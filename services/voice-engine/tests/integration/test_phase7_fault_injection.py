"""Phase 7 fault-injection, reliability, and restart-behavior tests."""

import asyncio
import io
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from voice_engine.adapters.outbound.stt.sarvam.client import SarvamClient
from voice_engine.adapters.outbound.stt.sarvam.provider import SarvamProvider
from voice_engine.application.transcription.service import TranscriptionService
from voice_engine.core.config import Settings
from voice_engine.core.dependencies import build_audio_ingestion_service, build_audio_storage
from voice_engine.domain.audio.exceptions import AudioStorageError
from voice_engine.main import create_app

from tests.audio_fixtures import build_wav_bytes

pytestmark = [pytest.mark.integration, pytest.mark.security_reliability]


def _make_fault_app(
    tmp_path: Path,
    handler: Any,
    *,
    timeout_seconds: float = 5.0,
    stt_timeout_seconds: float = 5.0,
    rate_limit_requests: int = 60,
    rate_limit_enabled: bool = False,
) -> Any:
    settings = Settings(
        _env_file=None,
        audio_temp_directory=tmp_path,
        sarvam_api_key="fault_test_secret_key",
        auth_enabled=False,
        http_request_timeout_seconds=timeout_seconds,
        stt_request_timeout_seconds=stt_timeout_seconds,
        rate_limit_enabled=rate_limit_enabled,
        rate_limit_requests=rate_limit_requests,
        rate_limit_window_seconds=60,
    )
    app = create_app(settings)
    storage = build_audio_storage(settings)
    ingestion = build_audio_ingestion_service(settings, storage=storage)
    client = SarvamClient(
        api_key="fault_test_secret_key",
        timeout_seconds=stt_timeout_seconds,
        transport=httpx.MockTransport(handler),
    )
    provider = SarvamProvider(client=client, storage_reader=storage)
    app.state.transcription_service = TranscriptionService(
        audio_ingestion=ingestion,
        provider=provider,
    )
    return app


@pytest.mark.parametrize(
    ("status_code", "body", "expected_http", "expected_error_code"),
    [
        (
            429,
            {"error": {"code": "rate_limit_error", "message": "too fast"}},
            503,
            "PROVIDER_RATE_LIMIT_ERROR",
        ),
        (
            402,
            {"error": {"code": "insufficient_quota_error", "message": "no credits"}},
            502,
            "PROVIDER_QUOTA_EXCEEDED",
        ),
        (
            503,
            {"error": {"code": "service_unavailable", "message": "down"}},
            503,
            "PROVIDER_UNAVAILABLE_ERROR",
        ),
        (
            200,
            {"language_code": "te-IN"},  # missing transcript field
            502,
            "PROVIDER_RESPONSE_ERROR",
        ),
    ],
)
def test_provider_failures_map_canonically_with_zero_retries_and_clean_temp(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    status_code: int,
    body: dict[str, Any],
    expected_http: int,
    expected_error_code: str,
) -> None:
    call_count = 0

    def _handler(_req: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        return httpx.Response(status_code, json=body)

    app = _make_fault_app(tmp_path, _handler)
    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/transcriptions",
            files={"file": ("clip.wav", io.BytesIO(build_wav_bytes()), "audio/wav")},
        )

    assert resp.status_code == expected_http
    assert resp.json()["error"]["code"] == expected_error_code
    assert call_count == 1  # Explicitly verify zero hidden retries.
    assert list(tmp_path.iterdir()) == []
    captured = capsys.readouterr()
    assert "fault_test_secret_key" not in (captured.out + captured.err + resp.text)


def test_provider_invalid_json_and_httpx_timeout_fault_injection(tmp_path: Path) -> None:
    def _bad_json(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"not-json{{{")

    app_bad_json = _make_fault_app(tmp_path, _bad_json)
    with TestClient(app_bad_json) as client:
        r_bad = client.post(
            "/api/v1/transcriptions",
            files={"file": ("clip.wav", io.BytesIO(build_wav_bytes()), "audio/wav")},
        )
    assert r_bad.status_code == 502
    assert r_bad.json()["error"]["code"] == "PROVIDER_RESPONSE_ERROR"
    assert list(tmp_path.iterdir()) == []

    def _timeout(req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out reading sarvam", request=req)

    app_timeout = _make_fault_app(tmp_path, _timeout)
    with TestClient(app_timeout) as client:
        r_to = client.post(
            "/api/v1/transcriptions",
            files={"file": ("clip.wav", io.BytesIO(build_wav_bytes()), "audio/wav")},
        )
    assert r_to.status_code == 504
    assert r_to.json()["error"]["code"] == "PROVIDER_TIMEOUT_ERROR"
    assert list(tmp_path.iterdir()) == []


def test_storage_write_failure_returns_503_without_partial_temp_artifacts(tmp_path: Path) -> None:
    app = _make_fault_app(
        tmp_path,
        lambda _req: httpx.Response(200, json={"transcript": "unused"}),
    )

    async def _fail_save(*_args: Any, **_kwargs: Any) -> Any:
        raise AudioStorageError("Simulated disk-full write failure.")

    app.state.transcription_service._audio_ingestion._storage.save_stream = _fail_save

    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/transcriptions",
            files={"file": ("clip.wav", io.BytesIO(build_wav_bytes()), "audio/wav")},
        )

    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "AUDIO_STORAGE_ERROR"
    assert list(tmp_path.iterdir()) == []


@pytest.mark.asyncio
async def test_concurrent_fault_burst_and_disconnect_leave_no_temp_files_or_tasks(
    tmp_path: Path,
) -> None:
    counter = 0

    def _flaky(_req: httpx.Request) -> httpx.Response:
        nonlocal counter
        counter += 1
        if counter % 2 == 0:
            return httpx.Response(503, json={"error": {"code": "service_unavailable"}})
        return httpx.Response(200, json={"transcript": "ok", "language_code": "en-IN"})

    app = _make_fault_app(tmp_path, _flaky)
    transport = httpx.ASGITransport(app=app)
    baseline_tasks = len(asyncio.all_tasks())

    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        responses = await asyncio.gather(
            *[
                client.post(
                    "/api/v1/transcriptions",
                    files={"file": ("clip.wav", build_wav_bytes(), "audio/wav")},
                )
                for _ in range(10)
            ]
        )

    assert sorted(r.status_code for r in responses) == [200] * 5 + [503] * 5
    assert list(tmp_path.iterdir()) == []
    assert len(asyncio.all_tasks()) <= baseline_tasks + 1


def test_process_restart_resets_in_memory_rate_limiter_and_metrics(tmp_path: Path) -> None:
    app1 = _make_fault_app(
        tmp_path,
        lambda _req: httpx.Response(200, json={"transcript": "ok", "language_code": "en"}),
        rate_limit_enabled=True,
        rate_limit_requests=1,
    )
    with TestClient(app1) as c1:
        assert (
            c1.post(
                "/api/v1/transcriptions",
                files={"file": ("clip.wav", io.BytesIO(build_wav_bytes()), "audio/wav")},
            ).status_code
            == 200
        )
        assert (
            c1.post(
                "/api/v1/transcriptions",
                files={"file": ("clip.wav", io.BytesIO(build_wav_bytes()), "audio/wav")},
            ).status_code
            == 429
        )
        m1 = c1.get("/metrics").text
        assert "scalar_transcription_audio_bytes_count 1" in m1

    # Simulated worker restart (new app instance) resets per-process rate limit & metrics.
    app2 = _make_fault_app(
        tmp_path,
        lambda _req: httpx.Response(200, json={"transcript": "ok", "language_code": "en"}),
        rate_limit_enabled=True,
        rate_limit_requests=1,
    )
    with TestClient(app2) as c2:
        assert (
            c2.post(
                "/api/v1/transcriptions",
                files={"file": ("clip.wav", io.BytesIO(build_wav_bytes()), "audio/wav")},
            ).status_code
            == 200
        )
        m2 = c2.get("/metrics").text
        assert "scalar_transcription_audio_bytes_count 1" in m2
