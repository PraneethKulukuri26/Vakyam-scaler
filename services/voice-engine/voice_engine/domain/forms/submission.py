"""Submission data model: nested containers, permanent item IDs, value states, and paths.

Data layout (stored as JSON)::

    {
      "household": {"values": {"village": <value>}, "groups": {}},
      "members": {"items": [
          {"id": "m_ab12cd34", "values": {"age": <value>}, "groups": {"children": {"items": []}}}
      ]}
    }

A <value> is ``{"value": ..., "state": ..., "quote": ..., "confidence": ..., "manual": bool,
"updated_at": ..., "alternate": {"value": ..., "quote": ...} | None}``.

Paths address values without array positions, so edits never shift other items::

    household.village
    members[@m_ab12cd34].age
    members[@m_ab12cd34].children[@c_19be0000].name
    members[+son_1].age          # item created earlier in the same batch (client_ref)
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from typing import Any
from uuid import uuid4

from voice_engine.domain.forms.exceptions import FormPathError
from voice_engine.domain.forms.template import FormField, FormGroup, FormTemplate, label_for


class ValueState(StrEnum):
    FILLED = "filled"
    INFERRED = "inferred"
    APPROXIMATE = "approximate"
    UNKNOWN = "unknown"
    DECLINED = "declined"
    MISSING = "missing"
    CONFLICT = "conflict"


ANSWERED_STATES = frozenset(
    {
        ValueState.FILLED,
        ValueState.INFERRED,
        ValueState.APPROXIMATE,
        ValueState.UNKNOWN,
        ValueState.DECLINED,
    }
)

_SEGMENT_RE = re.compile(
    r"^(?P<key>[a-z][a-z0-9_]*)(?:\[(?P<sigil>[@+])(?P<ref>[A-Za-z0-9_\-]{1,40})\])?$"
)


@dataclass(frozen=True)
class PathPart:
    key: str
    ref: str | None = None
    is_new: bool = False  # True for "[+client_ref]"


def parse_path(path: str) -> tuple[PathPart, ...]:
    """Split a value/group/item path into parts; raise FormPathError on bad syntax."""
    raw = (path or "").strip()
    if not raw or len(raw) > 300:
        raise FormPathError("Empty or too long path.")
    parts: list[PathPart] = []
    for segment in raw.split("."):
        match = _SEGMENT_RE.match(segment.strip())
        if not match:
            raise FormPathError(f"Invalid path segment '{segment}'.")
        parts.append(
            PathPart(
                key=match["key"],
                ref=match["ref"],
                is_new=match["sigil"] == "+",
            )
        )
    return tuple(parts)


def format_path(parts: tuple[PathPart, ...]) -> str:
    out = []
    for part in parts:
        if part.ref is None:
            out.append(part.key)
        else:
            out.append(f"{part.key}[{'+' if part.is_new else '@'}{part.ref}]")
    return ".".join(out)


def new_item_id(group_key: str) -> str:
    prefix = (group_key[:1] or "i").lower()
    return f"{prefix}_{uuid4().hex[:10]}"


def empty_container(group: FormGroup) -> dict[str, Any]:
    if group.repeat:
        return {"items": []}
    return {
        "values": {},
        "groups": {child.key: empty_container(child) for child in group.groups},
    }


def empty_item(group: FormGroup, item_id: str) -> dict[str, Any]:
    return {
        "id": item_id,
        "values": {},
        "groups": {child.key: empty_container(child) for child in group.groups},
    }


def empty_data(template: FormTemplate) -> dict[str, Any]:
    return {section.key: empty_container(section) for section in template.sections}


def make_value(
    value: Any,
    *,
    state: ValueState,
    quote: str | None,
    confidence: float | None,
    manual: bool,
    now_iso: str,
) -> dict[str, Any]:
    return {
        "value": value,
        "state": state.value,
        "quote": quote,
        "confidence": confidence,
        "manual": manual,
        "updated_at": now_iso,
        "alternate": None,
    }


def value_state(entry: dict[str, Any] | None) -> ValueState:
    if not entry:
        return ValueState.MISSING
    try:
        return ValueState(entry.get("state", "missing"))
    except ValueError:
        return ValueState.MISSING


def is_visible(spec_visible_if: Any, container: dict[str, Any]) -> bool:
    """Evaluate a VisibleIf against sibling values in the same container."""
    if spec_visible_if is None:
        return True
    entry = container.get("values", {}).get(spec_visible_if.field)
    if not entry or entry.get("value") is None:
        return False
    return str(entry.get("value")) in spec_visible_if.values


@dataclass(frozen=True)
class ValueRef:
    """One defined field in one concrete container (whether or not it has a value)."""

    path: str
    field: FormField
    group: FormGroup
    container: dict[str, Any]
    item_id: str | None
    item_path: str | None
    visible: bool

    @property
    def entry(self) -> dict[str, Any] | None:
        return self.container.get("values", {}).get(self.field.key)


@dataclass(frozen=True)
class ItemRef:
    path: str
    group: FormGroup
    item: dict[str, Any]
    index: int


def iter_items(template: FormTemplate, data: dict[str, Any]) -> Iterator[ItemRef]:
    """Every repeat item at any depth, in display order."""

    def walk(prefix: str, group: FormGroup, node: dict[str, Any]) -> Iterator[ItemRef]:
        if group.repeat:
            for index, item in enumerate(node.get("items", [])):
                item_path = f"{prefix}{group.key}[@{item['id']}]"
                yield ItemRef(path=item_path, group=group, item=item, index=index)
                for child in group.groups:
                    yield from walk(
                        f"{item_path}.", child, item.get("groups", {}).get(child.key, {})
                    )
        else:
            for child in group.groups:
                yield from walk(
                    f"{prefix}{group.key}.", child, node.get("groups", {}).get(child.key, {})
                )

    for section in template.sections:
        yield from walk("", section, data.get(section.key, {}))


def iter_values(template: FormTemplate, data: dict[str, Any]) -> Iterator[ValueRef]:
    """Every field in every container, including missing ones, with visibility resolved."""

    def fields_of(
        prefix: str,
        group: FormGroup,
        container: dict[str, Any],
        item_id: str | None,
        item_path: str | None,
        parent_visible: bool,
    ) -> Iterator[ValueRef]:
        for fdef in group.fields:
            visible = parent_visible and is_visible(fdef.visible_if, container)
            yield ValueRef(
                path=f"{prefix}{fdef.key}",
                field=fdef,
                group=group,
                container=container,
                item_id=item_id,
                item_path=item_path,
                visible=visible,
            )
        for child in group.groups:
            child_visible = parent_visible and is_visible(child.visible_if, container)
            node = container.get("groups", {}).get(child.key, {})
            yield from walk(prefix, child, node, child_visible)

    def walk(
        prefix: str, group: FormGroup, node: dict[str, Any], visible: bool
    ) -> Iterator[ValueRef]:
        if group.repeat:
            for item in node.get("items", []):
                path = f"{prefix}{group.key}[@{item['id']}]"
                yield from fields_of(f"{path}.", group, item, item["id"], path, visible)
        else:
            yield from fields_of(f"{prefix}{group.key}.", group, node, None, None, visible)

    for section in template.sections:
        yield from walk("", section, data.get(section.key, {}), True)


def display_value(field: FormField, entry: dict[str, Any] | None, language: str | None) -> str:
    """Human-readable value in the user's language (option labels, yes/no)."""
    if not entry or entry.get("value") is None:
        return ""
    value = entry["value"]
    if field.options:
        codes = value if isinstance(value, list) else [value]
        names = []
        for code in codes:
            opt = field.option(str(code))
            names.append(label_for(opt.labels, language) if opt else str(code))
        return ", ".join(names)
    if isinstance(value, bool):
        return {"te": ("అవును", "లేదు"), "hi": ("हाँ", "नहीं")}.get(language or "", ("Yes", "No"))[
            0 if value else 1
        ]
    if field.unit and value is not None:
        return f"{value} {field.unit}"
    return str(value)


def item_summary(group: FormGroup, item: dict[str, Any], index: int, language: str | None) -> str:
    """Short label for a repeat item, e.g. "Member 2 · Son · 23"."""
    parts = [f"{label_for(group.item_labels, language)} {index + 1}"]
    for key in group.summary_fields:
        fdef = group.field(key)
        entry = item.get("values", {}).get(key)
        if fdef and entry and entry.get("value") is not None:
            parts.append(display_value(fdef, entry, language))
    return " · ".join(parts)
