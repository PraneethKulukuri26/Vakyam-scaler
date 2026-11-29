"""Integration and architecture-boundary tests for Phase 3 STT provider layer."""

import ast
import asyncio
import io
import os
from pathlib import Path

import httpx
import pytest
from voice_engine.adapters.outbound.stt.sarvam.client import SarvamClient
from voice_engine.adapters.outbound.stt.sarvam.provider import SarvamProvider
from voice_engine.application.audio.dto import IncomingAudioDTO
from voice_engine.core.config import Settings
from voice_engine.core.dependencies import build_audio_ingestion_service, build_stt_provider
from voice_engine.domain.transcription.exceptions import (
    ProviderAuthenticationError,
    ProviderConfigurationError,
)
from voice_engine.domain.transcription.schemas import TranscriptionOptions

from tests.audio_fixtures import build_wav_bytes


@pytest.mark.asyncio
async def test_mocked_ingestion_and_provider_lifecycle_cleans_up_on_success_error_and_cancel(
    tmp_path: Path,
) -> None:
    temp_dir = tmp_path / "scalar-audio"
    settings = Settings(
        _env_file=None,
        audio_temp_directory=temp_dir,
        sarvam_api_key="mock_sarvam_key",
    )
    ingestion_service = build_audio_ingestion_service(settings)
    wav_bytes = build_wav_bytes(duration_seconds=0.5)

    # 1. Successful transcription followed by deterministic application cleanup
    ok_client = SarvamClient(
        api_key="mock_sarvam_key",
        transport=httpx.MockTransport(
            lambda _req: httpx.Response(
                200,
                json={"transcript": "నమస్తే", "language_code": "te-IN"},
            )
        ),
    )
    ok_provider = SarvamProvider(client=ok_client, storage_reader=ingestion_service._storage)

    async with ingestion_service.ingest_context(
        IncomingAudioDTO(
            stream=io.BytesIO(wav_bytes),
            original_filename="greeting.wav",
            declared_mime_type="audio/wav",
        )
    ) as audio_input:
        transcript = await ok_provider.transcribe(audio_input, TranscriptionOptions(language="te"))
        assert transcript.transcript == "నమస్తే"
        assert transcript.detected_language == "te-IN"
        assert Path(audio_input.file_reference.location).exists()

    assert list(temp_dir.iterdir()) == []

    # 2. Failed provider request still guarantees temp file cleanup by caller context
    fail_client = SarvamClient(
        api_key="bad_key",
        transport=httpx.MockTransport(
            lambda _req: httpx.Response(403, json={"error": {"code": "invalid_api_key_error"}})
        ),
    )
    fail_provider = SarvamProvider(client=fail_client, storage_reader=ingestion_service._storage)

    with pytest.raises(ProviderAuthenticationError):
        async with ingestion_service.ingest_context(
            IncomingAudioDTO(
                stream=io.BytesIO(wav_bytes),
                original_filename="greeting.wav",
                declared_mime_type="audio/wav",
            )
        ) as audio_input:
            await fail_provider.transcribe(audio_input)

    assert list(temp_dir.iterdir()) == []

    # 3. Cancelled transcription task propagates CancelledError and cleans up temp file
    class _SlowTransport(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            await asyncio.sleep(5)
            return httpx.Response(200, json={"transcript": "never"})

    slow_provider = SarvamProvider(
        client=SarvamClient(api_key="mock_key", transport=_SlowTransport()),
        storage_reader=ingestion_service._storage,
    )

    async def _run_and_cancel() -> None:
        async with ingestion_service.ingest_context(
            IncomingAudioDTO(
                stream=io.BytesIO(wav_bytes),
                original_filename="cancelled.wav",
                declared_mime_type="audio/wav",
            )
        ) as audio_input:
            await slow_provider.transcribe(audio_input)

    task = asyncio.create_task(_run_and_cancel())
    await asyncio.sleep(0.05)
    task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await task

    assert list(temp_dir.iterdir()) == []


def test_di_provider_selection_builds_sarvam_and_rejects_unsupported_provider(
    tmp_path: Path,
) -> None:
    settings = Settings(
        _env_file=None,
        audio_temp_directory=tmp_path,
        stt_provider="sarvam",
    )
    provider = build_stt_provider(settings)
    assert isinstance(provider, SarvamProvider)
    assert provider.capabilities.provider_name == "sarvam"
    assert provider.capabilities.max_duration_ms == 30_000

    bad_settings = Settings.model_construct(stt_provider="unknown_vendor")
    with pytest.raises(ProviderConfigurationError, match="Unsupported STT provider"):
        build_stt_provider(bad_settings)


def test_domain_and_application_layers_have_zero_sarvam_or_httpx_imports() -> None:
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
                elif isinstance(node, ast.ImportFrom) and node.module:
                    top = node.module.split(".", 1)[0]
                    assert top not in forbidden, f"{py_file} imports {top}"
                    assert not node.module.startswith("voice_engine.adapters")


@pytest.mark.asyncio
@pytest.mark.skipif(
    os.getenv("RUN_REAL_PROVIDER_TESTS") != "1" or not os.getenv("SARVAM_API_KEY"),
    reason="Real Sarvam integration test requires RUN_REAL_PROVIDER_TESTS=1 and SARVAM_API_KEY.",
)
async def test_real_sarvam_api_integration(tmp_path: Path) -> None:
    settings = Settings(
        audio_temp_directory=tmp_path / "scalar-audio",
        sarvam_api_key=os.environ["SARVAM_API_KEY"],
    )
    ingestion_service = build_audio_ingestion_service(settings)
    provider = build_stt_provider(settings)
    wav_bytes = build_wav_bytes(duration_seconds=0.5)

    async with ingestion_service.ingest_context(
        IncomingAudioDTO(
            stream=io.BytesIO(wav_bytes),
            original_filename="live_smoke.wav",
            declared_mime_type="audio/wav",
        )
    ) as audio_input:
        result = await provider.transcribe(audio_input, TranscriptionOptions(language="en"))
        assert result.provider_name == "sarvam"
        assert result.provider_model == settings.sarvam_model
        assert isinstance(result.transcript, str)
        assert result.latency_ms >= 0
