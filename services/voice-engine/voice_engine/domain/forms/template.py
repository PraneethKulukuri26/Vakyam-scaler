"""Form template model: sections, nested repeating groups, typed fields, options, and rules.

Templates are plain data (dicts) parsed into frozen dataclasses so they can come from the
built-in library today and from photo/XLSForm import later without code changes.
"""

from collections.abc import Iterator
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from voice_engine.domain.forms.exceptions import FormTemplateError

Labels = dict[str, str]


class FieldType(StrEnum):
    TEXT = "text"
    INTEGER = "integer"
    DECIMAL = "decimal"
    MEASUREMENT = "measurement"
    DATE = "date"
    SELECT = "select"
    MULTISELECT = "multiselect"
    BOOLEAN = "boolean"
    PHONE = "phone"


class RuleLevel(StrEnum):
    ERROR = "error"
    WARNING = "warning"


def label_for(labels: Labels, language: str | None) -> str:
    """Label in the requested language, falling back to English, then any value."""
    if language and language in labels:
        return labels[language]
    if "en" in labels:
        return labels["en"]
    return next(iter(labels.values()), "")


@dataclass(frozen=True)
class FormOption:
    code: str
    labels: Labels
    synonyms: tuple[str, ...] = ()
    # Sibling values this choice implies, e.g. SON -> (("sex", "M"),). Stored as inferred.
    implies: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class VisibleIf:
    """Show a field or group only when a sibling field has one of the given values."""

    field: str
    values: tuple[str, ...]


@dataclass(frozen=True)
class FormField:
    key: str
    type: FieldType
    labels: Labels
    required: bool = False
    min: float | None = None
    max: float | None = None
    unit: str | None = None
    options: tuple[FormOption, ...] = ()
    sensitive: bool = False
    visible_if: VisibleIf | None = None

    def option(self, code: str) -> FormOption | None:
        return next((opt for opt in self.options if opt.code == code), None)


@dataclass(frozen=True)
class FormGroup:
    """A section or nested group. Repeating groups hold items (e.g. household members)."""

    key: str
    labels: Labels
    fields: tuple[FormField, ...] = ()
    groups: tuple["FormGroup", ...] = ()
    repeat: bool = False
    min_items: int = 0
    max_items: int = 50
    item_labels: Labels = field(default_factory=dict)
    summary_fields: tuple[str, ...] = ()
    visible_if: VisibleIf | None = None

    def field(self, key: str) -> FormField | None:
        return next((f for f in self.fields if f.key == key), None)

    def group(self, key: str) -> "FormGroup | None":
        return next((g for g in self.groups if g.key == key), None)


@dataclass(frozen=True)
class FormRule:
    """Typed, declarative validation rule evaluated by deterministic code.

    Types:
      * ``count_matches``  — number of items in ``group`` equals the value of ``count_path``.
      * ``exactly_one``    — exactly one item in ``group`` has ``field`` == ``value``.
      * ``younger_than``   — items whose ``role_field`` is in ``subject_values`` have ``field``
        smaller than the largest ``field`` among items whose role is in ``than_values``.
      * ``min_value_when`` — ``field`` >= ``min`` for items whose ``when_field`` is in
        ``when_values``.
    """

    id: str
    type: str
    level: RuleLevel
    messages: Labels
    params: dict[str, Any]


@dataclass(frozen=True)
class FormTemplate:
    key: str
    version: int
    titles: Labels
    descriptions: Labels
    sections: tuple[FormGroup, ...]
    rules: tuple[FormRule, ...] = ()
    icon: str = "clipboard"

    def section(self, key: str) -> FormGroup | None:
        return next((s for s in self.sections if s.key == key), None)

    def iter_groups(self) -> Iterator[tuple[str, FormGroup]]:
        """Yield (dotted group path without item ids, group) for every group, depth-first."""

        def walk(prefix: str, group: FormGroup) -> Iterator[tuple[str, FormGroup]]:
            path = f"{prefix}.{group.key}" if prefix else group.key
            yield path, group
            for child in group.groups:
                yield from walk(path, child)

        for section in self.sections:
            yield from walk("", section)


# ---------------------------------------------------------------- parsing


def _labels(raw: Any, fallback: str) -> Labels:
    if isinstance(raw, dict) and raw:
        return {str(k): str(v) for k, v in raw.items()}
    if isinstance(raw, str) and raw.strip():
        return {"en": raw.strip()}
    return {"en": fallback.replace("_", " ").capitalize()}


def _visible_if(raw: Any) -> VisibleIf | None:
    if not raw:
        return None
    if not isinstance(raw, dict) or "field" not in raw or "in" not in raw:
        raise FormTemplateError("visible_if needs 'field' and 'in'.")
    return VisibleIf(field=str(raw["field"]), values=tuple(str(v) for v in raw["in"]))


def _parse_options(raw: Any, code_lists: dict[str, Any]) -> tuple[FormOption, ...]:
    if isinstance(raw, str):
        name = raw
        raw = code_lists.get(name)
        if raw is None:
            raise FormTemplateError(f"Unknown code list '{name}'.")
    options: list[FormOption] = []
    for item in raw or ():
        code = str(item["code"])
        options.append(
            FormOption(
                code=code,
                labels=_labels(item.get("label"), code),
                synonyms=tuple(str(s) for s in item.get("synonyms", ())),
                implies=tuple((str(k), str(v)) for k, v in (item.get("implies") or {}).items()),
            )
        )
    return tuple(options)


def _parse_field(raw: dict[str, Any], code_lists: dict[str, Any]) -> FormField:
    key = str(raw["key"])
    try:
        ftype = FieldType(raw.get("type", "text"))
    except ValueError as exc:
        raise FormTemplateError(f"Field '{key}' has unknown type '{raw.get('type')}'.") from exc
    options = _parse_options(raw.get("options") or raw.get("code_list"), code_lists)
    if ftype in (FieldType.SELECT, FieldType.MULTISELECT) and not options:
        raise FormTemplateError(f"Choice field '{key}' needs options.")
    return FormField(
        key=key,
        type=ftype,
        labels=_labels(raw.get("label"), key),
        required=bool(raw.get("required", False)),
        min=raw.get("min"),
        max=raw.get("max"),
        unit=raw.get("unit"),
        options=options,
        sensitive=bool(raw.get("sensitive", False)),
        visible_if=_visible_if(raw.get("visible_if")),
    )


def _parse_group(raw: dict[str, Any], code_lists: dict[str, Any]) -> FormGroup:
    key = str(raw["key"])
    repeat_raw = raw.get("repeat")
    fields = tuple(
        _parse_field(f, code_lists) for f in raw.get("fields", ()) if f.get("type") != "group"
    )
    groups = tuple(
        _parse_group(g, code_lists)
        for g in [
            *raw.get("groups", ()),
            *[f for f in raw.get("fields", ()) if f.get("type") == "group"],
        ]
    )
    keys = [f.key for f in fields] + [g.key for g in groups]
    if len(keys) != len(set(keys)):
        raise FormTemplateError(f"Group '{key}' has duplicate field keys.")
    return FormGroup(
        key=key,
        labels=_labels(raw.get("title") or raw.get("label"), key),
        fields=fields,
        groups=groups,
        repeat=bool(repeat_raw),
        min_items=int((repeat_raw or {}).get("min", 0)) if isinstance(repeat_raw, dict) else 0,
        max_items=int((repeat_raw or {}).get("max", 50)) if isinstance(repeat_raw, dict) else 50,
        item_labels=_labels(
            (repeat_raw or {}).get("item_label") if isinstance(repeat_raw, dict) else None, "item"
        ),
        summary_fields=tuple(raw.get("summary_fields", ())),
        visible_if=_visible_if(raw.get("visible_if")),
    )


def parse_template(raw: dict[str, Any]) -> FormTemplate:
    """Parse and validate a template definition."""
    code_lists = raw.get("code_lists", {})
    sections = tuple(_parse_group(s, code_lists) for s in raw.get("sections", ()))
    if not sections:
        raise FormTemplateError("A form needs at least one section.")
    section_keys = [s.key for s in sections]
    if len(section_keys) != len(set(section_keys)):
        raise FormTemplateError("Section keys must be unique.")
    rules = tuple(
        FormRule(
            id=str(r["id"]),
            type=str(r["type"]),
            level=RuleLevel(r.get("level", "error")),
            messages=_labels(r.get("message"), r["id"]),
            params={k: v for k, v in r.items() if k not in {"id", "type", "level", "message"}},
        )
        for r in raw.get("rules", ())
    )
    return FormTemplate(
        key=str(raw["key"]),
        version=int(raw.get("version", 1)),
        titles=_labels(raw.get("title"), raw["key"]),
        descriptions=_labels(raw.get("description"), ""),
        sections=sections,
        rules=rules,
        icon=str(raw.get("icon", "clipboard")),
    )
