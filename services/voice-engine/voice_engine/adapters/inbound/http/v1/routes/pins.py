"""Authenticated HTTP v1 endpoints for pinning lists and forms in a workspace."""

from fastapi import APIRouter, Response, status
from pydantic import BaseModel

from voice_engine.adapters.inbound.http.v1.routes.auth import CurrentUserDep
from voice_engine.adapters.inbound.http.v1.schemas.common import ErrorResponse
from voice_engine.core.dependencies import PinServiceDep

pins_router = APIRouter(tags=["Pins"])
_ERRORS = {
    400: {"model": ErrorResponse},
    401: {"model": ErrorResponse},
    404: {"model": ErrorResponse},
}


class PublicPin(BaseModel):
    item_type: str
    item_id: str
    pinned_at: str


class PinsResponse(BaseModel):
    success: bool = True
    pins: list[PublicPin]


class PinResponse(BaseModel):
    success: bool = True
    pin: PublicPin


@pins_router.get(
    "/workspaces/{workspace_id}/pins",
    response_model=PinsResponse,
    responses=_ERRORS,
    summary="Lists and forms pinned to the top of this workspace (newest pin first)",
)
async def list_pins(
    workspace_id: str, current_user: CurrentUserDep, pins: PinServiceDep
) -> PinsResponse:
    rows = pins.list_pins(user=current_user, workspace_id=workspace_id)
    return PinsResponse(pins=[PublicPin(**row.__dict__) for row in rows])


@pins_router.put(
    "/workspaces/{workspace_id}/pins/{item_type}/{item_id}",
    response_model=PinResponse,
    responses=_ERRORS,
    summary="Pin a list or form to the top of the workspace",
)
async def pin_item(
    workspace_id: str,
    item_type: str,
    item_id: str,
    current_user: CurrentUserDep,
    pins: PinServiceDep,
) -> PinResponse:
    row = pins.pin(
        user=current_user, workspace_id=workspace_id, item_type=item_type, item_id=item_id
    )
    return PinResponse(pin=PublicPin(**row.__dict__))


@pins_router.delete(
    "/workspaces/{workspace_id}/pins/{item_type}/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_ERRORS,
    summary="Unpin a list or form",
)
async def unpin_item(
    workspace_id: str,
    item_type: str,
    item_id: str,
    current_user: CurrentUserDep,
    pins: PinServiceDep,
) -> Response:
    pins.unpin(user=current_user, workspace_id=workspace_id, item_type=item_type, item_id=item_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
