"""Authenticated HTTP v1 endpoints for workspace Lists, Revisions, and Exports."""

from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from voice_engine.adapters.inbound.http.v1.routes.auth import CurrentUserDep
from voice_engine.adapters.inbound.http.v1.schemas.common import ErrorResponse
from voice_engine.adapters.inbound.http.v1.schemas.lists import (
    AddCategoryRequest,
    AddItemRequest,
    CreateListRequest,
    DeleteListResponse,
    ListResponse,
    ListRevisionsResponse,
    ListsCollectionResponse,
    PublicListRevision,
    PublicWorkspaceList,
    RenameCategoryRequest,
    RestoreRevisionRequest,
    UpdateItemRequest,
    UpdateListMetadataRequest,
)
from voice_engine.application.lists.dto import ListExportFormat
from voice_engine.core.dependencies import ListServiceDep
from voice_engine.use_cases.create_list.operations import make_add_item_op

lists_router = APIRouter(tags=["Lists"])


@lists_router.get(
    "/workspaces/{workspace_id}/lists",
    response_model=ListsCollectionResponse,
    status_code=status.HTTP_200_OK,
    responses={401: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="List all lists belonging to a user-owned workspace",
)
async def get_workspace_lists(
    workspace_id: str,
    current_user: CurrentUserDep,
    list_service: ListServiceDep,
) -> ListsCollectionResponse:
    """Return lists inside the verified user workspace."""
    lists = list_service.list_for_workspace(workspace_id=workspace_id, user_id=current_user.id)
    return ListsCollectionResponse(lists=[PublicWorkspaceList.from_domain(item) for item in lists])


@lists_router.post(
    "/workspaces/{workspace_id}/lists",
    response_model=ListResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Create a new persistent list inside a user-owned workspace",
)
async def create_workspace_list(
    workspace_id: str,
    payload: CreateListRequest,
    current_user: CurrentUserDep,
    list_service: ListServiceDep,
) -> ListResponse:
    """Create a persistent list artifact and revision v1."""
    initial_ops = tuple(
        make_add_item_op(
            name=item.name,
            original_name=item.original_name,
            category_name=item.category_name,
            quantity=item.quantity,
            unit=item.unit,
            description=item.description,
            checked=item.checked,
        )
        for item in payload.items
    )
    created = list_service.create_list(
        workspace_id=workspace_id,
        user_id=current_user.id,
        title=payload.title,
        title_is_manual=True,
        description=payload.description,
        initial_operations=initial_ops,
    )
    return ListResponse(list=PublicWorkspaceList.from_domain(created))


@lists_router.get(
    "/lists/{list_id}",
    response_model=ListResponse,
    status_code=status.HTTP_200_OK,
    responses={401: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Retrieve a canonical list by ID",
)
async def get_list(
    list_id: str,
    current_user: CurrentUserDep,
    list_service: ListServiceDep,
) -> ListResponse:
    """Fetch a single list owned by the authenticated user."""
    found = list_service.get_list(list_id=list_id, user_id=current_user.id)
    return ListResponse(list=PublicWorkspaceList.from_domain(found))


@lists_router.patch(
    "/lists/{list_id}",
    response_model=ListResponse,
    status_code=status.HTTP_200_OK,
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Update list title or description",
)
async def update_list_metadata(
    list_id: str,
    payload: UpdateListMetadataRequest,
    current_user: CurrentUserDep,
    list_service: ListServiceDep,
) -> ListResponse:
    """Update list metadata transactionally using expected_revision."""
    updated = list_service.update_metadata(
        list_id=list_id,
        user_id=current_user.id,
        expected_revision=payload.expected_revision,
        title=payload.title,
        description=payload.description,
        update_description=payload.update_description,
    )
    return ListResponse(list=PublicWorkspaceList.from_domain(updated))


@lists_router.delete(
    "/lists/{list_id}",
    response_model=DeleteListResponse,
    status_code=status.HTTP_200_OK,
    responses={401: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Delete a user-owned list",
)
async def delete_list(
    list_id: str,
    current_user: CurrentUserDep,
    list_service: ListServiceDep,
) -> DeleteListResponse:
    """Remove a list belonging to the authenticated user."""
    list_service.delete_list(list_id=list_id, user_id=current_user.id)
    return DeleteListResponse()


@lists_router.post(
    "/lists/{list_id}/categories",
    response_model=ListResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Add a category to a list",
)
async def add_category(
    list_id: str,
    payload: AddCategoryRequest,
    current_user: CurrentUserDep,
    list_service: ListServiceDep,
) -> ListResponse:
    """Add a new category creating a new list revision."""
    updated = list_service.add_category(
        list_id=list_id,
        user_id=current_user.id,
        expected_revision=payload.expected_revision,
        name=payload.name,
    )
    return ListResponse(list=PublicWorkspaceList.from_domain(updated))


@lists_router.patch(
    "/lists/{list_id}/categories/{category_id}",
    response_model=ListResponse,
    status_code=status.HTTP_200_OK,
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Rename a list category",
)
async def rename_category(
    list_id: str,
    category_id: str,
    payload: RenameCategoryRequest,
    current_user: CurrentUserDep,
    list_service: ListServiceDep,
) -> ListResponse:
    """Rename a category creating a new list revision."""
    updated = list_service.rename_category(
        list_id=list_id,
        user_id=current_user.id,
        category_id=category_id,
        expected_revision=payload.expected_revision,
        new_name=payload.name,
    )
    return ListResponse(list=PublicWorkspaceList.from_domain(updated))


@lists_router.delete(
    "/lists/{list_id}/categories/{category_id}",
    response_model=ListResponse,
    status_code=status.HTTP_200_OK,
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Remove an empty category from a list",
)
async def remove_category(
    list_id: str,
    category_id: str,
    expected_revision: Annotated[int, Query(ge=1)],
    current_user: CurrentUserDep,
    list_service: ListServiceDep,
) -> ListResponse:
    """Remove an empty category creating a new list revision."""
    updated = list_service.remove_category(
        list_id=list_id,
        user_id=current_user.id,
        category_id=category_id,
        expected_revision=expected_revision,
    )
    return ListResponse(list=PublicWorkspaceList.from_domain(updated))


@lists_router.post(
    "/lists/{list_id}/items",
    response_model=ListResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Add an item to a list",
)
async def add_item(
    list_id: str,
    payload: AddItemRequest,
    current_user: CurrentUserDep,
    list_service: ListServiceDep,
) -> ListResponse:
    """Add an item to the specified category (auto-creating category if needed)."""
    updated = list_service.add_item(
        list_id=list_id,
        user_id=current_user.id,
        expected_revision=payload.expected_revision,
        name=payload.name,
        original_name=payload.original_name,
        category_name=payload.category_name,
        quantity=payload.quantity,
        unit=payload.unit,
        description=payload.description,
        checked=payload.checked,
    )
    return ListResponse(list=PublicWorkspaceList.from_domain(updated))


@lists_router.patch(
    "/lists/{list_id}/items/{item_id}",
    response_model=ListResponse,
    status_code=status.HTTP_200_OK,
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Edit item fields or move item across categories",
)
async def update_item(
    list_id: str,
    item_id: str,
    payload: UpdateItemRequest,
    current_user: CurrentUserDep,
    list_service: ListServiceDep,
) -> ListResponse:
    """Edit or move an item creating a new list revision."""
    updated = list_service.update_item(
        list_id=list_id,
        user_id=current_user.id,
        item_id=item_id,
        expected_revision=payload.expected_revision,
        name=payload.name,
        original_name=payload.original_name,
        description=payload.description,
        quantity=payload.quantity,
        clear_quantity=payload.clear_quantity,
        unit=payload.unit,
        clear_unit=payload.clear_unit,
        checked=payload.checked,
        target_category_name=payload.target_category_name,
    )
    return ListResponse(list=PublicWorkspaceList.from_domain(updated))


@lists_router.delete(
    "/lists/{list_id}/items/{item_id}",
    response_model=ListResponse,
    status_code=status.HTTP_200_OK,
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Remove an item from a list",
)
async def remove_item(
    list_id: str,
    item_id: str,
    expected_revision: Annotated[int, Query(ge=1)],
    current_user: CurrentUserDep,
    list_service: ListServiceDep,
) -> ListResponse:
    """Delete an item creating a new list revision."""
    updated = list_service.remove_item(
        list_id=list_id,
        user_id=current_user.id,
        item_id=item_id,
        expected_revision=expected_revision,
    )
    return ListResponse(list=PublicWorkspaceList.from_domain(updated))


@lists_router.get(
    "/lists/{list_id}/revisions",
    response_model=ListRevisionsResponse,
    status_code=status.HTTP_200_OK,
    responses={401: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Retrieve full revision history for a list",
)
async def get_revisions(
    list_id: str,
    current_user: CurrentUserDep,
    list_service: ListServiceDep,
) -> ListRevisionsResponse:
    """Return ordered list revisions newest-first."""
    revisions = list_service.list_revisions(list_id=list_id, user_id=current_user.id)
    return ListRevisionsResponse(
        revisions=[PublicListRevision.from_domain(rev) for rev in revisions],
    )


@lists_router.post(
    "/lists/{list_id}/restore/{revision_id}",
    response_model=ListResponse,
    status_code=status.HTTP_200_OK,
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
    summary="Restore a historical list revision by creating a new head revision",
)
async def restore_revision(
    list_id: str,
    revision_id: str,
    payload: RestoreRevisionRequest,
    current_user: CurrentUserDep,
    list_service: ListServiceDep,
) -> ListResponse:
    """Restore snapshot from `revision_id` non-destructively."""
    restored = list_service.restore_revision(
        list_id=list_id,
        user_id=current_user.id,
        revision_id=revision_id,
        expected_revision=payload.expected_revision,
    )
    return ListResponse(list=PublicWorkspaceList.from_domain(restored))


@lists_router.get(
    "/lists/{list_id}/export",
    status_code=status.HTTP_200_OK,
    responses={401: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Export canonical saved list in Markdown, TXT, JSON, or CSV format",
)
async def export_list(
    list_id: str,
    current_user: CurrentUserDep,
    list_service: ListServiceDep,
    format: Annotated[ListExportFormat, Query()] = ListExportFormat.MARKDOWN,
) -> Response:
    """Return formatted export generated directly from canonical saved list state."""
    exported = list_service.export_list(
        list_id=list_id,
        user_id=current_user.id,
        fmt=format,
    )
    return Response(
        content=exported.content,
        media_type=exported.media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{exported.filename}"',
        },
    )
