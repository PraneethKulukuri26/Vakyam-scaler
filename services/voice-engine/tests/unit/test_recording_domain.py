"""Unit tests for pure recording domain entities, lifecycle rules, and provenance."""

import pytest
from voice_engine.domain.audio.value_objects import AudioFormat
from voice_engine.domain.recordings import (
    ListRecordingLink,
    Recording,
    RecordingAlreadyTranscribedError,
    RecordingDeletionPendingError,
    RecordingDomainError,
    RecordingLinkType,
    RecordingLinkValidationError,
    RecordingStatus,
    RecordingTranscriptionAttempt,
    RecordingTranscriptionInProgressError,
    TranscriptionAttemptStatus,
    validate_can_begin_attempt,
    validate_can_mark_delete_pending,
)
from voice_engine.domain.transcription.schemas import TranscriptionMode

pytestmark = pytest.mark.unit


def _sample_recording(status: RecordingStatus = RecordingStatus.UPLOADED) -> Recording:
    return Recording(
        id="rec_01",
        workspace_id="ws_01",
        user_id="usr_01",
        original_filename="sample.wav",
        mime_type="audio/wav",
        detected_format=AudioFormat.WAV,
        file_size_bytes=16044,
        duration_ms=500,
        sample_rate=16000,
        channels=1,
        bit_depth=16,
        sha256="ab" * 32,
        storage_key="usr_01/ws_01/rec_01.wav",
        status=status,
        attempt_count=0,
        latest_transcription_id=None,
        last_error_code=None,
        last_error_message=None,
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        transcribed_at=None,
    )


def test_recording_and_attempt_invariants() -> None:
    rec = _sample_recording()
    assert rec.status == RecordingStatus.UPLOADED

    in_prog = RecordingTranscriptionAttempt(
        id="rta_1",
        recording_id="rec_01",
        attempt_number=1,
        status=TranscriptionAttemptStatus.IN_PROGRESS,
        requested_language="te",
        auto_detect_language=False,
        mode=TranscriptionMode.TRANSCRIBE,
        include_segments=False,
        vocabulary_hints=(),
        session_id=None,
        worker_instance_id="wrk_1",
        transcription_id=None,
        transcript=None,
        detected_language=None,
        language_confidence=None,
        segments=None,
        provider_name=None,
        provider_model=None,
        provider_latency_ms=None,
        processing_latency_ms=None,
        audio_metadata_json=None,
        request_id=None,
        error_code=None,
        error_message=None,
        created_at="2026-01-01T00:00:00+00:00",
        completed_at=None,
    )
    assert in_prog.completed_at is None

    with pytest.raises(RecordingDomainError):
        RecordingTranscriptionAttempt(
            **{
                **in_prog.__dict__,
                "completed_at": "2026-01-01T00:00:01+00:00",
            }
        )

    with pytest.raises(RecordingDomainError):
        RecordingTranscriptionAttempt(
            **{
                **in_prog.__dict__,
                "status": TranscriptionAttemptStatus.SUCCEEDED,
                "completed_at": "2026-01-01T00:00:01+00:00",
                "transcription_id": None,
            }
        )

    with pytest.raises(RecordingDomainError):
        RecordingTranscriptionAttempt(
            **{
                **in_prog.__dict__,
                "status": TranscriptionAttemptStatus.FAILED,
                "completed_at": "2026-01-01T00:00:01+00:00",
                "error_code": None,
            }
        )


def test_lifecycle_transition_guards() -> None:
    validate_can_begin_attempt(RecordingStatus.UPLOADED, force=False)
    validate_can_begin_attempt(RecordingStatus.FAILED, force=False)
    validate_can_begin_attempt(RecordingStatus.TRANSCRIBED, force=True)

    with pytest.raises(RecordingAlreadyTranscribedError):
        validate_can_begin_attempt(RecordingStatus.TRANSCRIBED, force=False)

    with pytest.raises(RecordingTranscriptionInProgressError):
        validate_can_begin_attempt(RecordingStatus.TRANSCRIBING, force=True)

    with pytest.raises(RecordingDeletionPendingError):
        validate_can_begin_attempt(RecordingStatus.DELETE_PENDING, force=True)

    validate_can_mark_delete_pending(RecordingStatus.UPLOADED)
    validate_can_mark_delete_pending(RecordingStatus.TRANSCRIBED)
    validate_can_mark_delete_pending(RecordingStatus.FAILED)
    validate_can_mark_delete_pending(RecordingStatus.DELETE_PENDING)

    with pytest.raises(RecordingTranscriptionInProgressError):
        validate_can_mark_delete_pending(RecordingStatus.TRANSCRIBING)


def test_list_recording_link_provenance_rules() -> None:
    attached = ListRecordingLink(
        id="lrl_1",
        list_id="lst_1",
        recording_id="rec_1",
        transcription_attempt_id=None,
        revision_number=None,
        link_type=RecordingLinkType.ATTACHED,
        created_at="2026-01-01T00:00:00+00:00",
    )
    assert attached.revision_number is None

    with pytest.raises(RecordingLinkValidationError):
        ListRecordingLink(
            id="lrl_bad1",
            list_id="lst_1",
            recording_id="rec_1",
            transcription_attempt_id=None,
            revision_number=1,
            link_type=RecordingLinkType.ATTACHED,
            created_at="2026-01-01T00:00:00+00:00",
        )

    for link_type in (RecordingLinkType.CREATED_FROM, RecordingLinkType.UPDATED_FROM):
        with pytest.raises(RecordingLinkValidationError):
            ListRecordingLink(
                id="lrl_bad2",
                list_id="lst_1",
                recording_id="rec_1",
                transcription_attempt_id="rta_1",
                revision_number=None,
                link_type=link_type,
                created_at="2026-01-01T00:00:00+00:00",
            )
