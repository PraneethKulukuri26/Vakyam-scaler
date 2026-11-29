"""Canonical HTTP v1 schemas for workspace recordings, attempts, and list provenance."""

from pydantic import BaseModel, Field

from voice_engine.adapters.inbound.http.v1.schemas.common import ErrorDetail
from voice_engine.adapters.inbound.http.v1.schemas.transcription import SegmentResponse
from voice_engine.application.recordings.dto import (
    ListLinkedRecordingItem,
    RecordingDetailResult,
    RecordingUploadResult,
)
from voice_engine.domain.recordings.entities import (
    ListRecordingLink,
    Recording,
    RecordingTranscriptionAttempt,
)
from voice_engine.domain.recordings.lifecycle import RecordingLinkType
from voice_engine.domain.transcription.schemas import TranscriptionMode


class TranscribeRecordingRequest(BaseModel):
    """Request payload for transcribing or retrying a stored recording."""

    language: str | None = Field(default=None, max_length=32)
    auto_detect_language: bool = True
    mode: TranscriptionMode = TranscriptionMode.TRANSCRIBE
    include_segments: bool = False
    vocabulary_hints: list[str] | None = None
    session_id: str | None = Field(default=None, max_length=128)
    force: bool = False


class AttachRecordingRequest(BaseModel):
    """Request payload allowing public callers to attach a recording to a list."""

    link_type: RecordingLinkType = RecordingLinkType.ATTACHED
    revision_number: int | None = None


class PublicRecordingAttempt(BaseModel):
    """Sanitized transcription attempt and canonical output (omits internal worker/path details)."""

    attempt_id: str
    recording_id: str
    attempt_number: int
    status: str
    requested_language: str | None = None
    auto_detect_language: bool
    mode: str
    include_segments: bool
    vocabulary_hints: list[str]
    session_id: str | None = None
    transcription_id: str | None = None
    transcript: str | None = None
    detected_language: str | None = None
    language_confidence: float | None = None
    segments: list[SegmentResponse] | None = None
    provider_name: str | None = None
    provider_model: str | None = None
    provider_latency_ms: int | None = None
    processing_latency_ms: int | None = None
    request_id: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    created_at: str
    completed_at: str | None = None

    @classmethod
    def from_domain(cls, attempt: RecordingTranscriptionAttempt) -> "PublicRecordingAttempt":
        """Map domain RecordingTranscriptionAttempt to public HTTP response schema."""
        segments = (
            [
                SegmentResponse(text=seg.text, start_ms=seg.start_ms, end_ms=seg.end_ms)
                for seg in attempt.segments
            ]
            if attempt.segments is not None
            else None
        )
        return cls(
            attempt_id=attempt.id,
            recording_id=attempt.recording_id,
            attempt_number=attempt.attempt_number,
            status=attempt.status.value,
            requested_language=attempt.requested_language,
            auto_detect_language=attempt.auto_detect_language,
            mode=attempt.mode.value,
            include_segments=attempt.include_segments,
            vocabulary_hints=list(attempt.vocabulary_hints),
            session_id=attempt.session_id,
            transcription_id=attempt.transcription_id,
            transcript=attempt.transcript,
            detected_language=attempt.detected_language,
            language_confidence=attempt.language_confidence,
            segments=segments,
            provider_name=attempt.provider_name,
            provider_model=attempt.provider_model,
            provider_latency_ms=attempt.provider_latency_ms,
            processing_latency_ms=attempt.processing_latency_ms,
            request_id=attempt.request_id,
            error_code=attempt.error_code,
            error_message=attempt.error_message,
            created_at=attempt.created_at,
            completed_at=attempt.completed_at,
        )


class PublicListRecordingLink(BaseModel):
    """Public list-to-recording association metadata."""

    link_id: str
    list_id: str
    recording_id: str
    transcription_attempt_id: str | None = None
    revision_number: int | None = None
    link_type: str
    created_at: str

    @classmethod
    def from_domain(cls, link: ListRecordingLink) -> "PublicListRecordingLink":
        """Map domain ListRecordingLink to public HTTP schema."""
        return cls(
            link_id=link.id,
            list_id=link.list_id,
            recording_id=link.recording_id,
            transcription_attempt_id=link.transcription_attempt_id,
            revision_number=link.revision_number,
            link_type=link.link_type.value,
            created_at=link.created_at,
        )


class PublicRecording(BaseModel):
    """Sanitized persisted workspace recording metadata (never leaks storage keys/paths)."""

    recording_id: str
    workspace_id: str
    original_filename: str
    mime_type: str
    format: str
    file_size_bytes: int
    duration_ms: int | None = None
    sample_rate: int | None = None
    channels: int | None = None
    bit_depth: int | None = None
    sha256: str
    status: str
    attempt_count: int
    latest_transcription_id: str | None = None
    last_error_code: str | None = None
    last_error_message: str | None = None
    created_at: str
    updated_at: str
    transcribed_at: str | None = None

    @classmethod
    def from_domain(cls, rec: Recording) -> "PublicRecording":
        """Map domain Recording to public HTTP schema."""
        return cls(
            recording_id=rec.id,
            workspace_id=rec.workspace_id,
            original_filename=rec.original_filename,
            mime_type=rec.mime_type,
            format=rec.detected_format.value,
            file_size_bytes=rec.file_size_bytes,
            duration_ms=rec.duration_ms,
            sample_rate=rec.sample_rate,
            channels=rec.channels,
            bit_depth=rec.bit_depth,
            sha256=rec.sha256,
            status=rec.status.value,
            attempt_count=rec.attempt_count,
            latest_transcription_id=rec.latest_transcription_id,
            last_error_code=rec.last_error_code,
            last_error_message=rec.last_error_message,
            created_at=rec.created_at,
            updated_at=rec.updated_at,
            transcribed_at=rec.transcribed_at,
        )


class RecordingDetailResponse(BaseModel):
    """Full workspace recording payload with canonical attempt history and list links."""

    success: bool = True
    recording: PublicRecording
    latest_transcription: PublicRecordingAttempt | None = None
    attempts: list[PublicRecordingAttempt]
    linked_lists: list[PublicListRecordingLink] = Field(default_factory=list)

    @classmethod
    def from_result(cls, result: RecordingDetailResult) -> "RecordingDetailResponse":
        """Map application RecordingDetailResult to HTTP response."""
        return cls(
            recording=PublicRecording.from_domain(result.detail.recording),
            latest_transcription=(
                PublicRecordingAttempt.from_domain(result.detail.latest_transcription)
                if result.detail.latest_transcription is not None
                else None
            ),
            attempts=[PublicRecordingAttempt.from_domain(att) for att in result.detail.attempts],
            linked_lists=[PublicListRecordingLink.from_domain(lnk) for lnk in result.linked_lists],
        )


class RecordingUploadResponse(BaseModel):
    """Response returned when uploading a durable workspace recording."""

    success: bool = True
    recording: PublicRecording
    latest_transcription: PublicRecordingAttempt | None = None
    attempts: list[PublicRecordingAttempt]
    deferred_transcription_error: ErrorDetail | None = None

    @classmethod
    def from_result(
        cls,
        result: RecordingUploadResult,
        *,
        request_id: str | None = None,
    ) -> "RecordingUploadResponse":
        """Map application RecordingUploadResult to HTTP response."""
        deferred = (
            ErrorDetail(
                code=result.deferred_error_code,
                message=result.deferred_error_message or "Deferred transcription could not run.",
                request_id=request_id,
                details=result.deferred_error_details,
            )
            if result.deferred_error_code is not None
            else None
        )
        return cls(
            recording=PublicRecording.from_domain(result.detail.recording),
            latest_transcription=(
                PublicRecordingAttempt.from_domain(result.detail.latest_transcription)
                if result.detail.latest_transcription is not None
                else None
            ),
            attempts=[PublicRecordingAttempt.from_domain(att) for att in result.detail.attempts],
            deferred_transcription_error=deferred,
        )


class WorkspaceRecordingsResponse(BaseModel):
    """Ordered collection of workspace recordings."""

    success: bool = True
    recordings: list[RecordingDetailResponse]


class DeleteRecordingResponse(BaseModel):
    """Confirmation returned after durable recording and metadata deletion succeeds."""

    success: bool = True
    message: str = "Recording deleted."


class AttachRecordingResponse(BaseModel):
    """Confirmation returned after attaching a recording to a list."""

    success: bool = True
    link: PublicListRecordingLink


class PublicListLinkedRecording(BaseModel):
    """Enriched provenance link item returned when querying recordings linked to a list."""

    link: PublicListRecordingLink
    recording: PublicRecording
    latest_transcript: str | None = None
    latest_detected_language: str | None = None

    @classmethod
    def from_item(cls, item: ListLinkedRecordingItem) -> "PublicListLinkedRecording":
        """Map application ListLinkedRecordingItem to HTTP response."""
        return cls(
            link=PublicListRecordingLink.from_domain(item.link),
            recording=PublicRecording.from_domain(item.recording),
            latest_transcript=item.latest_transcript,
            latest_detected_language=item.latest_detected_language,
        )


class ListLinkedRecordingsResponse(BaseModel):
    """Provenance entries associating recordings with a list."""

    success: bool = True
    recordings: list[PublicListLinkedRecording]
