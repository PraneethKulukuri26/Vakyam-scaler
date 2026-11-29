"""Canonical provider-independent transcription result entities."""

from dataclasses import dataclass


@dataclass(frozen=True)
class TranscriptSegment:
    """Timestamped transcript segment (phrase/sentence chunk) in milliseconds."""

    text: str
    start_ms: int
    end_ms: int

    def __post_init__(self) -> None:
        if self.start_ms < 0:
            raise ValueError("Segment start_ms must be non-negative.")
        if self.end_ms < self.start_ms:
            raise ValueError("Segment end_ms must be greater than or equal to start_ms.")


@dataclass(frozen=True)
class ProviderTranscript:
    """Canonical result returned by every STTProvider adapter.

    Optional fields (`detected_language`, `language_confidence`, `segments`,
    `request_id`) remain None unless reliably provided by the vendor response.
    """

    transcript: str
    detected_language: str | None
    language_confidence: float | None
    segments: tuple[TranscriptSegment, ...] | None
    provider_name: str
    provider_model: str
    latency_ms: int
    request_id: str | None = None

    def __post_init__(self) -> None:
        if self.latency_ms < 0:
            raise ValueError("latency_ms must be non-negative.")
        if self.language_confidence is not None and not (0.0 <= self.language_confidence <= 1.0):
            raise ValueError("language_confidence must be between 0.0 and 1.0.")
