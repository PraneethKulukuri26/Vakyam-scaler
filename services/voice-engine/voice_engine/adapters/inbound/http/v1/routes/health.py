"""Health and readiness HTTP endpoints (inbound adapters)."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse

from voice_engine.adapters.inbound.http.security import require_health_api_key
from voice_engine.adapters.inbound.http.v1.schemas.common import (
    ErrorResponse,
    HealthResponse,
    ReadinessResponse,
)
from voice_engine.core.dependencies import SettingsDep
from voice_engine.infrastructure.audio.temporary_storage import LocalTemporaryAudioStorage

health_router = APIRouter(tags=["Health"])


@health_router.get(
    "/health",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_health_api_key)],
    responses={
        401: {"model": ErrorResponse, "description": "Missing or invalid API key."},
    },
    summary="Service health check",
    description="Returns lightweight process-level liveness metadata.",
)
async def get_health(settings: SettingsDep) -> HealthResponse:
    """Return process-level health metadata."""
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        timestamp=datetime.now(UTC),
    )


@health_router.get(
    "/ready",
    response_model=ReadinessResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_health_api_key)],
    responses={
        401: {"model": ErrorResponse, "description": "Missing or invalid API key."},
        503: {
            "model": ReadinessResponse,
            "description": "Service is not ready (storage unavailable or provider unconfigured).",
        },
    },
    summary="Service readiness probe",
    description=(
        "Verifies temporary audio storage writability and STT provider credential configuration "
        "without placing paid external network calls."
    ),
)
async def get_readiness(settings: SettingsDep) -> ReadinessResponse | JSONResponse:
    """Return component readiness without calling paid external APIs or exposing secrets."""
    storage = LocalTemporaryAudioStorage(base_directory=settings.audio_temp_directory)
    storage_ok = storage.check_writable()

    selected_provider = settings.stt_provider.strip().lower()
    if selected_provider == "sarvam":
        has_key = settings.sarvam_api_key is not None and bool(
            settings.sarvam_api_key.get_secret_value().strip()
        )
        provider_status = "ok" if has_key else "missing_credentials"
        provider_ok = has_key
    else:
        provider_status = "unsupported_provider"
        provider_ok = False

    is_ready = storage_ok and provider_ok
    payload = ReadinessResponse(
        status="ready" if is_ready else "not_ready",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        timestamp=datetime.now(UTC),
        checks={
            "temporary_storage": "ok" if storage_ok else "error",
            "stt_provider_config": provider_status,
        },
    )

    if is_ready:
        return payload
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content=payload.model_dump(mode="json"),
    )
