"""Application-layer request and canonical result DTOs for transcription."""

from dataclasses import dataclass
from typing import Any

from voice_engine.application.audio.dto import IncomingAudioDTO
from voice_engine.domain.transcription.entities import TranscriptSegment
from voice_engine.domain.transcription.schemas import TranscriptionMode


@dataclass(frozen=True)
class TranscriptionRequest:
    """Provider-independent application request for transcribing incoming audio."""

    audio: IncomingAudioDTO
    language: str | None = None
    auto_detect_language: bool = True
    mode: TranscriptionMode = TranscriptionMode.TRANSCRIBE
    include_segments: bool = False
    vocabulary_hints: tuple[str, ...] | None = None
    session_id: str | None = None


@dataclass(frozen=True)
class TranscriptionResult:
    """Canonical application-level transcription output free of vendor/storage leaks."""

    transcription_id: str
    session_id: str | None
    transcript: str
    detected_language: str | None
    language_confidence: float | None
    segments: tuple[TranscriptSegment, ...] | None
    provider_name: str
    provider_model: str
    provider_latency_ms: int
    processing_latency_ms: int
    audio_metadata: dict[str, Any]
    request_id: str | None = None
