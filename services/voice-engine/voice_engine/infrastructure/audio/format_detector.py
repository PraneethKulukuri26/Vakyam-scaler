"""Content-based audio container/format detection using magic-byte signatures."""

from pathlib import Path

from voice_engine.domain.audio.exceptions import (
    AudioStorageError,
    UnsupportedAudioFormatError,
)
from voice_engine.domain.audio.value_objects import (
    AudioFormat,
    AudioStorageRef,
    DetectedFormat,
)

_MP4_AUDIO_BRANDS: frozenset[bytes] = frozenset(
    {
        b"M4A ",
        b"M4B ",
        b"mp42",
        b"isom",
        b"iso2",
        b"mp41",
        b"F4A ",
        b"3gp4",
        b"3gp5",
    }
)


def _is_valid_mpeg_frame_header(header: bytes) -> bool:
    """Validate a 4-byte MPEG audio frame header (MP3)."""
    if len(header) < 4:
        return False
    b0, b1, b2, _ = header[0], header[1], header[2], header[3]
    if b0 != 0xFF or (b1 & 0xE0) != 0xE0:
        return False
    version_bits = (b1 >> 3) & 0x03
    layer_bits = (b1 >> 1) & 0x03
    bitrate_idx = (b2 >> 4) & 0x0F
    sample_rate_idx = (b2 >> 2) & 0x03
    return (
        version_bits != 0x01
        and layer_bits != 0x00
        and bitrate_idx not in (0x00, 0x0F)
        and sample_rate_idx != 0x03
    )


def _has_valid_id3v2_header(header: bytes) -> bool:
    """Check whether header starts with a structurally valid ID3v2 tag."""
    if len(header) < 10 or header[:3] != b"ID3":
        return False
    major_version = header[3]
    minor_version = header[4]
    size_bytes = header[6:10]
    return (
        major_version in (2, 3, 4)
        and minor_version == 0
        and all((byte & 0x80) == 0 for byte in size_bytes)
    )


class MagicByteFormatDetector:
    """Detects WAV, MP3, M4A, and FLAC by inspecting file header bytes."""

    def detect(self, ref: AudioStorageRef) -> DetectedFormat:
        """Inspect header bytes of a stored audio file and return its DetectedFormat."""
        path = Path(ref.location)
        try:
            with path.open("rb") as handle:
                header = handle.read(64)
        except OSError as exc:
            raise AudioStorageError("Unable to read stored audio for format detection.") from exc

        if len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WAVE":
            return DetectedFormat(format=AudioFormat.WAV, mime_type="audio/wav")

        if len(header) >= 4 and header[:4] == b"fLaC":
            return DetectedFormat(format=AudioFormat.FLAC, mime_type="audio/flac")

        if len(header) >= 12 and header[4:8] == b"ftyp" and header[8:12] in _MP4_AUDIO_BRANDS:
            return DetectedFormat(format=AudioFormat.M4A, mime_type="audio/mp4")

        if _has_valid_id3v2_header(header) or _is_valid_mpeg_frame_header(header):
            return DetectedFormat(format=AudioFormat.MP3, mime_type="audio/mpeg")

        raise UnsupportedAudioFormatError(
            "Audio content signature does not match any supported format."
        )
