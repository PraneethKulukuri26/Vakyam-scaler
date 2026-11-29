"""Pure Python internal exception base hierarchy (zero web framework dependencies)."""

from typing import Any


class ScalarBaseError(Exception):
    """Base exception for all structured Scalar Voice Engine errors."""

    def __init__(
        self,
        message: str,
        *,
        error_code: str = "INTERNAL_ERROR",
        status_code: int = 500,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.error_code = error_code
        self.status_code = status_code
        self.details = details


class ApplicationError(ScalarBaseError):
    """Errors raised by application orchestration or input validation."""

    def __init__(
        self,
        message: str,
        *,
        error_code: str = "APPLICATION_ERROR",
        status_code: int = 400,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            error_code=error_code,
            status_code=status_code,
            details=details,
        )


class ConfigurationError(ScalarBaseError):
    """Errors caused by invalid or missing service configuration."""

    def __init__(
        self,
        message: str,
        *,
        error_code: str = "CONFIGURATION_ERROR",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            error_code=error_code,
            status_code=500,
            details=details,
        )


class InfrastructureError(ScalarBaseError):
    """Errors originating from infrastructure dependencies or I/O layers."""

    def __init__(
        self,
        message: str,
        *,
        error_code: str = "INFRASTRUCTURE_ERROR",
        status_code: int = 503,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            error_code=error_code,
            status_code=status_code,
            details=details,
        )


class ProviderError(InfrastructureError):
    """Base error for future STT provider integration failures (Phase 3+)."""

    def __init__(
        self,
        message: str,
        *,
        error_code: str = "PROVIDER_ERROR",
        status_code: int = 502,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            error_code=error_code,
            status_code=status_code,
            details=details,
        )


class RequestTimeoutError(ApplicationError):
    """Raised when an outer HTTP request processing deadline expires."""

    def __init__(
        self,
        message: str = "Request processing timed out.",
        *,
        error_code: str = "REQUEST_TIMEOUT",
    ) -> None:
        super().__init__(message, error_code=error_code, status_code=504)


class UploadTimeoutError(ApplicationError):
    """Raised when receiving the incoming HTTP request body stalls or times out."""

    def __init__(
        self,
        message: str = "Client audio upload timed out before completion.",
        *,
        error_code: str = "UPLOAD_TIMEOUT",
    ) -> None:
        super().__init__(message, error_code=error_code, status_code=408)


class PayloadTooLargeError(ApplicationError):
    """Raised when an HTTP request body exceeds the configured byte limit."""

    def __init__(
        self,
        message: str = "Request payload exceeds maximum allowed size.",
        *,
        error_code: str = "PAYLOAD_TOO_LARGE",
    ) -> None:
        super().__init__(message, error_code=error_code, status_code=413)


class UnauthorizedError(ApplicationError):
    """Raised when API credentials are missing or invalid."""

    def __init__(
        self,
        message: str = "Missing or invalid API credentials.",
        *,
        error_code: str = "UNAUTHORIZED",
    ) -> None:
        super().__init__(message, error_code=error_code, status_code=401)


class ConflictError(ApplicationError):
    """Raised when attempting to create a conflicting duplicate resource."""

    def __init__(
        self,
        message: str = "Resource already exists.",
        *,
        error_code: str = "CONFLICT",
    ) -> None:
        super().__init__(message, error_code=error_code, status_code=409)


class RateLimitExceededError(ApplicationError):
    """Raised when a client exceeds the configured request rate limit."""

    def __init__(
        self,
        message: str = "Rate limit exceeded. Please retry later.",
        *,
        error_code: str = "RATE_LIMIT_EXCEEDED",
        retry_after_seconds: int = 1,
    ) -> None:
        super().__init__(
            message,
            error_code=error_code,
            status_code=429,
            details={"retry_after_seconds": retry_after_seconds},
        )
        self.retry_after_seconds = retry_after_seconds
