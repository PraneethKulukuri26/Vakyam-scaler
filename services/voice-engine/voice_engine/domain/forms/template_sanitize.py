"""Clean up imported template definitions (photo/PDF reader or XLSForm) into a safe, valid form.

Every importer produces a raw dict; this module makes it consistent before a person reviews it:
safe unique keys, known field types, real options, size limits, and privacy (identity-number
fields become yes/no questions). Each change is reported as a plain note for the review screen.
"""

import re
import unicodedata
from typing import Any

from voice_engine.domain.forms.exceptions import FormTemplateError
from voice_engine.domain.forms.template import FieldType, parse_template

MAX_SECTIONS = 12
MAX_FIELDS_PER_GROUP = 60
MAX_OPTIONS = 40
MAX_DEPTH = 2  # section -> repeat -> nested repeat
MAX_LABEL = 120

_TYPE_ALIASES = {
    "text": "text",
    "string": "text",
    "textarea": "text",
    "paragraph": "text",
    "name": "text",
    "integer": "integer",
    "int": "integer",
    "number": "integer",
    "count": "integer",
    "age": "integer",
    "decimal": "decimal",
    "float": "decimal",
    "amount": "decimal",
    "money": "decimal",
    "measurement": "measurement",
    "length": "measurement",
    "date": "date",
    "dob": "date",
    "select": "select",
    "select_one": "select",
    "choice": "select",
    "radio": "select",
    "dropdown": "select",
    "multiselect": "multiselect",
    "select_multiple": "multiselect",
    "checkboxes": "multiselect",
    "boolean": "boolean",
    "yes_no": "boolean",
    "yesno": "boolean",
    "checkbox": "boolean",
    "phone": "phone",
    "mobile": "phone",
    "telephone": "phone",
}

# Labels/keys that ask for an identity or account NUMBER (never stored by voice).
_ID_NUMBER = re.compile(
    r"aadha+r|aadhar|uid\b|\bpan\b|passport\s*(no|number)|voter\s*id|epic|ration\s*card\s*(no|number)"
    r"|account\s*(no|number)|\bifsc\b|bank\s*a/?c|ఆధార్|आधार",
    re.IGNORECASE,
)


def _ascii_key(raw: str, fallback: str) -> str:
    text = unicodedata.normalize("NFKD", raw or "").encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-zA-Z0-9]+", "_", text).strip("_").lower()
    if not text or not text[0].isalpha():
        text = f"{fallback}_{text}" if text else fallback
    return text[:40]


def _code(raw: str, index: int) -> str:
    text = unicodedata.normalize("NFKD", raw or "").encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-zA-Z0-9]+", "_", text).strip("_").upper()
    return text[:40] or f"OPT_{index + 1}"


def _labels(raw: Any, fallback: str) -> dict[str, str]:
    if isinstance(raw, str):
        raw = {"en": raw}
    out: dict[str, str] = {}
    if isinstance(raw, dict):
        for lang, text in raw.items():
            if isinstance(text, str) and text.strip():
                out[str(lang)[:5]] = re.sub(r"\s+", " ", text).strip()[:MAX_LABEL]
    if not out:
        out["en"] = fallback.replace("_", " ").capitalize()
    return out


def _unique(key: str, used: set[str]) -> str:
    candidate, n = key, 2
    while candidate in used:
        candidate = f"{key[:36]}_{n}"
        n += 1
    used.add(candidate)
    return candidate


class _Cleaner:
    def __init__(self) -> None:
        self.notes: list[str] = []

    def options(self, raw: Any, field_label: str) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        seen: set[str] = set()
        for index, item in enumerate(raw or []):
            if isinstance(item, str):
                item = {"label": item}
            if not isinstance(item, dict):
                continue
            labels = _labels(item.get("label") or item.get("labels"), str(item.get("code", "")))
            code = _code(
                str(item.get("code") or labels.get("en") or next(iter(labels.values()))), index
            )
            if code in seen:
                continue
            seen.add(code)
            option: dict[str, Any] = {"code": code, "label": labels}
            if item.get("synonyms"):
                option["synonyms"] = [str(s)[:60] for s in item["synonyms"]][:10]
            out.append(option)
        if len(out) > MAX_OPTIONS:
            self.notes.append(f"'{field_label}': kept the first {MAX_OPTIONS} choices.")
            out = out[:MAX_OPTIONS]
        return out

    def field(self, raw: dict[str, Any], used: set[str], index: int) -> dict[str, Any] | None:
        labels = _labels(
            raw.get("label") or raw.get("labels"), str(raw.get("key") or f"field {index + 1}")
        )
        display = labels.get("en") or next(iter(labels.values()))
        key = _unique(_ascii_key(str(raw.get("key") or display), f"field_{index + 1}"), used)
        ftype = _TYPE_ALIASES.get(str(raw.get("type", "text")).strip().lower())
        if ftype is None:
            self.notes.append(f"'{display}': unknown type '{raw.get('type')}', made it text.")
            ftype = "text"
        out: dict[str, Any] = {"key": key, "type": ftype, "label": labels}
        if raw.get("required"):
            out["required"] = True

        if _ID_NUMBER.search(f"{key} {display}") and ftype not in ("boolean", "phone"):
            out["type"] = "boolean"
            out["key"] = _unique(f"has_{key}"[:40], used)
            out["label"] = {lang: f"{text}?" for lang, text in labels.items()}
            out["sensitive"] = True
            self.notes.append(
                f"'{display}': identity numbers are not stored by voice, "
                "so this became a yes/no question."
            )
            return out

        if ftype in ("select", "multiselect"):
            options = self.options(raw.get("options"), display)
            if len(options) < 2:
                self.notes.append(f"'{display}': fewer than 2 choices found, made it text.")
                out["type"] = "text"
            else:
                yes_no = {o["code"] for o in options} <= {"YES", "NO", "Y", "N", "HAAN", "NAHI"}
                if ftype == "select" and yes_no and len(options) == 2:
                    out["type"] = "boolean"
                else:
                    out["options"] = options
        for bound in ("min", "max"):
            value = raw.get(bound)
            if (
                isinstance(value, int | float)
                and not isinstance(value, bool)
                and out["type"] in ("integer", "decimal", "measurement")
            ):
                out[bound] = value
        if out["type"] == "measurement":
            out["unit"] = str(raw.get("unit") or "in")[:8]
        if isinstance(raw.get("visible_if"), dict):
            out["visible_if"] = raw["visible_if"]
        return out

    def group(
        self, raw: dict[str, Any], used: set[str], index: int, depth: int
    ) -> dict[str, Any] | None:
        labels = _labels(
            raw.get("title") or raw.get("label") or raw.get("labels"), f"section {index + 1}"
        )
        display = labels.get("en") or next(iter(labels.values()))
        key = _unique(_ascii_key(str(raw.get("key") or display), f"section_{index + 1}"), used)
        child_used: set[str] = set()
        fields = []
        for n, f in enumerate(raw.get("fields") or []):
            if isinstance(f, dict) and f.get("type") not in ("group",):
                cleaned = self.field(f, child_used, n)
                if cleaned:
                    fields.append(cleaned)
        if len(fields) > MAX_FIELDS_PER_GROUP:
            self.notes.append(f"'{display}': kept the first {MAX_FIELDS_PER_GROUP} fields.")
            fields = fields[:MAX_FIELDS_PER_GROUP]
        groups = []
        nested = [g for g in (raw.get("groups") or []) if isinstance(g, dict)]
        nested += [
            f for f in (raw.get("fields") or []) if isinstance(f, dict) and f.get("type") == "group"
        ]
        for n, g in enumerate(nested):
            if depth >= MAX_DEPTH:
                self.notes.append(f"'{display}': groups nested too deeply were dropped.")
                break
            cleaned = self.group(g, child_used, n, depth + 1)
            if cleaned:
                groups.append(cleaned)
        if not fields and not groups:
            self.notes.append(f"Section '{display}' had no usable fields and was removed.")
            return None
        out: dict[str, Any] = {"key": key, "title": labels, "fields": fields}
        if groups:
            out["groups"] = groups
        repeat = raw.get("repeat")
        if repeat:
            item_label = (
                repeat.get("item_label") if isinstance(repeat, dict) else None
            ) or raw.get("item_label")
            out["repeat"] = {
                "min": 0,
                "max": int(repeat.get("max", 30)) if isinstance(repeat, dict) else 30,
                "item_label": _labels(item_label, "item"),
            }
            summary = [f["key"] for f in fields if f["type"] in ("text", "select")][:2]
            if summary:
                out["summary_fields"] = summary
        return out


def sanitize_template(
    raw: dict[str, Any], *, key: str, fallback_title: str
) -> tuple[dict[str, Any], list[str]]:
    """Return (clean template dict, notes). Raises FormTemplateError if nothing usable remains."""
    cleaner = _Cleaner()
    used: set[str] = set()
    sections = []
    raw_sections = [s for s in (raw.get("sections") or []) if isinstance(s, dict)]
    if len(raw_sections) > MAX_SECTIONS:
        cleaner.notes.append(f"Kept the first {MAX_SECTIONS} sections.")
        raw_sections = raw_sections[:MAX_SECTIONS]
    for index, section in enumerate(raw_sections):
        cleaned = cleaner.group(section, used, index, 1)
        if cleaned:
            sections.append(cleaned)
    if not sections:
        raise FormTemplateError("No usable questions were found in this form.")
    template = {
        "key": key,
        "version": int(raw.get("version") or 1),
        "icon": "clipboard",
        "title": _labels(raw.get("title"), fallback_title),
        "description": _labels(raw.get("description"), ""),
        "sections": sections,
        "rules": [],
    }
    parse_template(template)  # final structural validation
    return template, cleaner.notes


def field_type_names() -> list[str]:
    return [t.value for t in FieldType]
