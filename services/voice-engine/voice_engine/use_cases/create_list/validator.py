"""Deterministic structural validator for CREATE_LIST typed operations."""

from voice_engine.domain.lists.entities import ListArtifactState, casefold_key
from voice_engine.domain.lists.exceptions import ListDomainError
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
    serialize_operation,
)
from voice_engine.use_cases.create_list.operations import normalize_list_operation


def _update_changes_item(op: UpdateItemOp, existing_list: ListArtifactState | None) -> bool:
    """Return True when an UpdateItemOp would actually change the referenced item."""
    current = None
    if existing_list is not None:
        for cat in existing_list.categories:
            for item in cat.items:
                if item.id == op.item_id:
                    current = item
                    break
    if current is None:
        # Unknown item: keep it so the validator reports the bad reference explicitly.
        return True
    if op.clear_quantity and current.quantity is not None:
        return True
    if op.clear_unit and current.unit is not None:
        return True
    proposed = (
        (op.name, current.name),
        (op.original_name, current.original_name),
        (op.description, current.description),
        (op.quantity, current.quantity),
        (op.unit, current.unit),
        (op.checked, current.checked),
    )
    return any(new is not None and new != old for new, old in proposed)


def sanitize_voice_operations(
    operations: tuple[ListOperation, ...],
    *,
    existing_list: ListArtifactState | None,
) -> tuple[ListOperation, ...]:
    """Drop redundant LLM-proposed operations before strict validation (voice path only).

    Removes exact duplicate operations, updates that change nothing, and ``add_category``
    for a category that already exists or is created earlier in the same batch. Manual API
    callers keep strict duplicate-category errors because they bypass this step.
    """
    known_categories: set[str] = set()
    if existing_list is not None:
        known_categories.update(cat.normalized_name for cat in existing_list.categories)

    seen: set[tuple[tuple[str, object], ...]] = set()
    kept: list[ListOperation] = []
    for raw_op in operations:
        op = normalize_list_operation(raw_op)
        fingerprint = tuple(sorted(serialize_operation(op).items()))
        if fingerprint in seen:
            continue
        seen.add(fingerprint)

        if isinstance(op, UpdateItemOp) and not _update_changes_item(op, existing_list):
            continue
        if isinstance(op, AddCategoryOp):
            key = casefold_key(op.name)
            if key in known_categories:
                continue
            known_categories.add(key)
        elif isinstance(op, AddItemOp):
            known_categories.add(casefold_key(op.category_name))
        elif isinstance(op, MoveItemOp):
            known_categories.add(casefold_key(op.target_category_name))
        elif isinstance(op, RenameCategoryOp):
            known_categories.add(casefold_key(op.new_name))
        kept.append(op)
    return tuple(kept)


def validate_proposed_operations(
    operations: tuple[ListOperation, ...],
    *,
    existing_list: ListArtifactState | None,
    allow_auto_rename: bool = True,
) -> tuple[ListOperation, ...]:
    """Validate and normalize proposed ListOperations against current ListArtifactState.

    Enforces create-vs-update mode isolation, field invariants, ID existence,
    intra-batch conflict detection, manual-title protection, and empty-category rules.
    """
    existing_item_ids: set[str] = set()
    existing_cat_ids: set[str] = set()
    existing_cat_items: dict[str, set[str]] = {}
    existing_cat_id_to_norm_name: dict[str, str] = {}

    if existing_list is not None:
        for cat in existing_list.categories:
            existing_cat_ids.add(cat.id)
            existing_cat_id_to_norm_name[cat.id] = cat.normalized_name
            cat_item_ids = {item.id for item in cat.items}
            existing_cat_items[cat.id] = cat_item_ids
            existing_item_ids.update(cat_item_ids)

    normalized_ops = tuple(normalize_list_operation(raw_op) for raw_op in operations)

    removed_item_ids: set[str] = set()
    updated_item_ids: set[str] = set()
    moved_item_targets: dict[str, str] = {}
    added_category_names: set[str] = set()
    renamed_category_ids: set[str] = set()
    removed_category_ids: set[str] = set()
    targeted_item_category_names: set[str] = set()
    rename_list_count = 0
    update_desc_count = 0

    for op in normalized_ops:
        if existing_list is None and not isinstance(op, AddItemOp | AddCategoryOp):
            raise ListDomainError(
                f"Operation '{op.op_type.value}' is not permitted when creating a new list."
            )

        if isinstance(op, AddItemOp):
            targeted_item_category_names.add(casefold_key(op.category_name))
            continue

        if isinstance(op, AddCategoryOp):
            norm_cat = casefold_key(op.name)
            if norm_cat in added_category_names:
                raise ListDomainError(
                    f"Duplicate category creation '{op.name}' within the same operation batch."
                )
            added_category_names.add(norm_cat)
            continue

        if isinstance(op, RenameListOp):
            rename_list_count += 1
            if rename_list_count > 1:
                raise ListDomainError("Conflicting RenameListOp operations in the same batch.")
            continue

        if isinstance(op, UpdateDescriptionOp):
            update_desc_count += 1
            if update_desc_count > 1:
                raise ListDomainError(
                    "Conflicting UpdateDescriptionOp operations in the same batch."
                )
            continue

        if isinstance(op, UpdateItemOp):
            assert existing_list is not None
            if op.item_id not in existing_item_ids:
                raise ListDomainError(
                    f"Referenced item '{op.item_id}' does not exist in list revision "
                    f"{existing_list.current_revision}."
                )
            if op.clear_quantity and op.quantity is not None:
                raise ListDomainError(
                    f"Conflicting quantity update on item '{op.item_id}': "
                    "cannot set quantity and clear_quantity together."
                )
            if op.clear_unit and op.unit is not None:
                raise ListDomainError(
                    f"Conflicting unit update on item '{op.item_id}': "
                    "cannot set unit and clear_unit together."
                )
            if op.item_id in updated_item_ids:
                raise ListDomainError(
                    f"Conflicting multiple updates targeting item '{op.item_id}' in the same batch."
                )
            updated_item_ids.add(op.item_id)
            continue

        if isinstance(op, RemoveItemOp):
            assert existing_list is not None
            if op.item_id not in existing_item_ids:
                raise ListDomainError(
                    f"Referenced item '{op.item_id}' does not exist in list revision "
                    f"{existing_list.current_revision}."
                )
            if op.item_id in removed_item_ids:
                raise ListDomainError(
                    f"Duplicate RemoveItemOp targeting item '{op.item_id}' in the same batch."
                )
            removed_item_ids.add(op.item_id)
            continue

        if isinstance(op, MoveItemOp):
            assert existing_list is not None
            if op.item_id not in existing_item_ids:
                raise ListDomainError(
                    f"Referenced item '{op.item_id}' does not exist in list revision "
                    f"{existing_list.current_revision}."
                )
            if op.item_id in moved_item_targets:
                raise ListDomainError(
                    f"Conflicting multiple moves targeting item '{op.item_id}' in the same batch."
                )
            target_norm = casefold_key(op.target_category_name)
            moved_item_targets[op.item_id] = target_norm
            targeted_item_category_names.add(target_norm)
            continue

        if isinstance(op, RenameCategoryOp):
            if op.category_id not in existing_cat_ids:
                raise ListDomainError(f"Referenced category '{op.category_id}' does not exist.")
            if op.category_id in renamed_category_ids:
                raise ListDomainError(
                    f"Conflicting multiple renames targeting category '{op.category_id}'."
                )
            renamed_category_ids.add(op.category_id)
            continue

        if isinstance(op, RemoveCategoryOp):
            if op.category_id not in existing_cat_ids:
                raise ListDomainError(f"Referenced category '{op.category_id}' does not exist.")
            if op.category_id in removed_category_ids:
                raise ListDomainError(
                    f"Duplicate RemoveCategoryOp targeting category '{op.category_id}'."
                )
            removed_category_ids.add(op.category_id)

    # Second pass: order-independent intra-batch conflicts
    overlap_remove_update = removed_item_ids & updated_item_ids
    if overlap_remove_update:
        conflict_id = sorted(overlap_remove_update)[0]
        raise ListDomainError(
            f"Conflicting batch operations: cannot both remove and update item '{conflict_id}'."
        )

    overlap_remove_move = removed_item_ids & set(moved_item_targets.keys())
    if overlap_remove_move:
        conflict_id = sorted(overlap_remove_move)[0]
        raise ListDomainError(
            f"Conflicting batch operations: cannot both remove and move item '{conflict_id}'."
        )

    overlap_cat_rename_remove = removed_category_ids & renamed_category_ids
    if overlap_cat_rename_remove:
        conflict_cat = sorted(overlap_cat_rename_remove)[0]
        raise ListDomainError(
            f"Conflicting batch operations: cannot both rename and remove category "
            f"'{conflict_cat}'."
        )

    for cat_id in removed_category_ids:
        cat_norm_name = existing_cat_id_to_norm_name[cat_id]
        if cat_norm_name in targeted_item_category_names or cat_norm_name in added_category_names:
            raise ListDomainError(
                f"Conflicting batch operations: cannot remove category '{cat_id}' while "
                "adding or moving items into it."
            )
        remaining = {
            item_id
            for item_id in existing_cat_items.get(cat_id, set())
            if item_id not in removed_item_ids and item_id not in moved_item_targets
        }
        if remaining:
            raise ListDomainError(
                "Cannot remove a non-empty category unless all items are moved or removed."
            )

    validated: list[ListOperation] = []
    for op in normalized_ops:
        if (
            isinstance(op, RenameListOp)
            and existing_list is not None
            and existing_list.title_is_manual
            and not op.is_manual
            and not allow_auto_rename
        ):
            continue
        validated.append(op)

    return tuple(validated)
