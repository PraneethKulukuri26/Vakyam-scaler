"""Common Speech-to-Text provider interface and standardized result schema."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from utils.audio import AudioMetadata
from utils.file_utils import sanitize_for_output

SARVAM_LANGUAGE_MAP: Dict[str, str] = {
    "hi": "hi-IN",
    "bn": "bn-IN",
    "kn": "kn-IN",
    "ml": "ml-IN",
    "mr": "mr-IN",
    "or": "od-IN",
    "od": "od-IN",
    "pa": "pa-IN",
    "ta": "ta-IN",
    "te": "te-IN",
    "en": "en-IN",
    "gu": "gu-IN",
    "as": "as-IN",
    "ur": "ur-IN",
    "ne": "ne-IN",
    "kok": "kok-IN",
    "ks": "ks-IN",
    "sd": "sd-IN",
    "sa": "sa-IN",
    "sat": "sat-IN",
    "mni": "mni-IN",
    "brx": "brx-IN",
    "mai": "mai-IN",
    "doi": "doi-IN",
}


def normalize_language_for_sarvam(language: Optional[str]) -> str:
    """Convert a language option to a Sarvam BCP-47 code or 'unknown' for auto-detect."""
    if not language:
        return "unknown"
    cleaned = language.strip()
    if not cleaned or cleaned.lower() in {"auto", "unknown"}:
        return "unknown"
    lowered = cleaned.lower()
    if lowered in SARVAM_LANGUAGE_MAP:
        return SARVAM_LANGUAGE_MAP[lowered]
    if "-" in cleaned:
        lang_part, region_part = cleaned.split("-", 1)
        if lang_part.lower() == "or":
            return f"od-{region_part.upper()}"
        return f"{lang_part.lower()}-{region_part.upper()}"
    return cleaned


def normalize_language_for_groq(language: Optional[str]) -> Optional[str]:
    """Convert a language option to an ISO-639-1 code for Groq Whisper, or None for auto."""
    if not language:
        return None
    cleaned = language.strip()
    if not cleaned or cleaned.lower() in {"auto", "unknown"}:
        return None
    base = cleaned.split("-", 1)[0].lower()
    if base == "od":
        return "or"
    return base


@dataclass
class TranscriptionResult:
    """Standardized provider output returned by all STT provider implementations."""

    provider: str
    model: str
    success: bool
    transcript: Optional[str] = None
    language: Optional[str] = None
    latency_seconds: Optional[float] = None
    segments: List[Dict[str, Any]] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None
    error_type: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Serialize to a sanitized, JSON-compatible dictionary."""
        data = asdict(self)
        return sanitize_for_output(data)


class BaseSTTProvider(ABC):
    """Abstract base class defining the unified STT provider contract."""

    name: str
    model: str

    @abstractmethod
    def transcribe(
        self,
        audio_path: str | Path,
        *,
        language: Optional[str] = None,
        mode: Optional[str] = None,
        keyterms: Optional[List[str]] = None,
        audio_metadata: Optional[AudioMetadata] = None,
    ) -> TranscriptionResult:
        """Transcribe an audio file and return a standardized TranscriptionResult.

        Implementations must catch provider/network errors and return a
        TranscriptionResult with success=False instead of terminating the benchmark.
        """
