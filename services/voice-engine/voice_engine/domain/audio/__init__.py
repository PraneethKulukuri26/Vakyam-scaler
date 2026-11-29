"""Audio domain models, value objects, and exceptions."""

from voice_engine.domain.audio.entities import AudioInput
from voice_engine.domain.audio.exceptions import (
    AudioDurationExceededError,
    AudioFileTooLargeError,
    AudioFormatMismatchError,
    AudioStorageError,
    AudioValidationError,
    CorruptAudioError,
    EmptyAudioError,
    InvalidAudioMetadataError,
    MetadataExtractionError,
    UnsupportedAudioFormatError,
)
from voice_engine.domain.audio.value_objects import (
    AudioFormat,
    AudioMetadata,
    AudioStorageRef,
    DetectedFormat,
)

__all__ = [
    "AudioDurationExceededError",
    "AudioFileTooLargeError",
    "AudioFormat",
    "AudioFormatMismatchError",
    "AudioInput",
    "AudioMetadata",
    "AudioStorageError",
    "AudioStorageRef",
    "AudioValidationError",
    "CorruptAudioError",
    "DetectedFormat",
    "EmptyAudioError",
    "InvalidAudioMetadataError",
    "MetadataExtractionError",
    "UnsupportedAudioFormatError",
]
