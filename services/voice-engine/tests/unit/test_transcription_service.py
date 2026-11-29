"""Unit tests for Phase 4 TranscriptionService orchestration and capability checks."""

import asyncio
import io
from contextlib import asynccontextmanager

import pytest
from voice_engine.application.audio.dto import IncomingAudioDTO
from voice_engine.application.transcription.dto import TranscriptionRequest
from voice_engine.application.transcription.service import TranscriptionService
from voice_engine.core.errors import ApplicationError
from voice_engine.domain.audio.entities import AudioInput
from voice_engine.domain.audio.exceptions import CorruptAudioError
from voice_engine.domain.audio.value_objects import AudioFormat, AudioStorageRef
from voice_engine.domain.transcription.entities import (
    ProviderTranscript,
    TranscriptSegment,
)
from voice_engine.domain.transcription.exceptions import (
    ProviderAuthenticationError,
    ProviderInvalidRequestError,
    ProviderQuotaExceededError,
    ProviderRateLimitError,
    ProviderResponseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
    UnsupportedProviderCapabilityError,
)
from voice_engine.domain.transcription.schemas import (
    ProviderCapabilities,
    TranscriptionMode,
    TranscriptionOptions,
)


def _sample_audio_input(*, duration_ms: int | None = 1200) -> AudioInput:
    return AudioInput(
        audio_id="aud_unit_1",
        file_reference=AudioStorageRef(
            storage_id="aud_unit_1.wav",
            location="/tmp/scalar-audio/aud_unit_1.wav",
            file_size_bytes=2048,
            sha256="a" * 64,
        ),
        original_filename="note.wav",
        detected_format=AudioFormat.WAV,
        mime_type="audio/wav",
        file_size_bytes=2048,
        duration_ms=duration_ms,
        sample_rate=16000,
        channels=1,
        bit_depth=16,
    )


def _sample_dto() -> IncomingAudioDTO:
    return IncomingAudioDTO(
        stream=io.BytesIO(b"RIFF\x00\x00\x00\x00WAVE"),
        original_filename="note.wav",
        declared_mime_type="audio/wav",
    )


class _FakeAudioIngestor:
    def __init__(
        self,
        *,
        audio_input: AudioInput | None = None,
        ingest_error: BaseException | None = None,
    ) -> None:
        self._audio_input = audio_input or _sample_audio_input()
        self._ingest_error = ingest_error
        self.ingest_calls = 0
        self.cleanup_calls = 0
        self.active_files: set[str] = set()

    @asynccontextmanager
    async def ingest_context(self, request: IncomingAudioDTO):
        self.ingest_calls += 1
        if self._ingest_error is not None:
            raise self._ingest_error
        storage_id = self._audio_input.file_reference.storage_id
        self.active_files.add(storage_id)
        try:
            yield self._audio_input
        finally:
            self.active_files.discard(storage_id)
            self.cleanup_calls += 1


class _FakeSTTProvider:
    def __init__(
        self,
        *,
        capabilities: ProviderCapabilities | None = None,
        result: ProviderTranscript | None = None,
        error: BaseException | None = None,
        delay_seconds: float = 0.0,
    ) -> None:
        self._capabilities = capabilities or ProviderCapabilities(
            provider_name="fake-stt",
            model="fake-v1",
            supports_auto_language=True,
            supports_segments=True,
            supports_vocabulary_hints=True,
            max_duration_ms=30_000,
            supported_modes=frozenset(
                {
                    TranscriptionMode.TRANSCRIBE,
                    TranscriptionMode.CODEMIX,
                    TranscriptionMode.VERBATIM,
                }
            ),
        )
        self._result = result or ProviderTranscript(
            transcript="నమస్కారం Scalar",
            detected_language="te-IN",
            language_confidence=0.95,
            segments=(TranscriptSegment(text="నమస్కారం Scalar", start_ms=0, end_ms=1200),),
            provider_name="fake-stt",
            provider_model="fake-v1",
            latency_ms=150,
            request_id="req_fake_1",
        )
        self._error = error
        self._delay_seconds = delay_seconds
        self.calls: list[tuple[AudioInput, TranscriptionOptions | None]] = []

    @property
    def capabilities(self) -> ProviderCapabilities:
        return self._capabilities

    async def transcribe(
        self,
        audio: AudioInput,
        options: TranscriptionOptions | None = None,
    ) -> ProviderTranscript:
        self.calls.append((audio, options))
        if self._delay_seconds > 0:
            await asyncio.sleep(self._delay_seconds)
        if self._error is not None:
            raise self._error
        return self._result


@pytest.mark.asyncio
async def test_orchestration_happy_path_returns_canonical_result_and_cleans_up() -> None:
    ingestor = _FakeAudioIngestor()
    provider = _FakeSTTProvider()
    service = TranscriptionService(audio_ingestion=ingestor, provider=provider)

    result = await service.transcribe(
        TranscriptionRequest(
            audio=_sample_dto(),
            language=" te ",
            mode=TranscriptionMode.CODEMIX,
            include_segments=True,
            vocabulary_hints=("Scalar", "  ", "Hyderabad"),
            session_id="sess_123",
        )
    )

    assert ingestor.ingest_calls == 1
    assert ingestor.cleanup_calls == 1
    assert ingestor.active_files == set()
    assert len(provider.calls) == 1

    _, passed_options = provider.calls[0]
    assert passed_options == TranscriptionOptions(
        language="te",
        auto_detect_language=True,
        mode=TranscriptionMode.CODEMIX,
        include_segments=True,
        vocabulary_hints=("Scalar", "Hyderabad"),
    )

    assert result.transcription_id.startswith("tr_")
    assert result.session_id == "sess_123"
    assert result.transcript == "నమస్కారం Scalar"
    assert result.detected_language == "te-IN"
    assert result.language_confidence == pytest.approx(0.95)
    assert result.segments == (TranscriptSegment(text="నమస్కారం Scalar", start_ms=0, end_ms=1200),)
    assert result.provider_name == "fake-stt"
    assert result.provider_model == "fake-v1"
    assert result.provider_latency_ms == 150
    assert result.processing_latency_ms >= 0
    assert result.request_id == "req_fake_1"
    assert "location" not in result.audio_metadata
    assert result.audio_metadata["audio_id"] == "aud_unit_1"


@pytest.mark.asyncio
async def test_capability_validation_rejects_unsupported_options_without_ingesting() -> None:
    limited_caps = ProviderCapabilities(
        provider_name="limited",
        model="lim-1",
        supports_auto_language=False,
        supports_segments=False,
        supports_vocabulary_hints=False,
        max_duration_ms=10_000,
        supported_modes=frozenset({TranscriptionMode.TRANSCRIBE}),
    )

    ingestor = _FakeAudioIngestor()
    provider = _FakeSTTProvider(capabilities=limited_caps)
    service = TranscriptionService(audio_ingestion=ingestor, provider=provider)

    # Unsupported mode
    with pytest.raises(UnsupportedProviderCapabilityError, match="mode"):
        await service.transcribe(
            TranscriptionRequest(audio=_sample_dto(), language="te", mode=TranscriptionMode.CODEMIX)
        )

    # Unsupported auto language detection
    with pytest.raises(UnsupportedProviderCapabilityError, match="Automatic language"):
        await service.transcribe(TranscriptionRequest(audio=_sample_dto(), language=None))

    # Unsupported segments
    with pytest.raises(UnsupportedProviderCapabilityError, match="segments"):
        await service.transcribe(
            TranscriptionRequest(audio=_sample_dto(), language="te", include_segments=True)
        )

    # Unsupported vocabulary hints
    with pytest.raises(UnsupportedProviderCapabilityError, match="Vocabulary hints"):
        await service.transcribe(
            TranscriptionRequest(
                audio=_sample_dto(),
                language="te",
                vocabulary_hints=("Kirana",),
            )
        )

    # Invalid options (auto_detect_language=False without language)
    with pytest.raises(ApplicationError, match="explicit language"):
        await service.transcribe(
            TranscriptionRequest(
                audio=_sample_dto(),
                language=None,
                auto_detect_language=False,
            )
        )

    assert ingestor.ingest_calls == 0
    assert provider.calls == []


@pytest.mark.asyncio
async def test_capability_validation_rejects_excessive_or_missing_duration_and_cleans_up() -> None:
    ingestor_long = _FakeAudioIngestor(audio_input=_sample_audio_input(duration_ms=45_000))
    provider = _FakeSTTProvider()
    service_long = TranscriptionService(audio_ingestion=ingestor_long, provider=provider)

    with pytest.raises(UnsupportedProviderCapabilityError, match="maximum limit"):
        await service_long.transcribe(TranscriptionRequest(audio=_sample_dto()))

    assert ingestor_long.ingest_calls == 1
    assert ingestor_long.cleanup_calls == 1
    assert ingestor_long.active_files == set()
    assert provider.calls == []

    ingestor_unknown_dur = _FakeAudioIngestor(audio_input=_sample_audio_input(duration_ms=None))
    service_unknown = TranscriptionService(audio_ingestion=ingestor_unknown_dur, provider=provider)
    with pytest.raises(UnsupportedProviderCapabilityError, match="could not be verified"):
        await service_unknown.transcribe(TranscriptionRequest(audio=_sample_dto()))
    assert ingestor_unknown_dur.cleanup_calls == 1
    assert provider.calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "provider_exc",
    [
        ProviderAuthenticationError(),
        ProviderQuotaExceededError(),
        ProviderRateLimitError(),
        ProviderTimeoutError(),
        ProviderUnavailableError(),
        ProviderInvalidRequestError(),
        ProviderResponseError(),
        RuntimeError("unexpected crash"),
    ],
)
async def test_orchestration_preserves_provider_errors_and_always_cleans_up(
    provider_exc: BaseException,
) -> None:
    ingestor = _FakeAudioIngestor()
    provider = _FakeSTTProvider(error=provider_exc)
    service = TranscriptionService(audio_ingestion=ingestor, provider=provider)

    with pytest.raises(type(provider_exc)):
        await service.transcribe(TranscriptionRequest(audio=_sample_dto()))

    assert ingestor.cleanup_calls == 1
    assert ingestor.active_files == set()


@pytest.mark.asyncio
async def test_orchestration_propagates_ingestion_failure_without_calling_provider() -> None:
    ingestor = _FakeAudioIngestor(ingest_error=CorruptAudioError())
    provider = _FakeSTTProvider()
    service = TranscriptionService(audio_ingestion=ingestor, provider=provider)

    with pytest.raises(CorruptAudioError):
        await service.transcribe(TranscriptionRequest(audio=_sample_dto()))

    assert provider.calls == []


@pytest.mark.asyncio
async def test_orchestration_propagates_cancellation_and_cleans_up() -> None:
    ingestor = _FakeAudioIngestor()
    provider = _FakeSTTProvider(delay_seconds=5.0)
    service = TranscriptionService(audio_ingestion=ingestor, provider=provider)

    task = asyncio.create_task(service.transcribe(TranscriptionRequest(audio=_sample_dto())))
    await asyncio.sleep(0.05)
    task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await task

    assert ingestor.cleanup_calls == 1
    assert ingestor.active_files == set()
