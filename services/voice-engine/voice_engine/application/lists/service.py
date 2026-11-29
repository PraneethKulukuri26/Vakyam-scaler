"""Application orchestration for workspace List CRUD, operations, revisions, and exports."""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

from voice_engine.application.lists.dto import ExportedListFile, ListExportFormat
from voice_engine.application.lists.exporter import export_workspace_list
from voice_engine.application.lists.ports import ListRepository
from voice_engine.core.errors import ApplicationError
from voice_engine.domain.lists.entities import (
    ListActorType,
    ListArtifactState,
    ListRevision,
    WorkspaceList,
    normalize_description,
    normalize_name,
    normalize_unit,
    parse_decimal_quantity,
)
from voice_engine.domain.lists.exceptions import (
    ListNotFoundError,
    ListRevisionNotFoundError,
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
from voice_engine.domain.recordings.entities import ListRevisionProvenance
from voice_engine.use_cases.create_list.validator import validate_proposed_operations


class ListService:
    """Owns list CRUD, transactional operation application, revisions, and exports."""

    def __init__(self, *, repository: ListRepository) -> None:
        self._repo = repository

    def _require_workspace_owner(self, *, workspace_id: str, user_id: str) -> str:
        cleaned_ws = workspace_id.strip()
        if not cleaned_ws or not self._repo.workspace_exists_for_user(
            workspace_id=cleaned_ws,
            user_id=user_id,
        ):
            raise ApplicationError(
                "Workspace not found or you do not have access to it.",
                error_code="WORKSPACE_NOT_FOUND",
                status_code=404,
            )
        return cleaned_ws

    def _require_list_owner(self, *, list_id: str, user_id: str) -> WorkspaceList:
        cleaned_id = list_id.strip()
        existing = (
            self._repo.get_list_for_user(list_id=cleaned_id, user_id=user_id)
            if cleaned_id
            else None
        )
        if existing is None:
            raise ListNotFoundError()
        return existing

    def list_for_workspace(self, *, workspace_id: str, user_id: str) -> list[WorkspaceList]:
        """List all lists belonging to the verified user workspace."""
        cleaned_ws = self._require_workspace_owner(workspace_id=workspace_id, user_id=user_id)
        return self._repo.list_workspace_lists(workspace_id=cleaned_ws, user_id=user_id)

    def create_list(
        self,
        *,
        workspace_id: str,
        user_id: str,
        title: str,
        title_is_manual: bool = True,
        description: str | None = None,
        initial_operations: tuple[ListOperation, ...] = (),
        actor_type: ListActorType = ListActorType.USER,
        provenance: ListRevisionProvenance | None = None,
    ) -> WorkspaceList:
        """Create a new workspace list with optional validated initial operations."""
        cleaned_ws = self._require_workspace_owner(workspace_id=workspace_id, user_id=user_id)
        cleaned_title = normalize_name(title, field_label="List title", max_length=120)
        cleaned_desc = normalize_description(description)

        validated_ops = validate_proposed_operations(
            initial_operations,
            existing_list=None,
        )
        now_iso = datetime.now(UTC).isoformat()
        summary = f"Created list '{cleaned_title}'"
        if validated_ops:
            summary = f"{summary} with {len(validated_ops)} initial operation(s)"

        return self._repo.create_list(
            list_id=f"lst_{uuid4().hex[:20]}",
            workspace_id=cleaned_ws,
            user_id=user_id,
            title=cleaned_title,
            title_is_manual=title_is_manual,
            description=cleaned_desc,
            initial_operations=validated_ops,
            summary=summary,
            actor_type=actor_type,
            actor_id=user_id,
            created_at=now_iso,
            provenance=provenance,
        )

    def get_list(self, *, list_id: str, user_id: str) -> WorkspaceList:
        """Retrieve a user-owned list with all categories and items."""
        return self._require_list_owner(list_id=list_id, user_id=user_id)

    def apply_operations(
        self,
        *,
        list_id: str,
        user_id: str,
        expected_revision: int,
        operations: tuple[ListOperation, ...],
        actor_type: ListActorType = ListActorType.USER,
        summary: str | None = None,
        allow_auto_rename: bool = True,
        provenance: ListRevisionProvenance | None = None,
    ) -> WorkspaceList:
        """Validate and atomically apply typed operations with optimistic concurrency."""
        existing = self._require_list_owner(list_id=list_id, user_id=user_id)
        validated_ops = validate_proposed_operations(
            operations,
            existing_list=ListArtifactState.from_workspace_list(existing),
            allow_auto_rename=allow_auto_rename,
        )
        if not validated_ops:
            return existing

        resolved_summary = (
            summary.strip()
            if summary and summary.strip()
            else f"Applied {len(validated_ops)} update(s)"
        )
        return self._repo.apply_operations(
            list_id=existing.id,
            user_id=user_id,
            expected_revision=expected_revision,
            operations=validated_ops,
            actor_type=actor_type,
            actor_id=user_id,
            summary=resolved_summary,
            applied_at=datetime.now(UTC).isoformat(),
            provenance=provenance,
        )

    def update_metadata(
        self,
        *,
        list_id: str,
        user_id: str,
        expected_revision: int,
        title: str | None = None,
        description: str | None = None,
        update_description: bool = False,
    ) -> WorkspaceList:
        """Manually rename list title and/or update list description."""
        ops: list[ListOperation] = []
        if title is not None:
            ops.append(RenameListOp(new_title=title, is_manual=True))
        if update_description:
            ops.append(UpdateDescriptionOp(description=description))
        if not ops:
            return self._require_list_owner(list_id=list_id, user_id=user_id)
        return self.apply_operations(
            list_id=list_id,
            user_id=user_id,
            expected_revision=expected_revision,
            operations=tuple(ops),
            actor_type=ListActorType.USER,
            summary="Updated list details",
        )

    def add_category(
        self,
        *,
        list_id: str,
        user_id: str,
        expected_revision: int,
        name: str,
    ) -> WorkspaceList:
        """Add a category manually."""
        cleaned = normalize_name(name, field_label="Category name", max_length=80)
        return self.apply_operations(
            list_id=list_id,
            user_id=user_id,
            expected_revision=expected_revision,
            operations=(AddCategoryOp(name=cleaned),),
            summary=f"Added category '{cleaned}'",
        )

    def rename_category(
        self,
        *,
        list_id: str,
        user_id: str,
        category_id: str,
        expected_revision: int,
        new_name: str,
    ) -> WorkspaceList:
        """Rename an existing category."""
        cleaned = normalize_name(new_name, field_label="Category name", max_length=80)
        return self.apply_operations(
            list_id=list_id,
            user_id=user_id,
            expected_revision=expected_revision,
            operations=(RenameCategoryOp(category_id=category_id, new_name=cleaned),),
            summary=f"Renamed category to '{cleaned}'",
        )

    def remove_category(
        self,
        *,
        list_id: str,
        user_id: str,
        category_id: str,
        expected_revision: int,
    ) -> WorkspaceList:
        """Remove an empty category."""
        return self.apply_operations(
            list_id=list_id,
            user_id=user_id,
            expected_revision=expected_revision,
            operations=(RemoveCategoryOp(category_id=category_id),),
            summary="Removed empty category",
        )

    def add_item(
        self,
        *,
        list_id: str,
        user_id: str,
        expected_revision: int,
        name: str,
        original_name: str | None = None,
        category_name: str = "General",
        quantity: Decimal | int | str | None = None,
        unit: str | None = None,
        description: str | None = None,
        checked: bool = False,
    ) -> WorkspaceList:
        """Add an item manually into a category (creating category if absent)."""
        cleaned_name = normalize_name(name, field_label="Item name", max_length=160)
        cleaned_original = normalize_name(
            original_name if original_name and original_name.strip() else cleaned_name,
            field_label="Original item name",
            max_length=160,
        )
        cleaned_cat = normalize_name(category_name, field_label="Category name", max_length=80)
        op = AddItemOp(
            name=cleaned_name,
            original_name=cleaned_original,
            category_name=cleaned_cat,
            quantity=parse_decimal_quantity(quantity),
            unit=normalize_unit(unit),
            description=normalize_description(description),
            checked=checked,
        )
        return self.apply_operations(
            list_id=list_id,
            user_id=user_id,
            expected_revision=expected_revision,
            operations=(op,),
            summary=f"Added item '{cleaned_name}'",
        )

    def update_item(
        self,
        *,
        list_id: str,
        user_id: str,
        item_id: str,
        expected_revision: int,
        name: str | None = None,
        original_name: str | None = None,
        description: str | None = None,
        quantity: Decimal | int | str | None = None,
        clear_quantity: bool = False,
        unit: str | None = None,
        clear_unit: bool = False,
        checked: bool | None = None,
        target_category_name: str | None = None,
    ) -> WorkspaceList:
        """Update item properties and/or move item to another category in one revision."""
        ops: list[ListOperation] = []
        has_field_edit = any(
            [
                name is not None,
                original_name is not None,
                description is not None,
                quantity is not None,
                clear_quantity,
                unit is not None,
                clear_unit,
                checked is not None,
            ]
        )
        if has_field_edit:
            ops.append(
                UpdateItemOp(
                    item_id=item_id,
                    name=name,
                    original_name=original_name,
                    description=description,
                    quantity=parse_decimal_quantity(quantity),
                    clear_quantity=clear_quantity,
                    unit=unit,
                    clear_unit=clear_unit,
                    checked=checked,
                )
            )
        if target_category_name is not None:
            ops.append(MoveItemOp(item_id=item_id, target_category_name=target_category_name))

        if not ops:
            return self._require_list_owner(list_id=list_id, user_id=user_id)

        return self.apply_operations(
            list_id=list_id,
            user_id=user_id,
            expected_revision=expected_revision,
            operations=tuple(ops),
            summary="Updated list item",
        )

    def remove_item(
        self,
        *,
        list_id: str,
        user_id: str,
        item_id: str,
        expected_revision: int,
    ) -> WorkspaceList:
        """Remove an item manually from a list."""
        return self.apply_operations(
            list_id=list_id,
            user_id=user_id,
            expected_revision=expected_revision,
            operations=(RemoveItemOp(item_id=item_id),),
            summary="Removed list item",
        )

    def list_revisions(self, *, list_id: str, user_id: str) -> list[ListRevision]:
        """Return ordered revision history for a user-owned list."""
        self._require_list_owner(list_id=list_id, user_id=user_id)
        return self._repo.list_revisions(list_id=list_id, user_id=user_id)

    def restore_revision(
        self,
        *,
        list_id: str,
        user_id: str,
        revision_id: str,
        expected_revision: int,
    ) -> WorkspaceList:
        """Restore a historical revision snapshot by appending a new head revision."""
        self._require_list_owner(list_id=list_id, user_id=user_id)
        target = self._repo.get_revision_for_user(
            list_id=list_id,
            revision_id=revision_id.strip(),
            user_id=user_id,
        )
        if target is None:
            raise ListRevisionNotFoundError()

        return self._repo.restore_revision(
            list_id=list_id,
            user_id=user_id,
            expected_revision=expected_revision,
            target_revision_id=target.id,
            actor_id=user_id,
            restored_at=datetime.now(UTC).isoformat(),
        )

    def export_list(
        self,
        *,
        list_id: str,
        user_id: str,
        fmt: ListExportFormat,
    ) -> ExportedListFile:
        """Render canonical persisted list state into requested export format."""
        workspace_list = self._require_list_owner(list_id=list_id, user_id=user_id)
        return export_workspace_list(workspace_list, fmt)

    def delete_list(self, *, list_id: str, user_id: str) -> None:
        """Delete a user-owned list."""
        self._require_list_owner(list_id=list_id, user_id=user_id)
        deleted = self._repo.delete_list(list_id=list_id, user_id=user_id)
        if not deleted:
            raise ListNotFoundError()
