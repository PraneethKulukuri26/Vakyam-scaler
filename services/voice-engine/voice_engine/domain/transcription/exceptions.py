"""Provider-independent STT error hierarchy extending core ProviderError."""

from typing import Any

from voice_engine.core.errors import ApplicationError, ProviderError


class UnsupportedProviderCapabilityError(ApplicationError):
    """Raised when a transcription request requires a capability the provider lacks."""

    def __init__(
        self,
        message: str = "Configured STT provider does not support the requested capability.",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            error_code="UNSUPPORTED_PROVIDER_CAPABILITY",
            status_code=422,
            details=details,
        )


class ProviderConfigurationError(ProviderError):
    """Raised when an STT provider is misconfigured or missing required settings."""

    def __init__(
        self,
        message: str = "STT provider configuration is invalid or incomplete.",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            error_code="PROVIDER_CONFIGURATION_ERROR",
            status_code=500,
            details=details,
        )


class ProviderAuthenticationError(ProviderError):
    """Raised when the upstream STT provider rejects authentication credentials."""

    def __init__(
        self,
        message: str = "STT provider authentication failed.",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            error_code="PROVIDER_AUTHENTICATION_ERROR",
            status_code=502,
            details=details,
        )


class ProviderRateLimitError(ProviderError):
    """Raised when the upstream STT provider enforces rate throttling."""

    def __init__(
        self,
        message: str = "STT provider rate limit exceeded.",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            error_code="PROVIDER_RATE_LIMIT_ERROR",
            status_code=503,
            details=details,
        )


class ProviderQuotaExceededError(ProviderError):
    """Raised when the upstream STT provider rejects requests due to billing or quota exhaustion."""

    def __init__(
        self,
        message: str = "STT provider billing quota or credits exhausted.",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            error_code="PROVIDER_QUOTA_EXCEEDED",
            status_code=502,
            details=details,
        )


class ProviderTimeoutError(ProviderError):
    """Raised when an upstream STT provider request times out."""

    def __init__(
        self,
        message: str = "STT provider request timed out.",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            error_code="PROVIDER_TIMEOUT_ERROR",
            status_code=504,
            details=details,
        )


class ProviderUnavailableError(ProviderError):
    """Raised when the upstream STT provider is unreachable or returns a 5xx outage."""

    def __init__(
        self,
        message: str = "STT provider is currently unavailable.",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            error_code="PROVIDER_UNAVAILABLE_ERROR",
            status_code=503,
            details=details,
        )


class ProviderInvalidRequestError(ProviderError):
    """Raised when the STT provider rejects request parameters or audio constraints."""

    def __init__(
        self,
        message: str = "STT provider rejected the transcription request.",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            error_code="PROVIDER_INVALID_REQUEST_ERROR",
            status_code=422,
            details=details,
        )


class ProviderResponseError(ProviderError):
    """Raised when the STT provider returns malformed or unexpected response payloads."""

    def __init__(
        self,
        message: str = "STT provider returned an invalid or unexpected response.",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            error_code="PROVIDER_RESPONSE_ERROR",
            status_code=502,
            details=details,
        )
