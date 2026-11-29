"""Unit tests for canonical List exporters (Markdown, TXT, JSON, CSV)."""

import csv
import io
import json
from decimal import Decimal

import pytest
from voice_engine.application.lists.dto import ListExportFormat
from voice_engine.application.lists.exporter import export_workspace_list
from voice_engine.domain.lists.entities import ListCategory, ListItem, ListStatus, WorkspaceList

pytestmark = pytest.mark.unit


def _sample_list() -> WorkspaceList:
    return WorkspaceList(
        id="lst_export_1",
        workspace_id="ws_1",
        user_id="usr_1",
        title="Grocery Shopping List",
        title_is_manual=False,
        description="Weekly household items.",
        status=ListStatus.ACTIVE,
        current_revision=2,
        categories=(
            ListCategory(
                id="cat_1",
                list_id="lst_export_1",
                name="Vegetables",
                normalized_name="vegetables",
                sort_order=0,
                items=(
                    ListItem(
                        id="itm_1",
                        list_id="lst_export_1",
                        category_id="cat_1",
                        name="Carrot",
                        original_name="క్యారెట్",
                        normalized_name="carrot",
                        description=None,
                        quantity=Decimal("1.5"),
                        unit="kg",
                        checked=True,
                        sort_order=0,
                        created_at="2026-01-01T00:00:00Z",
                        updated_at="2026-01-01T00:00:00Z",
                    ),
                ),
                created_at="2026-01-01T00:00:00Z",
                updated_at="2026-01-01T00:00:00Z",
            ),
        ),
        created_at="2026-01-01T00:00:00Z",
        updated_at="2026-01-01T00:00:00Z",
    )


def test_exporters_render_markdown_txt_json_and_csv_from_canonical_state() -> None:
    ws_list = _sample_list()

    md = export_workspace_list(ws_list, ListExportFormat.MARKDOWN)
    assert md.filename == "grocery-shopping-list.md"
    assert "# Grocery Shopping List" in md.content
    assert "## Vegetables" in md.content
    assert "- [x] Carrot (క్యారెట్) — 1.5 kg" in md.content

    txt = export_workspace_list(ws_list, ListExportFormat.TXT)
    assert txt.filename == "grocery-shopping-list.txt"
    assert "[Vegetables]" in txt.content
    assert "[x] Carrot (క్యారెట్) - 1.5 kg" in txt.content

    js = export_workspace_list(ws_list, ListExportFormat.JSON)
    parsed = json.loads(js.content)
    assert parsed["revision"] == 2
    assert parsed["categories"][0]["items"][0]["quantity"] == "1.5"
    assert parsed["categories"][0]["items"][0]["original_name"] == "క్యారెట్"

    csv_file = export_workspace_list(ws_list, ListExportFormat.CSV)
    rows = list(csv.reader(io.StringIO(csv_file.content)))
    assert rows[0] == [
        "Category",
        "Item",
        "Original Name",
        "Quantity",
        "Unit",
        "Checked",
        "Description",
    ]
    assert rows[1][:6] == ["Vegetables", "Carrot", "క్యారెట్", "1.5", "kg", "true"]


def test_csv_export_escapes_formula_prefixes_and_preserves_rfc4180_quoting() -> None:
    ws_list = WorkspaceList(
        id="lst_csv_safe",
        workspace_id="ws_1",
        user_id="usr_1",
        title="Safe Export List",
        title_is_manual=True,
        description=None,
        status=ListStatus.ACTIVE,
        current_revision=1,
        categories=(
            ListCategory(
                id="cat_1",
                list_id="lst_csv_safe",
                name='=HYPERLINK("http://bad"), "Quotes"',
                normalized_name="cat1",
                sort_order=0,
                items=(
                    ListItem(
                        id="itm_eq",
                        list_id="lst_csv_safe",
                        category_id="cat_1",
                        name="+SUM(A1:A2)",
                        original_name="-1+1",
                        normalized_name="eq",
                        description="@cmd\nline2",
                        quantity=Decimal("2.50"),
                        unit="\tkg",
                        checked=False,
                        sort_order=0,
                        created_at="2026-01-01T00:00:00Z",
                        updated_at="2026-01-01T00:00:00Z",
                    ),
                    ListItem(
                        id="itm_cr",
                        list_id="lst_csv_safe",
                        category_id="cat_1",
                        name='\r=IMPORTXML("x")',
                        original_name='Normal, "Quoted" Rice',
                        normalized_name="cr",
                        description="Ordinary description",
                        quantity=Decimal("3"),
                        unit="bags",
                        checked=True,
                        sort_order=1,
                        created_at="2026-01-01T00:00:00Z",
                        updated_at="2026-01-01T00:00:00Z",
                    ),
                ),
                created_at="2026-01-01T00:00:00Z",
                updated_at="2026-01-01T00:00:00Z",
            ),
        ),
        created_at="2026-01-01T00:00:00Z",
        updated_at="2026-01-01T00:00:00Z",
    )

    csv_file = export_workspace_list(ws_list, ListExportFormat.CSV)
    rows = list(csv.reader(io.StringIO(csv_file.content)))

    assert rows[1] == [
        '\'=HYPERLINK("http://bad"), "Quotes"',
        "'+SUM(A1:A2)",
        "'-1+1",
        "2.5",
        "'\tkg",
        "false",
        "'@cmd\nline2",
    ]
    assert rows[2] == [
        '\'=HYPERLINK("http://bad"), "Quotes"',
        '\'\r=IMPORTXML("x")',
        'Normal, "Quoted" Rice',
        "3",
        "bags",
        "true",
        "Ordinary description",
    ]
    # RFC 4180 quoting must wrap commas, doubled quotes, and embedded newlines properly
    assert '"\'=HYPERLINK(""http://bad""), ""Quotes"""' in csv_file.content
    assert '"Normal, ""Quoted"" Rice"' in csv_file.content
