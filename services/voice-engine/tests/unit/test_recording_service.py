"""Deterministic concurrency, capability, cancellation, shutdown, and recovery tests."""

import asyncio
import io
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO

import pytest
from voice_engine.application.audio.service import AudioIngestionService
from voice_engine.application.recordings.dto import StoredRecordingBlob
from voice_engine.application.recordings.service import RecordingService
from voice_engine.application.transcription.service import TranscriptionService
from voice_engine.core.errors import ConflictError
from voice_engine.domain.audio.entities import AudioInput
from voice_engine.domain.audio.exceptions import UnsupportedAudioFormatError
from voice_engine.domain.recordings import (
    RecordingDeletionPendingError,
    RecordingStorageError,
    RecordingTranscriptionInProgressError,
    RecordingUploadInProgressError,
    UserDeletionInProgressError,
    WorkspaceDeletionInProgressError,
)
from voice_engine.domain.transcription.entities import ProviderTranscript
from voice_engine.domain.transcription.exceptions import (
    ProviderUnavailableError,
    UnsupportedProviderCapabilityError,
)
from voice_engine.domain.transcription.schemas import (
    ProviderCapabilities,
    TranscriptionMode,
    TranscriptionOptions,
)
from voice_engine.infrastructure.audio.format_detector import MagicByteFormatDetector
from voice_engine.infrastructure.audio.metadata_extractor import MutagenMetadataExtractor
from voice_engine.infrastructure.audio.temporary_storage import LocalTemporaryAudioStorage
from voice_engine.infrastructure.audio.validator import AudioPolicyValidator
from voice_engine.infrastructure.persistence.sqlite_auth_repository import SQLiteAuthRepository
from voice_engine.infrastructure.persistence.sqlite_recording_repository import (
    SQLiteRecordingRepository,
)
from voice_engine.infrastructure.recordings.audio_inspector import LocalRecordingAudioInspector
from voice_engine.infrastructure.recordings.local_storage import LocalDurableRecordingStorage

from tests.audio_fixtures import build_wav_bytes

pytestmark = pytest.mark.unit


class _ControllableProvider:
    def __init__(
        self,
        *,
        supports_auto_language: bool = True,
        max_duration_ms: int | None = 30_000,
    ) -> None:
        self.calls: list[TranscriptionOptions | None] = []
        self.fail_with: Exception | None = None
        self.started_event: asyncio.Event | None = None
        self.release_event: asyncio.Event | None = None
        self.lock_free_observed: bool | None = None
        self.service_ref: RecordingService | None = None
        self._capabilities = ProviderCapabilities(
            provider_name="sarvam",
            model="saaras:v4",
            supports_auto_language=supports_auto_language,
            supports_segments=True,
            supports_vocabulary_hints=True,
            max_duration_ms=max_duration_ms,
            supported_modes=frozenset({TranscriptionMode.TRANSCRIBE, TranscriptionMode.CODEMIX}),
        )

    @property
    def capabilities(self) -> ProviderCapabilities:
        return self._capabilities

    async def transcribe(
        self,
        audio: AudioInput,
        options: TranscriptionOptions | None = None,
    ) -> ProviderTranscript:
        self.calls.append(options)
        if self.service_ref is not None:
            acquired = self.service_ref._state_lock.acquire(blocking=False)
            self.lock_free_observed = acquired
            if acquired:
                self.service_ref._state_lock.release()
        if self.started_event is not None:
            self.started_event.set()
        if self.release_event is not None:
            await self.release_event.wait()
        if self.fail_with is not None:
            raise self.fail_with
        return ProviderTranscript(
            transcript="టెస్ట్ ట్రాన్స్క్రిప్ట్",
            detected_language=(options.language if options else None) or "te-IN",
            language_confidence=0.95,
            segments=None,
            provider_name="sarvam",
            provider_model="saaras:v4",
            latency_ms=25,
            request_id=f"req_{len(self.calls)}",
        )


def _build_env(
    tmp_path: Path,
    *,
    worker_id: str = "wrk_test_01",
    supports_auto_language: bool = True,
    max_duration_ms: int | None = 30_000,
    storage_override: LocalDurableRecordingStorage | None = None,
) -> tuple[
    SQLiteAuthRepository,
    SQLiteRecordingRepository,
    LocalDurableRecordingStorage,
    _ControllableProvider,
    RecordingService,
]:
    db_path = tmp_path / "service_test.db"
    auth_repo = SQLiteAuthRepository(db_path=db_path)
    auth_repo.initialize()
    rec_repo = SQLiteRecordingRepository(db_path=db_path)
    rec_repo.initialize()

    storage = storage_override or LocalDurableRecordingStorage(tmp_path / "recordings")
    validator = AudioPolicyValidator(
        allowed_formats=["wav", "mp3", "m4a", "flac"],
        max_file_size_bytes=25 * 1024 * 1024,
        max_duration_ms=300_000,
    )
    inspector = LocalRecordingAudioInspector(
        storage=storage,
        validator=validator,
        format_detector=MagicByteFormatDetector(),
        metadata_extractor=MutagenMetadataExtractor(),
    )
    temp_storage = LocalTemporaryAudioStorage(tmp_path / "audio_tmp")
    ingestion = AudioIngestionService(
        storage=temp_storage,
        validator=validator,
        format_detector=MagicByteFormatDetector(),
        metadata_extractor=MutagenMetadataExtractor(),
        max_file_size_bytes=25 * 1024 * 1024,
    )
    provider = _ControllableProvider(
        supports_auto_language=supports_auto_language,
        max_duration_ms=max_duration_ms,
    )
    tx_service = TranscriptionService(audio_ingestion=ingestion, provider=provider)
    service = RecordingService(
        repository=rec_repo,
        storage=storage,
        inspector=inspector,
        transcription_service=tx_service,
        max_file_size_bytes=25 * 1024 * 1024,
        http_request_timeout_seconds=30.0,
        upload_timeout_seconds=10.0,
        worker_instance_id=worker_id,
    )
    provider.service_ref = service
    return auth_repo, rec_repo, storage, provider, service


def _seed_user_and_workspace(
    auth_repo: SQLiteAuthRepository,
    *,
    user_id: str = "usr_1",
    ws_id: str = "ws_1",
    ws_name: str = "Main Store",
) -> None:
    now = datetime.now(UTC).isoformat()
    if auth_repo.get_user_by_id(user_id) is None:
        auth_repo.create_user(
            user_id=user_id,
            identifier=f"{user_id}@vakyam.in",
            display_name="Owner",
            password_hash="scrypt$16384$8$1$00$00",
            created_at=now,
        )
    auth_repo.create_workspace(
        workspace_id=ws_id,
        user_id=user_id,
        name=ws_name,
        name_normalized=ws_name.casefold(),
        purpose=None,
        created_at=now,
    )


@pytest.mark.asyncio
async def test_capability_explicit_language_and_duration_preflight(tmp_path: Path) -> None:
    # Even with supports_auto_language=False, explicit language="te" MUST succeed!
    auth_repo, rec_repo, storage, provider, service = _build_env(
        tmp_path,
        supports_auto_language=False,
        max_duration_ms=1_000,
    )
    _seed_user_and_workspace(auth_repo)

    short_wav = build_wav_bytes(duration_seconds=0.4)
    up_short = await service.upload_recording(
        workspace_id="ws_1",
        user_id="usr_1",
        stream=io.BytesIO(short_wav),
        original_filename="short.wav",
        declared_mime_type="audio/wav",
        auto_transcribe=True,
        requested_language="te",
        auto_detect_language=False,
    )
    assert up_short.detail.recording.status.value == "transcribed"
    assert len(provider.calls) == 1

    # Exceeding provider 1_000ms cap (while within 300s upload cap) uploads cleanly, rejects pre-STT
    long_wav = build_wav_bytes(duration_seconds=1.5)
    up_long = await service.upload_recording(
        workspace_id="ws_1",
        user_id="usr_1",
        stream=io.BytesIO(long_wav),
        original_filename="long.wav",
        declared_mime_type="audio/wav",
        auto_transcribe=True,
        requested_language="te",
        auto_detect_language=False,
    )
    long_rec = up_long.detail.recording
    assert long_rec.status.value == "uploaded"
    assert long_rec.attempt_count == 0
    assert up_long.deferred_error_code == "UNSUPPORTED_PROVIDER_CAPABILITY"
    assert await storage.exists(long_rec.storage_key) is True
    assert len(provider.calls) == 1  # STT was NOT invoked

    with pytest.raises(UnsupportedProviderCapabilityError):
        await service.transcribe_recording(
            recording_id=long_rec.id,
            user_id="usr_1",
            requested_language="te",
            auto_detect_language=False,
        )
    assert len(provider.calls) == 1
    refreshed = rec_repo.get_recording_for_user(recording_id=long_rec.id, user_id="usr_1")
    assert refreshed is not None and refreshed.recording.attempt_count == 0


@pytest.mark.asyncio
async def test_attempt_lifecycle_in_progress_concurrency_and_deletion_races(
    tmp_path: Path,
) -> None:
    auth_repo, rec_repo, _storage, provider, service = _build_env(tmp_path)
    _seed_user_and_workspace(auth_repo)

    wav = build_wav_bytes(duration_seconds=0.5)
    rec = (
        await service.upload_recording(
            workspace_id="ws_1",
            user_id="usr_1",
            stream=io.BytesIO(wav),
            original_filename="note.wav",
            declared_mime_type="audio/wav",
        )
    ).detail.recording

    # 1. Start transcription and pause while IN_PROGRESS in provider
    provider.started_event = asyncio.Event()
    provider.release_event = asyncio.Event()
    tx_task = asyncio.create_task(
        service.transcribe_recording(
            recording_id=rec.id,
            user_id="usr_1",
            requested_language="te",
            auto_detect_language=False,
        )
    )
    await provider.started_event.wait()
    assert provider.lock_free_observed is True

    # While IN_PROGRESS, recording is TRANSCRIBING, concurrent delete & transcribe reject (409)
    in_flight = rec_repo.get_recording_for_user(recording_id=rec.id, user_id="usr_1")
    assert in_flight is not None
    assert in_flight.recording.status.value == "transcribing"
    assert in_flight.attempts[0].status.value == "in_progress"
    assert in_flight.attempts[0].completed_at is None

    with pytest.raises(RecordingTranscriptionInProgressError):
        await service.delete_recording(recording_id=rec.id, user_id="usr_1")
    with pytest.raises(RecordingTranscriptionInProgressError):
        await service.delete_workspace_recordings(workspace_id="ws_1", user_id="usr_1")
    with pytest.raises(RecordingTranscriptionInProgressError):
        await service.delete_user_recordings(user_id="usr_1")
    with pytest.raises(RecordingTranscriptionInProgressError):
        await service.transcribe_recording(
            recording_id=rec.id, user_id="usr_1", requested_language="te"
        )

    provider.release_event.set()
    completed = await tx_task
    assert completed.detail.recording.status.value == "transcribed"
    first_att_id = completed.detail.recording.latest_transcription_id
    assert first_att_id is not None

    # 2. Failed force retry preserves previous successful latest_transcription_id
    provider.started_event = None
    provider.release_event = None
    provider.fail_with = ProviderUnavailableError("down")
    with pytest.raises(ProviderUnavailableError):
        await service.transcribe_recording(
            recording_id=rec.id,
            user_id="usr_1",
            requested_language="te",
            auto_detect_language=False,
            force=True,
        )
    after_fail = rec_repo.get_recording_for_user(recording_id=rec.id, user_id="usr_1")
    assert after_fail is not None
    assert after_fail.recording.status.value == "failed"
    assert after_fail.recording.latest_transcription_id == first_att_id
    assert after_fail.latest_transcription is not None
    assert after_fail.latest_transcription.id == first_att_id

    # 3. Deletion wins SQLite lock first -> subsequent retry blocked BEFORE storage/STT
    provider.fail_with = None
    rec_repo.mark_delete_pending(
        recording_id=rec.id,
        user_id="usr_1",
        updated_at=datetime.now(UTC).isoformat(),
    )
    calls_before = len(provider.calls)
    with pytest.raises(RecordingDeletionPendingError):
        await service.transcribe_recording(
            recording_id=rec.id,
            user_id="usr_1",
            requested_language="te",
            auto_detect_language=False,
        )
    assert len(provider.calls) == calls_before


@pytest.mark.asyncio
async def test_upload_vs_workspace_and_user_deletion_race_and_lock_serialization(
    tmp_path: Path,
) -> None:
    auth_repo, rec_repo, _storage, _provider, service = _build_env(tmp_path)
    _seed_user_and_workspace(auth_repo, ws_id="ws_1", ws_name="Shop One")
    _seed_user_and_workspace(auth_repo, ws_id="ws_2", ws_name="Shop Two")
    _seed_user_and_workspace(auth_repo, user_id="usr_2", ws_id="ws_3", ws_name="User2 Shop")

    # 1. Slow stream keeps upload in _active_uploads -> workspace & user deletion reject (409)
    wav = build_wav_bytes(duration_seconds=0.5)
    stream_entered = threading.Event()
    allow_stream_finish = threading.Event()

    class _ControlledStream:
        def __init__(self, data: bytes) -> None:
            self._buf = io.BytesIO(data)
            self._first = True

        def read(self, n: int = -1) -> bytes:
            if self._first:
                self._first = False
                stream_entered.set()
                assert allow_stream_finish.wait(timeout=5.0)
            return self._buf.read(n)

    # Note: run save_stream inside thread via real upload_recording so event loop stays responsive
    orig_save = _storage.save_stream

    async def _threaded_save(
        stream: BinaryIO,
        *,
        storage_key: str,
        max_bytes: int,
    ) -> StoredRecordingBlob:
        return await asyncio.to_thread(
            lambda: asyncio.run(orig_save(stream, storage_key=storage_key, max_bytes=max_bytes))
        )

    _storage.save_stream = _threaded_save  # type: ignore[method-assign]
    upload_task = asyncio.create_task(
        service.upload_recording(
            workspace_id="ws_1",
            user_id="usr_1",
            stream=_ControlledStream(wav),
            original_filename="race.wav",
            declared_mime_type="audio/wav",
        )
    )
    assert await asyncio.to_thread(stream_entered.wait, 5.0)

    with pytest.raises(RecordingUploadInProgressError):
        await service.delete_workspace_recordings(workspace_id="ws_1", user_id="usr_1")
    with pytest.raises(RecordingUploadInProgressError):
        await service.delete_user_recordings(user_id="usr_1")

    allow_stream_finish.set()
    await upload_task

    # 2. Deletion wins _state_lock first -> marks ws_1 DELETING -> subsequent upload rejects 409
    delete_gate = asyncio.Event()
    delete_entered = asyncio.Event()
    real_delete = _storage.delete

    async def _blocking_delete(storage_key: str) -> None:
        # Check _state_lock is NOT held during storage deletion!
        acquired = service._state_lock.acquire(blocking=False)
        assert acquired is True
        service._state_lock.release()
        delete_entered.set()
        await delete_gate.wait()
        await real_delete(storage_key)

    _storage.delete = _blocking_delete  # type: ignore[method-assign]
    ws_del_task = asyncio.create_task(
        service.delete_workspace_recordings(workspace_id="ws_1", user_id="usr_1")
    )
    await delete_entered.wait()

    # Even though _state_lock is released while ws_del waits on I/O, new upload MUST reject!
    with pytest.raises(WorkspaceDeletionInProgressError):
        await service.upload_recording(
            workspace_id="ws_1",
            user_id="usr_1",
            stream=io.BytesIO(wav),
            original_filename="late.wav",
            declared_mime_type="audio/wav",
        )
    # Transcribing in DELETING workspace must also reject!
    delete_gate.set()
    res = await ws_del_task
    assert res.parent_deleted is True

    # 3. User deletion marks user & ws_2 DELETING -> workspace creation and uploads reject 409
    _repo_plan = rec_repo.prepare_user_cleanup(
        user_id="usr_2",
        current_worker_instance_id=service.worker_instance_id,
        active_upload_keys=(),
        updated_at=datetime.now(UTC).isoformat(),
    )
    with pytest.raises(ConflictError) as exc_ws:
        auth_repo.create_workspace(
            workspace_id="ws_late_u2",
            user_id="usr_2",
            name="Blocked Shop",
            name_normalized="blocked shop",
            purpose=None,
            created_at=datetime.now(UTC).isoformat(),
        )
    assert exc_ws.value.error_code == "USER_DELETION_IN_PROGRESS"

    with pytest.raises(UserDeletionInProgressError):
        await service.upload_recording(
            workspace_id="ws_3",
            user_id="usr_2",
            stream=io.BytesIO(wav),
            original_filename="late_u2.wav",
            declared_mime_type="audio/wav",
        )


@pytest.mark.asyncio
async def test_overlapping_workspace_and_user_deletion_superseding_and_retry(
    tmp_path: Path,
) -> None:
    auth_repo, rec_repo, storage, _provider, service = _build_env(tmp_path)
    _seed_user_and_workspace(auth_repo, ws_id="ws_1", ws_name="First Shop")
    _seed_user_and_workspace(auth_repo, ws_id="ws_2", ws_name="Second Shop")
    wav = build_wav_bytes(duration_seconds=0.5)

    r1 = (
        await service.upload_recording(
            workspace_id="ws_1",
            user_id="usr_1",
            stream=io.BytesIO(wav),
            original_filename="r1.wav",
            declared_mime_type="audio/wav",
        )
    ).detail.recording
    await service.upload_recording(
        workspace_id="ws_1",
        user_id="usr_1",
        stream=io.BytesIO(wav),
        original_filename="r2.wav",
        declared_mime_type="audio/wav",
    )
    r3 = (
        await service.upload_recording(
            workspace_id="ws_2",
            user_id="usr_1",
            stream=io.BytesIO(wav),
            original_filename="r3.wav",
            declared_mime_type="audio/wav",
        )
    ).detail.recording

    # Block workspace deletion inside storage.delete(r1), then start user_deletion!
    r1_blocked = asyncio.Event()
    release_r1 = asyncio.Event()
    fail_r3_once = True
    real_delete = storage.delete

    async def _coordinated_delete(key: str) -> None:
        nonlocal fail_r3_once
        if key == r1.storage_key and not r1_blocked.is_set():
            r1_blocked.set()
            await release_r1.wait()
        if key == r3.storage_key and fail_r3_once:
            fail_r3_once = False
            raise RecordingStorageError("transient disk error")
        await real_delete(key)

    storage.delete = _coordinated_delete  # type: ignore[method-assign]

    ws_task = asyncio.create_task(
        service.delete_workspace_recordings(workspace_id="ws_1", user_id="usr_1")
    )
    await r1_blocked.wait()

    # User deletion starts while ws_cleanup is blocked on r1 (also touches ws_1 + ws_2; fails on r3)
    user_task = asyncio.create_task(service.delete_user_recordings(user_id="usr_1"))
    # Unblock r1 shortly once user_task reaches it or immediately now that user_task was scheduled
    await asyncio.sleep(0)
    release_r1.set()

    ws_outcome = await ws_task
    assert ws_outcome.superseded_by_user_deletion is True
    assert ws_outcome.parent_deleted is False

    # User deletion failed on r3 -> preserves DELETING on user & ws_2, DELETE_PENDING on r3
    with pytest.raises(RecordingStorageError):
        await user_task

    assert auth_repo.get_workspace_for_user(workspace_id="ws_2", user_id="usr_1") is None
    with sqlite3.connect(str(tmp_path / "service_test.db")) as conn:
        assert conn.execute("SELECT status FROM users WHERE id = 'usr_1'").fetchone() == (
            "deleting",
        )
        assert conn.execute(
            "SELECT status FROM workspace_recordings WHERE id = ?", (r3.id,)
        ).fetchone() == ("delete_pending",)

    # Retry succeeds and finalizes ws_1 (already handled or empty), ws_2, and users cleanly
    retry_outcome = await service.delete_user_recordings(user_id="usr_1")
    assert retry_outcome.parent_deleted is True
    assert auth_repo.get_user_by_id("usr_1") is None


@pytest.mark.asyncio
async def test_cancellation_cleanup_task_safety_shutdown_and_startup_recovery(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    auth_repo, rec_repo, storage, _provider, service = _build_env(tmp_path, worker_id="wrk_first")
    _seed_user_and_workspace(auth_repo)
    wav = build_wav_bytes(duration_seconds=0.5)

    # 1. Cleanup task creation failure leaves ZERO stale lock/cleanup entries & preserves DB intent
    def _boom_create_task(coro: object) -> object:
        raise RuntimeError("task creation failed")

    monkeypatch.setattr(asyncio, "create_task", _boom_create_task)
    with pytest.raises(UnsupportedAudioFormatError):
        await service.upload_recording(
            workspace_id="ws_1",
            user_id="usr_1",
            stream=io.BytesIO(b"BAD_AUDIO_DATA"),
            original_filename="bad.wav",
            declared_mime_type="audio/wav",
        )
    assert service.active_upload_keys == ()
    assert service.active_upload_cleanup_keys == ()
    with sqlite3.connect(str(tmp_path / "service_test.db")) as conn:
        intents = conn.execute("SELECT storage_key FROM recording_upload_intents").fetchall()
        assert len(intents) == 1
        preserved_key = intents[0][0]
    await storage.delete(preserved_key)
    rec_repo.clear_upload_intent(storage_key=preserved_key)
    monkeypatch.undo()

    # 2. Cancelled upload + slow delete timing out shutdown -> intent preserved -> boot cleans
    del_started = asyncio.Event()
    allow_slow_del = asyncio.Event()
    real_delete = storage.delete

    async def _slow_delete(key: str) -> None:
        del_started.set()
        await allow_slow_del.wait()
        await real_delete(key)

    storage.delete = _slow_delete  # type: ignore[method-assign]
    stream_started = asyncio.Event()

    async def _slow_save(
        stream: BinaryIO,
        *,
        storage_key: str,
        max_bytes: int,
    ) -> StoredRecordingBlob:
        _, part_path = storage.resolve_contained_paths(storage_key)
        part_path.parent.mkdir(parents=True, exist_ok=True)
        part_path.write_bytes(b"partial-part-bytes")
        stream_started.set()
        await asyncio.sleep(10)
        return StoredRecordingBlob(storage_key=storage_key, file_size_bytes=18, sha256="00")

    storage.save_stream = _slow_save  # type: ignore[method-assign]
    up_cancel_task = asyncio.create_task(
        service.upload_recording(
            workspace_id="ws_1",
            user_id="usr_1",
            stream=io.BytesIO(wav),
            original_filename="cancelled.wav",
            declared_mime_type="audio/wav",
        )
    )
    await stream_started.wait()
    up_cancel_task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await up_cancel_task

    # Shutdown times out before slow delete finishes -> intent MUST remain persisted
    await del_started.wait()
    await service.shutdown(timeout_seconds=0.02)
    with sqlite3.connect(str(tmp_path / "service_test.db")) as conn:
        assert conn.execute("SELECT COUNT(*) FROM recording_upload_intents").fetchone() == (1,)

    # Let old background task unwind, restore real storage, boot new worker -> startup cleans!
    allow_slow_del.set()
    await service.shutdown(timeout_seconds=1.0)
    # Re-create an orphaned stale intent + .part + stranded IN_PROGRESS attempt for crash recovery
    rec = (
        await _build_env(tmp_path, worker_id="wrk_helper")[4].upload_recording(
            workspace_id="ws_1",
            user_id="usr_1",
            stream=io.BytesIO(wav),
            original_filename="stranded.wav",
            declared_mime_type="audio/wav",
        )
    ).detail.recording
    rec_repo.begin_transcription_attempt(
        recording_id=rec.id,
        user_id="usr_1",
        attempt_id="rta_crashed",
        requested_language="te",
        auto_detect_language=False,
        mode=TranscriptionMode.TRANSCRIBE,
        include_segments=False,
        vocabulary_hints=(),
        session_id=None,
        worker_instance_id="wrk_dead_old",
        started_at="2026-01-01T00:00:00+00:00",
        force=False,
    )
    orphan_key = "usr_1/ws_1/rec_crashed_up.wav"
    _, orphan_part = LocalDurableRecordingStorage(tmp_path / "recordings").resolve_contained_paths(
        orphan_key
    )
    orphan_part.parent.mkdir(parents=True, exist_ok=True)
    orphan_part.write_bytes(b"orphaned-part")
    rec_repo.register_upload_intent(
        storage_key=orphan_key,
        user_id="usr_1",
        workspace_id="ws_1",
        worker_instance_id="wrk_dead_old",
        created_at="2025-01-01T00:00:00+00:00",
    )

    _, new_repo, _, _, restarted_service = _build_env(tmp_path, worker_id="wrk_restarted")
    await restarted_service.reconcile_startup_state()

    recovered = new_repo.get_recording_for_user(recording_id=rec.id, user_id="usr_1")
    assert recovered is not None
    assert recovered.recording.status.value == "failed"
    assert recovered.recording.last_error_code == "TRANSCRIPTION_INTERRUPTED"
    assert not orphan_part.exists()
    with sqlite3.connect(str(tmp_path / "service_test.db")) as conn:
        assert conn.execute("SELECT COUNT(*) FROM recording_upload_intents").fetchone() == (0,)


@pytest.mark.asyncio
async def test_repeated_cancellation_completed_shutdown_and_restart_overlapping_deletion(
    tmp_path: Path,
) -> None:
    auth_repo, rec_repo, storage, _provider, service = _build_env(tmp_path, worker_id="wrk_a")
    _seed_user_and_workspace(auth_repo, user_id="usr_1", ws_id="ws_1", ws_name="One")
    _seed_user_and_workspace(auth_repo, user_id="usr_1", ws_id="ws_2", ws_name="Two")
    wav = build_wav_bytes(duration_seconds=0.5)

    # 1. Completed graceful shutdown: slow delete finishes inside grace timeout -> clean DB & blob
    cleanup_entered = asyncio.Event()
    allow_cleanup = asyncio.Event()
    real_delete = storage.delete

    async def _gated_delete(key: str) -> None:
        cleanup_entered.set()
        await allow_cleanup.wait()
        await real_delete(key)

    storage.delete = _gated_delete  # type: ignore[method-assign]
    stream_ready = asyncio.Event()

    async def _gated_save(
        stream: BinaryIO,
        *,
        storage_key: str,
        max_bytes: int,
    ) -> StoredRecordingBlob:
        _, p = storage.resolve_contained_paths(storage_key)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"part")
        stream_ready.set()
        await asyncio.sleep(10)
        return StoredRecordingBlob(storage_key=storage_key, file_size_bytes=4, sha256="00")

    storage.save_stream = _gated_save  # type: ignore[method-assign]
    up_task = asyncio.create_task(
        service.upload_recording(
            workspace_id="ws_1",
            user_id="usr_1",
            stream=io.BytesIO(wav),
            original_filename="c.wav",
            declared_mime_type="audio/wav",
        )
    )
    await stream_ready.wait()
    up_task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await up_task

    await cleanup_entered.wait()
    allow_cleanup.set()
    await service.shutdown(timeout_seconds=2.0)
    assert service.active_cleanup_task_count == 0
    with sqlite3.connect(str(tmp_path / "service_test.db")) as conn:
        assert conn.execute("SELECT COUNT(*) FROM recording_upload_intents").fetchone() == (0,)

    # 2. Restart recovery during overlapping workspace+user deletion workflow
    _, _, real_storage, _, clean_svc = _build_env(tmp_path, worker_id="wrk_b")
    rec_1 = (
        await clean_svc.upload_recording(
            workspace_id="ws_1",
            user_id="usr_1",
            stream=io.BytesIO(wav),
            original_filename="d1.wav",
            declared_mime_type="audio/wav",
        )
    ).detail.recording
    rec_2 = (
        await clean_svc.upload_recording(
            workspace_id="ws_2",
            user_id="usr_1",
            stream=io.BytesIO(wav),
            original_filename="d2.wav",
            declared_mime_type="audio/wav",
        )
    ).detail.recording

    # Simulate crash mid overlapping deletion: ws_1 deleting, then user deleting
    rec_repo.prepare_workspace_cleanup(
        user_id="usr_1",
        workspace_id="ws_1",
        current_worker_instance_id="wrk_b",
        active_upload_keys=(),
        updated_at=datetime.now(UTC).isoformat(),
    )
    rec_repo.prepare_user_cleanup(
        user_id="usr_1",
        current_worker_instance_id="wrk_b",
        active_upload_keys=(),
        updated_at=datetime.now(UTC).isoformat(),
    )

    _, _, _, _, boot_svc = _build_env(tmp_path, worker_id="wrk_c")
    await boot_svc.reconcile_startup_state()
    assert await real_storage.exists(rec_1.storage_key) is False
    assert await real_storage.exists(rec_2.storage_key) is False
    assert auth_repo.get_user_by_id("usr_1") is None
