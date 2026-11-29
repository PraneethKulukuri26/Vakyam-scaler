"""Unit tests for inbound HTTP error mapping and request correlation ID helpers."""

import pytest
from voice_engine.adapters.inbound.http.error_mapper import map_scalar_error_to_http
from voice_engine.adapters.inbound.http.middleware import resolve_request_id
from voice_engine.core.errors import ApplicationError, InfrastructureError
from voice_engine.domain.audio.exceptions import (
    AudioDurationExceededError,
    AudioFileTooLargeError,
    AudioFormatMismatchError,
    AudioStorageError,
    CorruptAudioError,
    EmptyAudioError,
    InvalidAudioMetadataError,
    UnsupportedAudioFormatError,
)
from voice_engine.domain.transcription.exceptions import (
    ProviderAuthenticationError,
    ProviderConfigurationError,
    ProviderInvalidRequestError,
    ProviderQuotaExceededError,
    ProviderRateLimitError,
    ProviderResponseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
    UnsupportedProviderCapabilityError,
)
from voice_engine.use_cases.llm_exceptions import (
    LLMAuthenticationError,
    LLMConfigurationError,
    LLMRateLimitError,
    LLMSafetyRefusalError,
    LLMTimeoutError,
)


@pytest.mark.parametrize(
    ("exc", "expected_status", "expected_code"),
    [
        (EmptyAudioError(), 400, "EMPTY_AUDIO"),
        (AudioFileTooLargeError(), 413, "AUDIO_FILE_TOO_LARGE"),
        (UnsupportedAudioFormatError(), 415, "UNSUPPORTED_AUDIO_FORMAT"),
        (AudioFormatMismatchError(), 422, "AUDIO_FORMAT_MISMATCH"),
        (CorruptAudioError(), 422, "CORRUPT_AUDIO"),
        (InvalidAudioMetadataError(), 422, "INVALID_AUDIO_METADATA"),
        (AudioDurationExceededError(), 422, "AUDIO_DURATION_EXCEEDED"),
        (
            UnsupportedProviderCapabilityError("no segments"),
            422,
            "UNSUPPORTED_PROVIDER_CAPABILITY",
        ),
        (
            ApplicationError("bad opt", error_code="INVALID_OPT", status_code=422),
            422,
            "INVALID_OPT",
        ),
        (ProviderAuthenticationError("secret_key_leaked"), 502, "PROVIDER_AUTHENTICATION_ERROR"),
        (ProviderConfigurationError("missing secret"), 502, "PROVIDER_CONFIGURATION_ERROR"),
        (ProviderQuotaExceededError("vendor billing"), 502, "PROVIDER_QUOTA_EXCEEDED"),
        (ProviderRateLimitError("vendor throttle"), 503, "PROVIDER_RATE_LIMIT_ERROR"),
        (ProviderTimeoutError("timed out"), 504, "PROVIDER_TIMEOUT_ERROR"),
        (ProviderUnavailableError("502 raw"), 503, "PROVIDER_UNAVAILABLE_ERROR"),
        (ProviderInvalidRequestError("bad param"), 422, "PROVIDER_INVALID_REQUEST_ERROR"),
        (ProviderResponseError("raw vendor json"), 502, "PROVIDER_RESPONSE_ERROR"),
        (LLMAuthenticationError("bad AIza key"), 502, "LLM_AUTHENTICATION_ERROR"),
        (LLMConfigurationError("missing gem key"), 502, "LLM_CONFIGURATION_ERROR"),
        (LLMRateLimitError("429 throttle"), 503, "LLM_RATE_LIMIT_ERROR"),
        (LLMTimeoutError("gem timeout"), 504, "LLM_TIMEOUT_ERROR"),
        (LLMSafetyRefusalError("blocked policy"), 422, "LLM_SAFETY_REFUSAL"),
        (AudioStorageError("disk error"), 503, "AUDIO_STORAGE_ERROR"),
        (InfrastructureError("io error"), 503, "INFRASTRUCTURE_ERROR"),
    ],
)
def test_map_scalar_error_to_http_status_and_sanitization(
    exc: Exception,
    expected_status: int,
    expected_code: str,
) -> None:
    mapped = map_scalar_error_to_http(exc)  # type: ignore[arg-type]
    assert mapped.status_code == expected_status
    assert mapped.error_code == expected_code
    assert "secret_key_leaked" not in mapped.message
    assert "raw vendor json" not in mapped.message


def test_resolve_request_id_validates_and_bounds_client_header() -> None:
    assert resolve_request_id("client-req_123.abc") == "client-req_123.abc"

    generated_none = resolve_request_id(None)
    assert generated_none.startswith("req_")

    # Unsafe characters or oversized headers are rejected and regenerated safely.
    generated_unsafe = resolve_request_id("bad\nlog-injection")
    assert generated_unsafe.startswith("req_")

    generated_long = resolve_request_id("x" * 100)
    assert generated_long.startswith("req_")
