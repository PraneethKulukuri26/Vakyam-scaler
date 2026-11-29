"""Provider-independent transcription orchestration use case."""

import asyncio
import time
from collections import Counter
from dataclasses import replace
from uuid import uuid4

from voice_engine.application.transcription.dto import (
    TranscriptionRequest,
    TranscriptionResult,
)
from voice_engine.application.transcription.ports import AudioChunk, AudioChunker, AudioIngestor
from voice_engine.core.errors import ApplicationError
from voice_engine.domain.audio.entities import AudioInput
from voice_engine.domain.transcription.entities import ProviderTranscript, TranscriptSegment
from voice_engine.domain.transcription.exceptions import UnsupportedProviderCapabilityError
from voice_engine.domain.transcription.ports import STTProvider
from voice_engine.domain.transcription.schemas import (
    ProviderCapabilities,
    TranscriptionOptions,
)


class TranscriptionService:
    """Orchestrates audio ingestion, capability validation, STT call, and cleanup.

    Depends strictly on abstractions (`AudioIngestor`, `STTProvider`) and never
    imports concrete audio storage, HTTP clients, or vendor adapters.
    """

    # Leave headroom under the provider limit for container/encoding rounding.
    CHUNK_HEADROOM_MS = 3_000

    def __init__(
        self,
        *,
        audio_ingestion: AudioIngestor,
        provider: STTProvider,
        chunker: AudioChunker | None = None,
        max_total_duration_ms: int | None = None,
        chunk_concurrency: int = 3,
    ) -> None:
        self._audio_ingestion = audio_ingestion
        self._provider = provider
        self._chunker = chunker
        self._max_total_duration_ms = max_total_duration_ms
        self._chunk_concurrency = max(1, chunk_concurrency)

    @property
    def capabilities(self) -> ProviderCapabilities:
        """Effective capabilities: long audio is accepted when it can be split into chunks."""
        provider_caps = self._provider.capabilities
        if self._chunker is not None and provider_caps.max_duration_ms is not None:
            return replace(provider_caps, max_duration_ms=self._max_total_duration_ms)
        return provider_caps

    def _needs_chunking(self, duration_ms: int | None) -> bool:
        provider_max = self._provider.capabilities.max_duration_ms
        return (
            self._chunker is not None
            and provider_max is not None
            and duration_ms is not None
            and duration_ms > provider_max
        )

    async def transcribe(self, request: TranscriptionRequest) -> TranscriptionResult:
        """Execute end-to-end transcription while guaranteeing temporary audio cleanup."""
        start = time.perf_counter()
        options = self._build_options(request)
        capabilities = self._provider.capabilities

        # Fail fast on option/capability mismatches before writing temporary audio.
        self._validate_option_capabilities(capabilities, options)

        async with self._audio_ingestion.ingest_context(request.audio) as audio_input:
            self._validate_audio_capabilities(self.capabilities, audio_input.duration_ms)
            if self._needs_chunking(audio_input.duration_ms):
                provider_result = await self._transcribe_in_chunks(audio_input, options)
            else:
                provider_result = await self._provider.transcribe(audio_input, options)
            safe_audio_metadata = audio_input.to_public_metadata()

        processing_latency_ms = max(0, round((time.perf_counter() - start) * 1000))

        return TranscriptionResult(
            transcription_id=f"tr_{uuid4().hex}",
            session_id=request.session_id,
            transcript=provider_result.transcript,
            detected_language=provider_result.detected_language,
            language_confidence=provider_result.language_confidence,
            segments=provider_result.segments,
            provider_name=provider_result.provider_name,
            provider_model=provider_result.provider_model,
            provider_latency_ms=provider_result.latency_ms,
            processing_latency_ms=processing_latency_ms,
            audio_metadata=safe_audio_metadata,
            request_id=provider_result.request_id,
        )

    async def _transcribe_in_chunks(
        self,
        audio: AudioInput,
        options: TranscriptionOptions,
    ) -> ProviderTranscript:
        """Split at pauses, transcribe pieces with bounded concurrency, and merge in order."""
        assert self._chunker is not None
        provider_max = self._provider.capabilities.max_duration_ms
        assert provider_max is not None
        max_chunk_ms = max(5_000, provider_max - self.CHUNK_HEADROOM_MS)
        semaphore = asyncio.Semaphore(self._chunk_concurrency)

        async def run_one(chunk: AudioChunk) -> ProviderTranscript:
            async with semaphore:
                return await self._provider.transcribe(chunk.audio, options)

        async with self._chunker.split(audio, max_chunk_ms=max_chunk_ms) as chunks:
            tasks = [asyncio.create_task(run_one(chunk)) for chunk in chunks]
            try:
                results = await asyncio.gather(*tasks)
            except BaseException:
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
                raise
            return self._merge_chunk_results(
                chunks, results, include_segments=options.include_segments
            )

    def _merge_chunk_results(
        self,
        chunks: tuple[AudioChunk, ...],
        results: list[ProviderTranscript],
        *,
        include_segments: bool,
    ) -> ProviderTranscript:
        provider_caps = self._provider.capabilities
        texts = [r.transcript.strip() for r in results if r.transcript and r.transcript.strip()]

        # Language spoken for the most audio time wins.
        weights: Counter[str] = Counter()
        for chunk, result in zip(chunks, results, strict=True):
            if result.detected_language:
                weights[result.detected_language] += chunk.end_ms - chunk.start_ms
        detected = weights.most_common(1)[0][0] if weights else None
        confidences = [
            r.language_confidence
            for r in results
            if r.language_confidence is not None and r.detected_language == detected
        ]

        segments: tuple[TranscriptSegment, ...] | None = None
        if include_segments:
            shifted: list[TranscriptSegment] = []
            for chunk, result in zip(chunks, results, strict=True):
                for seg in result.segments or ():
                    shifted.append(
                        TranscriptSegment(
                            text=seg.text,
                            start_ms=seg.start_ms + chunk.start_ms,
                            end_ms=seg.end_ms + chunk.start_ms,
                        )
                    )
            segments = tuple(shifted)

        return ProviderTranscript(
            transcript=" ".join(texts),
            detected_language=detected,
            language_confidence=(sum(confidences) / len(confidences)) if confidences else None,
            segments=segments,
            provider_name=results[0].provider_name if results else provider_caps.provider_name,
            provider_model=results[0].provider_model if results else provider_caps.model,
            latency_ms=sum(r.latency_ms for r in results),
            request_id=results[0].request_id if results else None,
        )

    @staticmethod
    def _build_options(request: TranscriptionRequest) -> TranscriptionOptions:
        cleaned_language = request.language.strip() if isinstance(request.language, str) else None
        if cleaned_language == "":
            cleaned_language = None

        if not request.auto_detect_language and cleaned_language is None:
            raise ApplicationError(
                "An explicit language must be provided when auto_detect_language is disabled.",
                error_code="INVALID_TRANSCRIPTION_OPTIONS",
                status_code=422,
            )

        cleaned_hints: tuple[str, ...] | None = None
        if request.vocabulary_hints:
            filtered = tuple(term.strip() for term in request.vocabulary_hints if term.strip())
            if filtered:
                cleaned_hints = filtered

        return TranscriptionOptions(
            language=cleaned_language,
            auto_detect_language=request.auto_detect_language,
            mode=request.mode,
            include_segments=request.include_segments,
            vocabulary_hints=cleaned_hints,
        )

    @staticmethod
    def _validate_option_capabilities(
        capabilities: ProviderCapabilities,
        options: TranscriptionOptions,
    ) -> None:
        if options.mode not in capabilities.supported_modes:
            raise UnsupportedProviderCapabilityError(
                f"Transcription mode '{options.mode.value}' is not supported by "
                f"provider '{capabilities.provider_name}'."
            )

        requires_auto_detect = options.language is None or options.language.lower() in {
            "auto",
            "unknown",
        }
        if requires_auto_detect and not capabilities.supports_auto_language:
            raise UnsupportedProviderCapabilityError(
                f"Automatic language detection is not supported by "
                f"provider '{capabilities.provider_name}'."
            )

        if options.include_segments and not capabilities.supports_segments:
            raise UnsupportedProviderCapabilityError(
                f"Timestamped segments are not supported by "
                f"provider '{capabilities.provider_name}'."
            )

        if options.vocabulary_hints and not capabilities.supports_vocabulary_hints:
            raise UnsupportedProviderCapabilityError(
                f"Vocabulary hints are not supported by "
                f"provider '{capabilities.provider_name}'."
            )

    @staticmethod
    def _validate_audio_capabilities(
        capabilities: ProviderCapabilities,
        duration_ms: int | None,
    ) -> None:
        max_ms = capabilities.max_duration_ms
        if max_ms is None:
            return
        if duration_ms is None:
            raise UnsupportedProviderCapabilityError(
                f"Audio duration could not be verified against provider "
                f"'{capabilities.provider_name}' maximum limit ({max_ms} ms)."
            )
        if duration_ms > max_ms:
            raise UnsupportedProviderCapabilityError(
                f"Audio duration ({duration_ms} ms) exceeds provider "
                f"'{capabilities.provider_name}' maximum limit ({max_ms} ms).",
                details={
                    "max_duration_ms": max_ms,
                    "audio_duration_ms": duration_ms,
                },
            )
