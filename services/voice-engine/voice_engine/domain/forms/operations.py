"""Typed form operations and their deterministic, validated application.

The AI (or a manual edit) proposes operations; this module decides what is actually stored:
paths must exist, items must exist, voice values must quote the transcript, values must fit the
field type, and competing values follow fixed precedence rules (manual > correction > explicit
> inferred; disagreements become conflicts instead of silent overwrites).
"""

import copy
import re
from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum
from typing import Any

from voice_engine.domain.forms.exceptions import FormPathError
from voice_engine.domain.forms.normalize import NormalizationError, normalize_value, redact_ids
from voice_engine.domain.forms.quotes import quote_in_transcript
from voice_engine.domain.forms.submission import (
    PathPart,
    ValueState,
    empty_container,
    empty_item,
    make_value,
    new_item_id,
    parse_path,
    value_state,
)
from voice_engine.domain.forms.template import FormField, FormGroup, FormTemplate


class OpType(StrEnum):
    ADD_ITEM = "add_item"
    SET_VALUE = "set_value"
    BROADCAST_VALUE = "broadcast_value"
    MARK_STATE = "mark_state"
    CLEAR_VALUE = "clear_value"
    REMOVE_ITEM = "remove_item"


class Actor(StrEnum):
    VOICE = "voice"
    MANUAL = "manual"


# Words that signal the speaker is correcting something said earlier.
_CORRECTION_MARKERS = re.compile(
    r"(?:\b(?:no|not|actually|wait|sorry|correction|instead|wrong|change)\b"
    r"|కాదు|కాదండి|బదులు|తప్పు|నహీ|नहीं|नही|बल्कि|गलत|माफ़)",
    re.IGNORECASE,
)


def is_correction(*texts: str | None) -> bool:
    return any(t and _CORRECTION_MARKERS.search(t) for t in texts)


_ORDER = {
    OpType.ADD_ITEM: 0,
    OpType.BROADCAST_VALUE: 1,  # general statements first …
    OpType.SET_VALUE: 2,  # … so specific statements about one person win (E6)
    OpType.MARK_STATE: 3,
    OpType.CLEAR_VALUE: 4,
    OpType.REMOVE_ITEM: 5,
}


@dataclass(frozen=True)
class FormOp:
    op_type: OpType
    path: str | None = None
    group_path: str | None = None
    client_ref: str | None = None
    item_path: str | None = None
    field: str | None = None
    value: Any = None
    state: str | None = None
    quote: str | None = None
    confidence: float | None = None
    inferred: bool = False
    correction: bool = False
    approximate: bool = False
    except_items: tuple[str, ...] = ()


@dataclass
class OpOutcome:
    op: FormOp
    applied: bool
    reason: str | None = None
    paths: list[str] = field(default_factory=list)


@dataclass
class ApplyResult:
    data: dict[str, Any]
    outcomes: list[OpOutcome]
    item_ids: dict[str, str]

    @property
    def changed(self) -> bool:
        return any(o.paths for o in self.outcomes)

    @property
    def rejected(self) -> list[OpOutcome]:
        return [o for o in self.outcomes if not o.applied]


class _Rejected(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class _Applier:
    def __init__(
        self,
        template: FormTemplate,
        data: dict[str, Any],
        *,
        actor: Actor,
        transcript: str,
        today: date,
        now_iso: str,
    ) -> None:
        self.template = template
        self.data = copy.deepcopy(data)
        self.actor = actor
        self.transcript = transcript or ""
        self.today = today
        self.now_iso = now_iso
        self.refs: dict[str, str] = {}
        self.written_this_batch: set[str] = set()

    # ------------------------------------------------------------- resolution

    def _find_item(self, node: dict[str, Any], part: PathPart) -> dict[str, Any]:
        item_id = self.refs.get(part.ref or "") if part.is_new else part.ref
        if item_id is None:
            raise _Rejected(f"Unknown new item '+{part.ref}'.")
        for item in node.get("items", []):
            if item.get("id") == item_id:
                return item
        raise _Rejected(f"No item '{part.ref}' in '{part.key}'.")

    def _child_node(
        self, parent_group: FormGroup | None, parent_container: dict[str, Any] | None, key: str
    ) -> tuple[FormGroup, dict[str, Any]]:
        if parent_group is None:
            group = self.template.section(key)
            if group is None:
                raise _Rejected(f"Unknown section '{key}'.")
            node = self.data.setdefault(key, empty_container(group))
            return group, node
        group = parent_group.group(key)
        if group is None or parent_container is None:
            raise _Rejected(f"Unknown group '{key}'.")
        node = parent_container.setdefault("groups", {}).setdefault(key, empty_container(group))
        return group, node

    def container_at(self, parts: tuple[PathPart, ...]) -> tuple[FormGroup, dict[str, Any]]:
        group: FormGroup | None = None
        container: dict[str, Any] | None = None
        for part in parts:
            group, node = self._child_node(group, container, part.key)
            if group.repeat:
                if part.ref is None:
                    raise _Rejected(f"Say which {part.key} item (missing [@id]).")
                container = self._find_item(node, part)
            else:
                if part.ref is not None:
                    raise _Rejected(f"'{part.key}' is not a repeating group.")
                container = node
        if group is None or container is None:
            raise _Rejected("Empty path.")
        return group, container

    def group_node(self, parts: tuple[PathPart, ...]) -> tuple[FormGroup, dict[str, Any]]:
        if parts[-1].ref is not None:
            raise _Rejected("A group path must not point at one item.")
        if len(parts) == 1:
            group, node = self._child_node(None, None, parts[0].key)
        else:
            parent_group, parent_container = self.container_at(parts[:-1])
            group, node = self._child_node(parent_group, parent_container, parts[-1].key)
        if not group.repeat:
            raise _Rejected(f"'{group.key}' is not a repeating group.")
        return group, node

    def field_at(self, path: str) -> tuple[FormField, dict[str, Any], str]:
        parts = parse_path(path)
        if len(parts) < 2 or parts[-1].ref is not None:
            raise _Rejected(f"'{path}' is not a value path.")
        group, container = self.container_at(parts[:-1])
        fdef = group.field(parts[-1].key)
        if fdef is None:
            raise _Rejected(f"Unknown field '{parts[-1].key}' in '{group.key}'.")
        return fdef, container, self._canonical(parts)

    def _canonical(self, parts: tuple[PathPart, ...]) -> str:
        out = []
        for part in parts:
            if part.ref is None:
                out.append(part.key)
            else:
                item_id = self.refs.get(part.ref, part.ref) if part.is_new else part.ref
                out.append(f"{part.key}[@{item_id}]")
        return ".".join(out)

    # ------------------------------------------------------------- writing

    def _evidence(self, op: FormOp, fdef: FormField | None) -> str | None:
        if self.actor == Actor.MANUAL:
            return None
        if not quote_in_transcript(op.quote, self.transcript):
            raise _Rejected("The quoted words are not in what was said.")
        # Evidence is stored, so long digit runs (Aadhaar, phone) are always removed from it.
        return redact_ids(op.quote)

    def _spoken_correction(self, op: FormOp) -> bool:
        """Correction words in the quote or the transcript ("no, 19", "actually …")."""
        if self.actor != Actor.VOICE:
            return False
        return is_correction(op.quote, self.transcript)

    def _normalize(self, fdef: FormField, raw: Any) -> Any:
        try:
            return normalize_value(fdef, raw, today=self.today)
        except NormalizationError as exc:
            raise _Rejected(str(exc)) from exc

    def merge(
        self,
        container: dict[str, Any],
        fdef: FormField,
        canonical_path: str,
        value: Any,
        *,
        state: ValueState,
        quote: str | None,
        confidence: float | None,
        correction: bool,
    ) -> bool:
        """Write a value following the precedence rules. Returns True if storage changed."""
        values = container.setdefault("values", {})
        existing = values.get(fdef.key)
        current = value_state(existing)
        new_entry = make_value(
            value,
            state=state,
            quote=quote,
            confidence=confidence,
            manual=self.actor == Actor.MANUAL,
            now_iso=self.now_iso,
        )

        def write() -> bool:
            values[fdef.key] = new_entry
            self.written_this_batch.add(canonical_path)
            return True

        if self.actor == Actor.MANUAL or current == ValueState.MISSING:
            return write()
        # Inside one utterance the last statement wins ("18… no, 19").
        if canonical_path in self.written_this_batch:
            return write()
        same = existing.get("value") == value
        if same:
            if (
                current in (ValueState.INFERRED, ValueState.APPROXIMATE, ValueState.CONFLICT)
                and state == ValueState.FILLED
            ):
                return write()
            return False
        if state == ValueState.INFERRED and current not in (
            ValueState.INFERRED,
            ValueState.UNKNOWN,
        ):
            return False  # never let an inference replace something stated
        if current in (
            ValueState.INFERRED,
            ValueState.UNKNOWN,
            ValueState.DECLINED,
            ValueState.APPROXIMATE,
        ):
            return write()
        if existing.get("manual") or not correction:
            # Manual edits are never silently overwritten; unannounced disagreement is a conflict.
            existing["state"] = ValueState.CONFLICT.value
            existing["alternate"] = {"value": value, "quote": quote}
            existing["updated_at"] = self.now_iso
            self.written_this_batch.add(canonical_path)
            return True
        return write()

    # ------------------------------------------------------------- op handlers

    def add_item(self, op: FormOp) -> list[str]:
        if not op.group_path:
            raise _Rejected("add_item needs group_path.")
        group, node = self.group_node(parse_path(op.group_path))
        if len(node["items"]) >= group.max_items:
            raise _Rejected(f"At most {group.max_items} items allowed.")
        ref = (op.client_ref or "").strip()
        if self.actor == Actor.VOICE and not ref:
            raise _Rejected("add_item needs client_ref.")
        if ref and ref in self.refs:
            raise _Rejected(f"client_ref '{ref}' used twice.")
        item_id = new_item_id(group.key)
        node["items"].append(empty_item(group, item_id))
        if ref:
            self.refs[ref] = item_id
        return [f"{op.group_path}[@{item_id}]"]

    def set_value(self, op: FormOp) -> list[str]:
        if not op.path:
            raise _Rejected("set_value needs path.")
        fdef, container, canonical = self.field_at(op.path)
        quote = self._evidence(op, fdef)
        value = self._normalize(fdef, op.value)
        state = (
            ValueState.INFERRED
            if op.inferred
            else ValueState.APPROXIMATE
            if op.approximate
            else ValueState.FILLED
        )
        changed = self.merge(
            container,
            fdef,
            canonical,
            value,
            state=state,
            quote=quote,
            confidence=op.confidence,
            correction=op.correction or self._spoken_correction(op),
        )
        paths = [canonical] if changed else []
        if changed:
            paths += self._apply_implications(fdef, value, container, canonical, quote)
        return paths

    def _apply_implications(
        self,
        fdef: FormField,
        value: Any,
        container: dict[str, Any],
        canonical: str,
        quote: str | None,
    ) -> list[str]:
        """Fill sibling fields implied by a choice (relation SON -> sex M) when they are empty."""
        option = fdef.option(str(value)) if fdef.options else None
        if option is None or not option.implies:
            return []
        group = self._group_of(container)
        written: list[str] = []
        for key, implied in option.implies:
            target = group.field(key) if group else None
            current = value_state(container.get("values", {}).get(key))
            if target is None or current != ValueState.MISSING:
                continue
            container.setdefault("values", {})[key] = make_value(
                implied,
                state=ValueState.INFERRED,
                quote=quote,
                confidence=None,
                manual=False,
                now_iso=self.now_iso,
            )
            written.append(canonical.rsplit(".", 1)[0] + f".{key}")
        return written

    def _group_of(self, container: dict[str, Any]) -> FormGroup | None:
        """Template group that owns a concrete container (section or repeat item)."""

        def walk(group: FormGroup, node: dict[str, Any]) -> FormGroup | None:
            nodes = node.get("items", []) if group.repeat else [node]
            for current in nodes:
                if current is container:
                    return group
                for child in group.groups:
                    found = walk(child, current.get("groups", {}).get(child.key, {}))
                    if found:
                        return found
            return None

        for section in self.template.sections:
            found = walk(section, self.data.get(section.key, {}))
            if found:
                return found
        return None

    def broadcast(self, op: FormOp) -> list[str]:
        if not op.group_path or not op.field:
            raise _Rejected("broadcast_value needs group_path and field.")
        parts = parse_path(op.group_path)
        group, node = self.group_node(parts)
        fdef = group.field(op.field)
        if fdef is None:
            raise _Rejected(f"Unknown field '{op.field}' in '{group.key}'.")
        quote = self._evidence(op, fdef)
        value = self._normalize(fdef, op.value)
        excluded: set[str] = set()
        for raw in op.except_items:
            try:
                last = parse_path(raw)[-1]
            except FormPathError:
                continue
            if last.ref:
                excluded.add(self.refs.get(last.ref, last.ref) if last.is_new else last.ref)
        if not node["items"]:
            raise _Rejected("No items to apply this to yet.")
        prefix = self._canonical(parts)
        changed: list[str] = []
        for item in node["items"]:
            if item["id"] in excluded:
                continue
            path = f"{prefix}[@{item['id']}].{fdef.key}"
            if self.merge(
                item,
                fdef,
                path,
                value,
                state=ValueState.INFERRED if op.inferred else ValueState.FILLED,
                quote=quote,
                confidence=op.confidence,
                correction=op.correction,
            ):
                changed.append(path)
        return changed

    def mark_state(self, op: FormOp) -> list[str]:
        if not op.path or op.state not in (ValueState.UNKNOWN.value, ValueState.DECLINED.value):
            raise _Rejected("mark_state needs path and state unknown/declined.")
        fdef, container, canonical = self.field_at(op.path)
        quote = self._evidence(op, fdef)
        existing = container.get("values", {}).get(fdef.key)
        corrected = op.correction or self._spoken_correction(op)
        if (
            self.actor == Actor.VOICE
            and value_state(existing) in (ValueState.FILLED, ValueState.CONFLICT)
            and (existing.get("manual") or not corrected)
        ):
            raise _Rejected("A value was already given; keeping it.")
        container.setdefault("values", {})[fdef.key] = make_value(
            None,
            state=ValueState(op.state),
            quote=quote,
            confidence=None,
            manual=self.actor == Actor.MANUAL,
            now_iso=self.now_iso,
        )
        return [canonical]

    def clear_value(self, op: FormOp) -> list[str]:
        if not op.path:
            raise _Rejected("clear_value needs path.")
        fdef, container, canonical = self.field_at(op.path)
        if self.actor == Actor.VOICE:
            self._evidence(op, fdef)
        if container.get("values", {}).pop(fdef.key, None) is None:
            return []
        return [canonical]

    def remove_item(self, op: FormOp) -> list[str]:
        if not op.item_path:
            raise _Rejected("remove_item needs item_path.")
        parts = parse_path(op.item_path)
        if parts[-1].ref is None:
            raise _Rejected("remove_item must point at one item.")
        if self.actor == Actor.VOICE:
            self._evidence(op, None)
        group_parts = (*parts[:-1], PathPart(key=parts[-1].key))
        _, node = self.group_node(group_parts)
        item = self._find_item(node, parts[-1])
        node["items"].remove(item)
        return [self._canonical(parts)]


def apply_operations(
    template: FormTemplate,
    data: dict[str, Any],
    ops: list[FormOp] | tuple[FormOp, ...],
    *,
    actor: Actor,
    transcript: str = "",
    today: date,
    now_iso: str,
) -> ApplyResult:
    """Apply ops in a safe order; invalid ops are rejected individually with a reason."""
    applier = _Applier(
        template, data, actor=actor, transcript=transcript, today=today, now_iso=now_iso
    )
    handlers = {
        OpType.ADD_ITEM: applier.add_item,
        OpType.SET_VALUE: applier.set_value,
        OpType.BROADCAST_VALUE: applier.broadcast,
        OpType.MARK_STATE: applier.mark_state,
        OpType.CLEAR_VALUE: applier.clear_value,
        OpType.REMOVE_ITEM: applier.remove_item,
    }
    # Drop exact duplicates (models sometimes repeat an operation).
    unique: list[FormOp] = []
    for op in ops:
        if op not in unique:
            unique.append(op)
    ordered = sorted(enumerate(unique), key=lambda pair: (_ORDER[pair[1].op_type], pair[0]))
    outcomes: list[OpOutcome] = []
    for _, op in ordered:
        try:
            paths = handlers[op.op_type](op)
            outcomes.append(
                OpOutcome(op=op, applied=True, paths=paths, reason=None if paths else "No change.")
            )
        except (_Rejected, FormPathError) as exc:
            reason = exc.reason if isinstance(exc, _Rejected) else exc.message
            outcomes.append(OpOutcome(op=op, applied=False, reason=reason))
    return ApplyResult(data=applier.data, outcomes=outcomes, item_ids=dict(applier.refs))
