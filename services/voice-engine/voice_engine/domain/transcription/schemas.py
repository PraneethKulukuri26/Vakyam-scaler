"""Provider-independent transcription options and capability metadata."""

from dataclasses import dataclass
from enum import StrEnum


class TranscriptionMode(StrEnum):
    """Cross-provider transcription output mode options."""

    TRANSCRIBE = "transcribe"
    VERBATIM = "verbatim"
    CODEMIX = "codemix"
    TRANSLITERATE = "translit"
    TRANSLATE = "translate"


@dataclass(frozen=True)
class TranscriptionOptions:
    """Provider-independent request options passed to an STTProvider."""

    language: str | None = None
    auto_detect_language: bool = True
    mode: TranscriptionMode = TranscriptionMode.TRANSCRIBE
    include_segments: bool = False
    vocabulary_hints: tuple[str, ...] | None = None


@dataclass(frozen=True)
class ProviderCapabilities:
    """Explicit capability and constraint metadata declared by an STTProvider."""

    provider_name: str
    model: str
    supports_auto_language: bool
    supports_segments: bool
    supports_vocabulary_hints: bool
    supported_modes: frozenset[TranscriptionMode]
    max_duration_ms: int | None = None
