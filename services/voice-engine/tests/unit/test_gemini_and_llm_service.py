"""Unit tests for Gemini adapter, LLMIntegrationService, errors, retries, & unconfigured startup."""

import asyncio
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from google.genai import errors as genai_errors
from voice_engine.adapters.outbound.llm.gemini import GeminiStructuredLLMClient
from voice_engine.application.intelligence import LLMIntegrationService
from voice_engine.core.config import Settings
from voice_engine.core.dependencies import (
    build_gemini_llm_client,
    build_llm_integration_service,
    build_use_case_registry,
)
from voice_engine.main import create_app
from voice_engine.use_cases import UseCaseId
from voice_engine.use_cases.llm_exceptions import (
    LLMAuthenticationError,
    LLMConfigurationError,
    LLMInvalidRequestError,
    LLMRateLimitError,
    LLMResponseError,
    LLMSafetyRefusalError,
    LLMTimeoutError,
    LLMUnavailableError,
)
from voice_engine.use_cases.llm_ports import (
    LLMProviderCapabilities,
    StructuredLLMRequest,
    StructuredLLMResponse,
)

pytestmark = pytest.mark.unit


@dataclass
class _FakeUsage:
    prompt_token_count: int | None = None
    candidates_token_count: int | None = None
    total_token_count: int | None = None


@dataclass
class _FakeCandidate:
    finish_reason: str | None = "STOP"


@dataclass
class _FakePromptFeedback:
    block_reason: str | None = None


@dataclass
class _FakeGenAIResponse:
    text: str | None
    response_id: str | None = "resp_gem_1"
    model_version: str | None = "gemini-2.5-flash"
    usage_metadata: _FakeUsage | None = None
    candidates: tuple[_FakeCandidate, ...] = (_FakeCandidate(),)
    prompt_feedback: _FakePromptFeedback | None = None


class _FakeModelsNamespace:
    def __init__(self, handler: Any) -> None:
        self._handler = handler
        self.calls: list[dict[str, Any]] = []

    async def generate_content(self, *, model: str, contents: str, config: Any) -> Any:
        self.calls.append({"model": model, "contents": contents, "config": config})
        res = self._handler(model=model, contents=contents, config=config)
        if asyncio.iscoroutine(res):
            return await res
        return res


class _FakeAioNamespace:
    def __init__(self, handler: Any) -> None:
        self.models = _FakeModelsNamespace(handler)


class _FakeGenAISDKClient:
    def __init__(self, handler: Any) -> None:
        self.aio = _FakeAioNamespace(handler)


def _sample_request(timeout_seconds: float = 12.0) -> StructuredLLMRequest:
    return StructuredLLMRequest(
        system_prompt="Static instruction",
        user_payload_json='{"transcript": "2 kg apples"}',
        json_schema_json='{"type": "OBJECT", "properties": {"ok": {"type": "BOOLEAN"}}}',
        schema_name="test_schema",
        request_id="req_test_1",
        timeout_seconds=timeout_seconds,
        temperature=0.0,
        max_output_tokens=512,
    )


@pytest.mark.asyncio
async def test_gemini_adapter_request_response_and_token_metadata_mapping() -> None:
    def _ok_handler(**kwargs: Any) -> _FakeGenAIResponse:
        _ = kwargs
        return _FakeGenAIResponse(
            text='{"ok": true}',
            response_id="gem_resp_42",
            model_version="gemini-2.5-flash-001",
            usage_metadata=_FakeUsage(
                prompt_token_count=120,
                candidates_token_count=35,
                total_token_count=155,
            ),
        )

    sdk = _FakeGenAISDKClient(_ok_handler)
    adapter = GeminiStructuredLLMClient(model="gemini-2.5-flash", sdk_client=sdk)
    resp = await adapter.generate_structured(_sample_request(timeout_seconds=12.5))

    assert len(sdk.aio.models.calls) == 1
    call = sdk.aio.models.calls[0]
    assert call["model"] == "gemini-2.5-flash"
    assert call["contents"] == '{"transcript": "2 kg apples"}'
    assert call["config"].system_instruction == "Static instruction"
    assert call["config"].response_mime_type == "application/json"
    assert call["config"].response_json_schema == {
        "type": "OBJECT",
        "properties": {"ok": {"type": "BOOLEAN"}},
    }
    assert call["config"].http_options.timeout == 12500

    assert json.loads(resp.raw_json_text) == {"ok": True}
    assert resp.provider_name == "gemini"
    assert resp.model == "gemini-2.5-flash-001"
    assert resp.input_tokens == 120
    assert resp.output_tokens == 35
    assert resp.total_tokens == 155
    assert resp.request_id == "gem_resp_42"


@pytest.mark.asyncio
async def test_gemini_adapter_preserves_missing_token_metadata_without_inventing() -> None:
    sdk = _FakeGenAISDKClient(
        lambda **kwargs: _FakeGenAIResponse(
            text='{"ok": false}',
            usage_metadata=_FakeUsage(prompt_token_count=None, candidates_token_count=None),
        )
    )
    adapter = GeminiStructuredLLMClient(model="gemini-2.5-flash", sdk_client=sdk)
    resp = await adapter.generate_structured(_sample_request())
    assert resp.input_tokens is None
    assert resp.output_tokens is None
    assert resp.total_tokens is None


@pytest.mark.asyncio
async def test_gemini_adapter_error_classifications_and_safety_refusal() -> None:
    # 1. Authentication failure
    auth_err = genai_errors.APIError(
        401, {"error": {"code": 401, "message": "bad AIzaSecretKey", "status": "UNAUTHENTICATED"}}
    )
    with pytest.raises(LLMAuthenticationError) as exc_auth:
        await GeminiStructuredLLMClient(
            model="gemini-2.5-flash",
            sdk_client=_FakeGenAISDKClient(lambda **_: (_ for _ in ()).throw(auth_err)),
        ).generate_structured(_sample_request())
    assert "AIzaSecretKey" not in exc_auth.value.message

    # 2. Invalid request
    bad_req = genai_errors.APIError(
        400, {"error": {"code": 400, "message": "bad schema", "status": "INVALID_ARGUMENT"}}
    )
    with pytest.raises(LLMInvalidRequestError):
        await GeminiStructuredLLMClient(
            model="gemini-2.5-flash",
            sdk_client=_FakeGenAISDKClient(lambda **_: (_ for _ in ()).throw(bad_req)),
        ).generate_structured(_sample_request())

    # 3. Rate limit with Retry-After header
    http_429 = httpx.Response(
        429,
        headers={"Retry-After": "1.5"},
        request=httpx.Request("POST", "https://generativelanguage.googleapis.com/v1"),
    )
    rl_err = genai_errors.APIError(
        429,
        {"error": {"code": 429, "message": "quota", "status": "RESOURCE_EXHAUSTED"}},
        response=http_429,
    )
    with pytest.raises(LLMRateLimitError) as exc_rl:
        await GeminiStructuredLLMClient(
            model="gemini-2.5-flash",
            sdk_client=_FakeGenAISDKClient(lambda **_: (_ for _ in ()).throw(rl_err)),
        ).generate_structured(_sample_request())
    assert exc_rl.value.retry_after_seconds == 1.5

    # 4. Safety refusal via finish_reason & prompt_feedback
    with pytest.raises(LLMSafetyRefusalError):
        await GeminiStructuredLLMClient(
            model="gemini-2.5-flash",
            sdk_client=_FakeGenAISDKClient(
                lambda **_: _FakeGenAIResponse(
                    text=None, candidates=(_FakeCandidate(finish_reason="SAFETY"),)
                )
            ),
        ).generate_structured(_sample_request())

    with pytest.raises(LLMSafetyRefusalError):
        await GeminiStructuredLLMClient(
            model="gemini-2.5-flash",
            sdk_client=_FakeGenAISDKClient(
                lambda **_: _FakeGenAIResponse(
                    text='{"ok": true}',
                    prompt_feedback=_FakePromptFeedback(block_reason="SAFETY"),
                )
            ),
        ).generate_structured(_sample_request())

    # 5. Malformed JSON response
    with pytest.raises(LLMResponseError):
        await GeminiStructuredLLMClient(
            model="gemini-2.5-flash",
            sdk_client=_FakeGenAISDKClient(lambda **_: _FakeGenAIResponse(text="{not-json")),
        ).generate_structured(_sample_request())


@pytest.mark.asyncio
async def test_llm_integration_service_retries_transient_errors_only_and_handles_missing_key() -> (
    None
):
    unconfigured = LLMIntegrationService(provider=None)
    assert not unconfigured.is_configured
    with pytest.raises(LLMConfigurationError, match="not configured"):
        await unconfigured.invoke_structured(_sample_request())

    with pytest.raises(LLMConfigurationError):
        GeminiStructuredLLMClient(api_key="", model="gemini-2.5-flash")

    delays: list[float] = []

    async def _fake_sleep(secs: float) -> None:
        delays.append(secs)

    # Rate limit then temporary 503 then success -> retries twice with jitter/retry_after
    attempts = 0

    class _FlakyProvider:
        @property
        def capabilities(self) -> LLMProviderCapabilities:
            return LLMProviderCapabilities(provider_name="fake", model="m1")

        async def generate_structured(
            self,
            request: StructuredLLMRequest,
        ) -> StructuredLLMResponse:
            nonlocal attempts
            _ = request
            attempts += 1
            if attempts == 1:
                raise LLMRateLimitError("rate limit", retry_after_seconds=0.25)
            if attempts == 2:
                raise LLMUnavailableError("503")
            return StructuredLLMResponse(
                raw_json_text='{"ok": true}',
                provider_name="fake",
                model="m1",
                latency_ms=10,
            )

    svc = LLMIntegrationService(
        provider=_FlakyProvider(),
        max_retries=2,
        retry_base_delay_seconds=0.1,
        sleeper=_fake_sleep,
        rng=lambda: 0.5,
    )
    ok = await svc.invoke_structured(_sample_request())
    assert attempts == 3
    assert delays == [0.25, 0.2]
    assert json.loads(ok.raw_json_text) == {"ok": True}

    # Auth/safety/malformed-response NEVER retry
    for non_retry_exc in (
        LLMAuthenticationError("auth"),
        LLMSafetyRefusalError("safety"),
        LLMResponseError("malformed"),
    ):
        calls = 0

        class _FailFast:
            def __init__(self, exc: Exception) -> None:
                self._exc = exc

            @property
            def capabilities(self) -> LLMProviderCapabilities:
                return LLMProviderCapabilities(provider_name="fake", model="m1")

            async def generate_structured(
                self,
                request: StructuredLLMRequest,
            ) -> StructuredLLMResponse:
                nonlocal calls
                _ = request
                calls += 1
                raise self._exc

        with pytest.raises(type(non_retry_exc)):
            await LLMIntegrationService(
                provider=_FailFast(non_retry_exc),
                max_retries=3,
                sleeper=_fake_sleep,
            ).invoke_structured(_sample_request())
        assert calls == 1

    # Timeout triggers retry up to max_retries then raises LLMTimeoutError
    timeout_calls = 0

    class _SlowProvider:
        @property
        def capabilities(self) -> LLMProviderCapabilities:
            return LLMProviderCapabilities(provider_name="fake", model="m1")

        async def generate_structured(
            self,
            request: StructuredLLMRequest,
        ) -> StructuredLLMResponse:
            nonlocal timeout_calls
            _ = request
            timeout_calls += 1
            await asyncio.sleep(0.5)
            return StructuredLLMResponse(
                raw_json_text="{}", provider_name="fake", model="m1", latency_ms=1
            )

    with pytest.raises(LLMTimeoutError):
        await LLMIntegrationService(
            provider=_SlowProvider(),
            default_timeout_seconds=0.02,
            max_retries=1,
            retry_base_delay_seconds=0.0,
            sleeper=_fake_sleep,
        ).invoke_structured(_sample_request(timeout_seconds=0.02))
    assert timeout_calls == 2


def test_app_boots_gracefully_without_gemini_key_and_reports_unready(tmp_path: Path) -> None:
    settings = Settings(
        sqlite_db_path=tmp_path / "nokey.db",
        recording_storage_directory=tmp_path / "rec",
        audio_temp_directory=tmp_path / "tmp",
        gemini_api_key=None,
    )
    assert build_gemini_llm_client(settings) is None
    llm_svc = build_llm_integration_service(settings)
    assert not llm_svc.is_configured

    registry = build_use_case_registry(settings, llm_service=llm_svc)
    assert not registry.resolve(UseCaseId.CREATE_LIST).descriptor.intelligence_ready

    app = create_app(settings)
    with TestClient(app) as client:
        assert not app.state.use_case_registry.resolve(
            UseCaseId.CREATE_LIST
        ).descriptor.intelligence_ready
        # Configured path with key registers ready handler
        configured_settings = Settings(
            sqlite_db_path=tmp_path / "withkey.db",
            recording_storage_directory=tmp_path / "rec2",
            audio_temp_directory=tmp_path / "tmp2",
            gemini_api_key="test-key-value",
            gemini_model="gemini-2.5-flash",
        )
        ready_reg = build_use_case_registry(configured_settings)
        assert ready_reg.resolve(UseCaseId.CREATE_LIST).descriptor.intelligence_ready
        assert client.get("/health").status_code == 200
