"""Application-layer DTOs for workspace recording persistence, cleanup, and provenance."""

from dataclasses import dataclass

from voice_engine.domain.audio.value_objects import AudioFormat
from voice_engine.domain.recordings.entities import (
    ListRecordingLink,
    Recording,
    RecordingWithHistory,
)


@dataclass(frozen=True)
class StoredRecordingBlob:
    """Internal result from persisting an audio blob in RecordingAudioStorage."""

    storage_key: str
    file_size_bytes: int
    sha256: str


@dataclass(frozen=True)
class InspectedRecordingAudio:
    """Validated container format and header-extracted stream metadata."""

    detected_format: AudioFormat
    mime_type: str
    duration_ms: int | None
    sample_rate: int | None
    channels: int | None
    bit_depth: int | None = None


@dataclass(frozen=True)
class PendingDeleteRecordingRef:
    """Target recording awaiting blob deletion and DB finalization."""

    recording_id: str
    user_id: str
    storage_key: str


@dataclass(frozen=True)
class ScopedCleanupPlan:
    """Prepared snapshot of recordings and upload intents requiring storage cleanup."""

    scope_type: str
    user_id: str
    workspace_id: str | None
    delete_pending_recordings: tuple[PendingDeleteRecordingRef, ...]
    abandoned_upload_intents: tuple[str, ...]
    superseded_by_user_deletion: bool = False


@dataclass(frozen=True)
class InterruptedAttemptRef:
    """Stranded IN_PROGRESS attempt discovered during startup reconciliation."""

    recording_id: str
    attempt_id: str


@dataclass(frozen=True)
class DeletingWorkspaceRef:
    """Workspace stuck in DELETING status discovered at startup."""

    workspace_id: str
    user_id: str


@dataclass(frozen=True)
class StartupReconciliationPlan:
    """Snapshot of incomplete work discovered during single-worker startup."""

    interrupted_attempts: tuple[InterruptedAttemptRef, ...]
    delete_pending_recordings: tuple[PendingDeleteRecordingRef, ...]
    stale_upload_intents: tuple[str, ...]
    deleting_workspaces: tuple[DeletingWorkspaceRef, ...]
    deleting_user_ids: tuple[str, ...]


@dataclass(frozen=True)
class RecordingUploadResult:
    """Result returned by upload_recording, including optional deferred STT error."""

    detail: RecordingWithHistory
    deferred_error_code: str | None = None
    deferred_error_message: str | None = None
    deferred_error_details: dict[str, object] | None = None
    linked_lists: tuple[ListRecordingLink, ...] = ()


@dataclass(frozen=True)
class RecordingDetailResult:
    """Complete recording detail paired with history and list provenance links."""

    detail: RecordingWithHistory
    linked_lists: tuple[ListRecordingLink, ...] = ()


@dataclass(frozen=True)
class WorkspaceRecordingSummary:
    """Workspace recording paired with its latest successful attempt summary."""

    recording: Recording
    latest_transcription_id: str | None
    latest_transcript: str | None
    latest_detected_language: str | None


@dataclass(frozen=True)
class ListLinkedRecordingItem:
    """List-to-recording provenance entry enriched with recording summary."""

    link: ListRecordingLink
    recording: Recording
    latest_transcript: str | None
    latest_detected_language: str | None
