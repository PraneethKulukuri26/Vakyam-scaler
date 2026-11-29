"""Canonical HTTP v1 schemas for health and error responses."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Canonical health check response payload."""

    status: str = Field(default="ok", description="Operational status of the HTTP process.")
    service: str = Field(..., description="Configured service name.")
    version: str = Field(..., description="Configured service version.")
    environment: str = Field(..., description="Active deployment environment.")
    timestamp: datetime = Field(..., description="UTC timestamp of the health check.")


class ReadinessResponse(BaseModel):
    """Canonical readiness probe payload for controlled deployment."""

    status: str = Field(..., description="Readiness status ('ready' or 'not_ready').")
    service: str = Field(..., description="Configured service name.")
    version: str = Field(..., description="Configured service version.")
    environment: str = Field(..., description="Active deployment environment.")
    timestamp: datetime = Field(..., description="UTC timestamp of the readiness check.")
    checks: dict[str, str] = Field(
        default_factory=dict,
        description="Safe bounded component readiness states without secrets or paths.",
    )


class ErrorDetail(BaseModel):
    """Canonical structured error detail."""

    code: str = Field(..., description="Stable machine-readable error code.")
    message: str = Field(..., description="Safe human-readable error message.")
    request_id: str | None = Field(
        default=None,
        description="Correlation request ID matching the X-Request-ID response header.",
    )
    details: Any = Field(
        default=None,
        description="Optional structured validation or constraint details.",
    )


class ErrorResponse(BaseModel):
    """Canonical API error envelope."""

    success: bool = False
    error: ErrorDetail

    model_config = {
        "json_schema_extra": {
            "example": {
                "success": False,
                "error": {
                    "code": "UNSUPPORTED_PROVIDER_CAPABILITY",
                    "message": (
                        "Audio duration (45000 ms) exceeds provider 'sarvam' "
                        "maximum limit (30000 ms)."
                    ),
                    "request_id": "req_4f8a12b9c0e14d72",
                    "details": {
                        "max_duration_ms": 30000,
                        "audio_duration_ms": 45000,
                    },
                },
            }
        }
    }
