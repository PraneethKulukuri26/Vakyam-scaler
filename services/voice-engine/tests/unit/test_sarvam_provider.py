"""Unit tests for SarvamProvider adapter contract, duration cap, stream closure, and cancel."""

import asyncio
import io
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
import pytest
from voice_engine.adapters.outbound.stt.sarvam.client import SarvamClient
from voice_engine.adapters.outbound.stt.sarvam.provider import SarvamProvider
from voice_engine.domain.audio.entities import AudioInput
from voice_engine.domain.audio.exceptions import AudioStorageError
from voice_engine.domain.audio.value_objects import AudioFormat, AudioStorageRef
from voice_engine.domain.transcription.entities import TranscriptSegment
from voice_engine.domain.transcription.exceptions import (
    ProviderInvalidRequestError,
    ProviderUnavailableError,
)
from voice_engine.domain.transcription.schemas import (
    TranscriptionMode,
    TranscriptionOptions,
)
from voice_engine.infrastructure.audio.temporary_storage import LocalTemporaryAudioStorage

from tests.audio_fixtures import build_wav_bytes


def _make_audio_input(path: Path, *, duration_ms: int = 1000) -> AudioInput:
    wav_bytes = build_wav_bytes(duration_seconds=0.5)
    path.write_bytes(wav_bytes)
    return AudioInput(
        audio_id="aud_test_1",
        file_reference=AudioStorageRef(
            storage_id=path.name,
            location=str(path),
            file_size_bytes=len(wav_bytes),
            sha256="0" * 64,
        ),
        original_filename="voice_note.wav",
        detected_format=AudioFormat.WAV,
        mime_type="audio/wav",
        file_size_bytes=len(wav_bytes),
        duration_ms=duration_ms,
        sample_rate=16000,
        channels=1,
        bit_depth=16,
    )


@pytest.mark.asyncio
async def test_sarvam_provider_transcribes_with_timestamps_and_preserves_audio(
    tmp_path: Path,
) -> None:
    storage = LocalTemporaryAudioStorage(tmp_path)
    audio_path = tmp_path / "aud_test_1.wav"
    audio = _make_audio_input(audio_path)

    client = SarvamClient(
        api_key="test_key",
        transport=httpx.MockTransport(
            lambda _req: httpx.Response(
                200,
                json={
                    "request_id": "req_99",
                    "transcript": "hello scalar",
                    "language_code": "en-IN",
                    "timestamps": {
                        "words": ["hello scalar"],
                        "start_time_seconds": [0.0],
                        "end_time_seconds": [0.5],
                    },
                },
            )
        ),
    )
    provider = SarvamProvider(client=client, storage_reader=storage)

    assert provider.capabilities.provider_name == "sarvam"
    assert provider.capabilities.model == "saaras:v4"
    assert provider.capabilities.supports_auto_language is True
    assert provider.capabilities.max_duration_ms == 30_000

    result = await provider.transcribe(
        audio,
        TranscriptionOptions(
            language="en",
            mode=TranscriptionMode.TRANSCRIBE,
            include_segments=True,
        ),
    )

    assert result.transcript == "hello scalar"
    assert result.detected_language == "en-IN"
    assert result.provider_name == "sarvam"
    assert result.latency_ms >= 0
    assert result.segments == (TranscriptSegment(text="hello scalar", start_ms=0, end_ms=500),)
    # Provider must NOT own cleanup: audio file must still exist after transcription.
    assert audio_path.exists()


@pytest.mark.asyncio
async def test_sarvam_provider_rejects_duration_over_cap_before_http_and_validates_keyterms(
    tmp_path: Path,
) -> None:
    storage = LocalTemporaryAudioStorage(tmp_path)
    audio = _make_audio_input(tmp_path / "long.wav", duration_ms=31_000)
    http_calls = {"count": 0}

    def handler(_req: httpx.Request) -> httpx.Response:
        http_calls["count"] += 1
        return httpx.Response(200, json={"transcript": "x"})

    client = SarvamClient(api_key="test_key", transport=httpx.MockTransport(handler))
    provider = SarvamProvider(client=client, storage_reader=storage)

    with pytest.raises(ProviderInvalidRequestError, match="30000 ms"):
        await provider.transcribe(audio)

    assert http_calls["count"] == 0
    assert (tmp_path / "long.wav").exists()

    short_audio = _make_audio_input(tmp_path / "short.wav", duration_ms=1000)
    with pytest.raises(ProviderInvalidRequestError, match="50"):
        await provider.transcribe(
            short_audio,
            TranscriptionOptions(vocabulary_hints=tuple(f"term_{i}" for i in range(51))),
        )
    assert http_calls["count"] == 0


@pytest.mark.asyncio
async def test_sarvam_provider_closes_stream_on_client_failure_and_cancellation(
    tmp_path: Path,
) -> None:
    audio_path = tmp_path / "clip.wav"
    audio = _make_audio_input(audio_path)
    track = {"closes": 0}

    class _TrackingStream(io.BytesIO):
        def close(self) -> None:
            track["closes"] += 1
            super().close()

    class _TrackingReader:
        @asynccontextmanager
        async def open(self, ref):
            stream = _TrackingStream(b"RIFF\x00\x00\x00\x00WAVE")
            try:
                yield stream
            finally:
                stream.close()

    fail_client = SarvamClient(
        api_key="test_key",
        transport=httpx.MockTransport(
            lambda _req: httpx.Response(503, json={"error": {"code": "service_unavailable"}})
        ),
    )
    provider = SarvamProvider(client=fail_client, storage_reader=_TrackingReader())

    with pytest.raises(ProviderUnavailableError):
        await provider.transcribe(audio)
    assert track["closes"] == 1

    # Now test task cancellation: CancelledError must propagate and stream must close.
    class _SlowTransport(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            await asyncio.sleep(5)
            return httpx.Response(200, json={"transcript": "never"})

    slow_client = SarvamClient(api_key="test_key", transport=_SlowTransport())
    slow_provider = SarvamProvider(client=slow_client, storage_reader=_TrackingReader())

    task = asyncio.create_task(slow_provider.transcribe(audio))
    await asyncio.sleep(0.05)
    task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await task

    assert track["closes"] == 2
    assert audio_path.exists()


@pytest.mark.asyncio
async def test_sarvam_provider_propagates_storage_read_failure(tmp_path: Path) -> None:
    storage = LocalTemporaryAudioStorage(tmp_path)
    missing_audio = _make_audio_input(tmp_path / "missing.wav")
    (tmp_path / "missing.wav").unlink()

    client = SarvamClient(
        api_key="test_key",
        transport=httpx.MockTransport(lambda _req: httpx.Response(200, json={"transcript": "x"})),
    )
    provider = SarvamProvider(client=client, storage_reader=storage)

    with pytest.raises(AudioStorageError):
        await provider.transcribe(missing_audio)
