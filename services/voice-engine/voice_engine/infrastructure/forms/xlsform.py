"""Convert an XLSForm spreadsheet (ODK / KoboToolbox / SurveyCTO) into a raw template dict.

Supported: survey + choices sheets, multilingual labels (``label::Telugu (te)``), groups and
repeats (nested up to the sanitizer's depth), select_one / select_multiple, integer / decimal /
text / date / yes-no, ``required``, simple ``relevant`` (``${field} = 'code'``) and simple
numeric ``constraint`` bounds. Everything else (calculate, note, geopoint, media, metadata) is
skipped and reported as a note for the reviewer.
"""

import io
import re
from typing import Any

from openpyxl import load_workbook

from voice_engine.core.errors import ApplicationError

_TYPE_MAP = {
    "text": "text",
    "string": "text",
    "integer": "integer",
    "int": "integer",
    "decimal": "decimal",
    "range": "decimal",
    "date": "date",
    "datetime": "date",
}
_META = {
    "start",
    "end",
    "today",
    "deviceid",
    "subscriberid",
    "simserial",
    "phonenumber",
    "username",
    "email",
    "audit",
    "calculate",
    "hidden",
    "note",
    "acknowledge",
    "start-geopoint",
}
_MEDIA = {"geopoint", "geotrace", "geoshape", "image", "audio", "video", "file", "barcode", "time"}
_LANG_IN_PARENS = re.compile(r"\(([a-z]{2,3})\)\s*$", re.IGNORECASE)
_LANG_NAMES = {
    "english": "en",
    "telugu": "te",
    "hindi": "hi",
    "tamil": "ta",
    "kannada": "kn",
    "malayalam": "ml",
    "marathi": "mr",
    "bengali": "bn",
    "gujarati": "gu",
    "odia": "or",
    "punjabi": "pa",
    "urdu": "ur",
}
_RELEVANT = re.compile(r"^\s*\$\{(\w+)\}\s*=\s*['\"]([^'\"]+)['\"]\s*$")
_SELECTED = re.compile(r"^\s*selected\(\s*\$\{(\w+)\}\s*,\s*['\"]([^'\"]+)['\"]\s*\)\s*$")
_BOUND = re.compile(r"\.\s*(>=|<=|>|<)\s*(-?\d+(?:\.\d+)?)")


def _lang_code(column: str) -> str:
    """'label::Telugu (te)' -> 'te'; 'label' -> 'en'."""
    if "::" not in column:
        return "en"
    suffix = column.split("::", 1)[1].strip()
    match = _LANG_IN_PARENS.search(suffix)
    if match:
        return match.group(1).lower()
    return _LANG_NAMES.get(suffix.lower(), suffix.lower()[:5] or "en")


def _rows(sheet: Any) -> list[dict[str, Any]]:
    rows = list(sheet.iter_rows(values_only=True))
    if not rows:
        return []
    header = [str(h).strip() if h is not None else "" for h in rows[0]]
    out = []
    for row in rows[1:]:
        record = {
            header[i]: (str(v).strip() if v is not None else "")
            for i, v in enumerate(row)
            if i < len(header) and header[i]
        }
        if any(record.values()):
            out.append(record)
    return out


def _labels(row: dict[str, Any], prefix: str = "label") -> dict[str, str]:
    out: dict[str, str] = {}
    for column, value in row.items():
        base = column.split("::", 1)[0].strip().lower()
        if base == prefix and value:
            out.setdefault(_lang_code(column), value)
    return out


def _code(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "_", name).strip("_").upper()[:40]


def convert_xlsform(data: bytes) -> tuple[dict[str, Any], list[str]]:
    workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    sheets = {name.strip().lower(): workbook[name] for name in workbook.sheetnames}
    if "survey" not in sheets:
        raise ApplicationError(
            "This spreadsheet is not a valid XLSForm (needs a 'survey' sheet).",
            error_code="FORM_IMPORT_INVALID_XLSFORM",
            status_code=422,
        )
    notes: list[str] = []
    choices: dict[str, list[dict[str, Any]]] = {}
    if "choices" in sheets:
        for row in _rows(sheets["choices"]):
            list_name = row.get("list_name") or row.get("list name") or ""
            name = row.get("name", "")
            if list_name and name:
                choices.setdefault(list_name, []).append(
                    {"code": _code(name), "label": _labels(row) or {"en": name}}
                )
    title: dict[str, str] = {}
    if "settings" in sheets:
        settings_rows = _rows(sheets["settings"])
        if settings_rows:
            title = _labels(settings_rows[0], "form_title")

    root: dict[str, Any] = {
        "key": "details",
        "title": {"en": "Details"},
        "fields": [],
        "groups": [],
    }
    stack: list[dict[str, Any]] = [root]
    skipped: dict[str, int] = {}
    field_types: dict[str, str] = {}

    for row in _rows(sheets["survey"]):
        raw_type = re.sub(r"\s+", " ", row.get("type", "")).strip()
        name = row.get("name", "")
        head = raw_type.split(" ", 1)[0].lower()
        if head in ("begin_group", "begin_repeat") or raw_type.lower() in (
            "begin group",
            "begin repeat",
        ):
            is_repeat = "repeat" in raw_type.lower()
            group: dict[str, Any] = {
                "key": name or f"group_{len(stack[-1]['groups']) + 1}",
                "title": _labels(row) or {"en": name or "Group"},
                "fields": [],
                "groups": [],
            }
            if is_repeat:
                group["repeat"] = {"max": 30, "item_label": _labels(row) or {"en": name or "Item"}}
            stack[-1]["groups"].append(group)
            stack.append(group)
            continue
        if head in ("end_group", "end_repeat") or raw_type.lower() in ("end group", "end repeat"):
            if len(stack) > 1:
                stack.pop()
            continue
        if not raw_type or not name:
            continue
        if head in _META or head in _MEDIA:
            skipped[head] = skipped.get(head, 0) + 1
            continue

        field: dict[str, Any] = {"key": name, "label": _labels(row) or {"en": name}}
        if head in ("select_one", "select_multiple"):
            list_name = raw_type.split(" ", 1)[1].strip() if " " in raw_type else ""
            if list_name in ("yes_no", "yesno"):
                field["type"] = "boolean"
            else:
                field["type"] = "select" if head == "select_one" else "multiselect"
                field["options"] = choices.get(list_name, [])
                if not field["options"]:
                    notes.append(f"'{name}': choice list '{list_name}' was not found.")
        elif head in _TYPE_MAP:
            field["type"] = _TYPE_MAP[head]
            if head == "datetime":
                notes.append(f"'{name}': date and time became date only.")
        else:
            skipped[head] = skipped.get(head, 0) + 1
            continue
        if row.get("required", "").lower() in ("yes", "true", "1", "true()"):
            field["required"] = True
        constraint = row.get("constraint", "")
        for op, number in _BOUND.findall(constraint):
            value: float | int = float(number) if "." in number else int(number)
            field["min" if op.startswith(">") else "max"] = value
        relevant = row.get("relevant", "")
        if relevant:
            match = _RELEVANT.match(relevant) or _SELECTED.match(relevant)
            if match and field_types.get(match.group(1)) in ("select", "multiselect"):
                field["visible_if"] = {
                    "field": match.group(1).lower(),
                    "in": [_code(match.group(2))],
                }
            else:
                notes.append(
                    f"'{name}': show-only-when rule '{relevant[:60]}' "
                    "is not supported; always shown."
                )
        field_types[name] = field["type"]
        stack[-1]["fields"].append(field)

    if skipped:
        summary = ", ".join(f"{count} {kind}" for kind, count in sorted(skipped.items()))
        notes.append(f"Skipped items that cannot be answered by voice: {summary}.")

    sections: list[dict[str, Any]] = []
    if root["fields"]:
        sections.append(
            {"key": "details", "title": title or {"en": "Details"}, "fields": root["fields"]}
        )
    for group in root["groups"]:
        # Top-level groups become sections; a top-level repeat stays a repeating section.
        sections.append(group)
    return {"title": title, "sections": sections}, notes


class OpenpyxlXLSFormConverter:
    def convert(self, data: bytes) -> tuple[dict[str, Any], list[str]]:
        return convert_xlsform(data)
