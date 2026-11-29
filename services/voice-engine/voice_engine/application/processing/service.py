"""Application orchestration for fenced, idempotent, atomic voice intelligence execution."""

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from voice_engine.application.auth.dto import StoredUser, StoredWorkspace
from voice_engine.application.auth.ports import UserAuthRepository
from voice_engine.application.lists.service import ListService
from voice_engine.application.processing.dto import (
    attempt_to_transcription_result,
    compute_request_fingerprint,
    select_succeeded_attempt,
)
from voice_engine.application.processing.ports import (
    ProcessingCommitUnitOfWork,
    ProcessingRepository,
)
from voice_engine.application.recordings.service import RecordingService
from voice_engine.core.errors import ApplicationError, InfrastructureError, ScalarBaseError
from voice_engine.domain.lists.entities import ListArtifactState, WorkspaceList, normalize_name
from voice_engine.domain.lists.exceptions import RevisionConflictError
from voice_engine.domain.processing import (
    ClarificationAnswer,
    ClarificationValidationError,
    ProcessingDomainError,
    ProcessingIdempotencyConflictError,
    ProcessingInProgressError,
    ProcessingLeaseLostError,
    ProcessingRun,
    ProcessingRunNotFoundError,
    ProcessingRunStatus,
    ProcessingStaleRevisionError,
    ProcessingStateConflictError,
)
from voice_engine.domain.recordings.entities import (
    ListRevisionProvenance,
    Recording,
    RecordingTranscriptionAttempt,
)
from voice_engine.domain.recordings.exceptions import (
    RecordingDeletionPendingError,
    RecordingNotFoundError,
    UserDeletionInProgressError,
    WorkspaceDeletionInProgressError,
)
from voice_engine.use_cases import (
    UseCaseExecutionStatus,
    UseCaseId,
    UseCaseInput,
    UseCaseRegistry,
    UseCaseResult,
    UseCaseUserContext,
    UseCaseWorkspaceContext,
    VoiceUseCaseHandler,
)
from voice_engine.use_cases.create_list.schemas import CreateListConfig
from voice_engine.use_cases.llm_exceptions import LLMTimeoutError

logger = logging.getLogger(__name__)


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _normalize_idempotency_key(raw_key: str) -> str:
    cleaned = raw_key.strip()
    if not cleaned or len(cleaned) > 128:
        raise ApplicationError(
            "idempotency_key must be between 1 and 128 characters.",
            error_code="INVALID_IDEMPOTENCY_KEY",
            status_code=422,
        )
    return cleaned


def _sanitize_error(exc: Exception) -> tuple[str, str]:
    if isinstance(exc, ProcessingDomainError):
        return exc.error_code, exc.message[:300]
    if isinstance(exc, ScalarBaseError):
        return exc.error_code, exc.message[:300]
    return "PROCESSING_EXECUTION_FAILED", "Voice processing failed unexpectedly."


class ProcessingService:
    """Orchestrates transcript processing, clarification rounds, fencing, and atomic commit."""

    def __init__(
        self,
        *,
        processing_repo: ProcessingRepository,
        commit_uow: ProcessingCommitUnitOfWork,
        recording_service: RecordingService,
        list_service: ListService,
        auth_repository: UserAuthRepository,
        use_case_registry: UseCaseRegistry,
        worker_instance_id: str,
        processing_timeout_seconds: float = 45.0,
        clarification_ttl_seconds: int = 7 * 24 * 60 * 60,
        max_clarification_rounds: int = 5,
        default_list_title: str = "Voice List",
    ) -> None:
        self._proc_repo = processing_repo
        self._uow = commit_uow
        self._recording_service = recording_service
        self._list_service = list_service
        self._auth_repo = auth_repository
        self._registry = use_case_registry
        self._worker_instance_id = worker_instance_id
        self._processing_timeout_seconds = processing_timeout_seconds
        self._clarification_ttl_seconds = clarification_ttl_seconds
        self._max_clarification_rounds = max_clarification_rounds
        self._default_list_title = default_list_title
        self._background_tasks: set[asyncio.Task[None]] = set()

    def _require_workspace_owner(self, *, workspace_id: str, user_id: str) -> StoredWorkspace:
        workspace = self._auth_repo.get_workspace_for_user(
            workspace_id=workspace_id.strip(),
            user_id=user_id,
        )
        if workspace is None:
            raise ApplicationError(
                "Workspace not found or you do not have access to it.",
                error_code="WORKSPACE_NOT_FOUND",
                status_code=404,
            )
        return workspace

    @staticmethod
    def _replay_or_conflict(
        existing: ProcessingRun,
        *,
        expected_fingerprint: str,
    ) -> ProcessingRun:
        if existing.request_fingerprint != expected_fingerprint:
            raise ProcessingIdempotencyConflictError(run_id=existing.id)
        if existing.status == ProcessingRunStatus.RUNNING:
            raise ProcessingInProgressError(run_id=existing.id)
        return existing

    async def _shielded_fenced_fail(
        self,
        *,
        run_id: str,
        expected_execution_token: int,
        error_code: str,
        error_message: str,
    ) -> None:
        now_iso = _utc_now().isoformat()

        async def _persist() -> None:
            await asyncio.to_thread(
                self._proc_repo.complete_non_apply_outcome,
                run_id=run_id,
                expected_execution_token=expected_execution_token,
                status=ProcessingRunStatus.FAILED,
                updated_at=now_iso,
                completed_at=now_iso,
                error_code=error_code,
                error_message=error_message,
            )

        def _on_done(done_task: asyncio.Task[None]) -> None:
            self._background_tasks.discard(done_task)
            if not done_task.cancelled():
                exc = done_task.exception()
                if exc is not None:
                    logger.warning(
                        "processing_failure_persist_skipped run_id=%s error_type=%s",
                        run_id,
                        type(exc).__name__,
                    )

        coro = _persist()
        try:
            task = asyncio.create_task(coro)
            self._background_tasks.add(task)
            task.add_done_callback(_on_done)
        except Exception:
            coro.close()
            return

        try:
            await asyncio.wait_for(asyncio.shield(task), timeout=5.0)
        except (
            TimeoutError,
            asyncio.CancelledError,
            ProcessingLeaseLostError,
            InfrastructureError,
        ):
            logger.warning("processing_failure_persist_deferred run_id=%s", run_id)

    def _attempt_safe_fenced_transition(
        self,
        *,
        run_id: str,
        expected_execution_token: int,
        status: ProcessingRunStatus,
        error_code: str,
        error_message: str,
    ) -> None:
        now_iso = _utc_now().isoformat()
        try:
            self._proc_repo.complete_non_apply_outcome(
                run_id=run_id,
                expected_execution_token=expected_execution_token,
                status=status,
                updated_at=now_iso,
                completed_at=now_iso,
                error_code=error_code,
                error_message=error_message,
            )
        except ProcessingLeaseLostError:
            raise
        except InfrastructureError as exc:
            logger.warning(
                "processing_fenced_fail_deferred_to_recovery run_id=%s error_code=%s",
                run_id,
                exc.error_code,
            )

    @staticmethod
    def _build_use_case_input(
        *,
        attempt: RecordingTranscriptionAttempt,
        user: StoredUser,
        workspace: StoredWorkspace,
        config: CreateListConfig,
        existing_list: WorkspaceList | None,
        run: ProcessingRun,
    ) -> UseCaseInput[object, object]:
        dict_prefs = user.dictionary
        user_ctx = UseCaseUserContext(
            user_id=user.id,
            display_name=user.display_name,
            primary_language=dict_prefs.primary_language if dict_prefs else None,
            secondary_languages=tuple(dict_prefs.secondary_languages) if dict_prefs else (),
            speaking_style=dict_prefs.speaking_style if dict_prefs else None,
            work_domain=dict_prefs.work_domain if dict_prefs else None,
            preferred_output_goal=dict_prefs.preferred_output_goal if dict_prefs else None,
            frequent_terms=tuple(dict_prefs.frequent_terms) if dict_prefs else (),
        )
        ws_ctx = UseCaseWorkspaceContext(
            workspace_id=workspace.id,
            name=workspace.name,
            purpose=workspace.purpose,
        )
        return UseCaseInput(
            transcription=attempt_to_transcription_result(attempt),
            user=user_ctx,
            workspace=ws_ctx,
            config=config,
            existing_artifact=(
                ListArtifactState.from_workspace_list(existing_list)
                if existing_list is not None
                else None
            ),
            clarification_history=run.clarification_history,
        )

    async def _drive_claimed_execution(
        self,
        *,
        run: ProcessingRun,
        user: StoredUser,
        workspace: StoredWorkspace,
        attempt: RecordingTranscriptionAttempt,
        existing_list: WorkspaceList | None,
        config: CreateListConfig,
        handler: VoiceUseCaseHandler[object, object, object],
    ) -> ProcessingRun:
        claimed_token = run.execution_token
        uc_input = self._build_use_case_input(
            attempt=attempt,
            user=user,
            workspace=workspace,
            config=config,
            existing_list=existing_list,
            run=run,
        )

        # Invoke intelligence strictly OUTSIDE SQLite transactions under bounded timeout
        try:
            uc_result: UseCaseResult[object] = await asyncio.wait_for(
                handler.process(uc_input),
                timeout=self._processing_timeout_seconds,
            )
        except asyncio.CancelledError:
            await self._shielded_fenced_fail(
                run_id=run.id,
                expected_execution_token=claimed_token,
                error_code="PROCESSING_INTERRUPTED",
                error_message="Processing execution was cancelled before completion.",
            )
            raise
        except TimeoutError as exc:
            await self._shielded_fenced_fail(
                run_id=run.id,
                expected_execution_token=claimed_token,
                error_code="LLM_TIMEOUT_ERROR",
                error_message="Intelligence processing timed out before completion.",
            )
            raise LLMTimeoutError("Intelligence processing timed out.") from exc
        except Exception as exc:
            err_code, err_msg = _sanitize_error(exc)
            await self._shielded_fenced_fail(
                run_id=run.id,
                expected_execution_token=claimed_token,
                error_code=err_code,
                error_message=err_msg,
            )
            raise

        now_dt = _utc_now()
        now_iso = now_dt.isoformat()

        if uc_result.status == UseCaseExecutionStatus.NOT_IMPLEMENTED:
            return self._proc_repo.complete_non_apply_outcome(
                run_id=run.id,
                expected_execution_token=claimed_token,
                status=ProcessingRunStatus.NOT_IMPLEMENTED,
                updated_at=now_iso,
                completed_at=now_iso,
                summary=uc_result.summary,
                provider_metadata=uc_result.provider_metadata,
                error_code=uc_result.error_code or "INTELLIGENCE_NOT_IMPLEMENTED",
                error_message=uc_result.error_message,
            )

        if uc_result.status == UseCaseExecutionStatus.FAILED:
            return self._proc_repo.complete_non_apply_outcome(
                run_id=run.id,
                expected_execution_token=claimed_token,
                status=ProcessingRunStatus.FAILED,
                updated_at=now_iso,
                completed_at=now_iso,
                summary=uc_result.summary,
                provider_metadata=uc_result.provider_metadata,
                error_code=uc_result.error_code or "PROCESSING_FAILED",
                error_message=uc_result.error_message,
            )

        if uc_result.status == UseCaseExecutionStatus.NO_OP:
            return self._proc_repo.complete_non_apply_outcome(
                run_id=run.id,
                expected_execution_token=claimed_token,
                status=ProcessingRunStatus.NO_OP,
                updated_at=now_iso,
                completed_at=now_iso,
                summary=uc_result.summary,
                provider_metadata=uc_result.provider_metadata,
            )

        if uc_result.status == UseCaseExecutionStatus.AWAITING_CLARIFICATION:
            expires_at = (now_dt + timedelta(seconds=self._clarification_ttl_seconds)).isoformat()
            return self._proc_repo.complete_non_apply_outcome(
                run_id=run.id,
                expected_execution_token=claimed_token,
                status=ProcessingRunStatus.AWAITING_CLARIFICATION,
                updated_at=now_iso,
                completed_at=None,
                pending_clarifications=uc_result.clarifications,
                clarification_expires_at=expires_at,
                summary=uc_result.summary,
                provider_metadata=uc_result.provider_metadata,
            )

        # READY_TO_APPLY: Single atomic Unit of Work verified against expected_execution_token
        provenance = ListRevisionProvenance(
            recording_id=run.pinned_recording_id,
            link_type="created_from" if run.target_list_id is None else "updated_from",
            transcription_attempt_id=run.pinned_transcription_attempt_id,
        )
        ops = uc_result.proposed_operations  # type: ignore[assignment]
        try:
            if run.target_list_id is None:
                resolved_title = normalize_name(
                    uc_result.suggested_title or config.default_list_title,
                    field_label="List title",
                    max_length=120,
                )
                rev_summary = f"Created list '{resolved_title}' from voice recording"
                if ops:
                    rev_summary = f"{rev_summary} ({len(ops)} operation(s))"
                commit_result = self._uow.commit_create_and_apply_run(
                    run_id=run.id,
                    user_id=user.id,
                    workspace_id=workspace.id,
                    expected_execution_token=claimed_token,
                    list_id=f"lst_{uuid4().hex[:20]}",
                    title=resolved_title,
                    title_is_manual=False,
                    description=uc_result.suggested_description,
                    operations=ops,
                    list_revision_summary=rev_summary,
                    run_summary=uc_result.summary or rev_summary,
                    provenance=provenance,
                    proposed_title=resolved_title,
                    proposed_description=uc_result.suggested_description,
                    provider_metadata=uc_result.provider_metadata,
                    committed_at=now_iso,
                )
            else:
                assert run.base_revision is not None
                rev_summary = uc_result.summary or f"Applied {len(ops)} voice update(s)"
                commit_result = self._uow.commit_update_and_apply_run(
                    run_id=run.id,
                    user_id=user.id,
                    expected_execution_token=claimed_token,
                    list_id=run.target_list_id,
                    expected_revision=run.base_revision,
                    operations=ops,
                    list_revision_summary=rev_summary,
                    run_summary=uc_result.summary or rev_summary,
                    provenance=provenance,
                    provider_metadata=uc_result.provider_metadata,
                    committed_at=now_iso,
                )
            return commit_result.run
        except ProcessingLeaseLostError:
            raise
        except RevisionConflictError as exc:
            self._attempt_safe_fenced_transition(
                run_id=run.id,
                expected_execution_token=claimed_token,
                status=ProcessingRunStatus.STALE,
                error_code=exc.error_code,
                error_message=exc.message,
            )
            raise ProcessingStaleRevisionError(
                exc.message,
                expected_revision=run.base_revision,
                actual_revision=(
                    int(exc.details["actual_revision"])
                    if exc.details and "actual_revision" in exc.details
                    else None
                ),
            ) from exc
        except (RecordingNotFoundError, RecordingDeletionPendingError):
            self._attempt_safe_fenced_transition(
                run_id=run.id,
                expected_execution_token=claimed_token,
                status=ProcessingRunStatus.CANCELLED,
                error_code="RECORDING_DELETED",
                error_message="Source recording was deleted before processing completed.",
            )
            raise
        except (UserDeletionInProgressError, WorkspaceDeletionInProgressError):
            self._attempt_safe_fenced_transition(
                run_id=run.id,
                expected_execution_token=claimed_token,
                status=ProcessingRunStatus.CANCELLED,
                error_code="PARENT_DELETION_IN_PROGRESS",
                error_message="Parent workspace or account deletion is in progress.",
            )
            raise
        except Exception as exc:
            err_code, err_msg = _sanitize_error(exc)
            self._attempt_safe_fenced_transition(
                run_id=run.id,
                expected_execution_token=claimed_token,
                status=ProcessingRunStatus.FAILED,
                error_code=err_code,
                error_message=err_msg,
            )
            raise

    async def execute_from_recording(
        self,
        *,
        user: StoredUser,
        workspace_id: str,
        recording_id: str,
        use_case_id: UseCaseId,
        idempotency_key: str,
        transcription_attempt_id: str | None = None,
        target_list_id: str | None = None,
        config: CreateListConfig | None = None,
        retry_of_run_id: str | None = None,
    ) -> ProcessingRun:
        """Execute voice processing idempotently with pinned source provenance & worker fencing."""
        now_iso = _utc_now().isoformat()
        cleaned_key = _normalize_idempotency_key(idempotency_key)
        cleaned_recording_id = recording_id.strip()
        cleaned_attempt_req = (
            transcription_attempt_id.strip() if transcription_attempt_id is not None else None
        )
        if cleaned_attempt_req == "":
            cleaned_attempt_req = None
        cleaned_target_list_id = target_list_id.strip() if target_list_id is not None else None
        if cleaned_target_list_id == "":
            cleaned_target_list_id = None
        cleaned_retry_id = retry_of_run_id.strip() if retry_of_run_id is not None else None
        if cleaned_retry_id == "":
            cleaned_retry_id = None

        workspace = self._require_workspace_owner(workspace_id=workspace_id, user_id=user.id)
        handler = self._registry.resolve(use_case_id)
        active_config = config or CreateListConfig(default_list_title=self._default_list_title)

        fingerprint = compute_request_fingerprint(
            use_case_id=use_case_id,
            recording_id=cleaned_recording_id,
            requested_attempt_id=cleaned_attempt_req,
            target_list_id=cleaned_target_list_id,
            retry_of_run_id=cleaned_retry_id,
            config=active_config,
        )

        # 1. IDEMPOTENCY CHECK FIRST: Before resolving mutable latest transcription or list rev!
        existing_run = self._proc_repo.lookup_by_idempotency_key(
            user_id=user.id,
            workspace_id=workspace.id,
            idempotency_key=cleaned_key,
            now_iso=now_iso,
        )
        if existing_run is not None:
            return self._replay_or_conflict(existing_run, expected_fingerprint=fingerprint)

        # 2. Validate recording & pin exact SUCCEEDED transcription attempt
        detail_result = self._recording_service.get_recording_detail(
            recording_id=cleaned_recording_id,
            user_id=user.id,
        )
        recording: Recording = detail_result.detail.recording
        if recording.workspace_id != workspace.id:
            raise RecordingNotFoundError()
        attempt = select_succeeded_attempt(
            detail_result.detail,
            requested_attempt_id=cleaned_attempt_req,
        )

        # 3. Load target list snapshot & base_revision (NO write lock)
        existing_list: WorkspaceList | None = None
        if cleaned_target_list_id is not None:
            existing_list = self._list_service.get_list(
                list_id=cleaned_target_list_id,
                user_id=user.id,
            )
            if existing_list.workspace_id != workspace.id:
                raise ApplicationError(
                    "Target list does not belong to this workspace.",
                    error_code="LIST_WORKSPACE_MISMATCH",
                    status_code=422,
                )

        seed_history = ()
        seed_round = 0
        if cleaned_retry_id is not None:
            prior_run = self._proc_repo.get_run_for_user(
                run_id=cleaned_retry_id,
                user_id=user.id,
                now_iso=now_iso,
            )
            if prior_run is None:
                raise ProcessingRunNotFoundError()
            if (
                prior_run.workspace_id != workspace.id
                or prior_run.pinned_recording_id != recording.id
            ):
                raise ProcessingStateConflictError(
                    "retry_of_run_id does not match target workspace or recording."
                )
            seed_history = prior_run.clarification_history
            seed_round = len(seed_history)

        initial_run = ProcessingRun(
            id=f"run_{uuid4().hex[:20]}",
            user_id=user.id,
            workspace_id=workspace.id,
            use_case_id=use_case_id.value,
            retry_of_run_id=cleaned_retry_id,
            pinned_recording_id=recording.id,
            pinned_transcription_attempt_id=attempt.id,
            pinned_attempt_number=attempt.attempt_number,
            pinned_recording_name=recording.original_filename,
            pinned_transcript=attempt.transcript or "",
            pinned_detected_language=attempt.detected_language,
            pinned_target_list_id=existing_list.id if existing_list is not None else None,
            pinned_applied_list_id=None,
            pinned_applied_list_title=None,
            recording_id=recording.id,
            transcription_attempt_id=attempt.id,
            target_list_id=existing_list.id if existing_list is not None else None,
            applied_list_id=None,
            base_revision=existing_list.current_revision if existing_list is not None else None,
            applied_revision=None,
            status=ProcessingRunStatus.RUNNING,
            worker_instance_id=self._worker_instance_id,
            execution_token=1,
            idempotency_key=cleaned_key,
            request_fingerprint=fingerprint,
            proposed_title=None,
            proposed_description=None,
            proposed_operations=(),
            summary="",
            clarification_round=seed_round,
            pending_clarifications=(),
            clarification_history=seed_history,
            clarification_expires_at=None,
            llm_provider=None,
            llm_model=None,
            input_tokens=None,
            output_tokens=None,
            llm_latency_ms=None,
            error_code=None,
            error_message=None,
            recording_deleted_at=None,
            list_deleted_at=None,
            created_at=now_iso,
            updated_at=now_iso,
            completed_at=None,
        )

        # 4. Claim RUNNING atomically (re-checks idempotency inside BEGIN IMMEDIATE)
        claimed_run, created = self._proc_repo.create_idempotent_run(
            run=initial_run,
            now_iso=now_iso,
        )
        if not created:
            return self._replay_or_conflict(claimed_run, expected_fingerprint=fingerprint)

        return await self._drive_claimed_execution(
            run=claimed_run,
            user=user,
            workspace=workspace,
            attempt=attempt,
            existing_list=existing_list,
            config=active_config,
            handler=handler,
        )

    def get_processing_run(self, *, run_id: str, user_id: str) -> ProcessingRun:
        """Retrieve a processing run owned by user_id, enforcing lazy clarification expiry."""
        cleaned_id = run_id.strip()
        if not cleaned_id:
            raise ProcessingRunNotFoundError()
        found = self._proc_repo.get_run_for_user(
            run_id=cleaned_id,
            user_id=user_id,
            now_iso=_utc_now().isoformat(),
        )
        if found is None:
            raise ProcessingRunNotFoundError()
        return found

    def list_processing_runs(
        self,
        *,
        workspace_id: str,
        user_id: str,
        recording_id: str | None = None,
        limit: int = 50,
    ) -> list[ProcessingRun]:
        """List processing runs for a user workspace, optionally filtered by pinned recording."""
        workspace = self._require_workspace_owner(workspace_id=workspace_id, user_id=user_id)
        cleaned_rec = recording_id.strip() if recording_id is not None else None
        if cleaned_rec == "":
            cleaned_rec = None
        return self._proc_repo.list_runs_for_workspace(
            workspace_id=workspace.id,
            user_id=user_id,
            now_iso=_utc_now().isoformat(),
            pinned_recording_id=cleaned_rec,
            limit=limit,
        )

    async def submit_clarification(
        self,
        *,
        user: StoredUser,
        run_id: str,
        answers: tuple[ClarificationAnswer, ...],
        config: CreateListConfig | None = None,
    ) -> ProcessingRun:
        """Validate answers, claim next fenced execution token, re-evaluate, & commit atomically."""
        cleaned_id = run_id.strip()
        if not cleaned_id:
            raise ProcessingRunNotFoundError()
        if not answers:
            raise ClarificationValidationError("At least one clarification answer is required.")

        now_iso = _utc_now().isoformat()
        claimed_run, refreshed_list = self._proc_repo.claim_clarification_round(
            run_id=cleaned_id,
            user_id=user.id,
            answers=answers,
            worker_instance_id=self._worker_instance_id,
            updated_at=now_iso,
            max_rounds=self._max_clarification_rounds,
        )
        workspace = self._require_workspace_owner(
            workspace_id=claimed_run.workspace_id,
            user_id=user.id,
        )
        handler = self._registry.resolve(claimed_run.use_case_id)
        active_config = config or CreateListConfig(default_list_title=self._default_list_title)

        # Reconstruct pinned attempt without resolving mutable latest attempt
        if claimed_run.recording_id is None:
            raise RecordingNotFoundError()
        detail_result = self._recording_service.get_recording_detail(
            recording_id=claimed_run.recording_id,
            user_id=user.id,
        )
        attempt = select_succeeded_attempt(
            detail_result.detail,
            requested_attempt_id=claimed_run.pinned_transcription_attempt_id,
        )

        return await self._drive_claimed_execution(
            run=claimed_run,
            user=user,
            workspace=workspace,
            attempt=attempt,
            existing_list=refreshed_list,
            config=active_config,
            handler=handler,
        )

    def cancel_processing_run(self, *, run_id: str, user_id: str) -> ProcessingRun:
        """Cancel an AWAITING_CLARIFICATION run owned by user_id."""
        cleaned_id = run_id.strip()
        if not cleaned_id:
            raise ProcessingRunNotFoundError()
        return self._proc_repo.cancel_run(
            run_id=cleaned_id,
            user_id=user_id,
            cancelled_at=_utc_now().isoformat(),
        )

    async def delete_processing_run(self, *, run_id: str, user_id: str) -> None:
        """Delete a timeline entry and, when nothing else uses it, its source recording audio.

        The list a run created or changed is left intact; delete the list separately.
        """
        cleaned_id = run_id.strip()
        if not cleaned_id:
            raise ProcessingRunNotFoundError()
        recording_id, still_referenced = self._proc_repo.delete_run(
            run_id=cleaned_id,
            user_id=user_id,
        )
        if still_referenced:
            return
        try:
            await self._recording_service.delete_recording(
                recording_id=recording_id,
                user_id=user_id,
            )
        except (RecordingNotFoundError, RecordingDeletionPendingError):
            # Already gone or being removed; the timeline entry itself is deleted.
            return

    async def reconcile_startup_state(self) -> int:
        """Fail stale interrupted RUNNING runs and expire overdue clarifications on startup."""
        try:
            return await asyncio.to_thread(
                self._proc_repo.reconcile_startup_state,
                current_worker_instance_id=self._worker_instance_id,
                now_iso=_utc_now().isoformat(),
            )
        except Exception as exc:
            logger.warning(
                "processing_startup_reconciliation_failed error_type=%s",
                type(exc).__name__,
            )
            return 0

    async def shutdown(self, *, timeout_seconds: float = 10.0) -> None:
        """Await pending shielded failure-persistence tasks up to bounded grace deadline."""
        pending = list(self._background_tasks)
        if not pending:
            return
        _, still_running = await asyncio.wait(pending, timeout=timeout_seconds)
        if still_running:
            logger.warning(
                "processing_cleanup_shutdown_incomplete pending_count=%d",
                len(still_running),
            )
