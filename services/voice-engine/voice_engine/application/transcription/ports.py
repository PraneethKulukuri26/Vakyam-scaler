"""Application-layer ports required by transcription orchestration."""

from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from typing import Protocol

from voice_engine.application.audio.dto import IncomingAudioDTO
from voice_engine.domain.audio.entities import AudioInput


class AudioIngestor(Protocol):
    """Abstraction over audio ingestion with deterministic cleanup ownership."""

    def ingest_context(
        self,
        request: IncomingAudioDTO,
    ) -> AbstractAsyncContextManager[AudioInput]:
        """Ingest audio and guarantee temporary storage cleanup on context exit."""
        ...


@dataclass(frozen=True)
class AudioChunk:
    """One piece of a longer recording, cut at a pause, with its position in the original."""

    index: int
    start_ms: int
    end_ms: int
    audio: AudioInput


class AudioChunker(Protocol):
    """Splits audio longer than a provider limit into pause-aligned pieces."""

    def split(
        self,
        audio: AudioInput,
        *,
        max_chunk_ms: int,
    ) -> AbstractAsyncContextManager[tuple[AudioChunk, ...]]:
        """Yield ordered chunks no longer than `max_chunk_ms`; delete their files on exit.

        Chunks that contain only silence may be omitted, so indexes can have gaps.
        """
        ...
