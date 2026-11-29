"""Typed operation helpers bridging CREATE_LIST proposals to domain.lists.operations."""

from decimal import Decimal

from voice_engine.domain.lists.entities import (
    normalize_description,
    normalize_name,
    normalize_unit,
    parse_decimal_quantity,
)
from voice_engine.domain.lists.operations import (
    AddCategoryOp,
    AddItemOp,
    ListOperation,
    MoveItemOp,
    RemoveCategoryOp,
    RemoveItemOp,
    RenameCategoryOp,
    RenameListOp,
    UpdateDescriptionOp,
    UpdateItemOp,
)


def make_add_item_op(
    *,
    name: str,
    original_name: str | None = None,
    category_name: str = "General",
    quantity: Decimal | int | str | None = None,
    unit: str | None = None,
    description: str | None = None,
    checked: bool = False,
) -> AddItemOp:
    """Build a normalized AddItemOp preserving original_name separately from display name."""
    cleaned_name = normalize_name(name, field_label="Item name", max_length=160)
    cleaned_original = normalize_name(
        original_name if original_name and original_name.strip() else cleaned_name,
        field_label="Original item name",
        max_length=160,
    )
    cleaned_category = normalize_name(category_name, field_label="Category name", max_length=80)
    return AddItemOp(
        name=cleaned_name,
        original_name=cleaned_original,
        category_name=cleaned_category,
        quantity=parse_decimal_quantity(quantity),
        unit=normalize_unit(unit),
        description=normalize_description(description),
        checked=checked,
    )


def normalize_list_operation(op: ListOperation) -> ListOperation:
    """Return a structurally normalized copy of a ListOperation or raise ListDomainError."""
    if isinstance(op, AddItemOp):
        return make_add_item_op(
            name=op.name,
            original_name=op.original_name,
            category_name=op.category_name,
            quantity=op.quantity,
            unit=op.unit,
            description=op.description,
            checked=op.checked,
        )
    if isinstance(op, UpdateItemOp):
        return UpdateItemOp(
            item_id=normalize_name(op.item_id, field_label="Item ID", max_length=64),
            name=normalize_name(op.name, field_label="Item name", max_length=160)
            if op.name is not None
            else None,
            original_name=normalize_name(
                op.original_name, field_label="Original item name", max_length=160
            )
            if op.original_name is not None
            else None,
            description=normalize_description(op.description),
            quantity=parse_decimal_quantity(op.quantity),
            clear_quantity=op.clear_quantity,
            unit=normalize_unit(op.unit),
            clear_unit=op.clear_unit,
            checked=op.checked,
        )
    if isinstance(op, RemoveItemOp):
        return RemoveItemOp(
            item_id=normalize_name(op.item_id, field_label="Item ID", max_length=64),
        )
    if isinstance(op, MoveItemOp):
        return MoveItemOp(
            item_id=normalize_name(op.item_id, field_label="Item ID", max_length=64),
            target_category_name=normalize_name(
                op.target_category_name, field_label="Target category", max_length=80
            ),
        )
    if isinstance(op, AddCategoryOp):
        return AddCategoryOp(
            name=normalize_name(op.name, field_label="Category name", max_length=80),
        )
    if isinstance(op, RenameCategoryOp):
        return RenameCategoryOp(
            category_id=normalize_name(op.category_id, field_label="Category ID", max_length=64),
            new_name=normalize_name(op.new_name, field_label="Category name", max_length=80),
        )
    if isinstance(op, RemoveCategoryOp):
        return RemoveCategoryOp(
            category_id=normalize_name(op.category_id, field_label="Category ID", max_length=64),
        )
    if isinstance(op, RenameListOp):
        return RenameListOp(
            new_title=normalize_name(op.new_title, field_label="List title", max_length=120),
            is_manual=op.is_manual,
        )
    return UpdateDescriptionOp(description=normalize_description(op.description))
