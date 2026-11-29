"""Unit tests for audio metadata extraction across supported formats."""

from pathlib import Path

import pytest
from voice_engine.domain.audio.exceptions import CorruptAudioError, InvalidAudioMetadataError
from voice_engine.domain.audio.value_objects import AudioFormat, AudioMetadata, AudioStorageRef
from voice_engine.infrastructure.audio.metadata_extractor import MutagenMetadataExtractor

from tests.audio_fixtures import (
    build_flac_bytes,
    build_m4a_bytes,
    build_mp3_bytes,
    build_wav_bytes,
)


def _write_ref(tmp_path: Path, filename: str, data: bytes) -> AudioStorageRef:
    path = tmp_path / filename
    path.write_bytes(data)
    return AudioStorageRef(
        storage_id=filename,
        location=str(path),
        file_size_bytes=len(data),
        sha256="0" * 64,
    )


def test_extract_wav_metadata(tmp_path: Path) -> None:
    extractor = MutagenMetadataExtractor()
    ref = _write_ref(
        tmp_path,
        "sample.wav",
        build_wav_bytes(sample_rate=16000, channels=1, sample_width=2, duration_seconds=0.5),
    )

    meta = extractor.extract(ref, AudioFormat.WAV)
    assert meta.duration_ms == 500
    assert meta.sample_rate == 16000
    assert meta.channels == 1
    assert meta.bit_depth == 16


def test_extract_mp3_metadata_leaves_bit_depth_null(tmp_path: Path) -> None:
    extractor = MutagenMetadataExtractor()
    ref = _write_ref(tmp_path, "sample.mp3", build_mp3_bytes(frame_count=10))

    meta = extractor.extract(ref, AudioFormat.MP3)
    assert meta.duration_ms is not None and meta.duration_ms > 0
    assert meta.sample_rate == 44100
    assert meta.channels == 1
    assert meta.bit_depth is None


def test_extract_flac_metadata(tmp_path: Path) -> None:
    extractor = MutagenMetadataExtractor()
    ref = _write_ref(
        tmp_path,
        "sample.flac",
        build_flac_bytes(sample_rate=16000, channels=2, bits_per_sample=24, duration_seconds=1.0),
    )

    meta = extractor.extract(ref, AudioFormat.FLAC)
    assert meta.duration_ms == 1000
    assert meta.sample_rate == 16000
    assert meta.channels == 2
    assert meta.bit_depth == 24


def test_extract_m4a_metadata(tmp_path: Path) -> None:
    extractor = MutagenMetadataExtractor()
    ref = _write_ref(
        tmp_path,
        "sample.m4a",
        build_m4a_bytes(sample_rate=16000, channels=1, duration_seconds=1.0),
    )

    meta = extractor.extract(ref, AudioFormat.M4A)
    assert meta.duration_ms == 1000
    assert meta.sample_rate == 16000
    assert meta.channels == 1


def test_corrupt_audio_raises_corrupt_audio_error(tmp_path: Path) -> None:
    extractor = MutagenMetadataExtractor()
    corrupt_wav = _write_ref(tmp_path, "corrupt.wav", b"RIFF\x10\x00\x00\x00WAVEfmt \x00")
    corrupt_mp3 = _write_ref(
        tmp_path,
        "corrupt.mp3",
        b"ID3\x03\x00\x00\x00\x00\x00\x10" + b"\x00" * 20,
    )

    with pytest.raises(CorruptAudioError):
        extractor.extract(corrupt_wav, AudioFormat.WAV)

    with pytest.raises(CorruptAudioError):
        extractor.extract(corrupt_mp3, AudioFormat.MP3)


def test_invalid_metadata_invariants_rejected() -> None:
    with pytest.raises(InvalidAudioMetadataError):
        AudioMetadata(duration_ms=0, sample_rate=16000, channels=1, bit_depth=16)

    with pytest.raises(InvalidAudioMetadataError):
        AudioMetadata(duration_ms=500, sample_rate=-8000, channels=1, bit_depth=16)
