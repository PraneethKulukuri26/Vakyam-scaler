"""Canonical AudioInput domain entity."""

from dataclasses import dataclass
from typing import Any

from voice_engine.domain.audio.exceptions import InvalidAudioMetadataError
from voice_engine.domain.audio.value_objects import AudioFormat, AudioStorageRef


@dataclass(frozen=True)
class AudioInput:
    """Canonical provider-independent representation of validated incoming audio."""

    audio_id: str
    file_reference: AudioStorageRef
    original_filename: str
    detected_format: AudioFormat
    mime_type: str
    file_size_bytes: int
    duration_ms: int | None
    sample_rate: int | None
    channels: int | None
    bit_depth: int | None = None

    def __post_init__(self) -> None:
        if not self.audio_id:
            raise InvalidAudioMetadataError("audio_id must not be empty.")
        if self.file_size_bytes <= 0:
            raise InvalidAudioMetadataError("file_size_bytes must be positive.")
        if self.duration_ms is not None and self.duration_ms <= 0:
            raise InvalidAudioMetadataError("duration_ms must be positive when present.")
        if self.sample_rate is not None and self.sample_rate <= 0:
            raise InvalidAudioMetadataError("sample_rate must be positive when present.")
        if self.channels is not None and self.channels <= 0:
            raise InvalidAudioMetadataError("channels must be positive when present.")
        if self.bit_depth is not None and self.bit_depth <= 0:
            raise InvalidAudioMetadataError("bit_depth must be positive when present.")

    def to_public_metadata(self) -> dict[str, Any]:
        """Return safe public metadata without exposing internal storage locations."""
        return {
            "audio_id": self.audio_id,
            "original_filename": self.original_filename,
            "format": self.detected_format.value,
            "mime_type": self.mime_type,
            "file_size_bytes": self.file_size_bytes,
            "duration_ms": self.duration_ms,
            "sample_rate": self.sample_rate,
            "channels": self.channels,
            "bit_depth": self.bit_depth,
        }
