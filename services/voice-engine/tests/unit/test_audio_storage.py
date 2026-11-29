"""Unit tests for safe temporary audio storage and lifecycle cleanup."""

import asyncio
import hashlib
import io
from pathlib import Path

import pytest
from voice_engine.domain.audio.exceptions import (
    AudioFileTooLargeError,
    AudioStorageError,
    EmptyAudioError,
)
from voice_engine.domain.audio.value_objects import AudioStorageRef
from voice_engine.infrastructure.audio.temporary_storage import LocalTemporaryAudioStorage


@pytest.mark.asyncio
async def test_storage_creates_unique_server_controlled_filenames_and_deletes(
    tmp_path: Path,
) -> None:
    storage = LocalTemporaryAudioStorage(tmp_path / "audio-tmp")
    payload = b"RIFF\x00\x00\x00\x00WAVEdata"

    ref1 = await storage.save_stream(io.BytesIO(payload), suffix=".wav", max_bytes=1024)
    ref2 = await storage.save_stream(io.BytesIO(payload), suffix=".wav", max_bytes=1024)

    assert ref1.storage_id != ref2.storage_id
    assert ref1.location != ref2.location
    assert ref1.sha256 == hashlib.sha256(payload).hexdigest()
    assert Path(ref1.location).exists()
    assert Path(ref2.location).exists()

    # Deleting one file does not affect the concurrent second file.
    await storage.delete(ref1)
    assert not Path(ref1.location).exists()
    assert Path(ref2.location).exists()

    await storage.delete(ref2)
    assert not Path(ref2.location).exists()


@pytest.mark.asyncio
async def test_storage_rejects_empty_and_oversized_streams_without_leaking_files(
    tmp_path: Path,
) -> None:
    temp_dir = tmp_path / "audio-tmp"
    storage = LocalTemporaryAudioStorage(temp_dir)

    with pytest.raises(EmptyAudioError):
        await storage.save_stream(io.BytesIO(b""), suffix=".wav", max_bytes=1024)

    with pytest.raises(AudioFileTooLargeError):
        await storage.save_stream(io.BytesIO(b"a" * 2048), suffix=".wav", max_bytes=1024)

    assert list(temp_dir.iterdir()) == []


@pytest.mark.asyncio
async def test_storage_prevents_path_traversal_on_suffix_and_delete(tmp_path: Path) -> None:
    temp_dir = tmp_path / "audio-tmp"
    storage = LocalTemporaryAudioStorage(temp_dir)

    ref = await storage.save_stream(
        io.BytesIO(b"12345"),
        suffix="/../../escape.wav",
        max_bytes=1024,
    )
    assert Path(ref.location).parent == temp_dir.resolve()
    await storage.delete(ref)

    outside_file = tmp_path / "keep_me.txt"
    outside_file.write_text("do not delete", encoding="utf-8")
    malicious_ref = AudioStorageRef(
        storage_id="escape",
        location=str(outside_file),
        file_size_bytes=13,
        sha256="0" * 64,
    )
    with pytest.raises(AudioStorageError, match="outside temporary storage"):
        await storage.delete(malicious_ref)
    assert outside_file.exists()


@pytest.mark.asyncio
async def test_storage_concurrent_writes_stay_isolated(tmp_path: Path) -> None:
    temp_dir = tmp_path / "audio-tmp"
    storage = LocalTemporaryAudioStorage(temp_dir)

    refs = await asyncio.gather(
        *[
            storage.save_stream(
                io.BytesIO(f"audio-payload-{idx}".encode()),
                suffix=".wav",
                max_bytes=1024,
            )
            for idx in range(5)
        ]
    )
    assert len({r.storage_id for r in refs}) == 5
    for ref in refs:
        assert Path(ref.location).exists()
        await storage.delete(ref)
    assert list(temp_dir.iterdir()) == []


@pytest.mark.asyncio
async def test_storage_handles_permission_or_io_failure_without_exposing_path(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret_dir = tmp_path / "secret_host_dir"
    storage = LocalTemporaryAudioStorage(secret_dir)

    def _raise_perm(*args, **kwargs):
        raise PermissionError("access denied to secret_host_dir")

    monkeypatch.setattr(Path, "mkdir", _raise_perm)

    with pytest.raises(AudioStorageError) as exc_info:
        await storage.save_stream(io.BytesIO(b"1234"), suffix=".wav", max_bytes=1024)

    assert "secret_host_dir" not in exc_info.value.message
