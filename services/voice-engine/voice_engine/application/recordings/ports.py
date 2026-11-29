"""Application ports decoupling RecordingService from storage and SQLite implementations."""

from contextlib import AbstractAsyncContextManager
from typing import BinaryIO, Protocol

from voice_engine.application.recordings.dto import (
    InspectedRecordingAudio,
    ListLinkedRecordingItem,
    ScopedCleanupPlan,
    StartupReconciliationPlan,
    StoredRecordingBlob,
)
from voice_engine.application.transcription.dto import TranscriptionResult
from voice_engine.domain.recordings.entities import (
    ListRecordingLink,
    Recording,
    RecordingTranscriptionAttempt,
    RecordingWithHistory,
)
from voice_engine.domain.transcription.schemas import TranscriptionMode


class RecordingAudioStorage(Protocol):
    """Provider-independent abstraction for durable recording blob storage."""

    async def save_stream(
        self,
        stream: BinaryIO,
        *,
        storage_key: str,
        max_bytes: int,
    ) -> StoredRecordingBlob:
        """Persist bytes safely to durable storage via deterministic staging and O_EXCL."""
        ...

    def open(self, storage_key: str) -> AbstractAsyncContextManager[BinaryIO]:
        """Open a read-only binary stream for `storage_key`."""
        ...

    async def delete(self, storage_key: str) -> None:
        """Idempotently remove both finalized blob and any deterministic staging file."""
        ...

    async def exists(self, storage_key: str) -> bool:
        """Check whether finalized audio for `storage_key` exists."""
        ...


class RecordingAudioInspector(Protocol):
    """Port for memory-safe filename validation, header format check, and stream metadata."""

    def sanitize_filename(self, raw_filename: str) -> str:
        """Produce safe filename metadata free of path traversal components."""
        ...

    def validate_pre_ingest(
        self,
        *,
        safe_filename: str,
        declared_mime_type: str | None,
        declared_size_bytes: int | None,
    ) -> None:
        """Validate obvious upload metadata before allocating storage."""
        ...

    def inspect_and_validate(
        self,
        *,
        storage_key: str,
        file_size_bytes: int,
        safe_filename: str,
        declared_mime_type: str | None,
    ) -> InspectedRecordingAudio:
        """Inspect container headers without loading whole audio into RAM and enforce limits."""
        ...


class RecordingRepository(Protocol):
    """Transactional persistence contract for recordings, attempts, intents, and provenance."""

    def initialize(self) -> None:
        """Apply additive database schema migrations safely."""
        ...

    def workspace_exists_for_user(self, *, workspace_id: str, user_id: str) -> bool:
        """Verify workspace is ACTIVE and owned by an ACTIVE user."""
        ...

    def register_upload_intent(
        self,
        *,
        storage_key: str,
        user_id: str,
        workspace_id: str,
        worker_instance_id: str,
        created_at: str,
    ) -> None:
        """Verify active user + workspace atomically and insert intent row."""
        ...

    def clear_upload_intent(self, *, storage_key: str) -> bool:
        """Delete an upload intent row idempotently after storage cleanup succeeds."""
        ...

    def create_recording_from_intent(self, *, recording: Recording) -> Recording:
        """Verify parents still active, insert recording row, and remove matching intent."""
        ...

    def get_recording_for_user(
        self,
        *,
        recording_id: str,
        user_id: str,
    ) -> RecordingWithHistory | None:
        """Return active (non-DELETE_PENDING) recording with history for owner, else None."""
        ...

    def list_workspace_recordings(
        self,
        *,
        workspace_id: str,
        user_id: str,
    ) -> list[RecordingWithHistory]:
        """List active workspace recordings newest-first with latest transcription summary."""
        ...

    def begin_transcription_attempt(
        self,
        *,
        recording_id: str,
        user_id: str,
        attempt_id: str,
        requested_language: str | None,
        auto_detect_language: bool,
        mode: TranscriptionMode,
        include_segments: bool,
        vocabulary_hints: tuple[str, ...],
        session_id: str | None,
        worker_instance_id: str,
        started_at: str,
        force: bool,
        max_duration_ms: int | None = None,
        provider_name: str = "",
        provider_model: str = "",
    ) -> tuple[Recording, RecordingTranscriptionAttempt]:
        """Verify owner, active user/workspace, eligibility, and insert IN_PROGRESS atomically."""
        ...

    def complete_transcription_attempt_success(
        self,
        *,
        recording_id: str,
        attempt_id: str,
        result: TranscriptionResult,
        completed_at: str,
    ) -> RecordingWithHistory:
        """Mark IN_PROGRESS attempt SUCCEEDED and promote latest_transcription_id."""
        ...

    def complete_transcription_attempt_failure(
        self,
        *,
        recording_id: str,
        attempt_id: str,
        error_code: str,
        error_message: str,
        completed_at: str,
    ) -> RecordingWithHistory:
        """Mark attempt FAILED and recording FAILED while preserving prior latest_transcription."""
        ...

    def mark_delete_pending(
        self,
        *,
        recording_id: str,
        user_id: str,
        updated_at: str,
    ) -> Recording:
        """Reject TRANSCRIBING; transition recording to DELETE_PENDING (idempotent on retry)."""
        ...

    def prepare_workspace_cleanup(
        self,
        *,
        user_id: str,
        workspace_id: str,
        current_worker_instance_id: str,
        active_upload_keys: tuple[str, ...],
        updated_at: str,
    ) -> ScopedCleanupPlan:
        """Mark workspace DELETING and prepare eligible child cleanup inside BEGIN IMMEDIATE."""
        ...

    def prepare_user_cleanup(
        self,
        *,
        user_id: str,
        current_worker_instance_id: str,
        active_upload_keys: tuple[str, ...],
        updated_at: str,
    ) -> ScopedCleanupPlan:
        """Mark user + all user workspaces DELETING and revoke active sessions atomically."""
        ...

    def is_user_deleting(self, *, user_id: str) -> bool:
        """Check whether persistent user deletion currently owns cleanup."""
        ...

    def finalize_delete_recording(self, *, recording_id: str, user_id: str) -> bool:
        """Delete links, clear latest pointer, and delete recording after blob cleanup."""
        ...

    def finalize_delete_workspace(
        self,
        *,
        workspace_id: str,
        user_id: str,
        require_active_user: bool,
    ) -> str:
        """Verify zero remaining child recordings/intents and delete DELETING workspace."""
        ...

    def finalize_delete_user(self, *, user_id: str) -> str:
        """Verify zero workspaces/recordings/intents and delete DELETING user."""
        ...

    def create_attached_link(
        self,
        *,
        link_id: str,
        list_id: str,
        recording_id: str,
        user_id: str,
        created_at: str,
    ) -> ListRecordingLink:
        """Verify same user + same active workspace and create ATTACHED link."""
        ...

    def list_links_for_list(
        self,
        *,
        list_id: str,
        user_id: str,
    ) -> list[ListLinkedRecordingItem]:
        """List provenance links and recording summaries for a user-owned list."""
        ...

    def list_links_for_recording(
        self,
        *,
        recording_id: str,
        user_id: str,
    ) -> list[ListRecordingLink]:
        """List provenance links associated with a user-owned recording."""
        ...

    def list_reconcilable_state(
        self,
        *,
        stale_upload_before_iso: str,
        current_worker_instance_id: str,
    ) -> StartupReconciliationPlan:
        """Query interrupted attempts, DELETE_PENDING rows, stale intents, and DELETING parents."""
        ...

    def mark_interrupted_attempt_failed(
        self,
        *,
        recording_id: str,
        attempt_id: str,
        completed_at: str,
    ) -> None:
        """Transition stranded IN_PROGRESS attempt to FAILED preserving prior success."""
        ...
