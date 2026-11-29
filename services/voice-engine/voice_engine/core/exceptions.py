"""FastAPI exception handler registration backed by the core error hierarchy."""

import logging
from typing import Any

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from voice_engine.adapters.inbound.http.error_mapper import (
    map_processing_domain_error_to_http,
    map_scalar_error_to_http,
)
from voice_engine.core.errors import (
    ApplicationError,
    ConfigurationError,
    InfrastructureError,
    ProviderError,
    ScalarBaseError,
)
from voice_engine.domain.processing.exceptions import ProcessingDomainError

__all__ = [
    "ApplicationError",
    "ConfigurationError",
    "InfrastructureError",
    "ProviderError",
    "ScalarBaseError",
    "register_exception_handlers",
]

logger = logging.getLogger(__name__)


def _sanitize_validation_errors(raw_errors: Any) -> list[dict[str, Any]]:
    """Strip non-JSON-serializable objects (like UploadFile/bytes) from validation errors."""
    sanitized: list[dict[str, Any]] = []
    for err in raw_errors:
        if not isinstance(err, dict):
            continue
        sanitized.append(
            {
                "loc": list(err.get("loc", ())),
                "msg": str(err.get("msg", "Validation error")),
                "type": str(err.get("type", "value_error")),
            }
        )
    return sanitized


def _error_response(
    *,
    status_code: int,
    error_code: str,
    message: str,
    details: Any = None,
    request_id: str | None = None,
    extra_headers: dict[str, str] | None = None,
) -> JSONResponse:
    error_obj: dict[str, Any] = {
        "code": error_code,
        "message": message,
    }
    if details is not None:
        error_obj["details"] = details
    headers: dict[str, str] | None = dict(extra_headers) if extra_headers else None
    if request_id is not None:
        error_obj["request_id"] = request_id
        headers = headers or {}
        headers["X-Request-ID"] = request_id

    return JSONResponse(
        status_code=status_code,
        content={"success": False, "error": error_obj},
        headers=headers,
    )


def _get_request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


def register_exception_handlers(app: FastAPI) -> None:
    """Register centralized exception handlers on the FastAPI application."""

    @app.exception_handler(ScalarBaseError)
    async def handle_scalar_error(request: Request, exc: ScalarBaseError) -> JSONResponse:
        mapped = map_scalar_error_to_http(exc)
        logger.warning("Handled %s [%s]: %s", type(exc).__name__, mapped.error_code, mapped.message)
        return _error_response(
            status_code=mapped.status_code,
            error_code=mapped.error_code,
            message=mapped.message,
            details=mapped.details,
            request_id=_get_request_id(request),
            extra_headers=mapped.headers,
        )

    @app.exception_handler(ProcessingDomainError)
    async def handle_processing_domain_error(
        request: Request, exc: ProcessingDomainError
    ) -> JSONResponse:
        mapped = map_processing_domain_error_to_http(exc)
        logger.warning("Handled %s [%s]: %s", type(exc).__name__, mapped.error_code, mapped.message)
        return _error_response(
            status_code=mapped.status_code,
            error_code=mapped.error_code,
            message=mapped.message,
            details=mapped.details,
            request_id=_get_request_id(request),
            extra_headers=mapped.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return _error_response(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="VALIDATION_ERROR",
            message="Request validation failed.",
            details=_sanitize_validation_errors(exc.errors()),
            request_id=_get_request_id(request),
        )

    @app.exception_handler(HTTPException)
    async def handle_http_exception(request: Request, exc: HTTPException) -> JSONResponse:
        return _error_response(
            status_code=exc.status_code,
            error_code="HTTP_ERROR",
            message=str(exc.detail),
            request_id=_get_request_id(request),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled exception: %s", type(exc).__name__)
        return _error_response(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            error_code="INTERNAL_SERVER_ERROR",
            message="An unexpected internal error occurred.",
            request_id=_get_request_id(request),
        )
