"""Typed List mutation operations and lossless JSON serialization."""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Any

from voice_engine.domain.lists.entities import format_decimal_quantity, parse_decimal_quantity
from voice_engine.domain.lists.exceptions import ListDomainError


class ListOperationType(StrEnum):
    """Supported deterministic operations over a WorkspaceList."""

    ADD_ITEM = "add_item"
    UPDATE_ITEM = "update_item"
    REMOVE_ITEM = "remove_item"
    MOVE_ITEM = "move_item"
    ADD_CATEGORY = "add_category"
    RENAME_CATEGORY = "rename_category"
    REMOVE_CATEGORY = "remove_category"
    RENAME_LIST = "rename_list"
    UPDATE_DESCRIPTION = "update_description"


@dataclass(frozen=True)
class AddItemOp:
    """Add an item to a named or identified category."""

    name: str
    original_name: str
    category_name: str
    quantity: Decimal | None = None
    unit: str | None = None
    description: str | None = None
    checked: bool = False
    op_type: ListOperationType = ListOperationType.ADD_ITEM


@dataclass(frozen=True)
class UpdateItemOp:
    """Update fields on an existing list item."""

    item_id: str
    name: str | None = None
    original_name: str | None = None
    description: str | None = None
    quantity: Decimal | None = None
    clear_quantity: bool = False
    unit: str | None = None
    clear_unit: bool = False
    checked: bool | None = None
    op_type: ListOperationType = ListOperationType.UPDATE_ITEM


@dataclass(frozen=True)
class RemoveItemOp:
    """Remove an existing item from the list."""

    item_id: str
    op_type: ListOperationType = ListOperationType.REMOVE_ITEM


@dataclass(frozen=True)
class MoveItemOp:
    """Move an existing item to another category (creating the category if named)."""

    item_id: str
    target_category_name: str
    op_type: ListOperationType = ListOperationType.MOVE_ITEM


@dataclass(frozen=True)
class AddCategoryOp:
    """Create a category on the list if not already present."""

    name: str
    op_type: ListOperationType = ListOperationType.ADD_CATEGORY


@dataclass(frozen=True)
class RenameCategoryOp:
    """Rename an existing category."""

    category_id: str
    new_name: str
    op_type: ListOperationType = ListOperationType.RENAME_CATEGORY


@dataclass(frozen=True)
class RemoveCategoryOp:
    """Remove an empty category from the list."""

    category_id: str
    op_type: ListOperationType = ListOperationType.REMOVE_CATEGORY


@dataclass(frozen=True)
class RenameListOp:
    """Update list title and track whether rename was manual or automated."""

    new_title: str
    is_manual: bool = True
    op_type: ListOperationType = ListOperationType.RENAME_LIST


@dataclass(frozen=True)
class UpdateDescriptionOp:
    """Update or clear list description."""

    description: str | None
    op_type: ListOperationType = ListOperationType.UPDATE_DESCRIPTION


ListOperation = (
    AddItemOp
    | UpdateItemOp
    | RemoveItemOp
    | MoveItemOp
    | AddCategoryOp
    | RenameCategoryOp
    | RemoveCategoryOp
    | RenameListOp
    | UpdateDescriptionOp
)


def serialize_operation(op: ListOperation) -> dict[str, Any]:
    """Serialize a typed ListOperation into JSON-safe primitives preserving exact Decimals."""
    if isinstance(op, AddItemOp):
        return {
            "op_type": op.op_type.value,
            "name": op.name,
            "original_name": op.original_name,
            "category_name": op.category_name,
            "quantity": format_decimal_quantity(op.quantity),
            "unit": op.unit,
            "description": op.description,
            "checked": op.checked,
        }
    if isinstance(op, UpdateItemOp):
        return {
            "op_type": op.op_type.value,
            "item_id": op.item_id,
            "name": op.name,
            "original_name": op.original_name,
            "description": op.description,
            "quantity": format_decimal_quantity(op.quantity),
            "clear_quantity": op.clear_quantity,
            "unit": op.unit,
            "clear_unit": op.clear_unit,
            "checked": op.checked,
        }
    if isinstance(op, RemoveItemOp):
        return {"op_type": op.op_type.value, "item_id": op.item_id}
    if isinstance(op, MoveItemOp):
        return {
            "op_type": op.op_type.value,
            "item_id": op.item_id,
            "target_category_name": op.target_category_name,
        }
    if isinstance(op, AddCategoryOp):
        return {"op_type": op.op_type.value, "name": op.name}
    if isinstance(op, RenameCategoryOp):
        return {
            "op_type": op.op_type.value,
            "category_id": op.category_id,
            "new_name": op.new_name,
        }
    if isinstance(op, RemoveCategoryOp):
        return {"op_type": op.op_type.value, "category_id": op.category_id}
    if isinstance(op, RenameListOp):
        return {
            "op_type": op.op_type.value,
            "new_title": op.new_title,
            "is_manual": op.is_manual,
        }
    return {"op_type": op.op_type.value, "description": op.description}


def deserialize_operation(raw: dict[str, Any]) -> ListOperation:
    """Reconstruct a strongly typed ListOperation from stored JSON metadata."""
    op_type = raw.get("op_type")
    if op_type == ListOperationType.ADD_ITEM.value:
        return AddItemOp(
            name=str(raw["name"]),
            original_name=str(raw.get("original_name") or raw["name"]),
            category_name=str(raw["category_name"]),
            quantity=parse_decimal_quantity(raw.get("quantity")),
            unit=raw.get("unit"),
            description=raw.get("description"),
            checked=bool(raw.get("checked", False)),
        )
    if op_type == ListOperationType.UPDATE_ITEM.value:
        return UpdateItemOp(
            item_id=str(raw["item_id"]),
            name=raw.get("name"),
            original_name=raw.get("original_name"),
            description=raw.get("description"),
            quantity=parse_decimal_quantity(raw.get("quantity")),
            clear_quantity=bool(raw.get("clear_quantity", False)),
            unit=raw.get("unit"),
            clear_unit=bool(raw.get("clear_unit", False)),
            checked=raw.get("checked"),
        )
    if op_type == ListOperationType.REMOVE_ITEM.value:
        return RemoveItemOp(item_id=str(raw["item_id"]))
    if op_type == ListOperationType.MOVE_ITEM.value:
        return MoveItemOp(
            item_id=str(raw["item_id"]),
            target_category_name=str(raw["target_category_name"]),
        )
    if op_type == ListOperationType.ADD_CATEGORY.value:
        return AddCategoryOp(name=str(raw["name"]))
    if op_type == ListOperationType.RENAME_CATEGORY.value:
        return RenameCategoryOp(
            category_id=str(raw["category_id"]),
            new_name=str(raw["new_name"]),
        )
    if op_type == ListOperationType.REMOVE_CATEGORY.value:
        return RemoveCategoryOp(category_id=str(raw["category_id"]))
    if op_type == ListOperationType.RENAME_LIST.value:
        return RenameListOp(
            new_title=str(raw["new_title"]),
            is_manual=bool(raw.get("is_manual", True)),
        )
    if op_type == ListOperationType.UPDATE_DESCRIPTION.value:
        return UpdateDescriptionOp(description=raw.get("description"))
    raise ListDomainError(f"Unsupported stored operation type '{op_type}'.")
