"""Public versioned use-case discovery endpoints backed by UseCaseRegistry."""

from fastapi import APIRouter, status

from voice_engine.adapters.inbound.http.v1.routes.auth import CurrentUserDep
from voice_engine.adapters.inbound.http.v1.schemas.common import ErrorResponse
from voice_engine.adapters.inbound.http.v1.schemas.use_cases import (
    PublicUseCaseDescriptor,
    UseCasesListResponse,
)
from voice_engine.core.dependencies import UseCaseRegistryDep

use_cases_router = APIRouter(prefix="/use-cases", tags=["Use Cases"])


@use_cases_router.get(
    "",
    response_model=UseCasesListResponse,
    status_code=status.HTTP_200_OK,
    responses={401: {"model": ErrorResponse}},
    summary="List available voice use cases from UseCaseRegistry",
)
async def list_use_cases(
    current_user: CurrentUserDep,
    registry: UseCaseRegistryDep,
) -> UseCasesListResponse:
    """Return registered use-case descriptors for authenticated workspace users."""
    _ = current_user.id
    descriptors = registry.list_available()
    return UseCasesListResponse(
        use_cases=[PublicUseCaseDescriptor.from_descriptor(d) for d in descriptors],
    )
