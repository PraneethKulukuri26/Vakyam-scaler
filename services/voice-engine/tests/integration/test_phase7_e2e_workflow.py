"""Phase 7 end-to-end HTTP -> Ingestion -> Provider -> Cleanup workflow tests."""

import io
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from voice_engine.core.config import Settings
from voice_engine.core.dependencies import (
    build_audio_ingestion_service,
    build_audio_storage,
)
from voice_engine.domain.audio.entities import AudioInput
from voice_engine.domain.transcription.entities import ProviderTranscript, TranscriptSegment
from voice_engine.domain.transcription.schemas import (
    ProviderCapabilities,
    TranscriptionMode,
    TranscriptionOptions,
)
from voice_engine.main import create_app

from tests.audio_fixtures import (
    build_flac_bytes,
    build_m4a_bytes,
    build_mp3_bytes,
    build_wav_bytes,
)

pytestmark = [pytest.mark.integration, pytest.mark.contract]


class _DeterministicFakeSTTProvider:
    """Deterministic fake STTProvider implementing the real domain protocol."""

    def __init__(self, *, max_duration_ms: int = 30_000) -> None:
        self.calls: list[tuple[AudioInput, TranscriptionOptions]] = []
        self._capabilities = ProviderCapabilities(
            provider_name="fake-stt",
            model="fake-stt-v1",
            supports_auto_language=True,
            supports_segments=True,
            supports_vocabulary_hints=True,
            max_duration_ms=max_duration_ms,
            supported_modes=frozenset(TranscriptionMode),
        )

    @property
    def capabilities(self) -> ProviderCapabilities:
        return self._capabilities

    async def transcribe(
        self,
        audio: AudioInput,
        options: TranscriptionOptions | None = None,
    ) -> ProviderTranscript:
        active = options or TranscriptionOptions()
        self.calls.append((audio, active))
        segments = (
            (
                TranscriptSegment(
                    text="నమస్కారం Scalar",
                    start_ms=0,
                    end_ms=audio.duration_ms or 500,
                ),
            )
            if active.include_segments
            else None
        )
        return ProviderTranscript(
            transcript="నమస్కారం Scalar",
            detected_language=active.language or "te-IN",
            language_confidence=0.98,
            segments=segments,
            provider_name=self._capabilities.provider_name,
            provider_model=self._capabilities.model,
            latency_ms=8,
            request_id="prov_fake_123",
        )


def _wire_app(tmp_path: Path, provider: _DeterministicFakeSTTProvider) -> Any:
    settings = Settings(
        _env_file=None,
        audio_temp_directory=tmp_path,
        auth_enabled=False,
        rate_limit_enabled=False,
    )
    app = create_app(settings)
    storage = build_audio_storage(settings)
    ingestion = build_audio_ingestion_service(settings, storage=storage)
    from voice_engine.application.transcription.service import TranscriptionService

    app.state.transcription_service = TranscriptionService(
        audio_ingestion=ingestion,
        provider=provider,
    )
    return app


@pytest.mark.parametrize(
    ("filename", "mime", "builder", "expected_fmt"),
    [
        ("clip.wav", "audio/wav", lambda: build_wav_bytes(duration_seconds=0.5), "wav"),
        ("clip.mp3", "audio/mpeg", lambda: build_mp3_bytes(frame_count=12), "mp3"),
        ("clip.m4a", "audio/mp4", lambda: build_m4a_bytes(duration_seconds=0.5), "m4a"),
        ("clip.flac", "audio/flac", lambda: build_flac_bytes(duration_seconds=0.5), "flac"),
    ],
)
def test_e2e_supported_audio_formats_return_canonical_response_and_clean_temp(
    tmp_path: Path,
    filename: str,
    mime: str,
    builder: Any,
    expected_fmt: str,
) -> None:
    provider = _DeterministicFakeSTTProvider()
    app = _wire_app(tmp_path, provider)

    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/transcriptions",
            headers={"X-Request-ID": "req-e2e-fmt"},
            files={"file": (filename, io.BytesIO(builder()), mime)},
            data={
                "language": "te",
                "mode": "codemix",
                "include_segments": "true",
                "vocabulary_hints": '["Scalar", "Hyderabad"]',
                "session_id": "sess-e2e-1",
            },
        )

    assert resp.status_code == 200
    assert resp.headers.get("X-Request-ID") == "req-e2e-fmt"
    payload = resp.json()
    assert payload["success"] is True
    data = payload["data"]
    assert data["transcript"] == "నమస్కారం Scalar"
    assert data["provider_name"] == "fake-stt"
    assert data["audio_metadata"]["format"] == expected_fmt
    assert "file_reference" not in data["audio_metadata"]
    assert str(tmp_path) not in resp.text
    assert len(data["segments"]) == 1
    assert len(provider.calls) == 1
    assert provider.calls[0][1].vocabulary_hints == ("Scalar", "Hyderabad")
    assert list(tmp_path.iterdir()) == []


def test_e2e_duration_over_provider_limit_fails_cleanly_and_cleans_temp(tmp_path: Path) -> None:
    provider = _DeterministicFakeSTTProvider(max_duration_ms=1_000)
    app = _wire_app(tmp_path, provider)
    wav_2s = build_wav_bytes(duration_seconds=2.0)

    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/transcriptions",
            files={"file": ("long.wav", io.BytesIO(wav_2s), "audio/wav")},
        )

    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "UNSUPPORTED_PROVIDER_CAPABILITY"
    assert provider.calls == []
    assert list(tmp_path.iterdir()) == []
