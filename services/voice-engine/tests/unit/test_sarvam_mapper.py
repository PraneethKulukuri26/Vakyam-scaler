"""Unit tests for Sarvam response, timestamps, and option mappers."""

import pytest
from voice_engine.adapters.outbound.stt.sarvam.mapper import (
    map_language_to_sarvam,
    map_mode_to_sarvam,
    map_sarvam_response,
)
from voice_engine.domain.transcription.entities import TranscriptSegment
from voice_engine.domain.transcription.exceptions import (
    ProviderInvalidRequestError,
    ProviderResponseError,
)
from voice_engine.domain.transcription.schemas import TranscriptionMode


def test_map_language_to_sarvam() -> None:
    assert map_language_to_sarvam(None) == "unknown"
    assert map_language_to_sarvam("auto") == "unknown"
    assert map_language_to_sarvam("te") == "te-IN"
    assert map_language_to_sarvam("ml") == "ml-IN"
    assert map_language_to_sarvam("hi") == "hi-IN"
    assert map_language_to_sarvam("or") == "od-IN"
    assert map_language_to_sarvam("ta-in") == "ta-IN"

    with pytest.raises(ProviderInvalidRequestError):
        map_language_to_sarvam(None, auto_detect_language=False)


def test_map_mode_to_sarvam() -> None:
    assert map_mode_to_sarvam(TranscriptionMode.TRANSCRIBE) == "transcribe"
    assert map_mode_to_sarvam(TranscriptionMode.CODEMIX) == "codemix"
    assert map_mode_to_sarvam(TranscriptionMode.VERBATIM) == "verbatim"
    assert map_mode_to_sarvam(TranscriptionMode.TRANSLITERATE) == "translit"


def test_map_sarvam_response_preserves_raw_transcript_and_maps_timestamps() -> None:
    result = map_sarvam_response(
        {
            "request_id": "req_abc",
            "transcript": "  Raw   Transcript  ",
            "language_code": "te-IN",
            "language_probability": 0.94,
            "timestamps": {
                "words": ["Raw phrase", "Second phrase."],
                "start_time_seconds": [0.125, 0.6],
                "end_time_seconds": [0.599, 1.25],
            },
        },
        model="saaras:v4",
        latency_ms=412,
    )

    assert result.transcript == "  Raw   Transcript  "
    assert result.detected_language == "te-IN"
    assert result.language_confidence == pytest.approx(0.94)
    assert result.request_id == "req_abc"
    assert result.provider_name == "sarvam"
    assert result.provider_model == "saaras:v4"
    assert result.latency_ms == 412
    assert result.segments == (
        TranscriptSegment(text="Raw phrase", start_ms=125, end_ms=599),
        TranscriptSegment(text="Second phrase.", start_ms=600, end_ms=1250),
    )


def test_map_sarvam_response_handles_empty_transcript_and_absent_or_empty_timestamps() -> None:
    absent = map_sarvam_response({"transcript": ""}, model="saaras:v4", latency_ms=100)
    assert absent.transcript == ""
    assert absent.detected_language is None
    assert absent.language_confidence is None
    assert absent.segments is None
    assert absent.request_id is None

    empty_lists = map_sarvam_response(
        {
            "transcript": "hello",
            "timestamps": {"words": [], "start_time_seconds": [], "end_time_seconds": []},
        },
        model="saaras:v4",
        latency_ms=80,
    )
    assert empty_lists.segments is None


@pytest.mark.parametrize(
    "bad_payload",
    [
        {},
        {"transcript": None},
        {"transcript": "ok", "language_probability": 1.5},
        {"transcript": "ok", "timestamps": "invalid"},
        {"transcript": "ok", "timestamps": {"words": ["a"]}},
        {
            "transcript": "ok",
            "timestamps": {
                "words": ["a", "b"],
                "start_time_seconds": [0.1],
                "end_time_seconds": [0.5, 1.0],
            },
        },
        {
            "transcript": "ok",
            "timestamps": {
                "words": [123],
                "start_time_seconds": [0.1],
                "end_time_seconds": [0.5],
            },
        },
        {
            "transcript": "ok",
            "timestamps": {
                "words": ["a"],
                "start_time_seconds": [True],
                "end_time_seconds": [0.5],
            },
        },
        {
            "transcript": "ok",
            "timestamps": {
                "words": ["a"],
                "start_time_seconds": [2.0],
                "end_time_seconds": [1.0],
            },
        },
        {
            "transcript": "ok",
            "timestamps": {
                "words": ["a"],
                "start_time_seconds": [-0.5],
                "end_time_seconds": [1.0],
            },
        },
    ],
)
def test_map_sarvam_response_rejects_invalid_structures(bad_payload: dict[str, object]) -> None:
    with pytest.raises(ProviderResponseError):
        map_sarvam_response(bad_payload, model="saaras:v4", latency_ms=50)
