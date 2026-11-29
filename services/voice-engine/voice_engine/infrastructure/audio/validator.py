"""Policy validation and safe filename sanitization for incoming audio."""

import re
from collections.abc import Iterable
from pathlib import PurePosixPath, PureWindowsPath

from voice_engine.domain.audio.exceptions import (
    AudioDurationExceededError,
    AudioFileTooLargeError,
    AudioFormatMismatchError,
    EmptyAudioError,
    UnsupportedAudioFormatError,
)
from voice_engine.domain.audio.value_objects import AudioFormat, AudioMetadata

CANONICAL_MIME_MAP: dict[AudioFormat, frozenset[str]] = {
    AudioFormat.WAV: frozenset({"audio/wav", "audio/x-wav", "audio/wave", "audio/vnd.wave"}),
    AudioFormat.MP3: frozenset({"audio/mpeg", "audio/mp3", "audio/x-mp3", "audio/mpeg3"}),
    AudioFormat.M4A: frozenset({"audio/mp4", "audio/x-m4a", "audio/m4a", "audio/aac"}),
    AudioFormat.FLAC: frozenset({"audio/flac", "audio/x-flac"}),
}

_SAFE_FILENAME_CHARS = re.compile(r"[^A-Za-z0-9._-]")


class AudioPolicyValidator:
    """Enforces configurable allowlist, MIME, extension, size, and duration rules."""

    def __init__(
        self,
        *,
        allowed_formats: Iterable[str],
        max_file_size_bytes: int,
        max_duration_ms: int,
    ) -> None:
        self._allowed_formats = {AudioFormat(fmt.strip().lower()) for fmt in allowed_formats}
        self._max_file_size_bytes = max_file_size_bytes
        self._max_duration_ms = max_duration_ms
        self._allowed_mime_types: frozenset[str] = frozenset().union(
            *(CANONICAL_MIME_MAP[fmt] for fmt in self._allowed_formats)
        )

    def sanitize_filename(self, raw_filename: str) -> str:
        """Strip directory paths, null bytes, and unsafe characters from filename."""
        cleaned = (raw_filename or "").replace("\x00", "").strip()
        # Strip both POSIX and Windows separators regardless of host OS.
        basename = PurePosixPath(PureWindowsPath(cleaned).name).name
        sanitized = _SAFE_FILENAME_CHARS.sub("_", basename).lstrip(".")
        if not sanitized:
            return "unnamed_audio"
        return sanitized[:128]

    def _normalize_mime(self, declared_mime_type: str | None) -> str | None:
        if not declared_mime_type:
            return None
        normalized = declared_mime_type.split(";", 1)[0].strip().lower()
        return normalized or None

    def validate_pre_ingest(
        self,
        *,
        safe_filename: str,
        declared_mime_type: str | None,
        declared_size_bytes: int | None,
    ) -> None:
        """Reject obviously invalid requests before streaming to temporary storage."""
        if declared_size_bytes is not None:
            if declared_size_bytes <= 0:
                raise EmptyAudioError()
            if declared_size_bytes > self._max_file_size_bytes:
                raise AudioFileTooLargeError(
                    f"Audio file exceeds maximum size of {self._max_file_size_bytes} bytes."
                )

        ext = self._extract_extension(safe_filename)
        if ext is not None and ext not in {fmt.value for fmt in self._allowed_formats}:
            raise UnsupportedAudioFormatError(
                f"File extension '.{ext}' is not in the supported allowlist."
            )

        mime = self._normalize_mime(declared_mime_type)
        if mime is not None and mime not in self._allowed_mime_types:
            raise UnsupportedAudioFormatError(f"Declared MIME type '{mime}' is not supported.")

    def validate_detected_format(
        self,
        *,
        safe_filename: str,
        declared_mime_type: str | None,
        detected_format: AudioFormat,
    ) -> None:
        """Verify detected format is allowed and consistent with extension and MIME type."""
        if detected_format not in self._allowed_formats:
            raise UnsupportedAudioFormatError(
                f"Detected audio format '{detected_format.value}' is not permitted."
            )

        ext = self._extract_extension(safe_filename)
        if ext is not None and ext != detected_format.value:
            raise AudioFormatMismatchError(
                f"Filename extension '.{ext}' does not match detected format "
                f"'{detected_format.value}'."
            )

        mime = self._normalize_mime(declared_mime_type)
        if mime is not None and mime not in CANONICAL_MIME_MAP[detected_format]:
            raise AudioFormatMismatchError(
                f"Declared MIME type '{mime}' does not match detected format "
                f"'{detected_format.value}'."
            )

    def validate_metadata(
        self,
        *,
        file_size_bytes: int,
        metadata: AudioMetadata,
    ) -> None:
        """Validate extracted audio size and duration against configured limits."""
        if file_size_bytes <= 0:
            raise EmptyAudioError()
        if file_size_bytes > self._max_file_size_bytes:
            raise AudioFileTooLargeError(
                f"Audio file exceeds maximum size of {self._max_file_size_bytes} bytes."
            )
        if metadata.duration_ms is not None and metadata.duration_ms > self._max_duration_ms:
            raise AudioDurationExceededError(
                f"Audio duration ({metadata.duration_ms} ms) exceeds maximum allowed "
                f"limit ({self._max_duration_ms} ms)."
            )

    @staticmethod
    def _extract_extension(filename: str) -> str | None:
        if "." not in filename:
            return None
        ext = filename.rsplit(".", 1)[-1].strip().lower()
        return ext or None
