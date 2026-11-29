"""Application ports (abstractions) implemented by audio infrastructure adapters."""

from contextlib import AbstractAsyncContextManager
from typing import BinaryIO, Protocol

from voice_engine.domain.audio.entities import AudioFormat
from voice_engine.domain.audio.value_objects import (
    AudioMetadata,
    AudioStorageRef,
    DetectedFormat,
)


class AudioStorageReader(Protocol):
    """Read-only access to stored audio without exposing cleanup/delete privileges."""

    def open(self, ref: AudioStorageRef) -> AbstractAsyncContextManager[BinaryIO]:
        """Open a read-only binary stream for the stored audio, closing it on exit."""
        ...


class AudioTemporaryStorage(Protocol):
    """Abstraction for safe streaming temporary storage and cleanup."""

    async def save_stream(
        self,
        stream: BinaryIO,
        *,
        suffix: str = "",
        max_bytes: int,
    ) -> AudioStorageRef:
        """Stream incoming bytes to temporary storage, enforcing byte limits."""
        ...

    async def delete(self, ref: AudioStorageRef) -> None:
        """Remove a stored temporary audio resource safely and idempotently."""
        ...


class AudioFormatDetector(Protocol):
    """Abstraction for content-based audio container/format detection."""

    def detect(self, ref: AudioStorageRef) -> DetectedFormat:
        """Inspect actual file content to identify format and canonical MIME type."""
        ...


class AudioMetadataExtractor(Protocol):
    """Abstraction for extracting audio properties without modifying source audio."""

    def extract(self, ref: AudioStorageRef, detected_format: AudioFormat) -> AudioMetadata:
        """Extract duration, sample rate, channels, and optional bit depth."""
        ...


class AudioValidator(Protocol):
    """Abstraction for pre-storage sanitization and post-inspection policy validation."""

    def sanitize_filename(self, raw_filename: str) -> str:
        """Produce a safe metadata filename free of path traversal components."""
        ...

    def validate_pre_ingest(
        self,
        *,
        safe_filename: str,
        declared_mime_type: str | None,
        declared_size_bytes: int | None,
    ) -> None:
        """Validate obvious request-level invariants before writing to temporary storage."""
        ...

    def validate_detected_format(
        self,
        *,
        safe_filename: str,
        declared_mime_type: str | None,
        detected_format: AudioFormat,
    ) -> None:
        """Validate detected format against allowlist, filename extension, and declared MIME."""
        ...

    def validate_metadata(
        self,
        *,
        file_size_bytes: int,
        metadata: AudioMetadata,
    ) -> None:
        """Validate extracted audio metadata against size and duration limits."""
        ...
