"""Reusable provider-independent LLM Integration Service."""

import asyncio
import logging
import random
import time
from collections.abc import Awaitable, Callable

from voice_engine.use_cases.llm_exceptions import (
    LLMAuthenticationError,
    LLMConfigurationError,
    LLMIntegrationError,
    LLMInvalidRequestError,
    LLMRateLimitError,
    LLMResponseError,
    LLMSafetyRefusalError,
    LLMTimeoutError,
    LLMUnavailableError,
)
from voice_engine.use_cases.llm_ports import (
    LLMProviderCapabilities,
    StructuredLLMClient,
    StructuredLLMRequest,
    StructuredLLMResponse,
)

logger = logging.getLogger(__name__)

_TRANSIENT_ERRORS = (
    LLMRateLimitError,
    LLMTimeoutError,
    LLMUnavailableError,
)


class LLMIntegrationService:
    """Reusable application service managing LLM invocation, timeouts, and bounded retries."""

    def __init__(
        self,
        *,
        provider: StructuredLLMClient | None,
        default_timeout_seconds: float = 30.0,
        max_retries: int = 2,
        retry_base_delay_seconds: float = 0.5,
        sleeper: Callable[[float], Awaitable[None]] = asyncio.sleep,
        rng: Callable[[], float] = random.random,
    ) -> None:
        self._provider = provider
        self._default_timeout_seconds = max(default_timeout_seconds, 0.001)
        self._max_retries = max(0, max_retries)
        self._retry_base_delay_seconds = max(0.0, retry_base_delay_seconds)
        self._sleeper = sleeper
        self._rng = rng

    @property
    def is_configured(self) -> bool:
        """Return whether an active outbound LLM adapter is configured."""
        return self._provider is not None

    @property
    def provider(self) -> StructuredLLMClient | None:
        """The outbound adapter, so other services can share it with their own budgets."""
        return self._provider

    @property
    def capabilities(self) -> LLMProviderCapabilities:
        """Return provider capabilities or raise LLMConfigurationError when unconfigured."""
        if self._provider is None:
            raise LLMConfigurationError(
                "LLM intelligence provider is not configured (missing API key)."
            )
        return self._provider.capabilities

    def _compute_backoff_seconds(self, attempt: int, exc: LLMIntegrationError) -> float:
        if (
            isinstance(exc, LLMRateLimitError)
            and exc.retry_after_seconds is not None
            and exc.retry_after_seconds >= 0
        ):
            return min(exc.retry_after_seconds, 10.0)
        if self._retry_base_delay_seconds <= 0:
            return 0.0
        jitter_factor = 0.75 + (0.5 * self._rng())
        return min(self._retry_base_delay_seconds * (2**attempt) * jitter_factor, 10.0)

    async def invoke_structured(
        self,
        request: StructuredLLMRequest,
    ) -> StructuredLLMResponse:
        """Execute structured generation enforcing timeout, retries, normalization, & telemetry."""
        if self._provider is None:
            raise LLMConfigurationError(
                "LLM intelligence provider is not configured (missing GEMINI_API_KEY)."
            )

        if (
            not request.system_prompt.strip()
            or not request.user_payload_json.strip()
            or not request.json_schema_json.strip()
        ):
            raise LLMInvalidRequestError(
                "Structured LLM request requires non-empty instructions, payload, and JSON schema."
            )

        effective_timeout = (
            min(request.timeout_seconds, self._default_timeout_seconds)
            if request.timeout_seconds > 0
            else self._default_timeout_seconds
        )
        bounded_request = StructuredLLMRequest(
            system_prompt=request.system_prompt,
            user_payload_json=request.user_payload_json,
            json_schema_json=request.json_schema_json,
            schema_name=request.schema_name,
            request_id=request.request_id,
            timeout_seconds=effective_timeout,
            temperature=request.temperature,
            max_output_tokens=request.max_output_tokens,
            attachments=request.attachments,
        )

        caps = self._provider.capabilities
        start_total = time.perf_counter()

        for attempt in range(self._max_retries + 1):
            try:
                response = await asyncio.wait_for(
                    self._provider.generate_structured(bounded_request),
                    timeout=effective_timeout,
                )
                elapsed_ms = int((time.perf_counter() - start_total) * 1000)
                logger.info(
                    "llm_structured_success provider=%s model=%s schema=%s attempt=%d "
                    "latency_ms=%d input_tokens=%s output_tokens=%s total_tokens=%s",
                    response.provider_name,
                    response.model,
                    request.schema_name,
                    attempt + 1,
                    response.latency_ms if response.latency_ms >= 0 else elapsed_ms,
                    response.input_tokens,
                    response.output_tokens,
                    response.total_tokens,
                )
                return response
            except asyncio.CancelledError:
                raise
            except TimeoutError as exc:
                mapped: LLMIntegrationError = LLMTimeoutError(
                    f"LLM provider '{caps.provider_name}' timed out after {effective_timeout:.2f}s."
                )
                if attempt >= self._max_retries:
                    logger.warning(
                        "llm_structured_failed provider=%s model=%s error_code=%s attempts=%d",
                        caps.provider_name,
                        caps.model,
                        mapped.error_code,
                        attempt + 1,
                    )
                    raise mapped from exc
                delay = self._compute_backoff_seconds(attempt, mapped)
                logger.warning(
                    "llm_structured_retry provider=%s error_code=%s attempt=%d delay_s=%.2f",
                    caps.provider_name,
                    mapped.error_code,
                    attempt + 1,
                    delay,
                )
                if delay > 0:
                    await self._sleeper(delay)
            except (
                LLMAuthenticationError,
                LLMConfigurationError,
                LLMInvalidRequestError,
                LLMSafetyRefusalError,
                LLMResponseError,
            ) as exc:
                logger.warning(
                    "llm_structured_non_retryable provider=%s model=%s error_code=%s",
                    caps.provider_name,
                    caps.model,
                    exc.error_code,
                )
                raise
            except _TRANSIENT_ERRORS as exc:
                if attempt >= self._max_retries:
                    logger.warning(
                        "llm_structured_failed provider=%s model=%s error_code=%s attempts=%d",
                        caps.provider_name,
                        caps.model,
                        exc.error_code,
                        attempt + 1,
                    )
                    raise
                delay = self._compute_backoff_seconds(attempt, exc)
                logger.warning(
                    "llm_structured_retry provider=%s error_code=%s attempt=%d delay_s=%.2f",
                    caps.provider_name,
                    exc.error_code,
                    attempt + 1,
                    delay,
                )
                if delay > 0:
                    await self._sleeper(delay)
            except LLMIntegrationError as exc:
                logger.warning(
                    "llm_structured_error provider=%s model=%s error_code=%s",
                    caps.provider_name,
                    caps.model,
                    exc.error_code,
                )
                raise
            except Exception as exc:
                logger.warning(
                    "llm_structured_unexpected_error provider=%s error_type=%s",
                    caps.provider_name,
                    type(exc).__name__,
                )
                raise LLMResponseError(
                    "Intelligence provider failed with an unexpected internal error."
                ) from exc

        raise LLMUnavailableError("Intelligence provider failed after retry attempts.")
