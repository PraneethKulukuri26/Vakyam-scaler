"""Pydantic HTTP v1 contracts for workspace Lists, Categories, Items, Revisions, and Exports."""

import json
from typing import Any

from pydantic import BaseModel, Field, StrictInt, StrictStr

from voice_engine.domain.lists.entities import (
    ListCategory,
    ListItem,
    ListRevision,
    WorkspaceList,
    format_decimal_quantity,
)

StrictQuantityInput = StrictInt | StrictStr | None


class InitialListItemPayload(BaseModel):
    """Initial item supplied optionally when creating a list via REST."""

    name: str = Field(..., min_length=1, max_length=160)
    original_name: str | None = Field(default=None, max_length=160)
    category_name: str = Field(default="General", min_length=1, max_length=80)
    quantity: StrictQuantityInput = None
    unit: str | None = Field(default=None, max_length=40)
    description: str | None = Field(default=None, max_length=500)
    checked: bool = False


class CreateListRequest(BaseModel):
    """Create a workspace list with optional initial items."""

    title: str = Field(..., min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    items: list[InitialListItemPayload] = Field(default_factory=list)


class UpdateListMetadataRequest(BaseModel):
    """Update list title and/or description with optimistic concurrency."""

    expected_revision: int = Field(..., ge=1)
    title: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    update_description: bool = False


class AddCategoryRequest(BaseModel):
    """Create a new category inside a list."""

    expected_revision: int = Field(..., ge=1)
    name: str = Field(..., min_length=1, max_length=80)


class RenameCategoryRequest(BaseModel):
    """Rename a list category."""

    expected_revision: int = Field(..., ge=1)
    name: str = Field(..., min_length=1, max_length=80)


class DeleteCategoryRequest(BaseModel):
    """Optimistic-concurrency payload when removing an empty category."""

    expected_revision: int = Field(..., ge=1)


class AddItemRequest(BaseModel):
    """Add an item to a list category."""

    expected_revision: int = Field(..., ge=1)
    name: str = Field(..., min_length=1, max_length=160)
    original_name: str | None = Field(default=None, max_length=160)
    category_name: str = Field(default="General", min_length=1, max_length=80)
    quantity: StrictQuantityInput = None
    unit: str | None = Field(default=None, max_length=40)
    description: str | None = Field(default=None, max_length=500)
    checked: bool = False


class UpdateItemRequest(BaseModel):
    """Edit item fields or move item across categories."""

    expected_revision: int = Field(..., ge=1)
    name: str | None = Field(default=None, min_length=1, max_length=160)
    original_name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=500)
    quantity: StrictQuantityInput = None
    clear_quantity: bool = False
    unit: str | None = Field(default=None, max_length=40)
    clear_unit: bool = False
    checked: bool | None = None
    target_category_name: str | None = Field(default=None, min_length=1, max_length=80)


class RestoreRevisionRequest(BaseModel):
    """Restore an older revision snapshot by appending a new head revision."""

    expected_revision: int = Field(..., ge=1)


class PublicListItem(BaseModel):
    """Canonical serialized list item with exact decimal string quantity."""

    item_id: str
    category_id: str
    name: str
    original_name: str
    normalized_name: str
    description: str | None = None
    quantity: str | None = None
    unit: str | None = None
    checked: bool
    sort_order: int
    created_at: str
    updated_at: str

    @classmethod
    def from_domain(cls, item: ListItem) -> "PublicListItem":
        """Map domain ListItem to public JSON schema."""
        return cls(
            item_id=item.id,
            category_id=item.category_id,
            name=item.name,
            original_name=item.original_name,
            normalized_name=item.normalized_name,
            description=item.description,
            quantity=format_decimal_quantity(item.quantity),
            unit=item.unit,
            checked=item.checked,
            sort_order=item.sort_order,
            created_at=item.created_at,
            updated_at=item.updated_at,
        )


class PublicListCategory(BaseModel):
    """Canonical serialized list category containing ordered items."""

    category_id: str
    name: str
    normalized_name: str
    sort_order: int
    items: list[PublicListItem]

    @classmethod
    def from_domain(cls, category: ListCategory) -> "PublicListCategory":
        """Map domain ListCategory to public JSON schema."""
        return cls(
            category_id=category.id,
            name=category.name,
            normalized_name=category.normalized_name,
            sort_order=category.sort_order,
            items=[PublicListItem.from_domain(item) for item in category.items],
        )


class PublicWorkspaceList(BaseModel):
    """Canonical public List artifact JSON contract."""

    list_id: str
    workspace_id: str
    title: str
    title_is_manual: bool
    description: str | None = None
    status: str
    revision: int
    categories: list[PublicListCategory]
    created_at: str
    updated_at: str

    @classmethod
    def from_domain(cls, ws_list: WorkspaceList) -> "PublicWorkspaceList":
        """Map domain WorkspaceList to public JSON schema."""
        return cls(
            list_id=ws_list.id,
            workspace_id=ws_list.workspace_id,
            title=ws_list.title,
            title_is_manual=ws_list.title_is_manual,
            description=ws_list.description,
            status=ws_list.status.value,
            revision=ws_list.current_revision,
            categories=[PublicListCategory.from_domain(cat) for cat in ws_list.categories],
            created_at=ws_list.created_at,
            updated_at=ws_list.updated_at,
        )


class ListResponse(BaseModel):
    """Single list artifact payload."""

    success: bool = True
    list: PublicWorkspaceList


class ListsCollectionResponse(BaseModel):
    """Lists belonging to a user workspace."""

    success: bool = True
    lists: list[PublicWorkspaceList]


class PublicListRevision(BaseModel):
    """Historical list revision metadata and snapshot."""

    revision_id: str
    list_id: str
    revision_number: int
    actor_type: str
    actor_id: str
    summary: str
    operations: list[dict[str, Any]]
    snapshot: PublicWorkspaceList
    created_at: str

    @classmethod
    def from_domain(cls, rev: ListRevision) -> "PublicListRevision":
        """Map domain ListRevision to public JSON schema."""
        return cls(
            revision_id=rev.id,
            list_id=rev.list_id,
            revision_number=rev.revision_number,
            actor_type=rev.actor_type.value,
            actor_id=rev.actor_id,
            summary=rev.summary,
            operations=json.loads(rev.operations_json),
            snapshot=PublicWorkspaceList.from_domain(rev.snapshot),
            created_at=rev.created_at,
        )


class ListRevisionsResponse(BaseModel):
    """Ordered revision timeline for a list."""

    success: bool = True
    revisions: list[PublicListRevision]


class DeleteListResponse(BaseModel):
    """Confirmation returned when deleting a workspace list."""

    success: bool = True
    message: str = "List deleted."
