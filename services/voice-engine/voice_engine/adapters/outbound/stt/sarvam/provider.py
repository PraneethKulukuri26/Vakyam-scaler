"""Sarvam Saaras v4 implementation of the provider-independent STTProvider contract."""

import time

from voice_engine.adapters.outbound.stt.sarvam.client import SarvamClient
from voice_engine.adapters.outbound.stt.sarvam.mapper import (
    map_language_to_sarvam,
    map_mode_to_sarvam,
    map_sarvam_response,
)
from voice_engine.application.audio.ports import AudioStorageReader
from voice_engine.domain.audio.entities import AudioInput
from voice_engine.domain.transcription.entities import ProviderTranscript
from voice_engine.domain.transcription.exceptions import ProviderInvalidRequestError
from voice_engine.domain.transcription.schemas import (
    ProviderCapabilities,
    TranscriptionMode,
    TranscriptionOptions,
)

SARVAM_SYNC_MAX_DURATION_MS = 30_000
SARVAM_MAX_KEYTERMS = 50
SARVAM_MAX_KEYTERM_LENGTH = 64


class SarvamProvider:
    """Outbound adapter translating STTProvider calls to Sarvam Saaras v4 REST API."""

    def __init__(
        self,
        *,
        client: SarvamClient,
        storage_reader: AudioStorageReader,
    ) -> None:
        self._client = client
        self._storage_reader = storage_reader
        self._capabilities = ProviderCapabilities(
            provider_name="sarvam",
            model=client.model,
            supports_auto_language=True,
            supports_segments=True,
            supports_vocabulary_hints=True,
            max_duration_ms=SARVAM_SYNC_MAX_DURATION_MS,
            supported_modes=frozenset(
                {
                    TranscriptionMode.TRANSCRIBE,
                    TranscriptionMode.VERBATIM,
                    TranscriptionMode.CODEMIX,
                    TranscriptionMode.TRANSLITERATE,
                    TranscriptionMode.TRANSLATE,
                }
            ),
        )

    @property
    def capabilities(self) -> ProviderCapabilities:
        """Return explicit Sarvam Saaras v4 capability metadata."""
        return self._capabilities

    async def transcribe(
        self,
        audio: AudioInput,
        options: TranscriptionOptions | None = None,
    ) -> ProviderTranscript:
        """Transcribe AudioInput via Sarvam without owning or deleting the stored audio."""
        active_options = options or TranscriptionOptions()

        if active_options.mode not in self._capabilities.supported_modes:
            raise ProviderInvalidRequestError(
                f"Mode '{active_options.mode}' is not supported by Sarvam provider."
            )

        max_ms = self._capabilities.max_duration_ms
        if max_ms is not None and audio.duration_ms is not None and audio.duration_ms > max_ms:
            raise ProviderInvalidRequestError(
                f"Audio duration ({audio.duration_ms} ms) exceeds provider synchronous "
                f"limit ({max_ms} ms); longer audio requires a future long-audio provider "
                "strategy.",
                details={
                    "max_duration_ms": max_ms,
                    "audio_duration_ms": audio.duration_ms,
                },
            )

        keyterms = self._validate_vocabulary_hints(active_options.vocabulary_hints)
        sarvam_language = map_language_to_sarvam(
            active_options.language,
            auto_detect_language=active_options.auto_detect_language,
        )
        sarvam_mode = map_mode_to_sarvam(active_options.mode)

        start = time.perf_counter()
        async with self._storage_reader.open(audio.file_reference) as audio_stream:
            payload = await self._client.transcribe_file(
                file_stream=audio_stream,
                filename=audio.original_filename,
                mime_type=audio.mime_type,
                mode=sarvam_mode,
                language_code=sarvam_language,
                with_timestamps=active_options.include_segments,
                keyterms=keyterms,
            )
        latency_ms = max(0, round((time.perf_counter() - start) * 1000))

        return map_sarvam_response(
            payload,
            model=self._client.model,
            latency_ms=latency_ms,
        )

    @staticmethod
    def _validate_vocabulary_hints(hints: tuple[str, ...] | None) -> tuple[str, ...] | None:
        if not hints:
            return None
        cleaned = tuple(term.strip() for term in hints if term.strip())
        if not cleaned:
            return None
        if len(cleaned) > SARVAM_MAX_KEYTERMS:
            raise ProviderInvalidRequestError(
                f"Sarvam supports at most {SARVAM_MAX_KEYTERMS} vocabulary hints per request."
            )
        for term in cleaned:
            if len(term) > SARVAM_MAX_KEYTERM_LENGTH:
                raise ProviderInvalidRequestError(
                    f"Each Sarvam vocabulary hint must be <= {SARVAM_MAX_KEYTERM_LENGTH} chars."
                )
        return cleaned
