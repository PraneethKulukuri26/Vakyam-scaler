"""Public user authentication, voice profile dictionary, and records endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, status

from voice_engine.adapters.inbound.http.v1.schemas.auth import (
    AuthSessionResponse,
    CreateWorkspaceRequest,
    IdentifyRequest,
    IdentifyResponse,
    LoginRequest,
    LogoutResponse,
    PublicUserData,
    PublicVoiceRecord,
    PublicWorkspace,
    RegisterRequest,
    SaveProfileRequest,
    UserProfileResponse,
    VoiceRecordsListResponse,
    WorkspaceResponse,
    WorkspacesListResponse,
)
from voice_engine.adapters.inbound.http.v1.schemas.common import ErrorResponse
from voice_engine.application.auth.dto import StoredUser
from voice_engine.application.auth.service import AuthService
from voice_engine.core.dependencies import AuthServiceDep

auth_router = APIRouter(prefix="/auth", tags=["Authentication"])


def _extract_bearer_token(request: Request) -> str | None:
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        return None
    parts = auth_header.strip().split(None, 1)
    if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1].strip():
        return parts[1].strip()
    return None


def get_current_user(
    request: Request,
    auth_service: AuthServiceDep,
) -> StoredUser:
    """Resolve authenticated user from Authorization Bearer session token."""
    return auth_service.authenticate_token(_extract_bearer_token(request))


CurrentUserDep = Annotated[StoredUser, Depends(get_current_user)]


@auth_router.post(
    "/identify",
    response_model=IdentifyResponse,
    status_code=status.HTTP_200_OK,
    responses={422: {"model": ErrorResponse}},
    summary="Check whether an email or mobile number already has an account",
)
async def identify_account(
    payload: IdentifyRequest,
    auth_service: AuthServiceDep,
) -> IdentifyResponse:
    """Validate identifier format and indicate login vs seamless registration path."""
    result = auth_service.identify(payload.identifier)
    return IdentifyResponse(
        normalized_identifier=result.normalized_identifier,
        registered=result.registered,
    )


@auth_router.post(
    "/register",
    response_model=AuthSessionResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        409: {"model": ErrorResponse, "description": "Account already registered."},
        422: {"model": ErrorResponse, "description": "Invalid identifier or weak password."},
    },
    summary="Register a new user account in SQLite",
)
async def register_account(
    payload: RegisterRequest,
    auth_service: AuthServiceDep,
) -> AuthSessionResponse:
    """Create a real SQLite user account and issue a session token."""
    session = auth_service.register(
        raw_identifier=payload.identifier,
        password=payload.password,
        display_name=payload.display_name,
    )
    return AuthSessionResponse(
        access_token=session.access_token,
        expires_at=session.expires_at,
        user=PublicUserData.from_stored(session.user),
    )


@auth_router.post(
    "/login",
    response_model=AuthSessionResponse,
    status_code=status.HTTP_200_OK,
    responses={
        401: {"model": ErrorResponse, "description": "Invalid credentials."},
        422: {"model": ErrorResponse, "description": "Malformed identifier or empty password."},
    },
    summary="Authenticate user credentials against SQLite",
)
async def login_account(
    payload: LoginRequest,
    auth_service: AuthServiceDep,
) -> AuthSessionResponse:
    """Verify user credentials via scrypt and issue a bearer session token."""
    session = auth_service.login(
        raw_identifier=payload.identifier,
        password=payload.password,
    )
    return AuthSessionResponse(
        access_token=session.access_token,
        expires_at=session.expires_at,
        user=PublicUserData.from_stored(session.user),
    )


@auth_router.post(
    "/logout",
    response_model=LogoutResponse,
    status_code=status.HTTP_200_OK,
    summary="Revoke the active user session",
)
async def logout_account(
    request: Request,
    auth_service: AuthServiceDep,
) -> LogoutResponse:
    """Revoke active session token in SQLite."""
    auth_service.logout(_extract_bearer_token(request))
    return LogoutResponse()


@auth_router.get(
    "/me",
    response_model=UserProfileResponse,
    status_code=status.HTTP_200_OK,
    responses={401: {"model": ErrorResponse}},
    summary="Return the currently signed-in user and profile dictionary",
)
async def get_me(current_user: CurrentUserDep) -> UserProfileResponse:
    """Return authenticated user details without password hashes."""
    return UserProfileResponse(user=PublicUserData.from_stored(current_user))


@auth_router.put(
    "/profile",
    response_model=UserProfileResponse,
    status_code=status.HTTP_200_OK,
    responses={
        401: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Save or update the user's generalized onboarding voice profile dictionary",
)
async def save_profile(
    payload: SaveProfileRequest,
    current_user: CurrentUserDep,
    auth_service: AuthServiceDep,
) -> UserProfileResponse:
    """Validate and save user voice preferences in SQLite."""
    updated = auth_service.save_profile_dictionary(
        user=current_user,
        display_name=payload.display_name,
        primary_language=payload.dictionary.primary_language,
        secondary_languages=payload.dictionary.secondary_languages,
        speaking_style=payload.dictionary.speaking_style,
        work_domain=payload.dictionary.work_domain,
        preferred_output_goal=payload.dictionary.preferred_output_goal,
        speaking_environments=payload.dictionary.speaking_environments,
        frequent_terms=payload.dictionary.frequent_terms,
    )
    return UserProfileResponse(user=PublicUserData.from_stored(updated))


@auth_router.get(
    "/records",
    response_model=VoiceRecordsListResponse,
    status_code=status.HTTP_200_OK,
    responses={401: {"model": ErrorResponse}},
    summary="List the authenticated user's persisted voice records from SQLite",
)
async def list_records(
    current_user: CurrentUserDep,
    auth_service: AuthServiceDep,
) -> VoiceRecordsListResponse:
    """Fetch user's previous voice records from SQLite (empty initially)."""
    records = auth_service.list_records(current_user.id)
    return VoiceRecordsListResponse(records=[PublicVoiceRecord.from_stored(r) for r in records])


@auth_router.get(
    "/workspaces",
    response_model=WorkspacesListResponse,
    status_code=status.HTTP_200_OK,
    responses={401: {"model": ErrorResponse}},
    summary="List the authenticated user's persisted workspaces from SQLite",
)
async def list_workspaces(
    current_user: CurrentUserDep,
    auth_service: AuthServiceDep,
) -> WorkspacesListResponse:
    """Fetch user's workspaces ordered by most recently created."""
    workspaces = auth_service.list_workspaces(current_user.id)
    return WorkspacesListResponse(
        workspaces=[PublicWorkspace.from_stored(w) for w in workspaces],
    )


@auth_router.post(
    "/workspaces",
    response_model=WorkspaceResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        401: {"model": ErrorResponse},
        409: {"model": ErrorResponse, "description": "Workspace name already exists."},
        422: {"model": ErrorResponse, "description": "Invalid workspace name."},
    },
    summary="Create a new workspace for the signed-in user in SQLite",
)
async def create_workspace(
    payload: CreateWorkspaceRequest,
    current_user: CurrentUserDep,
    auth_service: AuthServiceDep,
) -> WorkspaceResponse:
    """Create a named workspace for the authenticated user."""
    workspace = auth_service.create_workspace(
        user_id=current_user.id,
        name=payload.name,
    )
    return WorkspaceResponse(workspace=PublicWorkspace.from_stored(workspace))


@auth_router.get(
    "/workspaces/{workspace_id}",
    response_model=WorkspaceResponse,
    status_code=status.HTTP_200_OK,
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
    summary="Load one workspace belonging to the authenticated user",
)
async def get_workspace(
    workspace_id: str,
    current_user: CurrentUserDep,
    auth_service: AuthServiceDep,
) -> WorkspaceResponse:
    """Retrieve a specific workspace owned by the signed-in user."""
    workspace = auth_service.get_workspace(
        user_id=current_user.id,
        workspace_id=workspace_id,
    )
    return WorkspaceResponse(workspace=PublicWorkspace.from_stored(workspace))


def _unused_import_guard(_: AuthService) -> None:
    return None
