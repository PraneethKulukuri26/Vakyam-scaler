"""Pure domain entities for workspace recordings, transcription attempts, and list links."""

from dataclasses import dataclass
from typing import Literal

from voice_engine.domain.audio.value_objects import AudioFormat
from voice_engine.domain.recordings.exceptions import RecordingDomainError
from voice_engine.domain.recordings.lifecycle import (
    RecordingLinkType,
    RecordingStatus,
    TranscriptionAttemptStatus,
    validate_link_type_revision_rule,
)
from voice_engine.domain.transcription.entities import TranscriptSegment
from voice_engine.domain.transcription.schemas import TranscriptionMode


@dataclass(frozen=True)
class Recording:
    """First-class workspace recording metadata decoupled from raw audio storage."""

    id: str
    workspace_id: str
    user_id: str
    original_filename: str
    mime_type: str
    detected_format: AudioFormat
    file_size_bytes: int
    duration_ms: int | None
    sample_rate: int | None
    channels: int | None
    bit_depth: int | None
    sha256: str
    storage_key: str
    status: RecordingStatus
    attempt_count: int
    latest_transcription_id: str | None
    last_error_code: str | None
    last_error_message: str | None
    created_at: str
    updated_at: str
    transcribed_at: str | None

    def __post_init__(self) -> None:
        if not self.id or not self.workspace_id or not self.user_id:
            raise RecordingDomainError("Recording identity fields must not be empty.")
        if self.file_size_bytes <= 0:
            raise RecordingDomainError("Recording file_size_bytes must be positive.")
        if self.attempt_count < 0:
            raise RecordingDomainError("Recording attempt_count must be non-negative.")


@dataclass(frozen=True)
class RecordingTranscriptionAttempt:
    """Immutable snapshot of a single transcription attempt and its canonical result or failure."""

    id: str
    recording_id: str
    attempt_number: int
    status: TranscriptionAttemptStatus
    requested_language: str | None
    auto_detect_language: bool
    mode: TranscriptionMode
    include_segments: bool
    vocabulary_hints: tuple[str, ...]
    session_id: str | None
    worker_instance_id: str
    transcription_id: str | None
    transcript: str | None
    detected_language: str | None
    language_confidence: float | None
    segments: tuple[TranscriptSegment, ...] | None
    provider_name: str | None
    provider_model: str | None
    provider_latency_ms: int | None
    processing_latency_ms: int | None
    audio_metadata_json: str | None
    request_id: str | None
    error_code: str | None
    error_message: str | None
    created_at: str
    completed_at: str | None

    def __post_init__(self) -> None:
        if self.attempt_number < 1:
            raise RecordingDomainError("attempt_number must be at least 1.")
        if self.status == TranscriptionAttemptStatus.IN_PROGRESS:
            if self.completed_at is not None:
                raise RecordingDomainError("IN_PROGRESS attempt must have completed_at=None.")
        elif self.status == TranscriptionAttemptStatus.SUCCEEDED:
            if self.completed_at is None or not self.transcription_id:
                raise RecordingDomainError(
                    "SUCCEEDED attempt requires completed_at and transcription_id."
                )
        elif self.status == TranscriptionAttemptStatus.FAILED:
            if self.completed_at is None or not self.error_code:
                raise RecordingDomainError(
                    "FAILED attempt requires completed_at and sanitized error_code."
                )


@dataclass(frozen=True)
class RecordingWithHistory:
    """Recording paired with latest successful transcription and full ordered attempt history."""

    recording: Recording
    latest_transcription: RecordingTranscriptionAttempt | None
    attempts: tuple[RecordingTranscriptionAttempt, ...]


@dataclass(frozen=True)
class ListRecordingLink:
    """Association between a workspace recording, optional transcription attempt, and a list."""

    id: str
    list_id: str
    recording_id: str
    transcription_attempt_id: str | None
    revision_number: int | None
    link_type: RecordingLinkType
    created_at: str

    def __post_init__(self) -> None:
        validate_link_type_revision_rule(self.link_type, self.revision_number)


@dataclass(frozen=True)
class ListRevisionProvenance:
    """Internal provenance metadata applied atomically within ListRepository transactions."""

    recording_id: str
    link_type: Literal["created_from", "updated_from"]
    transcription_attempt_id: str | None = None
