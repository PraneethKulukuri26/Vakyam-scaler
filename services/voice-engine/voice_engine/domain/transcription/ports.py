"""Domain port contract implemented by all STT provider adapters."""

from typing import Protocol

from voice_engine.domain.audio.entities import AudioInput
from voice_engine.domain.transcription.entities import ProviderTranscript
from voice_engine.domain.transcription.schemas import (
    ProviderCapabilities,
    TranscriptionOptions,
)


class STTProvider(Protocol):
    """Provider-independent Speech-to-Text adapter interface."""

    @property
    def capabilities(self) -> ProviderCapabilities:
        """Declare capabilities supported by this provider implementation."""
        ...

    async def transcribe(
        self,
        audio: AudioInput,
        options: TranscriptionOptions | None = None,
    ) -> ProviderTranscript:
        """Transcribe validated AudioInput and return a canonical ProviderTranscript."""
        ...
