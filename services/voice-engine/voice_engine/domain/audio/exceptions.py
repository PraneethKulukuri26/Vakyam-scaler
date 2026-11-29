"""Domain and infrastructure exceptions for audio validation, metadata, and storage."""

from typing import Any

from voice_engine.core.errors import ApplicationError, InfrastructureError


class AudioValidationError(ApplicationError):
    """Base error for invalid audio inputs rejected at ingestion."""

    def __init__(
        self,
        message: str,
        *,
        error_code: str = "AUDIO_VALIDATION_ERROR",
        status_code: int = 400,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            error_code=error_code,
            status_code=status_code,
            details=details,
        )


class EmptyAudioError(AudioValidationError):
    """Raised when the uploaded audio file contains zero bytes."""

    def __init__(self, message: str = "Audio input must not be empty.") -> None:
        super().__init__(message, error_code="EMPTY_AUDIO", status_code=400)


class AudioFileTooLargeError(AudioValidationError):
    """Raised when the uploaded audio file exceeds the configured byte limit."""

    def __init__(self, message: str = "Audio file exceeds maximum allowed size.") -> None:
        super().__init__(message, error_code="AUDIO_FILE_TOO_LARGE", status_code=413)


class UnsupportedAudioFormatError(AudioValidationError):
    """Raised when the audio format or MIME type is outside the supported allowlist."""

    def __init__(self, message: str = "Audio format is not supported.") -> None:
        super().__init__(message, error_code="UNSUPPORTED_AUDIO_FORMAT", status_code=415)


class AudioFormatMismatchError(AudioValidationError):
    """Raised when filename extension or declared MIME type disagrees with file signature."""

    def __init__(
        self,
        message: str = "Declared audio format or MIME type does not match file content.",
    ) -> None:
        super().__init__(message, error_code="AUDIO_FORMAT_MISMATCH", status_code=422)


class CorruptAudioError(AudioValidationError):
    """Raised when an audio container or stream cannot be parsed safely."""

    def __init__(self, message: str = "Audio file is corrupt or malformed.") -> None:
        super().__init__(message, error_code="CORRUPT_AUDIO", status_code=422)


class InvalidAudioMetadataError(AudioValidationError):
    """Raised when extracted audio metadata fails sanity invariants."""

    def __init__(self, message: str = "Extracted audio metadata is invalid.") -> None:
        super().__init__(message, error_code="INVALID_AUDIO_METADATA", status_code=422)


class AudioDurationExceededError(AudioValidationError):
    """Raised when audio duration exceeds the configured maximum."""

    def __init__(self, message: str = "Audio duration exceeds maximum allowed limit.") -> None:
        super().__init__(message, error_code="AUDIO_DURATION_EXCEEDED", status_code=422)


class AudioStorageError(InfrastructureError):
    """Raised when temporary audio storage fails (permissions, disk, I/O)."""

    def __init__(self, message: str = "Temporary audio storage operation failed.") -> None:
        super().__init__(message, error_code="AUDIO_STORAGE_ERROR", status_code=503)


class MetadataExtractionError(InfrastructureError):
    """Raised when metadata extraction encounters an unexpected technical failure."""

    def __init__(self, message: str = "Audio metadata extraction failed.") -> None:
        super().__init__(message, error_code="METADATA_EXTRACTION_ERROR", status_code=500)
