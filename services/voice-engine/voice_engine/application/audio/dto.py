"""Application DTOs for audio ingestion."""

from dataclasses import dataclass
from typing import BinaryIO


@dataclass(frozen=True)
class IncomingAudioDTO:
    """Transport-agnostic representation of an incoming audio stream."""

    stream: BinaryIO
    original_filename: str
    declared_mime_type: str | None = None
    declared_size_bytes: int | None = None
