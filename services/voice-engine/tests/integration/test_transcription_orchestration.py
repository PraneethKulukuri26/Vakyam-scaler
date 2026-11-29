"""Integration, DI lifecycle, and architecture boundary tests for Phase 4."""

import ast
import asyncio
import io
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from voice_engine.adapters.outbound.stt.sarvam.client import SarvamClient
from voice_engine.adapters.outbound.stt.sarvam.provider import SarvamProvider
from voice_engine.application.audio.dto import IncomingAudioDTO
from voice_engine.application.transcription.dto import (
    TranscriptionRequest,
    TranscriptionResult,
)
from voice_engine.application.transcription.service import TranscriptionService
from voice_engine.core.config import Settings
from voice_engine.core.dependencies import (
    build_audio_ingestion_service,
    build_audio_storage,
    build_transcription_service,
)
from voice_engine.domain.transcription.exceptions import (
    ProviderTimeoutError,
)
from voice_engine.domain.transcription.schemas import TranscriptionMode
from voice_engine.main import create_app

from tests.audio_fixtures import build_wav_bytes


@pytest.mark.asyncio
async def test_end_to_end_orchestration_with_real_ingestion_and_mocked_http(
    tmp_path: Path,
) -> None:
    temp_dir = tmp_path / "scalar-audio"
    settings = Settings(
        _env_file=None,
        audio_temp_directory=temp_dir,
        sarvam_api_key="mock_key",
    )
    storage = build_audio_storage(settings)
    ingestion = build_audio_ingestion_service(settings, storage=storage)
    wav_bytes = build_wav_bytes(duration_seconds=0.5)

    ok_client = SarvamClient(
        api_key="mock_key",
        transport=httpx.MockTransport(
            lambda _req: httpx.Response(
                200,
                json={
                    "request_id": "req_e2e_1",
                    "transcript": "నమస్కారం",
                    "language_code": "te-IN",
                    "language_probability": 0.98,
                    "timestamps": {
                        "words": ["నమస్కారం"],
                        "start_time_seconds": [0.0],
                        "end_time_seconds": [0.5],
                    },
                },
            )
        ),
    )
    provider = SarvamProvider(client=ok_client, storage_reader=storage)
    service = build_transcription_service(
        settings,
        audio_ingestion=ingestion,
        provider=provider,
    )

    result = await service.transcribe(
        TranscriptionRequest(
            audio=IncomingAudioDTO(
                stream=io.BytesIO(wav_bytes),
                original_filename="../../uploads/telugu.wav",
                declared_mime_type="audio/wav",
            ),
            language="te",
            mode=TranscriptionMode.TRANSCRIBE,
            include_segments=True,
            session_id="sess_e2e",
        )
    )

    assert isinstance(result, TranscriptionResult)
    assert result.transcript == "నమస్కారం"
    assert result.detected_language == "te-IN"
    assert result.provider_name == "sarvam"
    assert result.provider_model == "saaras:v4"
    assert result.audio_metadata["original_filename"] == "telugu.wav"
    assert "location" not in result.audio_metadata
    assert list(temp_dir.iterdir()) == []

    # Timeout cleans up temp audio
    def raise_timeout(_req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    timeout_service = build_transcription_service(
        settings,
        audio_ingestion=ingestion,
        provider=SarvamProvider(
            client=SarvamClient(api_key="mock_key", transport=httpx.MockTransport(raise_timeout)),
            storage_reader=storage,
        ),
    )
    with pytest.raises(ProviderTimeoutError):
        await timeout_service.transcribe(
            TranscriptionRequest(
                audio=IncomingAudioDTO(
                    stream=io.BytesIO(wav_bytes),
                    original_filename="timeout.wav",
                    declared_mime_type="audio/wav",
                )
            )
        )
    assert list(temp_dir.iterdir()) == []

    # Cancellation cleans up temp audio
    class _SlowTransport(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            await asyncio.sleep(5)
            return httpx.Response(200, json={"transcript": "never"})

    cancel_service = build_transcription_service(
        settings,
        audio_ingestion=ingestion,
        provider=SarvamProvider(
            client=SarvamClient(api_key="mock_key", transport=_SlowTransport()),
            storage_reader=storage,
        ),
    )
    task = asyncio.create_task(
        cancel_service.transcribe(
            TranscriptionRequest(
                audio=IncomingAudioDTO(
                    stream=io.BytesIO(wav_bytes),
                    original_filename="cancel.wav",
                    declared_mime_type="audio/wav",
                )
            )
        )
    )
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert list(temp_dir.iterdir()) == []

    # Audio over Sarvam's 30s limit is split at pauses; a fully silent clip yields no
    # provider calls, an empty transcript, and no leftover chunk files.
    long_wav = build_wav_bytes(sample_rate=8000, duration_seconds=31.0)
    long_result = await service.transcribe(
        TranscriptionRequest(
            audio=IncomingAudioDTO(
                stream=io.BytesIO(long_wav),
                original_filename="long.wav",
                declared_mime_type="audio/wav",
            )
        )
    )
    assert long_result.transcript == ""
    assert long_result.audio_metadata["duration_ms"] == 31_000
    assert list(temp_dir.iterdir()) == []


def test_app_reuses_provider_and_registers_versioned_transcription_route(tmp_path: Path) -> None:
    settings = Settings(_env_file=None, audio_temp_directory=tmp_path)
    app = create_app(settings=settings)

    assert isinstance(app.state.stt_provider, SarvamProvider)
    assert isinstance(app.state.transcription_service, TranscriptionService)
    assert app.state.transcription_service._provider is app.state.stt_provider

    with TestClient(app) as client:
        schema = client.get("/openapi.json").json()
        assert "/api/v1/transcriptions" in schema["paths"]
        assert "/health" in schema["paths"]


def test_application_and_domain_do_not_import_sarvam_httpx_or_fastapi() -> None:
    package_root = Path(__file__).resolve().parents[2] / "voice_engine"
    forbidden = {"fastapi", "starlette", "httpx", "sarvamai", "mutagen", "pydantic_settings"}
    for layer in ("domain", "application"):
        for py_file in (package_root / layer).rglob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".", 1)[0]
                        assert top not in forbidden, f"{py_file} imports {top}"
                        assert not alias.name.startswith("voice_engine.adapters")
                        assert not alias.name.startswith("voice_engine.infrastructure")
                elif isinstance(node, ast.ImportFrom) and node.module:
                    top = node.module.split(".", 1)[0]
                    assert top not in forbidden, f"{py_file} imports {top}"
                    assert not node.module.startswith("voice_engine.adapters")
                    assert not node.module.startswith("voice_engine.infrastructure")
