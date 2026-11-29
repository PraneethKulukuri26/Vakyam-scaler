"""Unit tests for audio format detection and policy validation rules."""

from pathlib import Path

import pytest
from voice_engine.domain.audio.exceptions import (
    AudioDurationExceededError,
    AudioFileTooLargeError,
    AudioFormatMismatchError,
    EmptyAudioError,
    UnsupportedAudioFormatError,
)
from voice_engine.domain.audio.value_objects import AudioFormat, AudioMetadata, AudioStorageRef
from voice_engine.infrastructure.audio.format_detector import MagicByteFormatDetector
from voice_engine.infrastructure.audio.validator import AudioPolicyValidator

from tests.audio_fixtures import (
    build_flac_bytes,
    build_m4a_bytes,
    build_mp3_bytes,
    build_wav_bytes,
)


def _ref_from_bytes(tmp_path: Path, name: str, data: bytes) -> AudioStorageRef:
    path = tmp_path / name
    path.write_bytes(data)
    return AudioStorageRef(
        storage_id=name,
        location=str(path),
        file_size_bytes=len(data),
        sha256="0" * 64,
    )


def test_format_detector_identifies_all_supported_signatures(tmp_path: Path) -> None:
    detector = MagicByteFormatDetector()

    wav_ref = _ref_from_bytes(tmp_path, "a.bin", build_wav_bytes())
    mp3_ref = _ref_from_bytes(tmp_path, "b.bin", build_mp3_bytes())
    flac_ref = _ref_from_bytes(tmp_path, "c.bin", build_flac_bytes())
    m4a_ref = _ref_from_bytes(tmp_path, "d.bin", build_m4a_bytes())

    assert detector.detect(wav_ref).format == AudioFormat.WAV
    assert detector.detect(mp3_ref).format == AudioFormat.MP3
    assert detector.detect(flac_ref).format == AudioFormat.FLAC
    assert detector.detect(m4a_ref).format == AudioFormat.M4A


def test_format_detector_rejects_arbitrary_non_audio_content(tmp_path: Path) -> None:
    detector = MagicByteFormatDetector()
    ref = _ref_from_bytes(tmp_path, "fake.wav", b"Not a real audio file at all")

    with pytest.raises(UnsupportedAudioFormatError):
        detector.detect(ref)


def test_validator_rejects_unsupported_extension_and_mime() -> None:
    validator = AudioPolicyValidator(
        allowed_formats=["wav", "mp3", "m4a", "flac"],
        max_file_size_bytes=1024 * 1024,
        max_duration_ms=30000,
    )

    with pytest.raises(UnsupportedAudioFormatError):
        validator.validate_pre_ingest(
            safe_filename="notes.ogg",
            declared_mime_type="audio/ogg",
            declared_size_bytes=100,
        )

    with pytest.raises(UnsupportedAudioFormatError):
        validator.validate_pre_ingest(
            safe_filename="sample.wav",
            declared_mime_type="text/plain",
            declared_size_bytes=100,
        )


def test_validator_rejects_empty_and_oversized_declared_inputs() -> None:
    validator = AudioPolicyValidator(
        allowed_formats=["wav"],
        max_file_size_bytes=1000,
        max_duration_ms=30000,
    )

    with pytest.raises(EmptyAudioError):
        validator.validate_pre_ingest(
            safe_filename="empty.wav",
            declared_mime_type="audio/wav",
            declared_size_bytes=0,
        )

    with pytest.raises(AudioFileTooLargeError):
        validator.validate_pre_ingest(
            safe_filename="big.wav",
            declared_mime_type="audio/wav",
            declared_size_bytes=1001,
        )


def test_validator_rejects_extension_and_mime_mismatch() -> None:
    validator = AudioPolicyValidator(
        allowed_formats=["wav", "mp3", "m4a", "flac"],
        max_file_size_bytes=1024 * 1024,
        max_duration_ms=30000,
    )

    with pytest.raises(AudioFormatMismatchError, match="extension"):
        validator.validate_detected_format(
            safe_filename="disguised.mp3",
            declared_mime_type=None,
            detected_format=AudioFormat.WAV,
        )

    with pytest.raises(AudioFormatMismatchError, match="MIME"):
        validator.validate_detected_format(
            safe_filename="audio.wav",
            declared_mime_type="audio/mpeg",
            detected_format=AudioFormat.WAV,
        )


def test_validator_enforces_duration_limit() -> None:
    validator = AudioPolicyValidator(
        allowed_formats=["wav"],
        max_file_size_bytes=1024 * 1024,
        max_duration_ms=5000,
    )

    with pytest.raises(AudioDurationExceededError):
        validator.validate_metadata(
            file_size_bytes=512,
            metadata=AudioMetadata(
                duration_ms=5001,
                sample_rate=16000,
                channels=1,
                bit_depth=16,
            ),
        )


def test_validator_sanitizes_traversal_filenames() -> None:
    validator = AudioPolicyValidator(
        allowed_formats=["wav"],
        max_file_size_bytes=1024,
        max_duration_ms=5000,
    )

    assert validator.sanitize_filename("../../etc/passwd.wav") == "passwd.wav"
    assert validator.sanitize_filename(r"C:\Users\secret\..\..\clip.wav") == "clip.wav"
    assert validator.sanitize_filename("...hidden\x00name?.wav") == "hiddenname_.wav"
    assert validator.sanitize_filename("") == "unnamed_audio"
