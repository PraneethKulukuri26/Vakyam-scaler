"""Authenticated HTTP v1 endpoints for workspace recordings, transcription, and list links."""

from typing import Annotated

from fastapi import APIRouter, File, Form, Request, UploadFile, status

from voice_engine.adapters.inbound.http.v1.routes.auth import CurrentUserDep
from voice_engine.adapters.inbound.http.v1.routes.transcriptions import _parse_vocabulary_hints
from voice_engine.adapters.inbound.http.v1.schemas.common import ErrorResponse
from voice_engine.adapters.inbound.http.v1.schemas.recordings import (
    AttachRecordingRequest,
    AttachRecordingResponse,
    DeleteRecordingResponse,
    ListLinkedRecordingsResponse,
    PublicListLinkedRecording,
    PublicListRecordingLink,
    RecordingDetailResponse,
    RecordingUploadResponse,
    TranscribeRecordingRequest,
    WorkspaceRecordingsResponse,
)
from voice_engine.core.dependencies import RecordingServiceDep
from voice_engine.domain.transcription.schemas import TranscriptionMode

recordings_router = APIRouter(tags=["Recordings"])


@recordings_router.post(
    "/workspaces/{workspace_id}/recordings",
    response_model=RecordingUploadResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        400: {"model": ErrorResponse},
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        415: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
    summary="Upload and persistently store an audio recording inside an owned workspace",
)
async def upload_workspace_recording(
    request: Request,
    workspace_id: str,
    current_user: CurrentUserDep,
    recording_service: RecordingServiceDep,
    file: Annotated[
        UploadFile,
        File(description="Audio file to persist (wav, mp3, m4a, flac)."),
    ],
    auto_transcribe: Annotated[
        bool,
        Form(description="Optionally run transcription immediately after durable storage."),
    ] = False,
    language: Annotated[
        str | None,
        Form(description="Optional spoken language code when auto_transcribe is enabled."),
    ] = None,
    auto_detect_language: Annotated[
        bool,
        Form(description="Allow automatic language detection when language is omitted."),
    ] = True,
    mode: Annotated[
        TranscriptionMode,
        Form(description="Canonical transcription output mode when auto_transcribe is true."),
    ] = TranscriptionMode.TRANSCRIBE,
    include_segments: Annotated[
        bool,
        Form(description="Include timestamped segments when supported by provider."),
    ] = False,
    vocabulary_hints: Annotated[
        str | None,
        Form(description="Optional JSON-encoded array of vocabulary hint strings."),
    ] = None,
    session_id: Annotated[
        str | None,
        Form(max_length=128, description="Optional client session correlation identifier."),
    ] = None,
) -> RecordingUploadResponse:
    """Validate and durably persist workspace recording, closing uploaded temp stream cleanly."""
    correlation_id: str | None = getattr(request.state, "request_id", None)
    try:
        parsed_hints = _parse_vocabulary_hints(vocabulary_hints)
        result = await recording_service.upload_recording(
            workspace_id=workspace_id,
            user_id=current_user.id,
            stream=file.file,
            original_filename=file.filename or "unnamed_audio",
            declared_mime_type=file.content_type,
            declared_size_bytes=file.size,
            auto_transcribe=auto_transcribe,
            requested_language=language,
            auto_detect_language=auto_detect_language,
            mode=mode,
            include_segments=include_segments,
            vocabulary_hints=parsed_hints,
            session_id=session_id,
        )
        return RecordingUploadResponse.from_result(result, request_id=correlation_id)
    finally:
        await file.close()


@recordings_router.get(
    "/workspaces/{workspace_id}/recordings",
    response_model=WorkspaceRecordingsResponse,
    status_code=status.HTTP_200_OK,
    responses={401: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="List active recordings stored inside a user-owned workspace",
)
async def list_workspace_recordings(
    workspace_id: str,
    current_user: CurrentUserDep,
    recording_service: RecordingServiceDep,
) -> WorkspaceRecordingsResponse:
    """List workspace recordings ordered newest-first."""
    items = recording_service.list_workspace_recordings(
        workspace_id=workspace_id,
        user_id=current_user.id,
    )
    return WorkspaceRecordingsResponse(
        recordings=[RecordingDetailResponse.from_result(item) for item in items],
    )


@recordings_router.get(
    "/recordings/{recording_id}",
    response_model=RecordingDetailResponse,
    status_code=status.HTTP_200_OK,
    responses={401: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Get recording metadata, attempt history, and list provenance",
)
async def get_recording_detail(
    recording_id: str,
    current_user: CurrentUserDep,
    recording_service: RecordingServiceDep,
) -> RecordingDetailResponse:
    """Retrieve one recording belonging to the authenticated user."""
    detail = recording_service.get_recording_detail(
        recording_id=recording_id,
        user_id=current_user.id,
    )
    return RecordingDetailResponse.from_result(detail)


@recordings_router.post(
    "/recordings/{recording_id}/transcribe",
    response_model=RecordingDetailResponse,
    status_code=status.HTTP_200_OK,
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        502: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
        504: {"model": ErrorResponse},
    },
    summary="Transcribe or retry transcription on an existing stored recording",
)
async def transcribe_workspace_recording(
    recording_id: str,
    payload: TranscribeRecordingRequest,
    current_user: CurrentUserDep,
    recording_service: RecordingServiceDep,
) -> RecordingDetailResponse:
    """Validate provider capabilities and run TranscriptionService on stored recording audio."""
    detail = await recording_service.transcribe_recording(
        recording_id=recording_id,
        user_id=current_user.id,
        requested_language=payload.language,
        auto_detect_language=payload.auto_detect_language,
        mode=payload.mode,
        include_segments=payload.include_segments,
        vocabulary_hints=payload.vocabulary_hints,
        session_id=payload.session_id,
        force=payload.force,
    )
    return RecordingDetailResponse.from_result(detail)


@recordings_router.delete(
    "/recordings/{recording_id}",
    response_model=DeleteRecordingResponse,
    status_code=status.HTTP_200_OK,
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
    summary="Delete a stored workspace recording using recoverable deletion lifecycle",
)
async def delete_workspace_recording(
    recording_id: str,
    current_user: CurrentUserDep,
    recording_service: RecordingServiceDep,
) -> DeleteRecordingResponse:
    """Mark DELETE_PENDING, delete audio blob, then cascade delete DB metadata."""
    await recording_service.delete_recording(
        recording_id=recording_id,
        user_id=current_user.id,
    )
    return DeleteRecordingResponse()


@recordings_router.post(
    "/lists/{list_id}/recordings/{recording_id}/link",
    response_model=AttachRecordingResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Attach a workspace recording to a list inside the same workspace",
)
async def attach_recording_to_list(
    list_id: str,
    recording_id: str,
    current_user: CurrentUserDep,
    recording_service: RecordingServiceDep,
    payload: AttachRecordingRequest | None = None,
) -> AttachRecordingResponse:
    """Create a public ATTACHED list-recording link (rejects fabricated revision provenance)."""
    req = payload or AttachRecordingRequest()
    link = recording_service.attach_recording_to_list(
        list_id=list_id,
        recording_id=recording_id,
        user_id=current_user.id,
        link_type=req.link_type,
        revision_number=req.revision_number,
    )
    return AttachRecordingResponse(link=PublicListRecordingLink.from_domain(link))


@recordings_router.get(
    "/lists/{list_id}/recordings",
    response_model=ListLinkedRecordingsResponse,
    status_code=status.HTTP_200_OK,
    responses={401: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="List recordings and provenance links associated with a user-owned list",
)
async def get_list_recordings(
    list_id: str,
    current_user: CurrentUserDep,
    recording_service: RecordingServiceDep,
) -> ListLinkedRecordingsResponse:
    """Return recordings linked to the verified list."""
    items = recording_service.list_recordings_for_list(
        list_id=list_id,
        user_id=current_user.id,
    )
    return ListLinkedRecordingsResponse(
        recordings=[PublicListLinkedRecording.from_item(item) for item in items],
    )
