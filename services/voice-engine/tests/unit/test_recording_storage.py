"""Unit tests for durable recording storage, containment, O_EXCL concurrency, and inspection."""

import asyncio
import hashlib
import io
import threading
from pathlib import Path

import pytest
from voice_engine.domain.audio.exceptions import (
    AudioFileTooLargeError,
    EmptyAudioError,
    UnsupportedAudioFormatError,
)
from voice_engine.domain.audio.value_objects import AudioFormat
from voice_engine.domain.recordings.exceptions import (
    RecordingStorageError,
    RecordingWriteConflictError,
)
from voice_engine.infrastructure.audio.format_detector import MagicByteFormatDetector
from voice_engine.infrastructure.audio.metadata_extractor import MutagenMetadataExtractor
from voice_engine.infrastructure.audio.validator import AudioPolicyValidator
from voice_engine.infrastructure.recordings.audio_inspector import LocalRecordingAudioInspector
from voice_engine.infrastructure.recordings.local_storage import LocalDurableRecordingStorage

from tests.audio_fixtures import build_flac_bytes, build_m4a_bytes, build_mp3_bytes, build_wav_bytes

pytestmark = pytest.mark.unit


@pytest.mark.asyncio
async def test_storage_saves_verifies_sha256_formats_and_deletes_idempotently(
    tmp_path: Path,
) -> None:
    storage = LocalDurableRecordingStorage(tmp_path / "recordings")
    inspector = LocalRecordingAudioInspector(
        storage=storage,
        validator=AudioPolicyValidator(
            allowed_formats=["wav", "mp3", "m4a", "flac"],
            max_file_size_bytes=5_000_000,
            max_duration_ms=300_000,
        ),
        format_detector=MagicByteFormatDetector(),
        metadata_extractor=MutagenMetadataExtractor(),
    )

    samples = [
        ("wav", "clip.wav", "audio/wav", build_wav_bytes(duration_seconds=0.5), AudioFormat.WAV),
        ("mp3", "clip.mp3", "audio/mpeg", build_mp3_bytes(frame_count=10), AudioFormat.MP3),
        ("flac", "clip.flac", "audio/flac", build_flac_bytes(), AudioFormat.FLAC),
        ("m4a", "clip.m4a", "audio/mp4", build_m4a_bytes(), AudioFormat.M4A),
    ]
    for idx, (ext, name, mime, payload, expected_fmt) in enumerate(samples):
        key = f"usr_1/ws_1/rec_{idx}.{ext}"
        blob = await storage.save_stream(io.BytesIO(payload), storage_key=key, max_bytes=5_000_000)
        assert blob.file_size_bytes == len(payload)
        assert blob.sha256 == hashlib.sha256(payload).hexdigest()
        assert await storage.exists(key) is True

        inspected = inspector.inspect_and_validate(
            storage_key=key,
            file_size_bytes=blob.file_size_bytes,
            safe_filename=name,
            declared_mime_type=mime,
        )
        assert inspected.detected_format == expected_fmt
        assert inspected.duration_ms is not None and inspected.duration_ms > 0

        await storage.delete(key)
        assert await storage.exists(key) is False
        # Idempotent second delete
        await storage.delete(key)


@pytest.mark.asyncio
async def test_storage_rejects_traversal_oversize_empty_and_cleans_part_files(
    tmp_path: Path,
) -> None:
    storage = LocalDurableRecordingStorage(tmp_path / "recordings")

    for bad_key in ("../escape.wav", "/abs/path.wav", "usr/../../x.wav", "a\x00b.wav", ""):
        with pytest.raises(RecordingStorageError):
            await storage.save_stream(io.BytesIO(b"123"), storage_key=bad_key, max_bytes=1024)

    with pytest.raises(EmptyAudioError):
        await storage.save_stream(
            io.BytesIO(b""), storage_key="usr_1/ws_1/empty.wav", max_bytes=1024
        )
    assert not (tmp_path / "recordings" / "usr_1" / "ws_1" / "empty.wav.part").exists()

    with pytest.raises(AudioFileTooLargeError):
        await storage.save_stream(
            io.BytesIO(b"A" * 200),
            storage_key="usr_1/ws_1/big.wav",
            max_bytes=100,
        )
    assert not (tmp_path / "recordings" / "usr_1" / "ws_1" / "big.wav").exists()
    assert not (tmp_path / "recordings" / "usr_1" / "ws_1" / "big.wav.part").exists()

    # Deterministic interrupted .part cleanup knowing only storage_key
    key = "usr_1/ws_1/interrupted.wav"
    _, part_path = storage.resolve_contained_paths(key)
    part_path.parent.mkdir(parents=True, exist_ok=True)
    part_path.write_bytes(b"partial-bytes")
    await storage.delete(key)
    assert not part_path.exists()


@pytest.mark.asyncio
async def test_storage_rejects_simultaneous_same_key_writes_and_invalid_content(
    tmp_path: Path,
) -> None:
    storage = LocalDurableRecordingStorage(tmp_path / "recordings")
    wav_payload = build_wav_bytes(duration_seconds=0.5)
    key = "usr_1/ws_1/concurrent.wav"

    writer_started = threading.Event()
    allow_writer_finish = threading.Event()

    class _SlowBlockingStream:
        def __init__(self, data: bytes) -> None:
            self._data = data
            self._pos = 0

        def read(self, n: int = -1) -> bytes:
            if self._pos == 0:
                self._pos = min(len(self._data), max(1, n // 2))
                return self._data[: self._pos]
            writer_started.set()
            assert allow_writer_finish.wait(timeout=5.0)
            rest = self._data[self._pos :]
            self._pos = len(self._data)
            return rest

    first_task = asyncio.create_task(
        asyncio.to_thread(
            lambda: asyncio.run(
                storage.save_stream(
                    _SlowBlockingStream(wav_payload),
                    storage_key=key,
                    max_bytes=1_000_000,
                )
            )
        )
    )
    assert await asyncio.to_thread(writer_started.wait, 5.0)

    # Second simultaneous writer targeting identical storage_key must fail without touching .part
    with pytest.raises(RecordingWriteConflictError):
        await storage.save_stream(
            io.BytesIO(b"corrupt-overwrite"),
            storage_key=key,
            max_bytes=1_000_000,
        )

    allow_writer_finish.set()
    blob = await first_task
    assert blob.sha256 == hashlib.sha256(wav_payload).hexdigest()

    # Overwriting already finalized key must also reject
    with pytest.raises(RecordingWriteConflictError):
        await storage.save_stream(io.BytesIO(wav_payload), storage_key=key, max_bytes=1_000_000)

    # Unsupported binary content must be rejected cleanly by inspector
    bad_key = "usr_1/ws_1/fake.wav"
    bad_blob = await storage.save_stream(
        io.BytesIO(b"NOT_REAL_AUDIO"), storage_key=bad_key, max_bytes=1024
    )
    inspector = LocalRecordingAudioInspector(
        storage=storage,
        validator=AudioPolicyValidator(
            allowed_formats=["wav"],
            max_file_size_bytes=1024,
            max_duration_ms=300_000,
        ),
        format_detector=MagicByteFormatDetector(),
        metadata_extractor=MutagenMetadataExtractor(),
    )
    with pytest.raises(UnsupportedAudioFormatError):
        inspector.inspect_and_validate(
            storage_key=bad_key,
            file_size_bytes=bad_blob.file_size_bytes,
            safe_filename="fake.wav",
            declared_mime_type="audio/wav",
        )
