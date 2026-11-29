"""HTTP status code and safe error-envelope mapping for inbound REST boundaries."""

from dataclasses import dataclass
from typing import Any

from voice_engine.core.errors import (
    ApplicationError,
    ConfigurationError,
    ConflictError,
    InfrastructureError,
    PayloadTooLargeError,
    RateLimitExceededError,
    RequestTimeoutError,
    ScalarBaseError,
    UnauthorizedError,
    UploadTimeoutError,
)
from voice_engine.domain.audio.exceptions import (
    AudioDurationExceededError,
    AudioFileTooLargeError,
    AudioFormatMismatchError,
    AudioStorageError,
    AudioValidationError,
    CorruptAudioError,
    EmptyAudioError,
    InvalidAudioMetadataError,
    MetadataExtractionError,
    UnsupportedAudioFormatError,
)
from voice_engine.domain.processing.exceptions import (
    ClarificationLimitExceededError,
    ClarificationValidationError,
    ProcessingClarificationExpiredError,
    ProcessingDomainError,
    ProcessingIdempotencyConflictError,
    ProcessingInProgressError,
    ProcessingLeaseLostError,
    ProcessingRunNotFoundError,
    ProcessingStaleRevisionError,
    ProcessingStateConflictError,
    RecordingNotReadyForProcessingError,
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
    LLMIntegrationError,
    LLMInvalidRequestError,
    LLMRateLimitError,
    LLMResponseError,
    LLMSafetyRefusalError,
    LLMTimeoutError,
    LLMUnavailableError,
)


@dataclass(frozen=True)
class MappedHttpError:
    """Sanitized HTTP error representation decoupled from domain internals."""

    status_code: int
    error_code: str
    message: str
    details: Any = None
    headers: dict[str, str] | None = None


SPEECH_KEY_NOT_SET = (
    "Speech key not set. Add SARVAM_API_KEY to services/voice-engine/.env to enable voice input."
)
AI_KEY_NOT_SET = (
    "AI key not set. Add GEMINI_API_KEY to services/voice-engine/.env to enable this feature."
)


def missing_key_message(exc: BaseException) -> str | None:
    """Return a friendly "key not set" message when a provider key is simply missing."""
    if isinstance(exc, ProviderConfigurationError) and "API_KEY" in str(exc):
        return SPEECH_KEY_NOT_SET
    code = getattr(exc, "error_code", "")
    if code == "INTELLIGENCE_NOT_CONFIGURED" or (
        isinstance(exc, LLMConfigurationError) and "not configured" in str(exc)
    ):
        return AI_KEY_NOT_SET
    return None


def map_scalar_error_to_http(exc: ScalarBaseError) -> MappedHttpError:
    """Map internal domain/application/infrastructure exceptions to HTTP responses.

    Never exposes raw vendor bodies, host filesystem paths, or secrets.
    """
    key_msg = missing_key_message(exc)
    if key_msg is not None:
        return MappedHttpError(503, exc.error_code, key_msg)
    if isinstance(exc, UnauthorizedError):
        return MappedHttpError(
            401,
            exc.error_code,
            exc.message,
            headers={"WWW-Authenticate": "Bearer"},
        )
    if isinstance(exc, ConflictError):
        return MappedHttpError(409, exc.error_code, exc.message, details=exc.details)
    if isinstance(exc, RateLimitExceededError):
        return MappedHttpError(
            429,
            exc.error_code,
            exc.message,
            details=exc.details,
            headers={"Retry-After": str(exc.retry_after_seconds)},
        )
    if isinstance(exc, PayloadTooLargeError):
        return MappedHttpError(413, exc.error_code, exc.message)
    if isinstance(exc, UploadTimeoutError):
        return MappedHttpError(408, exc.error_code, exc.message)
    if isinstance(exc, RequestTimeoutError):
        return MappedHttpError(504, exc.error_code, exc.message)

    if isinstance(exc, EmptyAudioError):
        return MappedHttpError(400, exc.error_code, exc.message)
    if isinstance(exc, AudioFileTooLargeError):
        return MappedHttpError(413, exc.error_code, exc.message)
    if isinstance(exc, UnsupportedAudioFormatError):
        return MappedHttpError(415, exc.error_code, exc.message)
    if isinstance(
        exc,
        AudioFormatMismatchError
        | CorruptAudioError
        | InvalidAudioMetadataError
        | AudioDurationExceededError,
    ):
        return MappedHttpError(422, exc.error_code, exc.message)
    if isinstance(exc, AudioValidationError):
        return MappedHttpError(400, exc.error_code, exc.message)

    if isinstance(exc, UnsupportedProviderCapabilityError):
        return MappedHttpError(422, exc.error_code, exc.message, exc.details)

    if isinstance(exc, ApplicationError):
        http_status = exc.status_code if exc.status_code in {400, 403, 404} else 422
        return MappedHttpError(http_status, exc.error_code, exc.message, exc.details)

    if isinstance(exc, ProviderAuthenticationError | ProviderConfigurationError):
        return MappedHttpError(
            502,
            exc.error_code,
            "Upstream STT provider authentication or configuration failed.",
        )
    if isinstance(exc, ProviderQuotaExceededError):
        return MappedHttpError(
            502,
            exc.error_code,
            "Upstream STT provider quota has been exhausted.",
        )
    if isinstance(exc, ProviderRateLimitError):
        return MappedHttpError(
            503,
            exc.error_code,
            "Upstream STT provider rate limit exceeded. Please retry later.",
        )
    if isinstance(exc, ProviderTimeoutError):
        return MappedHttpError(
            504,
            exc.error_code,
            "Upstream STT provider timed out.",
        )
    if isinstance(exc, ProviderUnavailableError):
        return MappedHttpError(
            503,
            exc.error_code,
            "Upstream STT provider is currently unavailable.",
        )
    if isinstance(exc, LLMAuthenticationError | LLMConfigurationError):
        return MappedHttpError(
            502,
            exc.error_code,
            "Upstream LLM authentication or configuration failed.",
        )
    if isinstance(exc, LLMRateLimitError):
        return MappedHttpError(
            503,
            exc.error_code,
            "Upstream LLM rate limit exceeded. Please retry later.",
        )
    if isinstance(exc, LLMTimeoutError):
        return MappedHttpError(
            504,
            exc.error_code,
            "Upstream LLM request timed out.",
        )
    if isinstance(exc, LLMUnavailableError):
        return MappedHttpError(
            503,
            exc.error_code,
            "Upstream LLM provider is currently unavailable.",
        )
    if isinstance(exc, LLMInvalidRequestError | LLMSafetyRefusalError):
        return MappedHttpError(422, exc.error_code, exc.message)
    if isinstance(exc, LLMResponseError | LLMIntegrationError):
        return MappedHttpError(
            502,
            exc.error_code,
            "Upstream LLM provider returned an invalid response.",
        )

    if isinstance(exc, ProviderInvalidRequestError):
        return MappedHttpError(
            422,
            exc.error_code,
            exc.message,
        )
    if isinstance(exc, ProviderResponseError):
        return MappedHttpError(
            502,
            exc.error_code,
            "Upstream STT provider returned an invalid response.",
        )

    if isinstance(exc, AudioStorageError | MetadataExtractionError | InfrastructureError):
        return MappedHttpError(503, exc.error_code, exc.message)

    if isinstance(exc, ConfigurationError):
        return MappedHttpError(500, exc.error_code, "Service configuration error.")

    return MappedHttpError(500, exc.error_code, "An internal server error occurred.")


def map_processing_domain_error_to_http(exc: ProcessingDomainError) -> MappedHttpError:
    """Map pure ProcessingDomainError hierarchy cleanly to HTTP responses."""
    if isinstance(exc, ProcessingRunNotFoundError):
        return MappedHttpError(404, exc.error_code, exc.message, details=exc.details)
    if isinstance(
        exc,
        ProcessingIdempotencyConflictError
        | ProcessingInProgressError
        | ProcessingLeaseLostError
        | ProcessingStateConflictError
        | ProcessingStaleRevisionError
        | ProcessingClarificationExpiredError,
    ):
        return MappedHttpError(409, exc.error_code, exc.message, details=exc.details)
    if isinstance(
        exc,
        ClarificationValidationError
        | ClarificationLimitExceededError
        | RecordingNotReadyForProcessingError,
    ):
        return MappedHttpError(422, exc.error_code, exc.message, details=exc.details)
    return MappedHttpError(422, exc.error_code, exc.message, details=exc.details)
