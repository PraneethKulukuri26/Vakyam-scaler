"""Durable local recording storage using deterministic staging and O_EXCL write locks."""

import hashlib
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path, PurePosixPath
from threading import Lock
from typing import BinaryIO

from voice_engine.application.recordings.dto import StoredRecordingBlob
from voice_engine.domain.audio.exceptions import AudioFileTooLargeError, EmptyAudioError
from voice_engine.domain.recordings.exceptions import (
    RecordingStorageError,
    RecordingWriteConflictError,
)

_CHUNK_SIZE = 65536


class LocalDurableRecordingStorage:
    """Stores durable recording blobs cleanly separated from ephemeral STT temp files."""

    def __init__(self, base_directory: Path) -> None:
        self._base_dir = base_directory
        self._active_lock = Lock()
        self._active_writes: set[str] = set()

    def _ensure_base_dir(self) -> Path:
        try:
            self._base_dir.mkdir(parents=True, exist_ok=True)
            return self._base_dir.resolve()
        except OSError as exc:
            raise RecordingStorageError("Recording storage directory is unavailable.") from exc

    @staticmethod
    def normalize_storage_key(storage_key: str) -> str:
        """Validate a normalized POSIX storage key without path traversal or null bytes."""
        cleaned = (storage_key or "").strip().replace("\\", "/")
        if not cleaned or "\x00" in cleaned or cleaned.startswith("/"):
            raise RecordingStorageError("Invalid recording storage key.")
        parts = PurePosixPath(cleaned).parts
        if any(part in {"", ".", ".."} for part in parts):
            raise RecordingStorageError("Storage key contains illegal path traversal segments.")
        return "/".join(parts)

    def resolve_contained_paths(self, storage_key: str) -> tuple[Path, Path]:
        """Resolve both final blob path and `<storage_key>.part` within base directory."""
        normalized = self.normalize_storage_key(storage_key)
        base_resolved = self._ensure_base_dir()
        final_path = (base_resolved / normalized).resolve()
        part_path = (base_resolved / f"{normalized}.part").resolve()

        if not final_path.is_relative_to(base_resolved) or final_path == base_resolved:
            raise RecordingStorageError("Resolved recording path escaped storage boundary.")
        if not part_path.is_relative_to(base_resolved) or part_path == base_resolved:
            raise RecordingStorageError("Resolved staging path escaped storage boundary.")
        if final_path.parent != part_path.parent:
            raise RecordingStorageError("Staging path parent must match final path parent.")

        return final_path, part_path

    async def save_stream(
        self,
        stream: BinaryIO,
        *,
        storage_key: str,
        max_bytes: int,
    ) -> StoredRecordingBlob:
        """Stream bytes via `<storage_key>.part` using O_EXCL and atomic os.replace()."""
        normalized = self.normalize_storage_key(storage_key)
        final_path, part_path = self.resolve_contained_paths(normalized)

        with self._active_lock:
            if normalized in self._active_writes or final_path.exists():
                raise RecordingWriteConflictError()
            self._active_writes.add(normalized)

        created_part = False
        handle: BinaryIO | None = None
        digest = hashlib.sha256()
        total_bytes = 0

        try:
            final_path.parent.mkdir(parents=True, exist_ok=True)
            try:
                fd = os.open(part_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                created_part = True
            except FileExistsError as exc:
                raise RecordingWriteConflictError() from exc

            handle = os.fdopen(fd, "wb")
            while True:
                chunk = stream.read(_CHUNK_SIZE)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > max_bytes:
                    raise AudioFileTooLargeError(
                        f"Audio file exceeds maximum size of {max_bytes} bytes."
                    )
                digest.update(chunk)
                handle.write(chunk)

            handle.flush()
            handle.close()
            handle = None

            if total_bytes == 0:
                raise EmptyAudioError()

            os.replace(part_path, final_path)
            created_part = False
            return StoredRecordingBlob(
                storage_key=normalized,
                file_size_bytes=total_bytes,
                sha256=digest.hexdigest(),
            )
        except (RecordingWriteConflictError, AudioFileTooLargeError, EmptyAudioError):
            if handle is not None:
                handle.close()
                handle = None
            if created_part:
                part_path.unlink(missing_ok=True)
            raise
        except OSError as exc:
            if handle is not None:
                handle.close()
                handle = None
            if created_part:
                part_path.unlink(missing_ok=True)
            raise RecordingStorageError("Failed to write audio to durable storage.") from exc
        except Exception:
            if handle is not None:
                handle.close()
                handle = None
            if created_part:
                part_path.unlink(missing_ok=True)
            raise
        finally:
            if handle is not None:
                handle.close()
            if created_part:
                part_path.unlink(missing_ok=True)
            with self._active_lock:
                self._active_writes.discard(normalized)

    @asynccontextmanager
    async def open(self, storage_key: str) -> AsyncIterator[BinaryIO]:
        """Open a finalized recording blob read-only and close handle cleanly on exit."""
        final_path, _ = self.resolve_contained_paths(storage_key)
        try:
            handle = final_path.open("rb")
        except OSError as exc:
            raise RecordingStorageError("Stored recording audio could not be opened.") from exc

        try:
            yield handle
        finally:
            handle.close()

    async def delete(self, storage_key: str) -> None:
        """Idempotently delete both finalized blob and `<storage_key>.part` staging file."""
        final_path, part_path = self.resolve_contained_paths(storage_key)
        try:
            final_path.unlink(missing_ok=True)
            part_path.unlink(missing_ok=True)
        except OSError as exc:
            raise RecordingStorageError("Failed to remove stored recording blob.") from exc

    async def exists(self, storage_key: str) -> bool:
        """Return True iff the finalized recording blob exists in durable storage."""
        final_path, _ = self.resolve_contained_paths(storage_key)
        return final_path.is_file()
