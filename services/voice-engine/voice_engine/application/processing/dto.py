"""Application-layer DTOs, fingerprinting, and attempt conversion helpers for processing."""

import hashlib
import json
from typing import Any

from voice_engine.application.transcription.dto import TranscriptionResult
from voice_engine.domain.processing.exceptions import RecordingNotReadyForProcessingError
from voice_engine.domain.recordings.entities import (
    RecordingTranscriptionAttempt,
    RecordingWithHistory,
)
from voice_engine.domain.recordings.lifecycle import RecordingStatus, TranscriptionAttemptStatus
from voice_engine.use_cases.base import UseCaseId
from voice_engine.use_cases.create_list.schemas import CreateListConfig


def select_succeeded_attempt(
    detail: RecordingWithHistory,
    *,
    requested_attempt_id: str | None = None,
) -> RecordingTranscriptionAttempt:
    """Resolve explicit or latest SUCCEEDED transcription attempt from a recording."""
    if detail.recording.status == RecordingStatus.DELETE_PENDING:
        raise RecordingNotReadyForProcessingError(
            "Cannot process a recording whose deletion is in progress.",
            error_code="RECORDING_DELETION_IN_PROGRESS",
        )

    if requested_attempt_id is not None:
        cleaned = requested_attempt_id.strip()
        for attempt in detail.attempts:
            if attempt.id == cleaned:
                if attempt.status != TranscriptionAttemptStatus.SUCCEEDED:
                    raise RecordingNotReadyForProcessingError(
                        f"Transcription attempt '{cleaned}' has status '{attempt.status.value}' "
                        "and cannot be processed.",
                        error_code="TRANSCRIPTION_ATTEMPT_NOT_SUCCEEDED",
                    )
                return attempt
        raise RecordingNotReadyForProcessingError(
            f"Transcription attempt '{cleaned}' was not found on this recording.",
            error_code="TRANSCRIPTION_ATTEMPT_NOT_FOUND",
        )

    latest = detail.latest_transcription
    if latest is None or latest.status != TranscriptionAttemptStatus.SUCCEEDED:
        raise RecordingNotReadyForProcessingError(
            "Recording does not have a succeeded transcription attempt ready for processing.",
            error_code="RECORDING_NOT_TRANSCRIBED",
        )
    return latest


def attempt_to_transcription_result(
    attempt: RecordingTranscriptionAttempt,
) -> TranscriptionResult:
    """Convert a succeeded RecordingTranscriptionAttempt into canonical TranscriptionResult."""
    if attempt.status != TranscriptionAttemptStatus.SUCCEEDED:
        raise RecordingNotReadyForProcessingError(
            "Only succeeded transcription attempts can be converted for processing.",
            error_code="TRANSCRIPTION_ATTEMPT_NOT_SUCCEEDED",
        )

    metadata: dict[str, Any] = {}
    if attempt.audio_metadata_json:
        try:
            loaded = json.loads(attempt.audio_metadata_json)
            if isinstance(loaded, dict):
                metadata = loaded
        except ValueError:
            metadata = {}

    return TranscriptionResult(
        transcription_id=attempt.transcription_id or attempt.id,
        session_id=attempt.session_id,
        transcript=attempt.transcript or "",
        detected_language=attempt.detected_language,
        language_confidence=attempt.language_confidence,
        segments=attempt.segments,
        provider_name=attempt.provider_name or "unknown",
        provider_model=attempt.provider_model or "unknown",
        provider_latency_ms=attempt.provider_latency_ms or 0,
        processing_latency_ms=attempt.processing_latency_ms or 0,
        audio_metadata=metadata,
        request_id=attempt.request_id,
    )


def compute_request_fingerprint(
    *,
    use_case_id: UseCaseId,
    recording_id: str,
    requested_attempt_id: str | None,
    target_list_id: str | None,
    retry_of_run_id: str | None,
    config: CreateListConfig,
) -> str:
    """Compute canonical SHA-256 fingerprint solely from normalized request inputs."""
    canonical = {
        "use_case_id": use_case_id.value,
        "recording_id": recording_id.strip(),
        "attempt_mode": "explicit" if requested_attempt_id is not None else "latest",
        "requested_transcription_attempt_id": (
            requested_attempt_id.strip() if requested_attempt_id is not None else None
        ),
        "target_list_id": target_list_id.strip() if target_list_id is not None else None,
        "retry_of_run_id": retry_of_run_id.strip() if retry_of_run_id is not None else None,
        "config": {
            "allow_auto_rename": config.allow_auto_rename,
            "default_category_name": config.default_category_name,
            "default_list_title": config.default_list_title,
            "preserve_original_language": config.preserve_original_language,
        },
    }
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()
