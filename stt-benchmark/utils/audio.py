"""Audio input validation, metadata extraction, and optional preprocessing."""

from __future__ import annotations

import shutil
import subprocess
import wave
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, Optional

import mutagen

from utils.file_utils import calculate_sha256

PRIMARY_AUDIO_FORMATS = {".wav", ".mp3", ".m4a", ".flac"}
# Formats documented as accepted by both Sarvam REST STT and Groq Whisper STT.
COMMON_SUPPORTED_FORMATS = PRIMARY_AUDIO_FORMATS | {".ogg", ".webm", ".mp4"}


class AudioValidationError(ValueError):
    """Raised when an input audio file fails validation."""


@dataclass(frozen=True)
class AudioMetadata:
    """Immutable metadata describing a validated audio input file."""

    filename: str
    file_path: str
    format: str
    file_size_bytes: int
    file_size_mb: float
    sha256: str
    duration_seconds: Optional[float] = None
    sample_rate_hz: Optional[int] = None
    channels: Optional[int] = None
    bit_depth: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable dictionary representation."""
        return asdict(self)


def _extract_wav_properties(path: Path) -> Dict[str, Optional[float | int]]:
    """Extract metadata from a PCM WAV file using the standard-library wave module."""
    with wave.open(str(path), "rb") as wav_file:
        channels = wav_file.getnchannels()
        sample_rate = wav_file.getframerate()
        sample_width = wav_file.getsampwidth()
        frame_count = wav_file.getnframes()

    duration = round(frame_count / sample_rate, 3) if sample_rate > 0 else None
    return {
        "duration_seconds": duration,
        "sample_rate_hz": sample_rate or None,
        "channels": channels or None,
        "bit_depth": (sample_width * 8) if sample_width else None,
    }


def _extract_mutagen_properties(path: Path) -> Dict[str, Optional[float | int]]:
    """Extract duration and stream properties via mutagen when available."""
    parsed = mutagen.File(str(path))
    if parsed is None or parsed.info is None:
        return {
            "duration_seconds": None,
            "sample_rate_hz": None,
            "channels": None,
            "bit_depth": None,
        }

    info = parsed.info
    duration = getattr(info, "length", None)
    sample_rate = getattr(info, "sample_rate", None)
    channels = getattr(info, "channels", None)
    bit_depth = getattr(info, "bits_per_sample", None)

    return {
        "duration_seconds": round(float(duration), 3) if duration is not None else None,
        "sample_rate_hz": int(sample_rate) if sample_rate is not None else None,
        "channels": int(channels) if channels is not None else None,
        "bit_depth": int(bit_depth) if bit_depth is not None else None,
    }


def _extract_audio_properties(path: Path, extension: str) -> Dict[str, Optional[float | int]]:
    """Inspect audio container/header properties without altering the file."""
    if extension == ".wav":
        try:
            return _extract_wav_properties(path)
        except (wave.Error, EOFError):
            pass

    try:
        return _extract_mutagen_properties(path)
    except Exception:
        return {
            "duration_seconds": None,
            "sample_rate_hz": None,
            "channels": None,
            "bit_depth": None,
        }


def validate_audio_file(file_path: str | Path) -> AudioMetadata:
    """Validate audio existence, readability, format, and extract metadata + SHA-256."""
    path = Path(file_path)

    if not path.exists():
        raise AudioValidationError(f"Audio file does not exist: {path}")
    if not path.is_file():
        raise AudioValidationError(f"Audio path is not a regular file: {path}")

    extension = path.suffix.lower()
    if extension not in COMMON_SUPPORTED_FORMATS:
        supported = ", ".join(sorted(COMMON_SUPPORTED_FORMATS))
        raise AudioValidationError(
            f"Unsupported audio format '{extension or '(none)'}'. "
            f"Supported formats accepted by both providers: {supported}"
        )

    try:
        with path.open("rb") as handle:
            first_byte = handle.read(1)
    except OSError as exc:
        raise AudioValidationError(f"Audio file is not readable: {path} ({exc})") from exc

    file_size_bytes = path.stat().st_size
    if file_size_bytes == 0 or not first_byte:
        raise AudioValidationError(f"Audio file is empty (0 bytes): {path}")

    sha256 = calculate_sha256(path)
    props = _extract_audio_properties(path, extension)

    return AudioMetadata(
        filename=path.name,
        file_path=str(path.resolve()),
        format=extension.lstrip("."),
        file_size_bytes=file_size_bytes,
        file_size_mb=round(file_size_bytes / (1024 * 1024), 4),
        sha256=sha256,
        duration_seconds=props["duration_seconds"],
        sample_rate_hz=props["sample_rate_hz"],
        channels=props["channels"],
        bit_depth=props["bit_depth"],
    )


def check_provider_audio_constraints(
    metadata: AudioMetadata,
    *,
    provider_name: str,
    max_duration_seconds: Optional[float] = None,
    max_file_size_bytes: Optional[int] = None,
) -> Optional[str]:
    """Check whether audio satisfies a provider's duration and size limits.

    Returns a descriptive violation message if a limit is exceeded, or None if valid.
    """
    if max_file_size_bytes is not None and metadata.file_size_bytes > max_file_size_bytes:
        limit_mb = max_file_size_bytes / (1024 * 1024)
        return (
            f"{provider_name} file size limit exceeded: {metadata.file_size_mb:.2f} MB "
            f"> {limit_mb:.2f} MB limit. Original audio was not truncated or altered."
        )

    if (
        max_duration_seconds is not None
        and metadata.duration_seconds is not None
        and metadata.duration_seconds > max_duration_seconds
    ):
        return (
            f"{provider_name} synchronous endpoint duration limit exceeded: "
            f"{metadata.duration_seconds:.2f}s > {max_duration_seconds:.2f}s limit. "
            "Original audio was not truncated or altered."
        )

    return None


def preprocess_audio_to_wav(
    source_path: str | Path,
    output_dir: str | Path,
    *,
    sample_rate: int = 16000,
    channels: int = 1,
) -> Path:
    """Explicit optional conversion to 16 kHz mono PCM WAV via ffmpeg.

    Preserves the original source file untouched and writes a separate derived WAV
    so the exact same converted audio can be sent to both providers.
    """
    src = Path(source_path)
    if not src.exists() or not src.is_file():
        raise AudioValidationError(f"Source audio file not found: {src}")

    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise RuntimeError(
            "Explicit audio preprocessing requires 'ffmpeg' on PATH, "
            "which was not found."
        )

    dest_dir = Path(output_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_path = dest_dir / f"{src.stem}_converted_{sample_rate}hz_mono.wav"

    cmd = [
        ffmpeg_bin,
        "-y",
        "-i",
        str(src),
        "-ar",
        str(sample_rate),
        "-ac",
        str(channels),
        "-c:a",
        "pcm_s16le",
        str(dest_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(
            f"ffmpeg audio conversion failed (exit {proc.returncode}): {proc.stderr.strip()}"
        )
    return dest_path
