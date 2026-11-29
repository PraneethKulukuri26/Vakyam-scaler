"""Normalization of Google Gemini SDK and transport exceptions into LLMIntegrationError."""

from typing import Any

import httpx
from google.genai import errors as genai_errors
from voice_engine.use_cases.llm_exceptions import (
    LLMAuthenticationError,
    LLMConfigurationError,
    LLMIntegrationError,
    LLMInvalidRequestError,
    LLMRateLimitError,
    LLMResponseError,
    LLMTimeoutError,
    LLMUnavailableError,
)


def _extract_retry_after(exc: genai_errors.APIError) -> float | None:
    resp = getattr(exc, "response", None)
    headers = getattr(resp, "headers", None)
    if headers is None:
        return None
    raw = headers.get("retry-after") or headers.get("Retry-After")
    if raw is None:
        return None
    try:
        parsed = float(str(raw).strip())
        return parsed if parsed >= 0 else None
    except ValueError:
        return None


def map_gemini_error(exc: Exception) -> LLMIntegrationError:
    """Translate Google GenAI SDK/HTTP errors into normalized LLMIntegrationError types."""
    if isinstance(exc, LLMIntegrationError):
        return exc

    if isinstance(exc, TimeoutError | httpx.TimeoutException):
        return LLMTimeoutError("Gemini API request timed out.")

    if isinstance(exc, httpx.TransportError):
        return LLMUnavailableError("Gemini API network transport failed temporarily.")

    if isinstance(exc, genai_errors.APIError):
        code = int(getattr(exc, "code", 0) or 0)
        status = str(getattr(exc, "status", "") or "").upper()
        details: dict[str, Any] = {"status_code": code}
        if status:
            details["vendor_status"] = status

        if code in (401, 403) or status in {"UNAUTHENTICATED", "PERMISSION_DENIED"}:
            return LLMAuthenticationError(
                "Gemini API authentication failed.",
                details=details,
            )
        if code == 429 or status == "RESOURCE_EXHAUSTED":
            return LLMRateLimitError(
                "Gemini API rate limit exceeded.",
                details=details,
                retry_after_seconds=_extract_retry_after(exc),
            )
        if code in (408, 504) or status == "DEADLINE_EXCEEDED":
            return LLMTimeoutError("Gemini API request timed out.", details=details)
        if code in (400, 422) or status in {"INVALID_ARGUMENT", "FAILED_PRECONDITION"}:
            return LLMInvalidRequestError(
                "Gemini API rejected the structured generation request.",
                details=details,
            )
        if code in (500, 502, 503) or status in {"INTERNAL", "UNAVAILABLE"}:
            return LLMUnavailableError(
                "Gemini API is temporarily unavailable.",
                details=details,
            )
        return LLMResponseError(
            f"Gemini API returned unexpected status {code}.",
            details=details,
        )

    if isinstance(exc, ValueError):
        return LLMConfigurationError("Invalid Gemini configuration or JSON schema.")

    return LLMResponseError("Gemini API failed unexpectedly.")
