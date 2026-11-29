"""Immutable value objects for audio formats, metadata, and storage references."""

from dataclasses import dataclass
from enum import StrEnum

from voice_engine.domain.audio.exceptions import InvalidAudioMetadataError


class AudioFormat(StrEnum):
    """Controlled allowlist of audio formats supported by the ingestion subsystem."""

    WAV = "wav"
    MP3 = "mp3"
    M4A = "m4a"
    FLAC = "flac"


@dataclass(frozen=True)
class DetectedFormat:
    """Result of inspecting actual audio file signatures."""

    format: AudioFormat
    mime_type: str


@dataclass(frozen=True)
class AudioMetadata:
    """Extracted stream properties; unknown properties are explicitly None."""

    duration_ms: int | None
    sample_rate: int | None
    channels: int | None
    bit_depth: int | None = None

    def __post_init__(self) -> None:
        if self.duration_ms is not None and self.duration_ms <= 0:
            raise InvalidAudioMetadataError("Audio duration must be greater than zero.")
        if self.sample_rate is not None and self.sample_rate <= 0:
            raise InvalidAudioMetadataError("Audio sample rate must be positive.")
        if self.channels is not None and self.channels <= 0:
            raise InvalidAudioMetadataError("Audio channel count must be positive.")
        if self.bit_depth is not None and self.bit_depth <= 0:
            raise InvalidAudioMetadataError("Audio bit depth must be positive.")


@dataclass(frozen=True)
class AudioStorageRef:
    """Opaque reference to temporary audio storage decoupled from domain metadata.

    `location` is an internal backend locator (e.g., local path) intended solely for
    internal storage and future STT adapters—never serialize it to public APIs.
    """

    storage_id: str
    location: str
    file_size_bytes: int
    sha256: str
    cleanup_owner: str = "caller"
