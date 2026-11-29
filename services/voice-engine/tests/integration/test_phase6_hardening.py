"""Integration tests for Phase 6 security, reliability, and observability hardening."""

import ast
import asyncio
import concurrent.futures
import io
from pathlib import Path
from typing import Any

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
    get_transcription_service,
)
from voice_engine.main import create_app

from tests.audio_fixtures import build_wav_bytes


class _StubService:
    def __init__(
        self,
        *,
        delay_seconds: float = 0.0,
        raise_cancelled: bool = False,
        transcript: str = "sensitive user spoken transcript phrase",
    ) -> None:
        self._delay_seconds = delay_seconds
        self._raise_cancelled = raise_cancelled
        self._transcript = transcript
        self.calls: list[TranscriptionRequest] = []

    async def transcribe(self, request: TranscriptionRequest) -> TranscriptionResult:
        self.calls.append(request)
        if self._delay_seconds > 0:
            await asyncio.sleep(self._delay_seconds)
        if self._raise_cancelled:
            raise asyncio.CancelledError()
        return TranscriptionResult(
            transcription_id="tr_p6_1",
            session_id=request.session_id,
            transcript=self._transcript,
            detected_language="en-IN",
            language_confidence=0.99,
            segments=None,
            provider_name="stub",
            provider_model="stub-v1",
            provider_latency_ms=10,
            processing_latency_ms=15,
            audio_metadata={
                "audio_id": "aud_p6_1",
                "original_filename": "clip.wav",
                "format": "wav",
                "mime_type": "audio/wav",
                "file_size_bytes": 4096,
                "duration_ms": 500,
                "sample_rate": 16000,
                "channels": 1,
                "bit_depth": 16,
            },
        )


def _upload_kwargs() -> dict[str, Any]:
    wav_bytes = build_wav_bytes(duration_seconds=0.25)
    return {"files": {"file": ("clip.wav", io.BytesIO(wav_bytes), "audio/wav")}}


def _settings(tmp_path: Path, **overrides: Any) -> Settings:
    defaults: dict[str, Any] = {
        "_env_file": None,
        "audio_temp_directory": tmp_path,
        "sarvam_api_key": "fake_sarvam_key_never_logged",
        "auth_enabled": False,
        "rate_limit_enabled": False,
    }
    defaults.update(overrides)
    return Settings(**defaults)


def test_api_key_auth_enforced_when_enabled(tmp_path: Path) -> None:
    app = create_app(
        _settings(
            tmp_path,
            auth_enabled=True,
            voice_engine_api_keys="valid-key-1,valid-key-2",
            auth_require_for_health=False,
        )
    )
    app.dependency_overrides[get_transcription_service] = lambda: _StubService()

    with TestClient(app) as client:
        # Liveness and readiness stay open when AUTH_REQUIRE_FOR_HEALTH=false,
        # while operational /metrics still requires authentication when AUTH_ENABLED=true.
        assert client.get("/health").status_code == 200
        assert client.get("/ready").status_code == 200
        assert client.get("/metrics").status_code == 401
        assert client.get("/metrics", headers={"X-API-Key": "valid-key-1"}).status_code == 200

        # Missing / invalid keys rejected cleanly with 401 + WWW-Authenticate.
        missing = client.post("/api/v1/transcriptions", **_upload_kwargs())
        assert missing.status_code == 401
        assert missing.headers.get("WWW-Authenticate") == "Bearer"
        assert missing.headers.get("X-Request-ID")
        assert missing.json()["error"]["code"] == "UNAUTHORIZED"

        wrong = client.post(
            "/api/v1/transcriptions",
            headers={"Authorization": "Bearer wrong-key"},
            **_upload_kwargs(),
        )
        assert wrong.status_code == 401

        ok_x = client.post(
            "/api/v1/transcriptions",
            headers={"X-API-Key": "valid-key-1"},
            **_upload_kwargs(),
        )
        assert ok_x.status_code == 200

        ok_bearer = client.post(
            "/api/v1/transcriptions",
            headers={"Authorization": "Bearer valid-key-2"},
            **_upload_kwargs(),
        )
        assert ok_bearer.status_code == 200


def test_health_readiness_and_metrics_auth_when_required(tmp_path: Path) -> None:
    app = create_app(
        _settings(
            tmp_path,
            auth_enabled=True,
            auth_require_for_health=True,
            voice_engine_api_keys="ops-key",
        )
    )
    with TestClient(app) as client:
        assert client.get("/health").status_code == 401
        assert client.get("/ready").status_code == 401
        assert client.get("/metrics").status_code == 401

        headers = {"X-API-Key": "ops-key"}
        assert client.get("/health", headers=headers).status_code == 200
        assert client.get("/ready", headers=headers).status_code == 200
        assert client.get("/metrics", headers=headers).status_code == 200


def test_readiness_returns_503_on_missing_credentials_or_unwritable_storage(
    tmp_path: Path,
) -> None:
    # Missing Sarvam API key
    app_no_key = create_app(_settings(tmp_path, sarvam_api_key=None))
    with TestClient(app_no_key) as client:
        resp = client.get("/api/v1/ready")
        assert resp.status_code == 503
        body = resp.json()
        assert body["status"] == "not_ready"
        assert body["checks"]["temporary_storage"] == "ok"
        assert body["checks"]["stt_provider_config"] == "missing_credentials"

    # Unwritable temp directory (pointing to an existing regular file)
    blocker = tmp_path / "blocker_file"
    blocker.write_text("x", encoding="utf-8")
    app_bad_dir = create_app(_settings(tmp_path, audio_temp_directory=blocker))
    with TestClient(app_bad_dir) as client:
        resp = client.get("/ready")
        assert resp.status_code == 503
        body = resp.json()
        assert body["status"] == "not_ready"
        assert body["checks"]["temporary_storage"] == "error"
        assert str(blocker) not in resp.text


def test_security_headers_and_restrictive_cors(tmp_path: Path) -> None:
    app = create_app(
        _settings(
            tmp_path,
            cors_allowed_origins="https://app.scalar.local",
        )
    )
    with TestClient(app) as client:
        allowed = client.get("/health", headers={"Origin": "https://app.scalar.local"})
        assert allowed.status_code == 200
        assert allowed.headers.get("access-control-allow-origin") == "https://app.scalar.local"
        assert allowed.headers.get("x-content-type-options") == "nosniff"
        assert allowed.headers.get("x-frame-options") == "DENY"
        assert allowed.headers.get("referrer-policy") == "no-referrer"
        assert allowed.headers.get("cache-control") == "no-store"

        disallowed = client.get("/health", headers={"Origin": "https://evil.example"})
        assert disallowed.status_code == 200
        assert "access-control-allow-origin" not in disallowed.headers


def test_request_body_size_limit_enforced_with_and_without_content_length(
    tmp_path: Path,
) -> None:
    app = create_app(
        _settings(tmp_path, request_max_body_size_mb=0.001, audio_max_file_size_mb=0.001)
    )
    with TestClient(app) as client:
        big_payload = b"a" * 2048
        # Normal POST sends Content-Length header
        resp = client.post(
            "/api/v1/transcriptions",
            files={"file": ("clip.wav", io.BytesIO(big_payload), "audio/wav")},
        )
        assert resp.status_code == 413
        assert resp.headers.get("X-Request-ID")
        assert resp.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"


@pytest.mark.asyncio
async def test_streaming_body_size_limit_without_content_length_returns_413(
    tmp_path: Path,
) -> None:
    app = create_app(
        _settings(tmp_path, request_max_body_size_mb=0.001, audio_max_file_size_mb=0.001)
    )

    async def _chunk_gen() -> Any:
        yield (
            b"--abc\r\n"
            b'Content-Disposition: form-data; name="file"; filename="clip.wav"\r\n'
            b"Content-Type: audio/wav\r\n\r\n"
        )
        for _ in range(5):
            yield b"x" * 512
        yield b"\r\n--abc--\r\n"

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        resp = await client.post(
            "/api/v1/transcriptions",
            content=_chunk_gen(),
            headers={"Content-Type": "multipart/form-data; boundary=abc"},
        )
    assert resp.status_code == 413
    assert resp.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"


def test_rate_limit_enforced_when_enabled(tmp_path: Path) -> None:
    app = create_app(
        _settings(
            tmp_path,
            rate_limit_enabled=True,
            rate_limit_requests=2,
            rate_limit_window_seconds=60,
        )
    )
    app.dependency_overrides[get_transcription_service] = lambda: _StubService()

    with TestClient(app) as client:
        r1 = client.post("/api/v1/transcriptions", **_upload_kwargs())
        r2 = client.post("/api/v1/transcriptions", **_upload_kwargs())
        r3 = client.post("/api/v1/transcriptions", **_upload_kwargs())

        assert r1.status_code == 200
        assert r1.headers.get("X-RateLimit-Limit") == "2"
        assert r1.headers.get("X-RateLimit-Remaining") == "1"
        assert r2.status_code == 200
        assert r2.headers.get("X-RateLimit-Remaining") == "0"
        assert r3.status_code == 429
        assert r3.headers.get("Retry-After")
        assert r3.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"


def test_outer_timeout_returns_504_and_cancellation_propagates(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path, http_request_timeout_seconds=0.05))
    app.dependency_overrides[get_transcription_service] = lambda: _StubService(delay_seconds=0.3)

    with TestClient(app) as client:
        resp = client.post("/api/v1/transcriptions", **_upload_kwargs())
        assert resp.status_code == 504
        assert resp.headers.get("X-Request-ID")
        assert resp.json()["error"]["code"] == "REQUEST_TIMEOUT"

    app_cancel = create_app(_settings(tmp_path, http_request_timeout_seconds=5.0))
    app_cancel.dependency_overrides[get_transcription_service] = lambda: _StubService(
        raise_cancelled=True
    )
    with TestClient(app_cancel, raise_server_exceptions=True) as client:
        with pytest.raises((asyncio.CancelledError, concurrent.futures.CancelledError)):
            client.post("/api/v1/transcriptions", **_upload_kwargs())


@pytest.mark.asyncio
async def test_concurrent_requests_isolate_request_ids_and_record_metrics(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    secret_sarvam = "secret_sarvam_key_999"
    secret_client = "secret_client_api_key_888"
    secret_transcript = "CONFIDENTIAL_TRANSCRIPT_DO_NOT_LOG"
    app = create_app(
        _settings(
            tmp_path,
            sarvam_api_key=secret_sarvam,
            auth_enabled=True,
            voice_engine_api_keys=secret_client,
        )
    )
    app.dependency_overrides[get_transcription_service] = lambda: _StubService(
        delay_seconds=0.02,
        transcript=secret_transcript,
    )

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:

        async def _call(idx: int) -> httpx.Response:
            wav_bytes = build_wav_bytes(duration_seconds=0.2)
            return await client.post(
                "/api/v1/transcriptions",
                headers={
                    "Authorization": f"Bearer {secret_client}",
                    "X-Request-ID": f"req-conc-{idx}",
                },
                files={"file": ("clip.wav", wav_bytes, "audio/wav")},
            )

        responses = await asyncio.gather(*[_call(i) for i in range(4)])

    for idx, resp in enumerate(responses):
        assert resp.status_code == 200
        assert resp.headers.get("X-Request-ID") == f"req-conc-{idx}"
        assert resp.json()["data"]["request_id"] == f"req-conc-{idx}"

    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        metrics_resp = await client.get(
            "/metrics",
            headers={"Authorization": f"Bearer {secret_client}"},
        )
    assert metrics_resp.status_code == 200
    assert (
        'scalar_transcriptions_total{provider="stub",outcome="success",'
        'error_category="none",mode="sync"} 4' in metrics_resp.text
    )

    captured = capsys.readouterr()
    combined_logs = captured.out + "\n" + captured.err
    assert "transcription_request endpoint=/api/v1/transcriptions" in combined_logs
    for idx in range(4):
        assert f"req=req-conc-{idx}" in combined_logs
    assert secret_sarvam not in combined_logs
    assert secret_client not in combined_logs
    assert secret_transcript not in combined_logs
    assert str(tmp_path) not in combined_logs


def test_domain_and_application_layers_remain_isolated_from_phase6_adapters() -> None:
    package_root = Path(__file__).resolve().parents[2] / "voice_engine"
    forbidden = {
        "fastapi",
        "httpx",
        "starlette",
        "mutagen",
        "sarvam",
        "security",
        "rate_limiter",
        "monitoring",
    }

    for subpkg in ("domain", "application"):
        for py_file in (package_root / subpkg).rglob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        parts = set(alias.name.split("."))
                        assert not (parts & forbidden), f"{py_file} imports {alias.name}"
                elif isinstance(node, ast.ImportFrom) and node.module:
                    parts = set(node.module.split("."))
                    assert not (parts & forbidden), f"{py_file} imports {node.module}"


@pytest.mark.asyncio
async def test_slow_stalled_upload_triggers_408_upload_timeout_and_leaves_no_temp_files(
    tmp_path: Path,
) -> None:
    app = create_app(
        _settings(
            tmp_path,
            upload_timeout_seconds=0.05,
            http_request_timeout_seconds=5.0,
        )
    )
    app.dependency_overrides[get_transcription_service] = lambda: _StubService()

    async def _stalled_upload() -> Any:
        yield (
            b"--abc\r\n"
            b'Content-Disposition: form-data; name="file"; filename="clip.wav"\r\n'
            b"Content-Type: audio/wav\r\n\r\n"
        )
        await asyncio.sleep(0.25)
        yield build_wav_bytes(duration_seconds=0.1)
        yield b"\r\n--abc--\r\n"

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        resp = await client.post(
            "/api/v1/transcriptions",
            content=_stalled_upload(),
            headers={"Content-Type": "multipart/form-data; boundary=abc"},
        )

    assert resp.status_code == 408
    assert resp.headers.get("X-Request-ID")
    assert resp.json()["error"]["code"] == "UPLOAD_TIMEOUT"
    assert list(tmp_path.iterdir()) == []


@pytest.mark.asyncio
async def test_proxy_aware_rate_limit_isolates_clients_and_blocks_spoofing(
    tmp_path: Path,
) -> None:
    app = create_app(
        _settings(
            tmp_path,
            rate_limit_enabled=True,
            rate_limit_requests=1,
            rate_limit_window_seconds=60,
            trusted_proxy_cidrs="10.0.0.0/8",
        )
    )
    app.dependency_overrides[get_transcription_service] = lambda: _StubService()

    # Use ASGI scope directly to simulate immediate TCP peer IP = trusted proxy 10.0.0.2
    # vs untrusted direct peer 203.0.113.99.
    async def _post_as(peer_ip: str, xff: str | None = None) -> int:
        headers = {"X-Forwarded-For": xff} if xff else {}
        wav_bytes = build_wav_bytes(duration_seconds=0.1)
        transport = httpx.ASGITransport(app=app, client=(peer_ip, 40000))
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            resp = await client.post(
                "/api/v1/transcriptions",
                headers=headers,
                files={"file": ("clip.wav", wav_bytes, "audio/wav")},
            )
            return resp.status_code

    # Two distinct clients behind trusted proxy get independent rate-limit buckets.
    assert await _post_as("10.0.0.2", "198.51.100.1") == 200
    assert await _post_as("10.0.0.2", "198.51.100.2") == 200
    # Spoofed left-most IP cannot escape bucket of real right-most client 198.51.100.1.
    assert await _post_as("10.0.0.2", "9.9.9.9, 198.51.100.1") == 429

    # Untrusted peer cannot spoof XFF to bypass its own rate-limit bucket.
    assert await _post_as("203.0.113.99", "198.51.100.50") == 200
    assert await _post_as("203.0.113.99", "198.51.100.51") == 429


@pytest.mark.asyncio
async def test_full_pipeline_timeout_and_cancellation_cleanup_provider_and_temp_audio(
    tmp_path: Path,
) -> None:
    provider_cancelled = False
    provider_completed = False
    transport_closed = False

    class _SlowCancellingTransport(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            nonlocal provider_cancelled, provider_completed
            try:
                await asyncio.sleep(0.4)
                provider_completed = True
                return httpx.Response(200, json={"transcript": "should not finish"})
            except asyncio.CancelledError:
                provider_cancelled = True
                raise

        async def aclose(self) -> None:
            nonlocal transport_closed
            transport_closed = True

    settings = _settings(
        tmp_path,
        http_request_timeout_seconds=0.05,
        stt_request_timeout_seconds=10.0,
        sarvam_api_key="test_key_never_logged",
    )
    app = create_app(settings)
    storage = build_audio_storage(settings)
    ingestion = build_audio_ingestion_service(settings, storage=storage)
    sarvam_client = SarvamClient(
        api_key="test_key_never_logged",
        timeout_seconds=10.0,
        transport=_SlowCancellingTransport(),
    )
    provider = SarvamProvider(client=sarvam_client, storage_reader=storage)
    real_service = TranscriptionService(audio_ingestion=ingestion, provider=provider)
    app.dependency_overrides[get_transcription_service] = lambda: real_service

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        resp = await client.post(
            "/api/v1/transcriptions",
            files={"file": ("clip.wav", build_wav_bytes(duration_seconds=0.2), "audio/wav")},
        )

    assert resp.status_code == 504
    assert resp.json()["error"]["code"] == "REQUEST_TIMEOUT"
    assert provider_cancelled is True
    assert provider_completed is False
    assert transport_closed is True
    assert list(tmp_path.iterdir()) == []

    # Direct task cancellation propagates CancelledError cleanly without ProviderError wrapping.
    provider_cancelled = False
    transport_closed = False

    task = asyncio.create_task(
        real_service.transcribe(
            TranscriptionRequest(
                audio=IncomingAudioDTO(
                    stream=io.BytesIO(build_wav_bytes(duration_seconds=0.2)),
                    original_filename="cancel.wav",
                    declared_mime_type="audio/wav",
                )
            )
        )
    )
    await asyncio.sleep(0.03)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert provider_cancelled is True
    assert transport_closed is True
    assert list(tmp_path.iterdir()) == []
