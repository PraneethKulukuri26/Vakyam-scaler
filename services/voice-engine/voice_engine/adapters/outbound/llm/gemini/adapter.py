"""Google Gemini outbound adapter implementing StructuredLLMClient."""

import asyncio
import json
import time
from typing import Any

from google import genai
from google.genai import types
from voice_engine.adapters.outbound.llm.gemini.exceptions import map_gemini_error
from voice_engine.use_cases.llm_exceptions import (
    LLMConfigurationError,
    LLMResponseError,
    LLMSafetyRefusalError,
)
from voice_engine.use_cases.llm_ports import (
    LLMProviderCapabilities,
    StructuredLLMRequest,
    StructuredLLMResponse,
)

_SAFETY_FINISH_REASONS = frozenset(
    {
        "SAFETY",
        "PROHIBITED_CONTENT",
        "BLOCKLIST",
        "SPII",
        "RECITATION",
        "IMAGE_SAFETY",
        "IMAGE_PROHIBITED_CONTENT",
    }
)


def _extract_enum_name(value: Any) -> str | None:
    if value is None:
        return None
    name = getattr(value, "name", None)
    return str(name) if name is not None else str(value)


def _check_safety_refusal(response: Any) -> None:
    prompt_feedback = getattr(response, "prompt_feedback", None)
    block_reason = _extract_enum_name(getattr(prompt_feedback, "block_reason", None))
    if block_reason and block_reason != "BLOCK_REASON_UNSPECIFIED":
        raise LLMSafetyRefusalError(
            "Gemini blocked the prompt due to safety policy.",
            details={"block_reason": block_reason},
        )

    candidates = getattr(response, "candidates", None) or ()
    for candidate in candidates:
        finish_reason = _extract_enum_name(getattr(candidate, "finish_reason", None))
        if finish_reason and finish_reason.upper() in _SAFETY_FINISH_REASONS:
            raise LLMSafetyRefusalError(
                "Gemini refused generation due to safety or policy constraints.",
                details={"finish_reason": finish_reason},
            )


class GeminiStructuredLLMClient:
    """Outbound adapter translating StructuredLLMClient calls to Google GenAI SDK."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str = "gemini-3.1-flash-lite",
        sdk_client: Any = None,
    ) -> None:
        cleaned_model = model.strip()
        if not cleaned_model:
            raise LLMConfigurationError("GEMINI_MODEL must not be empty.")

        if sdk_client is None:
            cleaned_key = api_key.strip() if api_key else ""
            if not cleaned_key:
                raise LLMConfigurationError("GEMINI_API_KEY is missing or empty.")
            self._client = genai.Client(api_key=cleaned_key)
        else:
            self._client = sdk_client

        self._capabilities = LLMProviderCapabilities(
            provider_name="gemini",
            model=cleaned_model,
            supports_strict_json_schema=True,
            max_output_tokens=8192,
        )

    @property
    def capabilities(self) -> LLMProviderCapabilities:
        """Return Gemini provider capabilities."""
        return self._capabilities

    async def generate_structured(
        self,
        request: StructuredLLMRequest,
    ) -> StructuredLLMResponse:
        """Invoke Gemini generate_content with isolated system instructions & JSON schema."""
        try:
            schema_obj = json.loads(request.json_schema_json)
        except ValueError as exc:
            raise LLMConfigurationError("Structured output JSON schema is invalid.") from exc

        timeout_ms = max(int(request.timeout_seconds * 1000), 1)
        config = types.GenerateContentConfig(
            system_instruction=request.system_prompt,
            temperature=request.temperature,
            max_output_tokens=request.max_output_tokens,
            response_mime_type="application/json",
            response_json_schema=schema_obj,
            thinking_config=types.ThinkingConfig(thinking_budget=0),
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            http_options=types.HttpOptions(
                timeout=timeout_ms,
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )

        started = time.perf_counter()
        try:
            contents: Any = request.user_payload_json
            if request.attachments:
                contents = [
                    *[
                        types.Part.from_bytes(data=item.data, mime_type=item.mime_type)
                        for item in request.attachments
                    ],
                    request.user_payload_json,
                ]
            response = await self._client.aio.models.generate_content(
                model=self._capabilities.model,
                contents=contents,
                config=config,
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            raise map_gemini_error(exc) from exc

        latency_ms = max(int((time.perf_counter() - started) * 1000), 0)
        _check_safety_refusal(response)

        raw_text = getattr(response, "text", None)
        if not isinstance(raw_text, str) or not raw_text.strip():
            raise LLMResponseError("Gemini returned an empty structured response payload.")

        # Validate raw JSON early at the adapter boundary before returning canonical text
        try:
            parsed = json.loads(raw_text)
        except ValueError as exc:
            raise LLMResponseError("Gemini returned invalid JSON for structured output.") from exc
        if not isinstance(parsed, dict):
            raise LLMResponseError("Gemini structured output root must be a JSON object.")

        usage = getattr(response, "usage_metadata", None)
        input_tokens = getattr(usage, "prompt_token_count", None) if usage else None
        output_tokens = getattr(usage, "candidates_token_count", None) if usage else None
        total_tokens = getattr(usage, "total_token_count", None) if usage else None

        response_id = getattr(response, "response_id", None)
        model_version = getattr(response, "model_version", None)

        return StructuredLLMResponse(
            raw_json_text=raw_text.strip(),
            provider_name="gemini",
            model=str(model_version) if model_version else self._capabilities.model,
            latency_ms=latency_ms,
            request_id=str(response_id) if response_id else request.request_id,
            input_tokens=int(input_tokens) if isinstance(input_tokens, int) else None,
            output_tokens=int(output_tokens) if isinstance(output_tokens, int) else None,
            total_tokens=int(total_tokens) if isinstance(total_tokens, int) else None,
        )
