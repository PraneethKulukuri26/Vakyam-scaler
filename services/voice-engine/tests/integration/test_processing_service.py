"""End-to-end Stage 3B integration tests for ProcessingService, UoW, fencing, & lifecycles."""

import asyncio
import sqlite3
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from voice_engine.application.auth.dto import StoredUser
from voice_engine.application.lists.service import ListService
from voice_engine.application.processing import ProcessingService
from voice_engine.application.recordings.service import RecordingService
from voice_engine.application.transcription.dto import TranscriptionResult
from voice_engine.core.config import Settings
from voice_engine.core.dependencies import (
    build_audio_ingestion_service,
    build_recording_storage,
    build_transcription_service,
)
from voice_engine.domain.audio.value_objects import AudioFormat
from voice_engine.domain.lists.entities import ListActorType
from voice_engine.domain.lists.operations import UpdateItemOp
from voice_engine.domain.processing import (
    ClarificationAnswer,
    ClarificationOption,
    ClarificationQuestion,
    ClarificationReason,
    ProcessingClarificationExpiredError,
    ProcessingIdempotencyConflictError,
    ProcessingInProgressError,
    ProcessingLeaseLostError,
    ProcessingRunStatus,
    ProcessingStaleRevisionError,
    ProcessingStateConflictError,
)
from voice_engine.domain.recordings.entities import Recording
from voice_engine.domain.recordings.lifecycle import RecordingStatus
from voice_engine.domain.transcription.schemas import ProviderCapabilities, TranscriptionMode
from voice_engine.infrastructure.audio.format_detector import MagicByteFormatDetector
from voice_engine.infrastructure.audio.metadata_extractor import MutagenMetadataExtractor
from voice_engine.infrastructure.audio.validator import AudioPolicyValidator
from voice_engine.infrastructure.persistence.sqlite_auth_repository import SQLiteAuthRepository
from voice_engine.infrastructure.persistence.sqlite_bootstrap import initialize_sqlite_database
from voice_engine.infrastructure.persistence.sqlite_list_repository import SQLiteListRepository
from voice_engine.infrastructure.persistence.sqlite_processing_repository import (
    SQLiteProcessingRepository,
    SQLiteProcessingUnitOfWork,
)
from voice_engine.infrastructure.persistence.sqlite_recording_repository import (
    SQLiteRecordingRepository,
)
from voice_engine.infrastructure.recordings.audio_inspector import LocalRecordingAudioInspector
from voice_engine.use_cases import UseCaseId, UseCaseProviderMetadata, UseCaseRegistry
from voice_engine.use_cases.create_list import (
    CreateListConfig,
    CreateListContext,
    CreateListProcessorOutput,
    CreateListProposalBatch,
    CreateListUseCaseHandler,
)
from voice_engine.use_cases.create_list.operations import make_add_item_op

pytestmark = pytest.mark.integration


class _FakeSTTProvider:
    def __init__(self) -> None:
        self._caps = ProviderCapabilities(
            provider_name="fake-stt",
            model="fake-v1",
            supports_auto_language=True,
            supports_segments=False,
            supports_vocabulary_hints=False,
            max_duration_ms=30_000,
            supported_modes=frozenset({TranscriptionMode.TRANSCRIBE}),
        )

    @property
    def capabilities(self) -> ProviderCapabilities:
        return self._caps

    async def transcribe(self, *args: object, **kwargs: object) -> object:
        raise NotImplementedError


class _CallbackCreateListProcessor:
    def __init__(
        self,
        fn: Callable[
            [CreateListContext],
            Awaitable[CreateListProposalBatch | CreateListProcessorOutput],
        ],
    ) -> None:
        self._fn = fn
        self.calls: list[CreateListContext] = []

    async def process(
        self,
        context: CreateListContext,
    ) -> CreateListProposalBatch | CreateListProcessorOutput:
        self.calls.append(context)
        return await self._fn(context)


@dataclass
class _Harness:
    db_path: Path
    settings: Settings
    user: StoredUser
    workspace_id: str
    auth_repo: SQLiteAuthRepository
    list_repo: SQLiteListRepository
    rec_repo: SQLiteRecordingRepository
    proc_repo: SQLiteProcessingRepository
    list_service: ListService
    rec_service: RecordingService

    def make_processing_service(
        self,
        *,
        processor: _CallbackCreateListProcessor | None = None,
        worker_instance_id: str = "wrk_test_a",
        test_failure_hook: Callable[[str], None] | None = None,
        clarification_ttl_seconds: int = 7 * 24 * 60 * 60,
    ) -> ProcessingService:
        reg = UseCaseRegistry()
        reg.register(CreateListUseCaseHandler(processor=processor))
        uow = SQLiteProcessingUnitOfWork(
            db_path=self.db_path,
            list_repo=self.list_repo,
            test_failure_hook=test_failure_hook,
        )
        return ProcessingService(
            processing_repo=self.proc_repo,
            commit_uow=uow,
            recording_service=self.rec_service,
            list_service=self.list_service,
            auth_repository=self.auth_repo,
            use_case_registry=reg,
            worker_instance_id=worker_instance_id,
            processing_timeout_seconds=5.0,
            clarification_ttl_seconds=clarification_ttl_seconds,
            max_clarification_rounds=5,
            default_list_title="Voice List",
        )

    def seed_recording_with_attempt(
        self,
        *,
        recording_id: str = "rec_1",
        attempt_id: str = "rta_1",
        transcript: str = "2 kg basmati rice, 1 liter milk",
    ) -> tuple[Recording, str]:
        storage_key = f"{self.user.id}/{self.workspace_id}/{recording_id}.wav"
        blob_path = self.settings.recording_storage_directory / storage_key
        blob_path.parent.mkdir(parents=True, exist_ok=True)
        blob_path.write_bytes(b"RIFFdemo")

        now_iso = "2026-01-01T00:00:00+00:00"
        self.rec_repo.register_upload_intent(
            storage_key=storage_key,
            user_id=self.user.id,
            workspace_id=self.workspace_id,
            worker_instance_id="wrk_seed",
            created_at=now_iso,
        )
        rec = Recording(
            id=recording_id,
            workspace_id=self.workspace_id,
            user_id=self.user.id,
            original_filename="note.wav",
            mime_type="audio/wav",
            detected_format=AudioFormat.WAV,
            file_size_bytes=8,
            duration_ms=1000,
            sample_rate=16000,
            channels=1,
            bit_depth=16,
            sha256="deadbeef",
            storage_key=storage_key,
            status=RecordingStatus.UPLOADED,
            attempt_count=0,
            latest_transcription_id=None,
            last_error_code=None,
            last_error_message=None,
            created_at=now_iso,
            updated_at=now_iso,
            transcribed_at=None,
        )
        self.rec_repo.create_recording_from_intent(recording=rec)
        return self._add_succeeded_attempt(
            recording_id=recording_id,
            attempt_id=attempt_id,
            transcript=transcript,
            force=False,
        )

    def _add_succeeded_attempt(
        self,
        *,
        recording_id: str,
        attempt_id: str,
        transcript: str,
        force: bool,
    ) -> tuple[Recording, str]:
        now_iso = "2026-01-01T00:01:00+00:00"
        self.rec_repo.begin_transcription_attempt(
            recording_id=recording_id,
            user_id=self.user.id,
            attempt_id=attempt_id,
            requested_language="en",
            auto_detect_language=True,
            mode=TranscriptionMode.TRANSCRIBE,
            include_segments=False,
            vocabulary_hints=(),
            session_id=None,
            worker_instance_id="wrk_seed",
            started_at=now_iso,
            force=force,
            max_duration_ms=30_000,
            provider_name="fake-stt",
            provider_model="fake-v1",
        )
        detail = self.rec_repo.complete_transcription_attempt_success(
            recording_id=recording_id,
            attempt_id=attempt_id,
            result=TranscriptionResult(
                transcription_id=f"tr_{attempt_id}",
                session_id=None,
                transcript=transcript,
                detected_language="en",
                language_confidence=0.98,
                segments=None,
                provider_name="fake-stt",
                provider_model="fake-v1",
                provider_latency_ms=40,
                processing_latency_ms=50,
                audio_metadata={"format": "wav"},
            ),
            completed_at="2026-01-01T00:01:05+00:00",
        )
        return detail.recording, attempt_id


def _build_harness(tmp_path: Path) -> _Harness:
    db_path = tmp_path / "stage3b.db"
    settings = Settings(
        sqlite_db_path=db_path,
        recording_storage_directory=tmp_path / "recordings",
        audio_temp_directory=tmp_path / "tmp_audio",
    )
    initialize_sqlite_database(db_path)

    auth_repo = SQLiteAuthRepository(db_path=db_path)
    user = auth_repo.create_user(
        user_id="usr_1",
        identifier="shop@vakyam.in",
        display_name="Ramesh",
        password_hash="scrypt$16384$8$1$00$00",
        created_at="2026-01-01T00:00:00+00:00",
    )
    ws = auth_repo.create_workspace(
        workspace_id="ws_1",
        user_id=user.id,
        name="Ramesh Mart",
        name_normalized="ramesh mart",
        purpose="grocery",
        created_at="2026-01-01T00:00:00+00:00",
    )

    list_repo = SQLiteListRepository(db_path=db_path)
    rec_repo = SQLiteRecordingRepository(db_path=db_path)
    proc_repo = SQLiteProcessingRepository(db_path=db_path)
    list_service = ListService(repository=list_repo)

    storage = build_recording_storage(settings)
    inspector = LocalRecordingAudioInspector(
        storage=storage,
        validator=AudioPolicyValidator(
            allowed_formats=["wav"],
            max_file_size_bytes=1_000_000,
            max_duration_ms=30_000,
        ),
        format_detector=MagicByteFormatDetector(),
        metadata_extractor=MutagenMetadataExtractor(),
    )
    tx_service = build_transcription_service(
        settings,
        audio_ingestion=build_audio_ingestion_service(settings),
        provider=_FakeSTTProvider(),  # type: ignore[arg-type]
    )
    rec_service = RecordingService(
        repository=rec_repo,
        storage=storage,
        inspector=inspector,
        transcription_service=tx_service,
        max_file_size_bytes=1_000_000,
        http_request_timeout_seconds=10.0,
        upload_timeout_seconds=10.0,
        worker_instance_id="wrk_seed",
    )
    return _Harness(
        db_path=db_path,
        settings=settings,
        user=user,
        workspace_id=ws.id,
        auth_repo=auth_repo,
        list_repo=list_repo,
        rec_repo=rec_repo,
        proc_repo=proc_repo,
        list_service=list_service,
        rec_service=rec_service,
    )


@pytest.mark.asyncio
async def test_atomic_uow_rollback_on_every_failure_point(tmp_path: Path) -> None:
    h = _build_harness(tmp_path)
    h.seed_recording_with_attempt(recording_id="rec_1", attempt_id="rta_1")

    async def _propose(ctx: CreateListContext) -> CreateListProcessorOutput:
        _ = ctx
        return CreateListProcessorOutput(
            proposal=CreateListProposalBatch(
                suggested_title="Weekly Mart",
                operations=(make_add_item_op(name="Basmati Rice", quantity="2", unit="kg"),),
            ),
            provider_metadata=UseCaseProviderMetadata(
                provider_name="fake", model="m1", latency_ms=12
            ),
        )

    for stage in ("after_list_write", "after_run_update"):
        proc = _CallbackCreateListProcessor(_propose)

        def _boom(point: str, target: str = stage) -> None:
            if point == target:
                raise RuntimeError(f"Injected failure at {point}")

        svc = h.make_processing_service(processor=proc, test_failure_hook=_boom)
        with pytest.raises(RuntimeError, match=f"Injected failure at {stage}"):
            await svc.execute_from_recording(
                user=h.user,
                workspace_id=h.workspace_id,
                recording_id="rec_1",
                use_case_id=UseCaseId.CREATE_LIST,
                idempotency_key=f"idem_{stage}",
            )

        # Zero lists or revisions left behind by UoW rollback, and run marked FAILED
        assert (
            h.list_service.list_for_workspace(workspace_id=h.workspace_id, user_id=h.user.id) == []
        )
        with sqlite3.connect(str(h.db_path)) as conn:
            assert conn.execute("SELECT COUNT(*) FROM list_revisions").fetchone() == (0,)
            assert conn.execute("SELECT COUNT(*) FROM list_recording_links").fetchone() == (0,)
            row = conn.execute(
                "SELECT status, applied_list_id, applied_revision FROM processing_runs "
                "WHERE idempotency_key = ?",
                (f"idem_{stage}",),
            ).fetchone()
            assert row == ("failed", None, None)


@pytest.mark.asyncio
async def test_stale_worker_fencing_blocks_commit_after_recovery(tmp_path: Path) -> None:
    h = _build_harness(tmp_path)
    h.seed_recording_with_attempt(recording_id="rec_1", attempt_id="rta_1")

    entered_llm = asyncio.Event()
    release_llm = asyncio.Event()

    async def _slow_llm(ctx: CreateListContext) -> CreateListProposalBatch:
        _ = ctx
        entered_llm.set()
        await release_llm.wait()
        return CreateListProposalBatch(
            suggested_title="Fenced List",
            operations=(make_add_item_op(name="Milk", quantity="1", unit="L"),),
        )

    worker_a = h.make_processing_service(
        processor=_CallbackCreateListProcessor(_slow_llm),
        worker_instance_id="wrk_old_a",
    )
    worker_b = h.make_processing_service(worker_instance_id="wrk_new_b")

    task_a = asyncio.create_task(
        worker_a.execute_from_recording(
            user=h.user,
            workspace_id=h.workspace_id,
            recording_id="rec_1",
            use_case_id=UseCaseId.CREATE_LIST,
            idempotency_key="idem_fence",
        )
    )
    await entered_llm.wait()

    # Worker B runs startup recovery while Worker A is mid-LLM call
    recovered = await worker_b.reconcile_startup_state()
    assert recovered == 1

    # Worker A finishes LLM call and attempts atomic UoW commit
    release_llm.set()
    with pytest.raises(ProcessingLeaseLostError):
        await task_a

    # Verify ZERO list created and run remains FAILED (PROCESSING_INTERRUPTED) at execution_token=2
    assert h.list_service.list_for_workspace(workspace_id=h.workspace_id, user_id=h.user.id) == []
    with sqlite3.connect(str(h.db_path)) as conn:
        row = conn.execute(
            "SELECT status, execution_token, error_code FROM processing_runs "
            "WHERE idempotency_key = 'idem_fence'"
        ).fetchone()
        assert row == ("failed", 2, "PROCESSING_INTERRUPTED")


@pytest.mark.asyncio
async def test_idempotency_first_replay_pins_attempt_a_after_attempt_b_appears(
    tmp_path: Path,
) -> None:
    h = _build_harness(tmp_path)
    h.seed_recording_with_attempt(recording_id="rec_1", attempt_id="rta_a", transcript="1 kg tea")

    async def _create_tea(ctx: CreateListContext) -> CreateListProposalBatch:
        return CreateListProposalBatch(
            suggested_title="Beverages",
            operations=(make_add_item_op(name=ctx.transcript, category_name="Drinks"),),
        )

    proc = _CallbackCreateListProcessor(_create_tea)
    svc = h.make_processing_service(processor=proc)

    run1 = await svc.execute_from_recording(
        user=h.user,
        workspace_id=h.workspace_id,
        recording_id="rec_1",
        use_case_id=UseCaseId.CREATE_LIST,
        idempotency_key="idem_latest_replay",
    )
    assert run1.status == ProcessingRunStatus.APPLIED
    assert run1.pinned_transcription_attempt_id == "rta_a"
    assert len(proc.calls) == 1

    # Newer SUCCEEDED attempt B arrives on the same recording
    h._add_succeeded_attempt(
        recording_id="rec_1",
        attempt_id="rta_b",
        transcript="5 kg coffee",
        force=True,
    )

    # Repeating identical request & key returns Attempt A run cleanly without calling LLM again
    run2 = await svc.execute_from_recording(
        user=h.user,
        workspace_id=h.workspace_id,
        recording_id="rec_1",
        use_case_id=UseCaseId.CREATE_LIST,
        idempotency_key="idem_latest_replay",
    )
    assert run2.id == run1.id
    assert run2.pinned_transcription_attempt_id == "rta_a"
    assert run2.pinned_transcript == "1 kg tea"
    assert len(proc.calls) == 1

    # Same key with different payload raises conflict
    with pytest.raises(ProcessingIdempotencyConflictError):
        await svc.execute_from_recording(
            user=h.user,
            workspace_id=h.workspace_id,
            recording_id="rec_1",
            use_case_id=UseCaseId.CREATE_LIST,
            idempotency_key="idem_latest_replay",
            config=CreateListConfig(allow_auto_rename=False),
        )


@pytest.mark.asyncio
async def test_concurrent_same_key_and_concurrent_clarification_submission(tmp_path: Path) -> None:
    h = _build_harness(tmp_path)
    h.seed_recording_with_attempt(recording_id="rec_1", attempt_id="rta_1")

    gate = asyncio.Event()
    started = asyncio.Event()

    async def _clarify_flow(ctx: CreateListContext) -> CreateListProposalBatch:
        if not ctx.clarification_history:
            started.set()
            await gate.wait()
            return CreateListProposalBatch(
                clarifications=(
                    ClarificationQuestion(
                        question_id="q_1",
                        reason=ClarificationReason.AMBIGUOUS_UNIT_OR_QUANTITY,
                        prompt="Pack size?",
                        options=(ClarificationOption(option_id="o_1", label="1 kg"),),
                    ),
                ),
            )
        await gate.wait()
        return CreateListProposalBatch(
            suggested_title="Clarified List",
            operations=(make_add_item_op(name="Sugar", quantity="1", unit="kg"),),
        )

    svc = h.make_processing_service(processor=_CallbackCreateListProcessor(_clarify_flow))

    t1 = asyncio.create_task(
        svc.execute_from_recording(
            user=h.user,
            workspace_id=h.workspace_id,
            recording_id="rec_1",
            use_case_id=UseCaseId.CREATE_LIST,
            idempotency_key="idem_conc",
        )
    )
    await started.wait()

    # Second concurrent request while first is RUNNING gets ProcessingInProgressError
    with pytest.raises(ProcessingInProgressError):
        await svc.execute_from_recording(
            user=h.user,
            workspace_id=h.workspace_id,
            recording_id="rec_1",
            use_case_id=UseCaseId.CREATE_LIST,
            idempotency_key="idem_conc",
        )

    gate.set()
    paused_run = await t1
    assert paused_run.status == ProcessingRunStatus.AWAITING_CLARIFICATION

    # Concurrent clarification submissions: one wins, one gets ProcessingStateConflictError
    gate.clear()
    ans = (ClarificationAnswer(question_id="q_1", selected_option_id="o_1"),)
    c1 = asyncio.create_task(
        svc.submit_clarification(user=h.user, run_id=paused_run.id, answers=ans)
    )
    await asyncio.sleep(0.05)
    with pytest.raises(ProcessingStateConflictError):
        await svc.submit_clarification(user=h.user, run_id=paused_run.id, answers=ans)

    gate.set()
    applied_run = await c1
    assert applied_run.status == ProcessingRunStatus.APPLIED
    assert applied_run.clarification_round == 1


@pytest.mark.asyncio
async def test_clarification_stale_revision_crash_recovery_retry_and_7day_expiry(
    tmp_path: Path,
) -> None:
    h = _build_harness(tmp_path)
    h.seed_recording_with_attempt(recording_id="rec_1", attempt_id="rta_1")

    existing = h.list_service.create_list(
        workspace_id=h.workspace_id,
        user_id=h.user.id,
        title="Pantry",
        initial_operations=(make_add_item_op(name="Basmati Rice", quantity="1", unit="kg"),),
    )

    async def _ambiguous_update(ctx: CreateListContext) -> CreateListProposalBatch:
        if not ctx.clarification_history:
            return CreateListProposalBatch(
                clarifications=(
                    ClarificationQuestion(
                        question_id="q_1",
                        reason=ClarificationReason.DUPLICATE_CANDIDATE,
                        prompt="Update existing item?",
                        options=(
                            ClarificationOption(
                                option_id="o_yes",
                                label="Yes",
                                target_item_id=existing.categories[0].items[0].id,
                            ),
                        ),
                    ),
                ),
            )
        # On retry after list changed to v2, re-evaluate against refreshed snapshot
        if ctx.existing_list is not None and ctx.existing_list.current_revision > 1:
            return CreateListProposalBatch(
                operations=(
                    UpdateItemOp(
                        item_id=ctx.existing_list.categories[0].items[0].id,
                        quantity=Decimal("3"),
                    ),
                ),
                summary="Updated on v2 after retry",
            )
        return CreateListProposalBatch(operations=())

    svc = h.make_processing_service(processor=_CallbackCreateListProcessor(_ambiguous_update))

    run = await svc.execute_from_recording(
        user=h.user,
        workspace_id=h.workspace_id,
        recording_id="rec_1",
        target_list_id=existing.id,
        use_case_id=UseCaseId.CREATE_LIST,
        idempotency_key="idem_stale",
    )
    assert run.status == ProcessingRunStatus.AWAITING_CLARIFICATION
    assert run.base_revision == 1

    # External edit bumps list revision 1 -> 2
    h.list_service.apply_operations(
        list_id=existing.id,
        user_id=h.user.id,
        expected_revision=1,
        operations=(make_add_item_op(name="Salt"),),
        actor_type=ListActorType.USER,
    )

    # Submitting clarification tied to v1 detects stale list revision and marks run STALE
    with pytest.raises(ProcessingStaleRevisionError):
        await svc.submit_clarification(
            user=h.user,
            run_id=run.id,
            answers=(ClarificationAnswer(question_id="q_1", selected_option_id="o_yes"),),
        )
    stale_run = h.proc_repo.get_run_for_user(
        run_id=run.id, user_id=h.user.id, now_iso=datetime.now(UTC).isoformat()
    )
    assert stale_run is not None and stale_run.status == ProcessingRunStatus.STALE

    # Crash after clarification claim -> retry_of_run_id preserves clarification_history
    run_crash = await svc.execute_from_recording(
        user=h.user,
        workspace_id=h.workspace_id,
        recording_id="rec_1",
        target_list_id=existing.id,
        use_case_id=UseCaseId.CREATE_LIST,
        idempotency_key="idem_crash_retry",
    )
    h.proc_repo.claim_clarification_round(
        run_id=run_crash.id,
        user_id=h.user.id,
        answers=(ClarificationAnswer(question_id="q_1", selected_option_id="o_yes"),),
        worker_instance_id="wrk_crashed",
        updated_at=datetime.now(UTC).isoformat(),
        max_rounds=5,
    )
    await h.make_processing_service(worker_instance_id="wrk_recover").reconcile_startup_state()
    recovered = svc.get_processing_run(run_id=run_crash.id, user_id=h.user.id)
    assert recovered.status == ProcessingRunStatus.FAILED
    assert recovered.error_code == "PROCESSING_INTERRUPTED"
    assert len(recovered.clarification_history) == 1

    retried = await svc.execute_from_recording(
        user=h.user,
        workspace_id=h.workspace_id,
        recording_id="rec_1",
        target_list_id=existing.id,
        use_case_id=UseCaseId.CREATE_LIST,
        idempotency_key="idem_retry_after_crash",
        retry_of_run_id=recovered.id,
    )
    assert retried.status == ProcessingRunStatus.APPLIED
    assert len(retried.clarification_history) == 1
    assert retried.applied_revision == 3

    # 7-day clarification expiry enforcement
    run_exp = await svc.execute_from_recording(
        user=h.user,
        workspace_id=h.workspace_id,
        recording_id="rec_1",
        target_list_id=existing.id,
        use_case_id=UseCaseId.CREATE_LIST,
        idempotency_key="idem_expire",
    )
    past = (datetime.now(UTC) - timedelta(days=8)).isoformat()
    with sqlite3.connect(str(h.db_path)) as conn:
        conn.execute(
            "UPDATE processing_runs SET clarification_expires_at = ? WHERE id = ?",
            (past, run_exp.id),
        )
    with pytest.raises(ProcessingClarificationExpiredError):
        await svc.submit_clarification(
            user=h.user,
            run_id=run_exp.id,
            answers=(ClarificationAnswer(question_id="q_1", selected_option_id="o_yes"),),
        )
    expired_view = svc.get_processing_run(run_id=run_exp.id, user_id=h.user.id)
    assert expired_view.status == ProcessingRunStatus.EXPIRED


@pytest.mark.asyncio
async def test_recording_list_workspace_and_user_deletion_preserve_or_cascade_cleanly(
    tmp_path: Path,
) -> None:
    h = _build_harness(tmp_path)
    h.seed_recording_with_attempt(
        recording_id="rec_1", attempt_id="rta_1", transcript="1 kg apples"
    )
    h.seed_recording_with_attempt(recording_id="rec_2", attempt_id="rta_2", transcript="2 kg pears")

    async def _proc_fn(ctx: CreateListContext) -> CreateListProposalBatch:
        if ctx.existing_list is not None:
            return CreateListProposalBatch(
                clarifications=(
                    ClarificationQuestion(
                        question_id="q_del",
                        reason=ClarificationReason.AMBIGUOUS_CATEGORY,
                        prompt="Category?",
                        options=(ClarificationOption(option_id="o_gen", label="General"),),
                    ),
                ),
            )
        return CreateListProposalBatch(
            suggested_title="Fruits",
            operations=(make_add_item_op(name="Apples", quantity="1", unit="kg"),),
        )

    svc = h.make_processing_service(processor=_CallbackCreateListProcessor(_proc_fn))
    applied_run = await svc.execute_from_recording(
        user=h.user,
        workspace_id=h.workspace_id,
        recording_id="rec_1",
        use_case_id=UseCaseId.CREATE_LIST,
        idempotency_key="idem_del_rec",
    )
    assert applied_run.applied_list_id is not None
    list_id = applied_run.applied_list_id

    pending_run = await svc.execute_from_recording(
        user=h.user,
        workspace_id=h.workspace_id,
        recording_id="rec_2",
        target_list_id=list_id,
        use_case_id=UseCaseId.CREATE_LIST,
        idempotency_key="idem_pending_list_del",
    )
    assert pending_run.status == ProcessingRunStatus.AWAITING_CLARIFICATION

    # 1. Delete rec_1 AFTER APPLIED -> live FKs become NULL, pinned source provenance survives
    await h.rec_service.delete_recording(recording_id="rec_1", user_id=h.user.id)
    after_rec_del = svc.get_processing_run(run_id=applied_run.id, user_id=h.user.id)
    assert after_rec_del.status == ProcessingRunStatus.APPLIED
    assert after_rec_del.recording_id is None
    assert after_rec_del.transcription_attempt_id is None
    assert after_rec_del.pinned_recording_id == "rec_1"
    assert after_rec_del.pinned_transcription_attempt_id == "rta_1"
    assert after_rec_del.pinned_transcript == "1 kg apples"
    assert after_rec_del.recording_deleted_at is not None

    # 2. Delete list -> active AWAITING_CLARIFICATION becomes STALE, APPLIED remains APPLIED
    h.list_service.delete_list(list_id=list_id, user_id=h.user.id)
    completed_after_list_del = svc.get_processing_run(run_id=applied_run.id, user_id=h.user.id)
    active_after_list_del = svc.get_processing_run(run_id=pending_run.id, user_id=h.user.id)
    assert completed_after_list_del.status == ProcessingRunStatus.APPLIED
    assert completed_after_list_del.applied_list_id is None
    assert completed_after_list_del.pinned_applied_list_id == list_id
    assert completed_after_list_del.list_deleted_at is not None
    assert active_after_list_del.status == ProcessingRunStatus.STALE
    assert active_after_list_del.error_code == "LIST_DELETED"

    # 3. Recording deleted WHILE RUNNING cancels active execution cleanly with zero list created
    h.seed_recording_with_attempt(recording_id="rec_3", attempt_id="rta_3", transcript="3 kg dal")
    entered = asyncio.Event()
    release = asyncio.Event()

    async def _slow_rec_del(ctx: CreateListContext) -> CreateListProposalBatch:
        _ = ctx
        entered.set()
        await release.wait()
        return CreateListProposalBatch(
            suggested_title="Orphan Check",
            operations=(make_add_item_op(name="Dal", quantity="3", unit="kg"),),
        )

    svc_slow = h.make_processing_service(processor=_CallbackCreateListProcessor(_slow_rec_del))
    t_del = asyncio.create_task(
        svc_slow.execute_from_recording(
            user=h.user,
            workspace_id=h.workspace_id,
            recording_id="rec_3",
            use_case_id=UseCaseId.CREATE_LIST,
            idempotency_key="idem_del_inflight",
        )
    )
    await entered.wait()
    await h.rec_service.delete_recording(recording_id="rec_3", user_id=h.user.id)
    release.set()
    with pytest.raises(ProcessingLeaseLostError):
        await t_del
    cancelled_view = svc_slow.get_processing_run(
        run_id=svc_slow.list_processing_runs(
            workspace_id=h.workspace_id, user_id=h.user.id, recording_id="rec_3"
        )[0].id,
        user_id=h.user.id,
    )
    assert cancelled_view.status == ProcessingRunStatus.CANCELLED
    assert cancelled_view.error_code == "RECORDING_DELETED"
    assert cancelled_view.recording_id is None
    assert h.list_service.list_for_workspace(workspace_id=h.workspace_id, user_id=h.user.id) == []

    # 4. Workspace & User deletion cascades cleanly with zero FK blocks or orphan processing_runs
    await h.rec_service.delete_workspace_recordings(workspace_id=h.workspace_id, user_id=h.user.id)
    await h.rec_service.delete_user_recordings(user_id=h.user.id)
    with sqlite3.connect(str(h.db_path)) as conn:
        assert conn.execute("SELECT COUNT(*) FROM processing_runs").fetchone() == (0,)
        assert conn.execute("SELECT COUNT(*) FROM user_workspaces").fetchone() == (0,)
        assert conn.execute("SELECT COUNT(*) FROM users").fetchone() == (0,)
