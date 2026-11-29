"""Unit tests for SarvamClient HTTP transport, timeouts, and error translation."""

import io
import json

import httpx
import pytest
from voice_engine.adapters.outbound.stt.sarvam.client import SarvamClient
from voice_engine.domain.transcription.exceptions import (
    ProviderAuthenticationError,
    ProviderConfigurationError,
    ProviderInvalidRequestError,
    ProviderQuotaExceededError,
    ProviderRateLimitError,
    ProviderResponseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)


@pytest.mark.asyncio
async def test_sarvam_client_success_sends_expected_multipart_and_headers() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["api_key"] = request.headers.get("api-subscription-key")
        captured["body"] = request.content
        return httpx.Response(
            200,
            json={
                "request_id": "req_001",
                "transcript": "నమస్కారం",
                "language_code": "te-IN",
                "language_probability": 0.96,
            },
        )

    client = SarvamClient(
        api_key="test_sarvam_secret_key",
        transport=httpx.MockTransport(handler),
    )

    payload = await client.transcribe_file(
        file_stream=io.BytesIO(b"RIFF\x00\x00\x00\x00WAVE"),
        filename="clip.wav",
        mime_type="audio/wav",
        mode="transcribe",
        language_code="te-IN",
        with_timestamps=True,
        keyterms=["Hyderabad", "Scalar"],
    )

    assert captured["url"] == "https://api.sarvam.ai/speech-to-text"
    assert captured["api_key"] == "test_sarvam_secret_key"
    body_bytes = captured["body"]
    assert isinstance(body_bytes, bytes)
    assert b"saaras:v4" in body_bytes
    assert b'name="with_timestamps"' in body_bytes
    assert b"true" in body_bytes
    assert b'["Hyderabad", "Scalar"]' in body_bytes
    assert payload["transcript"] == "నమస్కారం"


@pytest.mark.asyncio
async def test_sarvam_client_omits_with_timestamps_when_false() -> None:
    captured: dict[str, bytes] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = request.content
        return httpx.Response(200, json={"transcript": "ok"})

    client = SarvamClient(api_key="k", transport=httpx.MockTransport(handler))
    await client.transcribe_file(
        file_stream=io.BytesIO(b"RIFF\x00\x00\x00\x00WAVE"),
        filename="clip.wav",
        mime_type="audio/wav",
        mode="transcribe",
        language_code="unknown",
        with_timestamps=False,
    )
    assert b"with_timestamps" not in captured["body"]


@pytest.mark.asyncio
async def test_sarvam_client_requires_api_key() -> None:
    client = SarvamClient(api_key=None)
    with pytest.raises(ProviderConfigurationError):
        await client.transcribe_file(
            file_stream=io.BytesIO(b"abc"),
            filename="clip.wav",
            mime_type="audio/wav",
            mode="transcribe",
            language_code="unknown",
        )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status_code", "body", "expected_exc"),
    [
        (401, {"error": {"code": "invalid_api_key_error"}}, ProviderAuthenticationError),
        (403, {"error": {"code": "invalid_api_key_error"}}, ProviderAuthenticationError),
        (402, {"error": {"code": "insufficient_quota_error"}}, ProviderQuotaExceededError),
        (429, {"error": {"code": "rate_limit_exceeded_error"}}, ProviderRateLimitError),
        (
            400,
            {"error": {"code": "invalid_request_error", "message": "bad codec"}},
            ProviderInvalidRequestError,
        ),
        (422, {"error": {"code": "invalid_request_error"}}, ProviderInvalidRequestError),
        (500, {"error": {"code": "internal_server_error"}}, ProviderUnavailableError),
        (503, {"error": {"code": "service_unavailable"}}, ProviderUnavailableError),
    ],
)
async def test_sarvam_client_maps_http_errors(
    status_code: int,
    body: dict[str, object],
    expected_exc: type[Exception],
) -> None:
    client = SarvamClient(
        api_key="super_secret_key",
        transport=httpx.MockTransport(lambda _req: httpx.Response(status_code, json=body)),
    )

    with pytest.raises(expected_exc) as exc_info:
        await client.transcribe_file(
            file_stream=io.BytesIO(b"abc"),
            filename="clip.wav",
            mime_type="audio/wav",
            mode="transcribe",
            language_code="unknown",
        )

    assert "super_secret_key" not in str(exc_info.value)


@pytest.mark.asyncio
async def test_sarvam_client_handles_timeout_and_network_errors() -> None:
    def raise_timeout(_req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    def raise_connect(_req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    timeout_client = SarvamClient(
        api_key="k",
        transport=httpx.MockTransport(raise_timeout),
    )
    with pytest.raises(ProviderTimeoutError):
        await timeout_client.transcribe_file(
            file_stream=io.BytesIO(b"abc"),
            filename="clip.wav",
            mime_type="audio/wav",
            mode="transcribe",
            language_code="unknown",
        )

    net_client = SarvamClient(
        api_key="k",
        transport=httpx.MockTransport(raise_connect),
    )
    with pytest.raises(ProviderUnavailableError):
        await net_client.transcribe_file(
            file_stream=io.BytesIO(b"abc"),
            filename="clip.wav",
            mime_type="audio/wav",
            mode="transcribe",
            language_code="unknown",
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("raw_content", [b"not json", json.dumps(["unexpected", "list"]).encode()])
async def test_sarvam_client_rejects_malformed_or_unexpected_json(raw_content: bytes) -> None:
    client = SarvamClient(
        api_key="k",
        transport=httpx.MockTransport(
            lambda _req: httpx.Response(
                200,
                content=raw_content,
                headers={"content-type": "application/json"},
            )
        ),
    )

    with pytest.raises(ProviderResponseError):
        await client.transcribe_file(
            file_stream=io.BytesIO(b"abc"),
            filename="clip.wav",
            mime_type="audio/wav",
            mode="transcribe",
            language_code="unknown",
        )
