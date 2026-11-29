"""Application orchestration for workspace recordings, STT integration, and deletion lifecycle."""

import asyncio
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import PurePosixPath
from threading import Lock
from typing import BinaryIO
from uuid import uuid4

from voice_engine.application.audio.dto import IncomingAudioDTO
from voice_engine.application.recordings.dto import (
    ListLinkedRecordingItem,
    RecordingDetailResult,
    RecordingUploadResult,
)
from voice_engine.application.recordings.ports import (
    RecordingAudioInspector,
    RecordingAudioStorage,
    RecordingRepository,
)
from voice_engine.application.transcription.dto import (
    TranscriptionRequest,
    TranscriptionResult,
)
from voice_engine.application.transcription.service import TranscriptionService
from voice_engine.core.errors import ApplicationError, RequestTimeoutError, ScalarBaseError
from voice_engine.domain.recordings.entities import ListRecordingLink, Recording
from voice_engine.domain.recordings.exceptions import (
    RecordingNotFoundError,
    RecordingStorageError,
    RecordingUploadInProgressError,
)
from voice_engine.domain.recordings.lifecycle import (
    RecordingLinkType,
    RecordingStatus,
)
from voice_engine.domain.transcription.exceptions import (
    ProviderAuthenticationError,
    ProviderConfigurationError,
    ProviderQuotaExceededError,
    ProviderRateLimitError,
    ProviderResponseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
    UnsupportedProviderCapabilityError,
)
from voice_engine.domain.transcription.schemas import ProviderCapabilities, TranscriptionMode

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ScopedDeletionOutcome:
    """Outcome returned by workspace or user deletion cleanup coordination."""

    scope_type: str
    deleted_recording_count: int
    cleared_intent_count: int
    parent_deleted: bool
    superseded_by_user_deletion: bool = False


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _sanitize_error_for_persistence(exc: BaseException) -> tuple[str, str]:
    """Map exceptions cleanly without exposing host filesystem paths or vendor secrets."""
    if isinstance(exc, TimeoutError | ProviderTimeoutError):
        return ("PROVIDER_TIMEOUT_ERROR", "Upstream STT provider timed out.")
    if isinstance(exc, RequestTimeoutError):
        return (exc.error_code, exc.message)
    if isinstance(exc, ProviderConfigurationError) and "API_KEY" in str(exc):
        return (
            "SPEECH_KEY_NOT_SET",
            "Speech key not set. Add SARVAM_API_KEY to services/voice-engine/.env "
            "to enable voice input.",
        )
    if isinstance(exc, ProviderAuthenticationError | ProviderConfigurationError):
        return (exc.error_code, "Upstream STT provider authentication or configuration failed.")
    if isinstance(exc, ProviderQuotaExceededError):
        return (exc.error_code, "Upstream STT provider quota has been exhausted.")
    if isinstance(exc, ProviderRateLimitError):
        return (exc.error_code, "Upstream STT provider rate limit exceeded. Please retry later.")
    if isinstance(exc, ProviderUnavailableError):
        return (exc.error_code, "Upstream STT provider is currently unavailable.")
    if isinstance(exc, ProviderResponseError):
        return (exc.error_code, "Upstream STT provider returned an invalid response.")
    if isinstance(exc, ScalarBaseError):
        return (exc.error_code, exc.message)
    return ("INTERNAL_ERROR", "Transcription failed due to an unexpected internal error.")


class RecordingService:
    """Coordinates durable recording storage, Voice Engine transcription, and safe deletion."""

    def __init__(
        self,
        *,
        repository: RecordingRepository,
        storage: RecordingAudioStorage,
        inspector: RecordingAudioInspector,
        transcription_service: TranscriptionService,
        max_file_size_bytes: int,
        http_request_timeout_seconds: float,
        upload_timeout_seconds: float,
        worker_instance_id: str | None = None,
    ) -> None:
        self._repo = repository
        self._storage = storage
        self._inspector = inspector
        self._transcription_service = transcription_service
        self._max_file_size_bytes = max_file_size_bytes
        self._http_request_timeout_seconds = http_request_timeout_seconds
        self._upload_timeout_seconds = upload_timeout_seconds
        self._worker_instance_id = worker_instance_id or f"wrk_{uuid4().hex[:16]}"

        self._state_lock = Lock()
        self._active_uploads: dict[str, tuple[str, str]] = {}
        self._active_upload_cleanups: dict[str, tuple[str, str]] = {}
        self._cleanup_tasks: set[asyncio.Task[None]] = set()
        self._storage_key_locks: dict[str, asyncio.Lock] = {}

    @property
    def worker_instance_id(self) -> str:
        """Return unique process worker identifier created at startup."""
        return self._worker_instance_id

    @property
    def active_cleanup_task_count(self) -> int:
        """Return number of pending shielded cleanup tasks retained by service."""
        return len(self._cleanup_tasks)

    @property
    def active_upload_cleanup_keys(self) -> tuple[str, ...]:
        """Snapshot keys currently awaiting in-flight upload cleanup."""
        with self._state_lock:
            return tuple(self._active_upload_cleanups.keys())

    @property
    def active_upload_keys(self) -> tuple[str, ...]:
        """Snapshot keys currently tracked as active uploads."""
        with self._state_lock:
            return tuple(self._active_uploads.keys())

    def _get_storage_key_lock(self, storage_key: str) -> asyncio.Lock:
        with self._state_lock:
            lock = self._storage_key_locks.get(storage_key)
            if lock is None:
                lock = asyncio.Lock()
                self._storage_key_locks[storage_key] = lock
            return lock

    async def _delete_blob_serialized(self, storage_key: str) -> None:
        key_lock = self._get_storage_key_lock(storage_key)
        async with key_lock:
            await self._storage.delete(storage_key)

    @staticmethod
    def _build_storage_key(
        user_id: str,
        workspace_id: str,
        recording_id: str,
        safe_filename: str,
    ) -> str:
        suffix = PurePosixPath(safe_filename).suffix.lower()
        ext = suffix if suffix and len(suffix) <= 10 else ""
        return f"{user_id}/{workspace_id}/{recording_id}{ext}"

    @staticmethod
    def _normalize_vocabulary_hints(
        hints: tuple[str, ...] | list[str] | None,
    ) -> tuple[str, ...]:
        if not hints:
            return ()
        return tuple(term.strip() for term in hints if isinstance(term, str) and term.strip())

    @staticmethod
    def _validate_option_capabilities(
        capabilities: ProviderCapabilities,
        *,
        requested_language: str | None,
        auto_detect_language: bool,
        mode: TranscriptionMode,
        include_segments: bool,
        vocabulary_hints: tuple[str, ...],
    ) -> str | None:
        cleaned_language = (
            requested_language.strip() if isinstance(requested_language, str) else None
        )
        if cleaned_language == "":
            cleaned_language = None

        if not auto_detect_language and cleaned_language is None:
            raise ApplicationError(
                "An explicit language must be provided when auto_detect_language is disabled.",
                error_code="INVALID_TRANSCRIPTION_OPTIONS",
                status_code=422,
            )
        if mode not in capabilities.supported_modes:
            raise UnsupportedProviderCapabilityError(
                f"Transcription mode '{mode.value}' is not supported by "
                f"provider '{capabilities.provider_name}'.",
                details={
                    "provider_name": capabilities.provider_name,
                    "provider_model": capabilities.model,
                    "requested_mode": mode.value,
                },
            )

        requires_auto_detect = cleaned_language is None or cleaned_language.lower() in {
            "auto",
            "unknown",
        }
        if requires_auto_detect and not capabilities.supports_auto_language:
            raise UnsupportedProviderCapabilityError(
                f"Automatic language detection is not supported by "
                f"provider '{capabilities.provider_name}'.",
                details={
                    "provider_name": capabilities.provider_name,
                    "provider_model": capabilities.model,
                },
            )
        if include_segments and not capabilities.supports_segments:
            raise UnsupportedProviderCapabilityError(
                f"Timestamped segments are not supported by "
                f"provider '{capabilities.provider_name}'.",
                details={
                    "provider_name": capabilities.provider_name,
                    "provider_model": capabilities.model,
                },
            )
        if vocabulary_hints and not capabilities.supports_vocabulary_hints:
            raise UnsupportedProviderCapabilityError(
                f"Vocabulary hints are not supported by "
                f"provider '{capabilities.provider_name}'.",
                details={
                    "provider_name": capabilities.provider_name,
                    "provider_model": capabilities.model,
                },
            )
        return cleaned_language

    async def _launch_and_wait_upload_cleanup(
        self,
        *,
        storage_key: str,
        scope: tuple[str, str],
        recording_id: str,
    ) -> None:
        async def _run_cleanup() -> None:
            await self._delete_blob_serialized(storage_key)
            await asyncio.to_thread(self._repo.clear_upload_intent, storage_key=storage_key)

        def _on_done(done_task: asyncio.Task[None]) -> None:
            with self._state_lock:
                self._active_upload_cleanups.pop(storage_key, None)
            self._cleanup_tasks.discard(done_task)
            if not done_task.cancelled():
                exc = done_task.exception()
                if exc is not None:
                    logger.warning(
                        "upload_cleanup_failed recording_id=%s error_type=%s",
                        recording_id,
                        type(exc).__name__,
                    )

        coro = _run_cleanup()
        cleanup_task: asyncio.Task[None] | None = None
        try:
            with self._state_lock:
                self._active_upload_cleanups[storage_key] = scope
                self._active_uploads.pop(storage_key, None)
                cleanup_task = asyncio.create_task(coro)
                self._cleanup_tasks.add(cleanup_task)
                cleanup_task.add_done_callback(_on_done)
        except Exception as exc:
            coro.close()
            with self._state_lock:
                self._active_upload_cleanups.pop(storage_key, None)
                self._active_uploads.pop(storage_key, None)
            logger.warning(
                "upload_cleanup_spawn_failed recording_id=%s error_type=%s",
                recording_id,
                type(exc).__name__,
            )
            return

        try:
            await asyncio.wait_for(asyncio.shield(cleanup_task), timeout=5.0)
        except (TimeoutError, asyncio.CancelledError):
            logger.warning("upload_cleanup_deferred recording_id=%s", recording_id)
        except Exception as exc:
            logger.warning(
                "upload_cleanup_error recording_id=%s error_type=%s",
                recording_id,
                type(exc).__name__,
            )

    async def _shielded_attempt_failure_persist(
        self,
        *,
        recording_id: str,
        attempt_id: str,
        error_code: str,
        error_message: str,
    ) -> None:
        completed_at = _utc_now().isoformat()

        async def _persist() -> None:
            await asyncio.to_thread(
                self._repo.complete_transcription_attempt_failure,
                recording_id=recording_id,
                attempt_id=attempt_id,
                error_code=error_code,
                error_message=error_message,
                completed_at=completed_at,
            )

        def _on_done(done_task: asyncio.Task[None]) -> None:
            self._cleanup_tasks.discard(done_task)
            if not done_task.cancelled():
                exc = done_task.exception()
                if exc is not None:
                    logger.warning(
                        "attempt_failure_persist_failed recording_id=%s error_type=%s",
                        recording_id,
                        type(exc).__name__,
                    )

        coro = _persist()
        try:
            fail_task = asyncio.create_task(coro)
            self._cleanup_tasks.add(fail_task)
            fail_task.add_done_callback(_on_done)
        except Exception as exc:
            coro.close()
            logger.warning(
                "attempt_failure_spawn_failed recording_id=%s error_type=%s",
                recording_id,
                type(exc).__name__,
            )
            return

        try:
            await asyncio.wait_for(asyncio.shield(fail_task), timeout=5.0)
        except (TimeoutError, asyncio.CancelledError):
            logger.warning("attempt_failure_persist_deferred recording_id=%s", recording_id)
        except Exception as exc:
            logger.warning(
                "attempt_failure_persist_error recording_id=%s error_type=%s",
                recording_id,
                type(exc).__name__,
            )

    async def upload_recording(
        self,
        *,
        workspace_id: str,
        user_id: str,
        stream: BinaryIO,
        original_filename: str,
        declared_mime_type: str | None = None,
        declared_size_bytes: int | None = None,
        auto_transcribe: bool = False,
        requested_language: str | None = None,
        auto_detect_language: bool = True,
        mode: TranscriptionMode = TranscriptionMode.TRANSCRIBE,
        include_segments: bool = False,
        vocabulary_hints: tuple[str, ...] | list[str] | None = None,
        session_id: str | None = None,
    ) -> RecordingUploadResult:
        """Validate, persistently store, and register a workspace recording."""
        cleaned_ws = workspace_id.strip()
        if not cleaned_ws:
            raise ApplicationError(
                "Workspace not found or you do not have access to it.",
                error_code="WORKSPACE_NOT_FOUND",
                status_code=404,
            )

        safe_name = self._inspector.sanitize_filename(original_filename)
        self._inspector.validate_pre_ingest(
            safe_filename=safe_name,
            declared_mime_type=declared_mime_type,
            declared_size_bytes=declared_size_bytes,
        )

        recording_id = f"rec_{uuid4().hex[:20]}"
        storage_key = self._build_storage_key(user_id, cleaned_ws, recording_id, safe_name)
        now_iso = _utc_now().isoformat()

        intent_registered = False
        committed = False

        # Shared _state_lock protects active-upload registration + SQLite intent insert together.
        with self._state_lock:
            self._active_uploads[storage_key] = (user_id, cleaned_ws)
            try:
                self._repo.register_upload_intent(
                    storage_key=storage_key,
                    user_id=user_id,
                    workspace_id=cleaned_ws,
                    worker_instance_id=self._worker_instance_id,
                    created_at=now_iso,
                )
                intent_registered = True
            except Exception:
                self._active_uploads.pop(storage_key, None)
                raise

        try:
            blob = await self._storage.save_stream(
                stream,
                storage_key=storage_key,
                max_bytes=self._max_file_size_bytes,
            )
            inspected = self._inspector.inspect_and_validate(
                storage_key=storage_key,
                file_size_bytes=blob.file_size_bytes,
                safe_filename=safe_name,
                declared_mime_type=declared_mime_type,
            )
            saved_ts = _utc_now().isoformat()
            recording = Recording(
                id=recording_id,
                workspace_id=cleaned_ws,
                user_id=user_id,
                original_filename=safe_name,
                mime_type=inspected.mime_type,
                detected_format=inspected.detected_format,
                file_size_bytes=blob.file_size_bytes,
                duration_ms=inspected.duration_ms,
                sample_rate=inspected.sample_rate,
                channels=inspected.channels,
                bit_depth=inspected.bit_depth,
                sha256=blob.sha256,
                storage_key=blob.storage_key,
                status=RecordingStatus.UPLOADED,
                attempt_count=0,
                latest_transcription_id=None,
                last_error_code=None,
                last_error_message=None,
                created_at=now_iso,
                updated_at=saved_ts,
                transcribed_at=None,
            )
            persisted = self._repo.create_recording_from_intent(recording=recording)
            committed = True
            with self._state_lock:
                self._active_uploads.pop(storage_key, None)
        except asyncio.CancelledError:
            if intent_registered and not committed:
                await self._launch_and_wait_upload_cleanup(
                    storage_key=storage_key,
                    scope=(user_id, cleaned_ws),
                    recording_id=recording_id,
                )
            else:
                with self._state_lock:
                    self._active_uploads.pop(storage_key, None)
            raise
        except Exception:
            if intent_registered and not committed:
                await self._launch_and_wait_upload_cleanup(
                    storage_key=storage_key,
                    scope=(user_id, cleaned_ws),
                    recording_id=recording_id,
                )
            else:
                with self._state_lock:
                    self._active_uploads.pop(storage_key, None)
            raise

        detail = self._repo.get_recording_for_user(recording_id=persisted.id, user_id=user_id)
        assert detail is not None

        if not auto_transcribe:
            return RecordingUploadResult(detail=detail)

        try:
            transcribed_detail = await self.transcribe_recording(
                recording_id=persisted.id,
                user_id=user_id,
                requested_language=requested_language,
                auto_detect_language=auto_detect_language,
                mode=mode,
                include_segments=include_segments,
                vocabulary_hints=vocabulary_hints,
                session_id=session_id,
                force=False,
            )
            return RecordingUploadResult(detail=transcribed_detail.detail)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            code, msg = _sanitize_error_for_persistence(exc)
            details = getattr(exc, "details", None)
            logger.warning(
                "recording_auto_transcribe_failed recording_id=%s error_code=%s cause=%s",
                persisted.id,
                code,
                type(exc.__cause__).__name__ if exc.__cause__ else type(exc).__name__,
            )
            refreshed = self._repo.get_recording_for_user(
                recording_id=persisted.id,
                user_id=user_id,
            )
            return RecordingUploadResult(
                detail=refreshed if refreshed is not None else detail,
                deferred_error_code=code,
                deferred_error_message=msg,
                deferred_error_details=details if isinstance(details, dict) else None,
            )

    def list_workspace_recordings(
        self,
        *,
        workspace_id: str,
        user_id: str,
    ) -> list[RecordingDetailResult]:
        """List active recordings belonging to an ACTIVE user workspace."""
        cleaned_ws = workspace_id.strip()
        if not cleaned_ws or not self._repo.workspace_exists_for_user(
            workspace_id=cleaned_ws,
            user_id=user_id,
        ):
            raise ApplicationError(
                "Workspace not found or you do not have access to it.",
                error_code="WORKSPACE_NOT_FOUND",
                status_code=404,
            )
        items = self._repo.list_workspace_recordings(workspace_id=cleaned_ws, user_id=user_id)
        return [
            RecordingDetailResult(
                detail=item,
                linked_lists=tuple(
                    self._repo.list_links_for_recording(
                        recording_id=item.recording.id,
                        user_id=user_id,
                    )
                ),
            )
            for item in items
        ]

    def get_recording_detail(
        self,
        *,
        recording_id: str,
        user_id: str,
    ) -> RecordingDetailResult:
        """Retrieve recording metadata, attempt history, and list links for owner."""
        cleaned_id = recording_id.strip()
        detail = (
            self._repo.get_recording_for_user(recording_id=cleaned_id, user_id=user_id)
            if cleaned_id
            else None
        )
        if detail is None:
            raise RecordingNotFoundError()
        links = tuple(
            self._repo.list_links_for_recording(recording_id=detail.recording.id, user_id=user_id)
        )
        return RecordingDetailResult(detail=detail, linked_lists=links)

    async def transcribe_recording(
        self,
        *,
        recording_id: str,
        user_id: str,
        requested_language: str | None = None,
        auto_detect_language: bool = True,
        mode: TranscriptionMode = TranscriptionMode.TRANSCRIBE,
        include_segments: bool = False,
        vocabulary_hints: tuple[str, ...] | list[str] | None = None,
        session_id: str | None = None,
        force: bool = False,
    ) -> RecordingDetailResult:
        """Invoke existing Voice Engine TranscriptionService cleanly on durable audio."""
        cleaned_id = recording_id.strip()
        if not cleaned_id:
            raise RecordingNotFoundError()

        capabilities = self._transcription_service.capabilities
        normalized_hints = self._normalize_vocabulary_hints(vocabulary_hints)
        cleaned_language = self._validate_option_capabilities(
            capabilities,
            requested_language=requested_language,
            auto_detect_language=auto_detect_language,
            mode=mode,
            include_segments=include_segments,
            vocabulary_hints=normalized_hints,
        )
        cleaned_session = session_id.strip() if isinstance(session_id, str) else None
        if cleaned_session == "":
            cleaned_session = None

        attempt_id = f"rta_{uuid4().hex[:20]}"
        recording, _attempt = self._repo.begin_transcription_attempt(
            recording_id=cleaned_id,
            user_id=user_id,
            attempt_id=attempt_id,
            requested_language=cleaned_language,
            auto_detect_language=auto_detect_language,
            mode=mode,
            include_segments=include_segments,
            vocabulary_hints=normalized_hints,
            session_id=cleaned_session,
            worker_instance_id=self._worker_instance_id,
            started_at=_utc_now().isoformat(),
            force=force,
            max_duration_ms=capabilities.max_duration_ms,
            provider_name=capabilities.provider_name,
            provider_model=capabilities.model,
        )

        try:
            exists = await self._storage.exists(recording.storage_key)
            if not exists:
                raise RecordingStorageError(
                    "Stored audio for this recording could not be located.",
                    error_code="RECORDING_AUDIO_MISSING",
                )

            async with self._storage.open(recording.storage_key) as audio_stream:
                req = TranscriptionRequest(
                    audio=IncomingAudioDTO(
                        stream=audio_stream,
                        original_filename=recording.original_filename,
                        declared_mime_type=recording.mime_type,
                        declared_size_bytes=recording.file_size_bytes,
                    ),
                    language=cleaned_language,
                    auto_detect_language=auto_detect_language,
                    mode=mode,
                    include_segments=include_segments,
                    vocabulary_hints=normalized_hints or None,
                    session_id=cleaned_session,
                )
                try:
                    result: TranscriptionResult = await asyncio.wait_for(
                        self._transcription_service.transcribe(req),
                        timeout=self._http_request_timeout_seconds,
                    )
                except TimeoutError as exc:
                    raise RequestTimeoutError() from exc

            completed_detail = self._repo.complete_transcription_attempt_success(
                recording_id=recording.id,
                attempt_id=attempt_id,
                result=result,
                completed_at=_utc_now().isoformat(),
            )
            links = tuple(
                self._repo.list_links_for_recording(recording_id=recording.id, user_id=user_id)
            )
            return RecordingDetailResult(detail=completed_detail, linked_lists=links)
        except asyncio.CancelledError:
            await self._shielded_attempt_failure_persist(
                recording_id=recording.id,
                attempt_id=attempt_id,
                error_code="TRANSCRIPTION_INTERRUPTED",
                error_message="Transcription request was cancelled before completion.",
            )
            raise
        except Exception as exc:
            err_code, err_msg = _sanitize_error_for_persistence(exc)
            await self._shielded_attempt_failure_persist(
                recording_id=recording.id,
                attempt_id=attempt_id,
                error_code=err_code,
                error_message=err_msg,
            )
            raise

    async def delete_recording(self, *, recording_id: str, user_id: str) -> None:
        """Mark DELETE_PENDING, delete durable blob & staging file, then finalize DB deletion."""
        cleaned_id = recording_id.strip()
        if not cleaned_id:
            raise RecordingNotFoundError()

        pending_rec = self._repo.mark_delete_pending(
            recording_id=cleaned_id,
            user_id=user_id,
            updated_at=_utc_now().isoformat(),
        )
        await self._delete_blob_serialized(pending_rec.storage_key)
        self._repo.finalize_delete_recording(recording_id=pending_rec.id, user_id=user_id)

    async def delete_workspace_recordings(
        self,
        *,
        workspace_id: str,
        user_id: str,
    ) -> ScopedDeletionOutcome:
        """Delete workspace recordings atomically; yield cleanly if superseded by user deletion."""
        cleaned_ws = workspace_id.strip()
        with self._state_lock:
            for u_id, ws_id in list(self._active_uploads.values()) + list(
                self._active_upload_cleanups.values()
            ):
                if u_id == user_id and ws_id == cleaned_ws:
                    raise RecordingUploadInProgressError()

            active_keys = tuple(
                list(self._active_uploads.keys()) + list(self._active_upload_cleanups.keys())
            )
            plan = self._repo.prepare_workspace_cleanup(
                user_id=user_id,
                workspace_id=cleaned_ws,
                current_worker_instance_id=self._worker_instance_id,
                active_upload_keys=active_keys,
                updated_at=_utc_now().isoformat(),
            )

        deleted_count = 0
        cleared_intents = 0
        failures = 0

        for item in plan.delete_pending_recordings:
            if self._repo.is_user_deleting(user_id=user_id):
                return ScopedDeletionOutcome(
                    scope_type="workspace",
                    deleted_recording_count=deleted_count,
                    cleared_intent_count=cleared_intents,
                    parent_deleted=False,
                    superseded_by_user_deletion=True,
                )
            try:
                await self._delete_blob_serialized(item.storage_key)
                self._repo.finalize_delete_recording(
                    recording_id=item.recording_id,
                    user_id=user_id,
                )
                deleted_count += 1
            except Exception as exc:
                failures += 1
                logger.warning(
                    "workspace_recording_cleanup_failed recording_id=%s error_type=%s",
                    item.recording_id,
                    type(exc).__name__,
                )

        for intent_key in plan.abandoned_upload_intents:
            if self._repo.is_user_deleting(user_id=user_id):
                return ScopedDeletionOutcome(
                    scope_type="workspace",
                    deleted_recording_count=deleted_count,
                    cleared_intent_count=cleared_intents,
                    parent_deleted=False,
                    superseded_by_user_deletion=True,
                )
            try:
                await self._delete_blob_serialized(intent_key)
                self._repo.clear_upload_intent(storage_key=intent_key)
                cleared_intents += 1
            except Exception as exc:
                failures += 1
                logger.warning(
                    "workspace_intent_cleanup_failed workspace_id=%s error_type=%s",
                    cleaned_ws,
                    type(exc).__name__,
                )

        if failures > 0:
            raise RecordingStorageError(
                "Some workspace recording blobs could not be deleted; remaining items "
                "stay pending for retry."
            )

        final_state = self._repo.finalize_delete_workspace(
            workspace_id=cleaned_ws,
            user_id=user_id,
            require_active_user=True,
        )
        return ScopedDeletionOutcome(
            scope_type="workspace",
            deleted_recording_count=deleted_count,
            cleared_intent_count=cleared_intents,
            parent_deleted=(final_state == "deleted"),
            superseded_by_user_deletion=(final_state == "superseded_by_user_deletion"),
        )

    async def delete_user_recordings(self, *, user_id: str) -> ScopedDeletionOutcome:
        """Take superseding ownership of user deletion across workspaces, blobs, and intents."""
        with self._state_lock:
            for u_id, _ws_id in list(self._active_uploads.values()) + list(
                self._active_upload_cleanups.values()
            ):
                if u_id == user_id:
                    raise RecordingUploadInProgressError()

            active_keys = tuple(
                list(self._active_uploads.keys()) + list(self._active_upload_cleanups.keys())
            )
            plan = self._repo.prepare_user_cleanup(
                user_id=user_id,
                current_worker_instance_id=self._worker_instance_id,
                active_upload_keys=active_keys,
                updated_at=_utc_now().isoformat(),
            )

        deleted_count = 0
        cleared_intents = 0
        failures = 0

        for item in plan.delete_pending_recordings:
            try:
                await self._delete_blob_serialized(item.storage_key)
                self._repo.finalize_delete_recording(
                    recording_id=item.recording_id,
                    user_id=user_id,
                )
                deleted_count += 1
            except Exception as exc:
                failures += 1
                logger.warning(
                    "user_recording_cleanup_failed recording_id=%s error_type=%s",
                    item.recording_id,
                    type(exc).__name__,
                )

        for intent_key in plan.abandoned_upload_intents:
            try:
                await self._delete_blob_serialized(intent_key)
                self._repo.clear_upload_intent(storage_key=intent_key)
                cleared_intents += 1
            except Exception as exc:
                failures += 1
                logger.warning(
                    "user_intent_cleanup_failed user_id=%s error_type=%s",
                    user_id,
                    type(exc).__name__,
                )

        if failures > 0:
            raise RecordingStorageError(
                "Some user recording blobs could not be deleted; remaining items "
                "stay pending for retry."
            )

        # Clean up any deleting workspaces first, then the parent user
        reconcile = self._repo.list_reconcilable_state(
            stale_upload_before_iso=_utc_now().isoformat(),
            current_worker_instance_id=self._worker_instance_id,
        )
        for ws in reconcile.deleting_workspaces:
            if ws.user_id == user_id:
                self._repo.finalize_delete_workspace(
                    workspace_id=ws.workspace_id,
                    user_id=user_id,
                    require_active_user=False,
                )

        user_state = self._repo.finalize_delete_user(user_id=user_id)
        return ScopedDeletionOutcome(
            scope_type="user",
            deleted_recording_count=deleted_count,
            cleared_intent_count=cleared_intents,
            parent_deleted=(user_state == "deleted"),
        )

    def attach_recording_to_list(
        self,
        *,
        list_id: str,
        recording_id: str,
        user_id: str,
        link_type: RecordingLinkType = RecordingLinkType.ATTACHED,
        revision_number: int | None = None,
    ) -> ListRecordingLink:
        """Allow only ATTACHED provenance links via public API."""
        if link_type != RecordingLinkType.ATTACHED or revision_number is not None:
            raise ApplicationError(
                "Public API may only create ATTACHED list-recording links without a "
                "caller-supplied revision_number.",
                error_code="PROVENANCE_TYPE_RESTRICTED",
                status_code=422,
            )
        return self._repo.create_attached_link(
            link_id=f"lrl_{uuid4().hex[:20]}",
            list_id=list_id.strip(),
            recording_id=recording_id.strip(),
            user_id=user_id,
            created_at=_utc_now().isoformat(),
        )

    def list_recordings_for_list(
        self,
        *,
        list_id: str,
        user_id: str,
    ) -> list[ListLinkedRecordingItem]:
        """Return recordings and provenance entries linked to a user-owned list."""
        return self._repo.list_links_for_list(list_id=list_id.strip(), user_id=user_id)

    async def reconcile_startup_state(self) -> None:
        """Best-effort single-worker startup recovery; never blocks application boot."""
        stale_cutoff_seconds = max(self._upload_timeout_seconds * 2.0, 120.0)
        stale_before = (_utc_now() - timedelta(seconds=stale_cutoff_seconds)).isoformat()

        try:
            plan = self._repo.list_reconcilable_state(
                stale_upload_before_iso=stale_before,
                current_worker_instance_id=self._worker_instance_id,
            )
        except Exception as exc:
            logger.warning(
                "startup_reconciliation_query_failed error_type=%s",
                type(exc).__name__,
            )
            return

        now_iso = _utc_now().isoformat()
        for att in plan.interrupted_attempts:
            try:
                self._repo.mark_interrupted_attempt_failed(
                    recording_id=att.recording_id,
                    attempt_id=att.attempt_id,
                    completed_at=now_iso,
                )
            except Exception as exc:
                logger.warning(
                    "startup_attempt_reconcile_failed recording_id=%s error_type=%s",
                    att.recording_id,
                    type(exc).__name__,
                )

        # Resume user-owned deletions first so they supersede workspace cleanups cleanly
        for uid in plan.deleting_user_ids:
            try:
                await self.delete_user_recordings(user_id=uid)
            except Exception as exc:
                logger.warning(
                    "startup_user_deletion_resume_failed user_id=%s error_type=%s",
                    uid,
                    type(exc).__name__,
                )

        # Sweep remaining DELETE_PENDING recordings & stale upload intents before workspaces
        for item in plan.delete_pending_recordings:
            try:
                await self._delete_blob_serialized(item.storage_key)
                self._repo.finalize_delete_recording(
                    recording_id=item.recording_id,
                    user_id=item.user_id,
                )
            except Exception as exc:
                logger.warning(
                    "startup_recording_delete_failed recording_id=%s error_type=%s",
                    item.recording_id,
                    type(exc).__name__,
                )

        for intent_key in plan.stale_upload_intents:
            try:
                await self._delete_blob_serialized(intent_key)
                self._repo.clear_upload_intent(storage_key=intent_key)
            except Exception as exc:
                logger.warning(
                    "startup_intent_cleanup_failed error_type=%s",
                    type(exc).__name__,
                )

        for ws in plan.deleting_workspaces:
            try:
                await self.delete_workspace_recordings(
                    workspace_id=ws.workspace_id,
                    user_id=ws.user_id,
                )
            except Exception as exc:
                logger.warning(
                    "startup_workspace_deletion_resume_failed workspace_id=%s error_type=%s",
                    ws.workspace_id,
                    type(exc).__name__,
                )

    async def shutdown(self, *, timeout_seconds: float = 10.0) -> None:
        """Await pending shielded cleanup tasks up to a bounded grace deadline."""
        pending = list(self._cleanup_tasks)
        if not pending:
            return
        _, still_running = await asyncio.wait(pending, timeout=timeout_seconds)
        if still_running:
            logger.warning(
                "recording_cleanup_shutdown_incomplete pending_count=%d",
                len(still_running),
            )
