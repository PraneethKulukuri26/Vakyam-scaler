"""Provider-neutral LLM integration exceptions decoupled from transcription domain."""

from typing import Any

from voice_engine.core.errors import ProviderError


class LLMIntegrationError(ProviderError):
    """Base error for provider-neutral structured LLM integration failures."""

    def __init__(
        self,
        message: str = "LLM integration failed.",
        *,
        error_code: str = "LLM_INTEGRATION_ERROR",
        status_code: int = 502,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            error_code=error_code,
            status_code=status_code,
            details=details,
        )


class LLMConfigurationError(LLMIntegrationError):
    """Raised when the LLM integration is unconfigured or misconfigured."""

    def __init__(
        self,
        message: str = "LLM provider configuration is invalid or incomplete.",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            error_code="LLM_CONFIGURATION_ERROR",
            status_code=500,
            details=details,
        )


class LLMAuthenticationError(LLMIntegrationError):
    """Raised when the upstream LLM provider rejects authentication credentials."""

    def __init__(
        self,
        message: str = "LLM provider authentication failed.",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            error_code="LLM_AUTHENTICATION_ERROR",
            status_code=502,
            details=details,
        )


class LLMRateLimitError(LLMIntegrationError):
    """Raised when the upstream LLM provider enforces rate throttling."""

    def __init__(
        self,
        message: str = "LLM provider rate limit exceeded.",
        *,
        details: dict[str, Any] | None = None,
        retry_after_seconds: float | None = None,
    ) -> None:
        super().__init__(
            message,
            error_code="LLM_RATE_LIMIT_ERROR",
            status_code=503,
            details=details,
        )
        self.retry_after_seconds = retry_after_seconds


class LLMTimeoutError(LLMIntegrationError):
    """Raised when an upstream LLM generation request exceeds its bounded timeout."""

    def __init__(
        self,
        message: str = "LLM provider request timed out.",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            error_code="LLM_TIMEOUT_ERROR",
            status_code=504,
            details=details,
        )


class LLMUnavailableError(LLMIntegrationError):
    """Raised when the upstream LLM provider is temporarily unreachable or returning 5xx."""

    def __init__(
        self,
        message: str = "LLM provider is currently unavailable.",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            error_code="LLM_UNAVAILABLE_ERROR",
            status_code=503,
            details=details,
        )


class LLMInvalidRequestError(LLMIntegrationError):
    """Raised when the LLM provider rejects request parameters or schema."""

    def __init__(
        self,
        message: str = "LLM provider rejected the structured generation request.",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            error_code="LLM_INVALID_REQUEST_ERROR",
            status_code=422,
            details=details,
        )


class LLMSafetyRefusalError(LLMIntegrationError):
    """Raised when the LLM provider refuses generation under safety or policy constraints."""

    def __init__(
        self,
        message: str = "LLM provider refused to process the request due to safety policy.",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            error_code="LLM_SAFETY_REFUSAL",
            status_code=422,
            details=details,
        )


class LLMResponseError(LLMIntegrationError):
    """Raised when the LLM provider returns malformed, empty, or unexpected output."""

    def __init__(
        self,
        message: str = "LLM provider returned an invalid structured response.",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            error_code="LLM_RESPONSE_ERROR",
            status_code=502,
            details=details,
        )
