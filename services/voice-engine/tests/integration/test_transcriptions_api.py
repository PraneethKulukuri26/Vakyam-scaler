"""Integration and contract tests for POST /api/v1/transcriptions."""

import ast
import asyncio
import io
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from starlette.datastructures import UploadFile as StarletteUploadFile
from voice_engine.adapters.outbound.stt.sarvam.client import SarvamClient
from voice_engine.adapters.outbound.stt.sarvam.provider import SarvamProvider
from voice_engine.application.transcription.dto import (
    TranscriptionRequest,
    TranscriptionResult,
)
from voice_engine.core.config import Settings
from voice_engine.core.dependencies import (
    build_audio_ingestion_service,
    build_audio_storage,
    build_transcription_service,
    get_transcription_service,
)
from voice_engine.domain.audio.exceptions import (
    AudioFileTooLargeError,
    EmptyAudioError,
    UnsupportedAudioFormatError,
)
from voice_engine.domain.transcription.entities import TranscriptSegment
from voice_engine.domain.transcription.exceptions import (
    ProviderAuthenticationError,
    ProviderQuotaExceededError,
    ProviderRateLimitError,
    ProviderResponseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
    UnsupportedProviderCapabilityError,
)
from voice_engine.domain.transcription.schemas import TranscriptionMode
from voice_engine.main import create_app

from tests.audio_fixtures import build_wav_bytes


class _StubTranscriptionService:
    def __init__(
        self,
        *,
        result: TranscriptionResult | None = None,
        error: BaseException | None = None,
        delay_seconds: float = 0.0,
    ) -> None:
        self.calls: list[TranscriptionRequest] = []
        self._error = error
        self._delay_seconds = delay_seconds
        self._result = result or TranscriptionResult(
            transcription_id="tr_http_1",
            session_id="sess_default",
            transcript="నమస్కారం Scalar",
            detected_language="te-IN",
            language_confidence=0.97,
            segments=(TranscriptSegment(text="నమస్కారం Scalar", start_ms=0, end_ms=500),),
            provider_name="stub",
            provider_model="stub-v1",
            provider_latency_ms=110,
            processing_latency_ms=125,
            audio_metadata={
                "audio_id": "aud_1",
                "original_filename": "clip.wav",
                "format": "wav",
                "mime_type": "audio/wav",
                "file_size_bytes": 16044,
                "duration_ms": 500,
                "sample_rate": 16000,
                "channels": 1,
                "bit_depth": 16,
            },
            request_id=None,
        )

    async def transcribe(self, request: TranscriptionRequest) -> TranscriptionResult:
        self.calls.append(request)
        if self._delay_seconds > 0:
            await asyncio.sleep(self._delay_seconds)
        if self._error is not None:
            raise self._error
        return self._result


def _make_client_with_stub(
    stub: _StubTranscriptionService,
    tmp_path: Path,
) -> TestClient:
    settings = Settings(_env_file=None, audio_temp_directory=tmp_path, log_level="WARNING")
    app = create_app(settings=settings)
    app.dependency_overrides[get_transcription_service] = lambda: stub
    return TestClient(app, raise_server_exceptions=False)


def test_post_transcription_success_with_options_and_request_id(tmp_path: Path) -> None:
    stub = _StubTranscriptionService()
    wav_bytes = build_wav_bytes(duration_seconds=0.5)

    with _make_client_with_stub(stub, tmp_path) as client:
        response = client.post(
            "/api/v1/transcriptions",
            headers={"X-Request-ID": "mobile-corr-001"},
            files={"file": ("clip.wav", io.BytesIO(wav_bytes), "audio/wav")},
            data={
                "language": "te",
                "auto_detect_language": "true",
                "mode": "codemix",
                "include_segments": "true",
                "vocabulary_hints": '["Scalar", "Hyderabad"]',
                "session_id": "sess_default",
            },
        )

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "mobile-corr-001"
    body = response.json()
    assert body["success"] is True
    data = body["data"]
    assert data["transcription_id"] == "tr_http_1"
    assert data["session_id"] == "sess_default"
    assert data["transcript"] == "నమస్కారం Scalar"
    assert data["detected_language"] == "te-IN"
    assert data["segments"] == [{"text": "నమస్కారం Scalar", "start_ms": 0, "end_ms": 500}]
    assert data["request_id"] == "mobile-corr-001"
    assert "location" not in str(body)
    assert "file_reference" not in str(body)

    assert len(stub.calls) == 1
    req = stub.calls[0]
    assert req.language == "te"
    assert req.auto_detect_language is True
    assert req.mode == TranscriptionMode.CODEMIX
    assert req.include_segments is True
    assert req.vocabulary_hints == ("Scalar", "Hyderabad")
    assert req.session_id == "sess_default"


def test_post_transcription_defaults_and_generated_request_id(tmp_path: Path) -> None:
    stub = _StubTranscriptionService(
        result=TranscriptionResult(
            transcription_id="tr_http_2",
            session_id=None,
            transcript="hello",
            detected_language="en-IN",
            language_confidence=None,
            segments=None,
            provider_name="stub",
            provider_model="stub-v1",
            provider_latency_ms=50,
            processing_latency_ms=60,
            audio_metadata={
                "audio_id": "aud_2",
                "original_filename": "clip.wav",
                "format": "wav",
                "mime_type": "audio/wav",
                "file_size_bytes": 1000,
                "duration_ms": 500,
                "sample_rate": 16000,
                "channels": 1,
                "bit_depth": 16,
            },
            request_id=None,
        )
    )
    wav_bytes = build_wav_bytes()

    with _make_client_with_stub(stub, tmp_path) as client:
        response = client.post(
            "/api/v1/transcriptions",
            files={"file": ("clip.wav", io.BytesIO(wav_bytes), "audio/wav")},
        )

    assert response.status_code == 200
    assert response.headers["X-Request-ID"].startswith("req_")
    req = stub.calls[0]
    assert req.language is None
    assert req.auto_detect_language is True
    assert req.mode == TranscriptionMode.TRANSCRIBE
    assert req.include_segments is False
    assert req.vocabulary_hints is None
    assert req.session_id is None


@pytest.mark.parametrize(
    ("form_data", "files_payload", "expected_status", "expected_code"),
    [
        ({}, None, 422, "VALIDATION_ERROR"),
        (
            {"vocabulary_hints": "[not valid json"},
            {"file": ("clip.wav", io.BytesIO(b"RIFF\x00\x00\x00\x00WAVE"), "audio/wav")},
            422,
            "INVALID_VOCABULARY_HINTS",
        ),
        (
            {"vocabulary_hints": "[123, 456]"},
            {"file": ("clip.wav", io.BytesIO(b"RIFF\x00\x00\x00\x00WAVE"), "audio/wav")},
            422,
            "INVALID_VOCABULARY_HINTS",
        ),
        (
            {"mode": "nonexistent_mode"},
            {"file": ("clip.wav", io.BytesIO(b"RIFF\x00\x00\x00\x00WAVE"), "audio/wav")},
            422,
            "VALIDATION_ERROR",
        ),
        (
            {"include_segments": "not_a_boolean"},
            {"file": ("clip.wav", io.BytesIO(b"RIFF\x00\x00\x00\x00WAVE"), "audio/wav")},
            422,
            "VALIDATION_ERROR",
        ),
    ],
)
def test_request_validation_returns_canonical_error_envelope(
    tmp_path: Path,
    form_data: dict[str, str],
    files_payload: dict[str, Any] | None,
    expected_status: int,
    expected_code: str,
) -> None:
    stub = _StubTranscriptionService()
    with _make_client_with_stub(stub, tmp_path) as client:
        response = client.post("/api/v1/transcriptions", data=form_data, files=files_payload)

    assert response.status_code == expected_status
    assert "X-Request-ID" in response.headers
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == expected_code
    assert body["error"]["request_id"] == response.headers["X-Request-ID"]


@pytest.mark.parametrize(
    ("raised_exc", "expected_status", "expected_code"),
    [
        (EmptyAudioError(), 400, "EMPTY_AUDIO"),
        (AudioFileTooLargeError(), 413, "AUDIO_FILE_TOO_LARGE"),
        (UnsupportedAudioFormatError(), 415, "UNSUPPORTED_AUDIO_FORMAT"),
        (
            UnsupportedProviderCapabilityError("duration cap"),
            422,
            "UNSUPPORTED_PROVIDER_CAPABILITY",
        ),
        (ProviderAuthenticationError("secret_key_123"), 502, "PROVIDER_AUTHENTICATION_ERROR"),
        (ProviderQuotaExceededError(), 502, "PROVIDER_QUOTA_EXCEEDED"),
        (ProviderRateLimitError(), 503, "PROVIDER_RATE_LIMIT_ERROR"),
        (ProviderTimeoutError(), 504, "PROVIDER_TIMEOUT_ERROR"),
        (ProviderUnavailableError(), 503, "PROVIDER_UNAVAILABLE_ERROR"),
        (ProviderResponseError("raw vendor json"), 502, "PROVIDER_RESPONSE_ERROR"),
        (RuntimeError("internal stack secret"), 500, "INTERNAL_SERVER_ERROR"),
    ],
)
def test_http_error_mapping_and_sanitization(
    tmp_path: Path,
    raised_exc: BaseException,
    expected_status: int,
    expected_code: str,
) -> None:
    stub = _StubTranscriptionService(error=raised_exc)
    wav_bytes = build_wav_bytes()

    with _make_client_with_stub(stub, tmp_path) as client:
        response = client.post(
            "/api/v1/transcriptions",
            files={"file": ("clip.wav", io.BytesIO(wav_bytes), "audio/wav")},
        )

    assert response.status_code == expected_status
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == expected_code
    assert body["error"]["request_id"] == response.headers["X-Request-ID"]
    assert "secret_key_123" not in response.text
    assert "raw vendor json" not in response.text
    assert "internal stack secret" not in response.text


def test_upload_handle_closed_on_success_and_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    close_calls = {"count": 0}
    original_close = StarletteUploadFile.close

    async def tracked_close(self: StarletteUploadFile) -> None:
        close_calls["count"] += 1
        await original_close(self)

    monkeypatch.setattr(StarletteUploadFile, "close", tracked_close)
    wav_bytes = build_wav_bytes()

    ok_stub = _StubTranscriptionService()
    with _make_client_with_stub(ok_stub, tmp_path) as client:
        res_ok = client.post(
            "/api/v1/transcriptions",
            files={"file": ("clip.wav", io.BytesIO(wav_bytes), "audio/wav")},
        )
        assert res_ok.status_code == 200

    err_stub = _StubTranscriptionService(error=ProviderTimeoutError())
    with _make_client_with_stub(err_stub, tmp_path) as client:
        res_err = client.post(
            "/api/v1/transcriptions",
            files={"file": ("clip.wav", io.BytesIO(wav_bytes), "audio/wav")},
        )
        assert res_err.status_code == 504

    assert close_calls["count"] >= 2
    assert ok_stub.calls[0].audio.stream.closed is True
    assert err_stub.calls[0].audio.stream.closed is True


@pytest.mark.asyncio
async def test_cancellation_propagates_closes_upload_and_cleans_temp_storage(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    close_calls = {"count": 0}
    original_close = StarletteUploadFile.close

    async def tracked_close(self: StarletteUploadFile) -> None:
        close_calls["count"] += 1
        await original_close(self)

    monkeypatch.setattr(StarletteUploadFile, "close", tracked_close)

    temp_dir = tmp_path / "scalar-audio"
    settings = Settings(_env_file=None, audio_temp_directory=temp_dir, sarvam_api_key="mock_key")
    storage = build_audio_storage(settings)
    ingestion = build_audio_ingestion_service(settings, storage=storage)

    class _SlowTransport(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            await asyncio.sleep(5)
            return httpx.Response(200, json={"transcript": "never"})

    service = build_transcription_service(
        settings,
        audio_ingestion=ingestion,
        provider=SarvamProvider(
            client=SarvamClient(api_key="mock_key", transport=_SlowTransport()),
            storage_reader=storage,
        ),
    )

    app = create_app(settings=settings)
    app.dependency_overrides[get_transcription_service] = lambda: service

    wav_bytes = build_wav_bytes()

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as async_client:
        task = asyncio.create_task(
            async_client.post(
                "/api/v1/transcriptions",
                files={"file": ("cancel.wav", io.BytesIO(wav_bytes), "audio/wav")},
            )
        )
        await asyncio.sleep(0.05)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    assert close_calls["count"] >= 1
    assert list(temp_dir.iterdir()) == []


def test_real_ingestion_via_http_enforces_limits_and_cleans_temp_files(tmp_path: Path) -> None:
    temp_dir = tmp_path / "scalar-audio"
    settings = Settings(
        _env_file=None,
        audio_temp_directory=temp_dir,
        audio_max_file_size_mb=0.001,  # ~1 KB limit
        sarvam_api_key="mock_key",
    )
    storage = build_audio_storage(settings)
    ingestion = build_audio_ingestion_service(settings, storage=storage)
    service = build_transcription_service(
        settings,
        audio_ingestion=ingestion,
        provider=SarvamProvider(
            client=SarvamClient(
                api_key="mock_key",
                transport=httpx.MockTransport(
                    lambda _req: httpx.Response(
                        200,
                        json={"transcript": "ok", "language_code": "en-IN"},
                    )
                ),
            ),
            storage_reader=storage,
        ),
    )
    app = create_app(settings=settings)
    app.dependency_overrides[get_transcription_service] = lambda: service

    with TestClient(app, raise_server_exceptions=False) as client:
        # Oversized WAV (~16 KB > 1 KB)
        big_wav = build_wav_bytes(duration_seconds=0.5)
        res_big = client.post(
            "/api/v1/transcriptions",
            files={"file": ("big.wav", io.BytesIO(big_wav), "audio/wav")},
        )
        assert res_big.status_code == 413
        assert res_big.json()["error"]["code"] == "AUDIO_FILE_TOO_LARGE"
        assert not temp_dir.exists() or list(temp_dir.iterdir()) == []

        # Empty WAV
        res_empty = client.post(
            "/api/v1/transcriptions",
            files={"file": ("empty.wav", io.BytesIO(b""), "audio/wav")},
        )
        assert res_empty.status_code == 400
        assert res_empty.json()["error"]["code"] == "EMPTY_AUDIO"
        assert not temp_dir.exists() or list(temp_dir.iterdir()) == []

        # Unsupported extension
        res_bad_ext = client.post(
            "/api/v1/transcriptions",
            files={"file": ("notes.txt", io.BytesIO(b"hello"), "text/plain")},
        )
        assert res_bad_ext.status_code == 415
        assert res_bad_ext.json()["error"]["code"] == "UNSUPPORTED_AUDIO_FORMAT"
        assert not temp_dir.exists() or list(temp_dir.iterdir()) == []

        # Corrupt WAV (streamed to temp_dir, then cleaned up on CorruptAudioError)
        res_corrupt = client.post(
            "/api/v1/transcriptions",
            files={
                "file": (
                    "corrupt.wav",
                    io.BytesIO(b"RIFF\x10\x00\x00\x00WAVEbroken"),
                    "audio/wav",
                )
            },
        )
        assert res_corrupt.status_code == 422
        assert res_corrupt.json()["error"]["code"] == "CORRUPT_AUDIO"
        assert list(temp_dir.iterdir()) == []


def test_openapi_contract_documents_transcriptions_and_health_routes(tmp_path: Path) -> None:
    app = create_app(settings=Settings(_env_file=None, audio_temp_directory=tmp_path))
    with TestClient(app) as client:
        schema = client.get("/openapi.json").json()
        assert "/health" in schema["paths"]
        assert "/api/v1/health" in schema["paths"]
        assert "/api/v1/transcriptions" in schema["paths"]

        post_spec = schema["paths"]["/api/v1/transcriptions"]["post"]
        assert "multipart/form-data" in post_spec["requestBody"]["content"]
        for expected_code in ("200", "400", "413", "415", "422", "500", "502", "503", "504"):
            assert expected_code in post_spec["responses"]


def test_inbound_http_adapter_does_not_import_sarvam_or_httpx() -> None:
    inbound_root = (
        Path(__file__).resolve().parents[2] / "voice_engine" / "adapters" / "inbound" / "http"
    )
    for py_file in inbound_root.rglob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith(("httpx", "sarvamai"))
                    assert "adapters.outbound" not in alias.name
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith(("httpx", "sarvamai"))
                assert "adapters.outbound" not in node.module
