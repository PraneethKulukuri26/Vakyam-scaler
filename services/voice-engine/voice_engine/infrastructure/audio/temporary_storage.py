"""Safe local temporary storage for incoming audio streams."""

import hashlib
import re
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import BinaryIO
from uuid import uuid4

from voice_engine.domain.audio.exceptions import (
    AudioFileTooLargeError,
    AudioStorageError,
    EmptyAudioError,
)
from voice_engine.domain.audio.value_objects import AudioStorageRef

_SAFE_SUFFIX_RE = re.compile(r"^\.[a-z0-9]{1,8}$")
_TEMP_AUDIO_FILE_RE = re.compile(r"^aud_[0-9a-f]{32}(\.[a-z0-9]{1,8})?$")
_CHUNK_SIZE = 65536


class LocalTemporaryAudioStorage:
    """Stores incoming audio streams under server-controlled unique filenames.

    Never trusts client filenames for storage paths and isolates concurrent files
    via UUID-based names. Errors omit raw host filesystem paths.
    """

    def __init__(self, base_directory: Path) -> None:
        self._base_dir = base_directory

    def _ensure_base_dir(self) -> Path:
        try:
            self._base_dir.mkdir(parents=True, exist_ok=True)
            return self._base_dir.resolve()
        except OSError as exc:
            raise AudioStorageError("Temporary audio storage directory is unavailable.") from exc

    async def save_stream(
        self,
        stream: BinaryIO,
        *,
        suffix: str = "",
        max_bytes: int,
    ) -> AudioStorageRef:
        """Stream bytes to a unique temporary file, enforcing byte limit and computing SHA-256."""
        resolved_base = self._ensure_base_dir()
        safe_suffix = suffix.lower() if _SAFE_SUFFIX_RE.match(suffix.lower()) else ""
        storage_id = f"aud_{uuid4().hex}{safe_suffix}"
        target_path = (resolved_base / storage_id).resolve()

        if target_path.parent != resolved_base:
            raise AudioStorageError("Resolved storage location escaped temporary directory.")

        digest = hashlib.sha256()
        total_bytes = 0

        try:
            with target_path.open("wb") as handle:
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
        except AudioFileTooLargeError:
            target_path.unlink(missing_ok=True)
            raise
        except OSError as exc:
            target_path.unlink(missing_ok=True)
            raise AudioStorageError("Failed to write audio to temporary storage.") from exc

        if total_bytes == 0:
            target_path.unlink(missing_ok=True)
            raise EmptyAudioError()

        return AudioStorageRef(
            storage_id=storage_id,
            location=str(target_path),
            file_size_bytes=total_bytes,
            sha256=digest.hexdigest(),
            cleanup_owner="caller",
        )

    @asynccontextmanager
    async def open(self, ref: AudioStorageRef) -> AsyncIterator[BinaryIO]:
        """Open a stored temporary audio file read-only and guarantee handle closure."""
        try:
            resolved_base = self._base_dir.resolve()
            target_path = Path(ref.location).resolve()
            if target_path.parent != resolved_base:
                raise AudioStorageError("Refused to read path outside temporary storage.")
            handle = target_path.open("rb")
        except AudioStorageError:
            raise
        except OSError as exc:
            raise AudioStorageError("Failed to open stored audio for reading.") from exc

        try:
            yield handle
        finally:
            handle.close()

    async def delete(self, ref: AudioStorageRef) -> None:
        """Delete the stored temporary file safely if it still exists."""
        try:
            resolved_base = self._base_dir.resolve()
            target_path = Path(ref.location).resolve()
            if target_path.parent != resolved_base:
                raise AudioStorageError("Refused to delete path outside temporary storage.")
            target_path.unlink(missing_ok=True)
        except AudioStorageError:
            raise
        except OSError as exc:
            raise AudioStorageError("Failed to clean up temporary audio file.") from exc

    def check_writable(self) -> bool:
        """Verify temporary storage exists and accepts write/delete probes."""
        probe_path: Path | None = None
        try:
            resolved_base = self._ensure_base_dir()
            probe_path = resolved_base / f".probe_{uuid4().hex}"
            probe_path.write_bytes(b"")
            return True
        except (AudioStorageError, OSError):
            return False
        finally:
            if probe_path is not None:
                try:
                    probe_path.unlink(missing_ok=True)
                except OSError:
                    pass

    def cleanup_stale_files(self, *, max_age_seconds: int) -> int:
        """Remove stale Voice Engine temporary audio files older than retention.

        Only regular non-symlink files matching ``aud_<uuid>[.<ext>]`` inside the
        configured temporary directory are eligible for removal.
        """
        if max_age_seconds < 0:
            raise ValueError("max_age_seconds must be non-negative.")
        if not self._base_dir.exists():
            return 0

        try:
            resolved_base = self._base_dir.resolve()
        except OSError:
            return 0

        cutoff_timestamp = time.time() - max_age_seconds
        removed = 0
        try:
            entries = list(resolved_base.iterdir())
        except OSError:
            return 0

        for entry in entries:
            try:
                if entry.is_symlink() or not entry.is_file():
                    continue
                if _TEMP_AUDIO_FILE_RE.fullmatch(entry.name) is None:
                    continue
                if entry.stat().st_mtime <= cutoff_timestamp:
                    entry.unlink(missing_ok=True)
                    removed += 1
            except OSError:
                continue

        return removed
