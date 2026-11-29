"""Pure canonical exporters generating Markdown, TXT, JSON, and CSV from WorkspaceList."""

import csv
import io
import json
import re
from typing import Any

from voice_engine.application.lists.dto import ExportedListFile, ListExportFormat
from voice_engine.domain.lists.entities import WorkspaceList, format_decimal_quantity

_SLUG_RE = re.compile(r"[^a-z0-9]+")
_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _escape_csv_cell(value: str) -> str:
    """Neutralize spreadsheet formula triggers while preserving RFC 4180 CSV content."""
    if value.startswith(_CSV_FORMULA_PREFIXES):
        return f"'{value}"
    return value


def _safe_filename_stem(title: str) -> str:
    slug = _SLUG_RE.sub("-", title.lower()).strip("-")
    return slug[:60] or "vakyam-list"


def _format_item_qty(quantity_str: str | None, unit: str | None) -> str:
    if quantity_str and unit:
        return f"{quantity_str} {unit}"
    if quantity_str:
        return quantity_str
    if unit:
        return unit
    return ""


def _render_markdown(workspace_list: WorkspaceList) -> str:
    lines: list[str] = [f"# {workspace_list.title}", ""]
    if workspace_list.description:
        lines.extend([workspace_list.description, ""])

    if not workspace_list.categories:
        lines.append("_No items yet._")
        return "\n".join(lines).rstrip() + "\n"

    for category in workspace_list.categories:
        lines.append(f"## {category.name}")
        lines.append("")
        if not category.items:
            lines.append("_Empty category_")
        else:
            for item in category.items:
                mark = "x" if item.checked else " "
                qty_str = format_decimal_quantity(item.quantity)
                qty_unit = _format_item_qty(qty_str, item.unit)
                label = item.name
                if item.original_name != item.name:
                    label = f"{item.name} ({item.original_name})"
                suffix = f" — {qty_unit}" if qty_unit else ""
                desc = f" — {item.description}" if item.description else ""
                lines.append(f"- [{mark}] {label}{suffix}{desc}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def _render_txt(workspace_list: WorkspaceList) -> str:
    lines: list[str] = [workspace_list.title, "=" * len(workspace_list.title), ""]
    if workspace_list.description:
        lines.extend([workspace_list.description, ""])

    if not workspace_list.categories:
        lines.append("(No items yet)")
        return "\n".join(lines).rstrip() + "\n"

    for category in workspace_list.categories:
        lines.append(f"[{category.name}]")
        if not category.items:
            lines.append("  (empty)")
        else:
            for item in category.items:
                mark = "[x]" if item.checked else "[ ]"
                qty_unit = _format_item_qty(format_decimal_quantity(item.quantity), item.unit)
                suffix = f" - {qty_unit}" if qty_unit else ""
                orig = f" ({item.original_name})" if item.original_name != item.name else ""
                lines.append(f"  {mark} {item.name}{orig}{suffix}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def workspace_list_to_canonical_dict(workspace_list: WorkspaceList) -> dict[str, Any]:
    """Serialize WorkspaceList into canonical JSON structure with Decimal-safe quantities."""
    return {
        "list_id": workspace_list.id,
        "workspace_id": workspace_list.workspace_id,
        "title": workspace_list.title,
        "title_is_manual": workspace_list.title_is_manual,
        "description": workspace_list.description,
        "status": workspace_list.status.value,
        "revision": workspace_list.current_revision,
        "created_at": workspace_list.created_at,
        "updated_at": workspace_list.updated_at,
        "categories": [
            {
                "category_id": cat.id,
                "name": cat.name,
                "sort_order": cat.sort_order,
                "items": [
                    {
                        "item_id": item.id,
                        "name": item.name,
                        "original_name": item.original_name,
                        "description": item.description,
                        "quantity": format_decimal_quantity(item.quantity),
                        "unit": item.unit,
                        "checked": item.checked,
                        "sort_order": item.sort_order,
                    }
                    for item in cat.items
                ],
            }
            for cat in workspace_list.categories
        ],
    }


def _render_json(workspace_list: WorkspaceList) -> str:
    return json.dumps(
        workspace_list_to_canonical_dict(workspace_list),
        indent=2,
        ensure_ascii=False,
    )


def _render_csv(workspace_list: WorkspaceList) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["Category", "Item", "Original Name", "Quantity", "Unit", "Checked", "Description"]
    )
    for category in workspace_list.categories:
        for item in category.items:
            writer.writerow(
                [
                    _escape_csv_cell(category.name),
                    _escape_csv_cell(item.name),
                    _escape_csv_cell(item.original_name),
                    _escape_csv_cell(format_decimal_quantity(item.quantity) or ""),
                    _escape_csv_cell(item.unit or ""),
                    _escape_csv_cell("true" if item.checked else "false"),
                    _escape_csv_cell(item.description or ""),
                ]
            )
    return buf.getvalue()


def export_workspace_list(
    workspace_list: WorkspaceList,
    fmt: ListExportFormat,
) -> ExportedListFile:
    """Generate a downloadable export representation from canonical persisted list state."""
    stem = _safe_filename_stem(workspace_list.title)
    if fmt == ListExportFormat.MARKDOWN:
        return ExportedListFile(
            filename=f"{stem}.md",
            media_type="text/markdown; charset=utf-8",
            content=_render_markdown(workspace_list),
        )
    if fmt == ListExportFormat.TXT:
        return ExportedListFile(
            filename=f"{stem}.txt",
            media_type="text/plain; charset=utf-8",
            content=_render_txt(workspace_list),
        )
    if fmt == ListExportFormat.JSON:
        return ExportedListFile(
            filename=f"{stem}.json",
            media_type="application/json; charset=utf-8",
            content=_render_json(workspace_list),
        )
    return ExportedListFile(
        filename=f"{stem}.csv",
        media_type="text/csv; charset=utf-8",
        content=_render_csv(workspace_list),
    )
