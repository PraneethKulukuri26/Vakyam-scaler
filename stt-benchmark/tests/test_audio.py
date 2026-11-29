"""Automated tests for audio validation, metadata extraction, and SHA-256 hashing."""

from __future__ import annotations

import hashlib
import wave
from pathlib import Path

import pytest

from utils.audio import (
    AudioValidationError,
    check_provider_audio_constraints,
    validate_audio_file,
)
from utils.file_utils import calculate_sha256


def _create_pcm_wav(
    path: Path,
    *,
    sample_rate: int = 16000,
    channels: int = 1,
    sample_width: int = 2,
    duration_seconds: float = 1.0,
) -> Path:
    """Create a valid silent PCM WAV file for testing."""
    frame_count = int(sample_rate * duration_seconds)
    silence = b"\x00" * (frame_count * channels * sample_width)
    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(channels)
        wav_file.setsampwidth(sample_width)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(silence)
    return path


def test_validate_wav_audio_extracts_metadata_and_sha256(tmp_path: Path) -> None:
    wav_path = _create_pcm_wav(
        tmp_path / "sample.wav",
        sample_rate=16000,
        channels=1,
        sample_width=2,
        duration_seconds=2.5,
    )
    expected_sha = hashlib.sha256(wav_path.read_bytes()).hexdigest()

    metadata = validate_audio_file(wav_path)

    assert metadata.filename == "sample.wav"
    assert metadata.format == "wav"
    assert metadata.sha256 == expected_sha
    assert metadata.file_size_bytes == wav_path.stat().st_size
    assert metadata.duration_seconds == pytest.approx(2.5, abs=0.01)
    assert metadata.sample_rate_hz == 16000
    assert metadata.channels == 1
    assert metadata.bit_depth == 16


def test_calculate_sha256_matches_hashlib(tmp_path: Path) -> None:
    payload = b"indic-stt-benchmark-audio-bytes" * 500
    file_path = tmp_path / "sample.flac"
    file_path.write_bytes(payload)

    assert calculate_sha256(file_path, chunk_size=128) == hashlib.sha256(payload).hexdigest()


def test_validate_audio_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(AudioValidationError, match="does not exist"):
        validate_audio_file(tmp_path / "missing.wav")


def test_validate_audio_directory_raises(tmp_path: Path) -> None:
    with pytest.raises(AudioValidationError, match="not a regular file"):
        validate_audio_file(tmp_path)


def test_validate_audio_empty_file_raises(tmp_path: Path) -> None:
    empty_wav = tmp_path / "empty.wav"
    empty_wav.write_bytes(b"")

    with pytest.raises(AudioValidationError, match="empty"):
        validate_audio_file(empty_wav)


def test_validate_audio_unsupported_extension_raises(tmp_path: Path) -> None:
    bad_file = tmp_path / "notes.txt"
    bad_file.write_text("hello", encoding="utf-8")

    with pytest.raises(AudioValidationError, match="Unsupported audio format"):
        validate_audio_file(bad_file)


def test_validate_other_supported_extensions(tmp_path: Path) -> None:
    for ext in ("mp3", "m4a", "flac"):
        audio_file = tmp_path / f"clip.{ext}"
        audio_file.write_bytes(b"\x00\x01\x02\x03" * 10)
        metadata = validate_audio_file(audio_file)
        assert metadata.format == ext
        assert metadata.file_size_bytes == 40
        assert metadata.sha256 == calculate_sha256(audio_file)


def test_check_provider_audio_constraints_duration_and_size(tmp_path: Path) -> None:
    wav_path = _create_pcm_wav(tmp_path / "long.wav", duration_seconds=35.0)
    metadata = validate_audio_file(wav_path)

    duration_msg = check_provider_audio_constraints(
        metadata,
        provider_name="Sarvam Saaras v4",
        max_duration_seconds=30.0,
        max_file_size_bytes=25 * 1024 * 1024,
    )
    assert duration_msg is not None
    assert "30.00s" in duration_msg

    size_msg = check_provider_audio_constraints(
        metadata,
        provider_name="Groq Whisper",
        max_duration_seconds=None,
        max_file_size_bytes=1024,
    )
    assert size_msg is not None
    assert "file size limit exceeded" in size_msg
