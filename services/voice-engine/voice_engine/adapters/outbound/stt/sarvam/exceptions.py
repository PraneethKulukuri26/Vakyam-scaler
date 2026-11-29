"""Translation of Sarvam REST API HTTP errors into internal provider exceptions."""

from typing import Any

from voice_engine.domain.transcription.exceptions import (
    ProviderAuthenticationError,
    ProviderError,
    ProviderInvalidRequestError,
    ProviderQuotaExceededError,
    ProviderRateLimitError,
    ProviderResponseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)


def _extract_error_context(payload: Any) -> tuple[str | None, str | None, str | None]:
    """Safely extract (code, message, request_id) from Sarvam error JSON."""
    if not isinstance(payload, dict):
        return None, None, None

    error_obj = payload.get("error")
    if isinstance(error_obj, dict):
        code = error_obj.get("code")
        message = error_obj.get("message")
        request_id = error_obj.get("request_id")
        return (
            str(code) if code is not None else None,
            str(message) if message is not None else None,
            str(request_id) if request_id is not None else None,
        )

    detail = payload.get("detail") or payload.get("message")
    return None, (str(detail) if detail is not None else None), None


def map_sarvam_http_error(status_code: int, payload: Any) -> ProviderError:
    """Map an HTTP status code and optional Sarvam JSON error body to ProviderError."""
    vendor_code, vendor_message, request_id = _extract_error_context(payload)
    details: dict[str, Any] = {"status_code": status_code}
    if vendor_code:
        details["vendor_code"] = vendor_code
    if request_id:
        details["request_id"] = request_id

    if status_code in (401, 403) or vendor_code == "invalid_api_key_error":
        return ProviderAuthenticationError(
            "Sarvam API authentication failed.",
            details=details,
        )

    if status_code == 429 or vendor_code in (
        "rate_limit_exceeded_error",
        "model_rate_limit_exceeded_error",
    ):
        return ProviderRateLimitError(
            "Sarvam API rate limit exceeded.",
            details=details,
        )

    if status_code in (408, 504):
        return ProviderTimeoutError(
            "Sarvam API request timed out.",
            details=details,
        )

    if status_code in (400, 413, 422):
        msg = "Sarvam API rejected the audio or request parameters."
        if vendor_message:
            msg = f"{msg} ({vendor_message})"
        return ProviderInvalidRequestError(msg, details=details)

    if status_code == 402 or vendor_code == "insufficient_quota_error":
        return ProviderQuotaExceededError(
            "Sarvam API billing quota or credits exhausted.",
            details=details,
        )

    if 500 <= status_code <= 599:
        return ProviderUnavailableError(
            "Sarvam API service is temporarily unavailable.",
            details=details,
        )

    return ProviderResponseError(
        f"Sarvam API returned unexpected HTTP status {status_code}.",
        details=details,
    )
