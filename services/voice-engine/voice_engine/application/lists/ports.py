"""Persistence port decoupling ListService from SQLite storage details."""

from typing import Protocol

from voice_engine.domain.lists.entities import (
    ListActorType,
    ListRevision,
    WorkspaceList,
)
from voice_engine.domain.lists.operations import ListOperation
from voice_engine.domain.recordings.entities import ListRevisionProvenance


class ListRepository(Protocol):
    """Storage interface for transactional List, Category, Item, and Revision operations."""

    def initialize(self) -> None:
        """Apply additive versioned list schema migrations."""
        ...

    def workspace_exists_for_user(self, *, workspace_id: str, user_id: str) -> bool:
        """Verify `workspace_id` belongs strictly to `user_id`."""
        ...

    def list_workspace_lists(self, *, workspace_id: str, user_id: str) -> list[WorkspaceList]:
        """Return all lists inside `workspace_id` owned by `user_id`."""
        ...

    def create_list(
        self,
        *,
        list_id: str,
        workspace_id: str,
        user_id: str,
        title: str,
        title_is_manual: bool,
        description: str | None,
        initial_operations: tuple[ListOperation, ...],
        summary: str,
        actor_type: ListActorType,
        actor_id: str,
        created_at: str,
        provenance: ListRevisionProvenance | None = None,
    ) -> WorkspaceList:
        """Create a list, optional initial categories/items, and revision v1 atomically."""
        ...

    def get_list_for_user(self, *, list_id: str, user_id: str) -> WorkspaceList | None:
        """Return canonical WorkspaceList if owned by `user_id`, else None."""
        ...

    def apply_operations(
        self,
        *,
        list_id: str,
        user_id: str,
        expected_revision: int,
        operations: tuple[ListOperation, ...],
        actor_type: ListActorType,
        actor_id: str,
        summary: str,
        applied_at: str,
        provenance: ListRevisionProvenance | None = None,
    ) -> WorkspaceList:
        """Apply typed operations atomically, increment revision, and store revision snapshot."""
        ...

    def list_revisions(self, *, list_id: str, user_id: str) -> list[ListRevision]:
        """Return revision history ordered newest-first for a user-owned list."""
        ...

    def get_revision_for_user(
        self,
        *,
        list_id: str,
        revision_id: str,
        user_id: str,
    ) -> ListRevision | None:
        """Return a specific revision snapshot for a user-owned list."""
        ...

    def restore_revision(
        self,
        *,
        list_id: str,
        user_id: str,
        expected_revision: int,
        target_revision_id: str,
        actor_id: str,
        restored_at: str,
    ) -> WorkspaceList:
        """Restore historical snapshot by creating a new head revision atomically."""
        ...

    def delete_list(self, *, list_id: str, user_id: str) -> bool:
        """Delete a list owned by `user_id`."""
        ...
