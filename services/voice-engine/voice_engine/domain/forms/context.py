"""Compact, model-friendly views of a template and a submission's current values."""

from typing import Any

from voice_engine.domain.forms.submission import (
    ValueState,
    display_value,
    item_summary,
    value_state,
)
from voice_engine.domain.forms.template import FormField, FormGroup, FormTemplate, label_for


def _field_catalog(fdef: FormField, language: str | None) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "key": fdef.key,
        "type": fdef.type.value,
        "label": label_for(fdef.labels, "en"),
    }
    if language and language != "en" and language in fdef.labels:
        entry["label_local"] = fdef.labels[language]
    if fdef.required:
        entry["required"] = True
    if fdef.unit:
        entry["unit"] = fdef.unit
    if fdef.min is not None or fdef.max is not None:
        entry["range"] = [fdef.min, fdef.max]
    if fdef.sensitive:
        entry["sensitive"] = True
    if fdef.visible_if:
        entry["only_when"] = {fdef.visible_if.field: list(fdef.visible_if.values)}
    if fdef.options:
        entry["options"] = [
            {
                "code": o.code,
                "label": label_for(o.labels, "en"),
                **({"synonyms": list(o.synonyms)} if o.synonyms else {}),
            }
            for o in fdef.options
        ]
    return entry


def _group_catalog(prefix: str, group: FormGroup, language: str | None) -> dict[str, Any]:
    path = f"{prefix}{group.key}"
    entry: dict[str, Any] = {
        "group_path": path if not group.repeat else path,
        "repeat": group.repeat,
        "label": label_for(group.labels, "en"),
        "fields": [_field_catalog(f, language) for f in group.fields],
    }
    if group.repeat:
        entry["item_label"] = label_for(group.item_labels, "en")
        entry["max_items"] = group.max_items
    if group.groups:
        child_prefix = f"{path}[@ITEM]." if group.repeat else f"{path}."
        entry["groups"] = [_group_catalog(child_prefix, g, language) for g in group.groups]
    return entry


def template_catalog(template: FormTemplate, language: str | None) -> list[dict[str, Any]]:
    return [_group_catalog("", section, language) for section in template.sections]


def _values_view(
    group: FormGroup, container: dict[str, Any], language: str | None
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for fdef in group.fields:
        entry = container.get("values", {}).get(fdef.key)
        state = value_state(entry)
        if state == ValueState.MISSING:
            continue
        view: dict[str, Any] = {"value": entry.get("value"), "state": state.value}
        if entry.get("manual"):
            view["typed_by_user"] = True
        if state == ValueState.CONFLICT and entry.get("alternate"):
            view["also_heard"] = entry["alternate"].get("value")
        if fdef.options and entry.get("value") is not None:
            view["shown_as"] = display_value(fdef, entry, "en")
        out[fdef.key] = view
    return out


def current_state(
    template: FormTemplate, data: dict[str, Any], language: str | None
) -> list[dict[str, Any]]:
    """Values the model may refer to, with item paths (instance IDs) for every repeat item."""

    def walk(prefix: str, group: FormGroup, node: dict[str, Any]) -> dict[str, Any]:
        path = f"{prefix}{group.key}"
        if group.repeat:
            items = []
            for index, item in enumerate(node.get("items", [])):
                item_path = f"{path}[@{item['id']}]"
                view: dict[str, Any] = {
                    "item_path": item_path,
                    "summary": item_summary(group, item, index, "en"),
                    "values": _values_view(group, item, language),
                }
                if group.groups:
                    view["groups"] = [
                        walk(f"{item_path}.", g, item.get("groups", {}).get(g.key, {}))
                        for g in group.groups
                    ]
                items.append(view)
            return {"group_path": path, "items": items}
        view = {"group_path": path, "values": _values_view(group, node, language)}
        if group.groups:
            view["groups"] = [
                walk(f"{path}.", g, node.get("groups", {}).get(g.key, {})) for g in group.groups
            ]
        return view

    return [walk("", s, data.get(s.key, {})) for s in template.sections]
