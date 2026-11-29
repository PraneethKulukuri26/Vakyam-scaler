"""Authenticated HTTP v1 endpoints for Phase 3 Voice Intelligence Processing."""

from typing import Annotated

from fastapi import APIRouter, Query, status

from voice_engine.adapters.inbound.http.v1.routes.auth import CurrentUserDep
from voice_engine.adapters.inbound.http.v1.schemas.common import ErrorResponse
from voice_engine.adapters.inbound.http.v1.schemas.lists import PublicWorkspaceList
from voice_engine.adapters.inbound.http.v1.schemas.processing import (
    CreateListExecutionConfigPayload,
    ExecuteUseCaseRequest,
    ProcessingRunResponse,
    ProcessingRunsListResponse,
    PublicProcessingRun,
    SubmitClarificationRequest,
)
from voice_engine.application.lists.service import ListService
from voice_engine.core.dependencies import ListServiceDep, ProcessingServiceDep
from voice_engine.domain.lists.exceptions import ListNotFoundError
from voice_engine.domain.processing.clarifications import ClarificationAnswer
from voice_engine.domain.processing.entities import ProcessingRun
from voice_engine.use_cases.base import UseCaseId
from voice_engine.use_cases.create_list.schemas import CreateListConfig

processing_router = APIRouter(tags=["Processing"])


def _to_create_list_config(
    payload: CreateListExecutionConfigPayload | None,
) -> CreateListConfig | None:
    if payload is None:
        return None
    return CreateListConfig(
        default_category_name=payload.default_category_name,
        default_list_title=payload.default_list_title,
        allow_auto_rename=payload.allow_auto_rename,
        preserve_original_language=payload.preserve_original_language,
    )


def _build_run_response(
    *,
    run: ProcessingRun,
    user_id: str,
    list_service: ListService,
) -> ProcessingRunResponse:
    hydrated_list: PublicWorkspaceList | None = None
    if run.applied_list_id:
        try:
            ws_list = list_service.get_list(list_id=run.applied_list_id, user_id=user_id)
            hydrated_list = PublicWorkspaceList.from_domain(ws_list)
        except ListNotFoundError:
            hydrated_list = None
    return ProcessingRunResponse(
        run=PublicProcessingRun.from_domain(run),
        applied_list=hydrated_list,
    )


@processing_router.post(
    "/workspaces/{workspace_id}/use-cases/{use_case_id}/execute",
    response_model=ProcessingRunResponse,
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
    summary="Execute a registered voice use case on a transcribed recording",
)
async def execute_use_case(
    workspace_id: str,
    use_case_id: UseCaseId,
    payload: ExecuteUseCaseRequest,
    current_user: CurrentUserDep,
    processing_service: ProcessingServiceDep,
    list_service: ListServiceDep,
) -> ProcessingRunResponse:
    """Invoke ProcessingService idempotently for a transcribed workspace recording."""
    run = await processing_service.execute_from_recording(
        user=current_user,
        workspace_id=workspace_id,
        recording_id=payload.recording_id,
        use_case_id=use_case_id,
        idempotency_key=payload.idempotency_key,
        transcription_attempt_id=payload.transcription_attempt_id,
        target_list_id=payload.target_list_id,
        config=_to_create_list_config(payload.config),
        retry_of_run_id=payload.retry_of_run_id,
    )
    return _build_run_response(run=run, user_id=current_user.id, list_service=list_service)


@processing_router.get(
    "/processing-runs/{run_id}",
    response_model=ProcessingRunResponse,
    status_code=status.HTTP_200_OK,
    responses={401: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Fetch a single voice processing run and optional applied list",
)
async def get_processing_run(
    run_id: str,
    current_user: CurrentUserDep,
    processing_service: ProcessingServiceDep,
    list_service: ListServiceDep,
) -> ProcessingRunResponse:
    """Return owned ProcessingRun details."""
    run = processing_service.get_processing_run(run_id=run_id, user_id=current_user.id)
    return _build_run_response(run=run, user_id=current_user.id, list_service=list_service)


@processing_router.get(
    "/workspaces/{workspace_id}/processing-runs",
    response_model=ProcessingRunsListResponse,
    status_code=status.HTTP_200_OK,
    responses={401: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="List recent voice processing runs inside a workspace",
)
async def list_workspace_processing_runs(
    workspace_id: str,
    current_user: CurrentUserDep,
    processing_service: ProcessingServiceDep,
    recording_id: Annotated[str | None, Query(max_length=128)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> ProcessingRunsListResponse:
    """Return owned processing runs scoped to a workspace."""
    runs = processing_service.list_processing_runs(
        workspace_id=workspace_id,
        user_id=current_user.id,
        recording_id=recording_id,
        limit=limit,
    )
    return ProcessingRunsListResponse(
        runs=[PublicProcessingRun.from_domain(item) for item in runs],
    )


@processing_router.post(
    "/processing-runs/{run_id}/clarify",
    response_model=ProcessingRunResponse,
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
    summary="Submit clarification answers to resume a paused processing run",
)
async def submit_processing_clarification(
    run_id: str,
    payload: SubmitClarificationRequest,
    current_user: CurrentUserDep,
    processing_service: ProcessingServiceDep,
    list_service: ListServiceDep,
) -> ProcessingRunResponse:
    """Resume an AWAITING_CLARIFICATION run using validated user answers."""
    answers = tuple(
        ClarificationAnswer(
            question_id=ans.question_id,
            selected_option_id=ans.selected_option_id,
            answer_text=ans.answer_text,
        )
        for ans in payload.answers
    )
    run = await processing_service.submit_clarification(
        user=current_user,
        run_id=run_id,
        answers=answers,
        config=_to_create_list_config(payload.config),
    )
    return _build_run_response(run=run, user_id=current_user.id, list_service=list_service)


@processing_router.delete(
    "/processing-runs/{run_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
    summary="Delete a voice processing run (timeline entry)",
)
async def delete_processing_run(
    run_id: str,
    current_user: CurrentUserDep,
    processing_service: ProcessingServiceDep,
) -> None:
    """Remove the run and its source audio when no other run uses it; lists are untouched."""
    await processing_service.delete_processing_run(run_id=run_id, user_id=current_user.id)


@processing_router.post(
    "/processing-runs/{run_id}/cancel",
    response_model=ProcessingRunResponse,
    status_code=status.HTTP_200_OK,
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
    summary="Cancel a non-terminal voice processing run",
)
async def cancel_processing_run(
    run_id: str,
    current_user: CurrentUserDep,
    processing_service: ProcessingServiceDep,
    list_service: ListServiceDep,
) -> ProcessingRunResponse:
    """Transition RUNNING or AWAITING_CLARIFICATION run to CANCELLED."""
    run = processing_service.cancel_processing_run(run_id=run_id, user_id=current_user.id)
    return _build_run_response(run=run, user_id=current_user.id, list_service=list_service)
