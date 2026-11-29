"""FastAPI application bootstrap and composition root."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from threading import RLock
from uuid import uuid4

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from voice_engine.adapters.inbound.http.middleware import (
    RequestIDMiddleware,
    RequestSizeLimitMiddleware,
    SecurityHeadersMiddleware,
)
from voice_engine.adapters.inbound.http.rate_limiter import InMemoryRateLimiter
from voice_engine.adapters.inbound.http.v1.routes.auth import auth_router
from voice_engine.adapters.inbound.http.v1.routes.forms import forms_router
from voice_engine.adapters.inbound.http.v1.routes.health import health_router
from voice_engine.adapters.inbound.http.v1.routes.khata import khata_router
from voice_engine.adapters.inbound.http.v1.routes.lists import lists_router
from voice_engine.adapters.inbound.http.v1.routes.metrics import metrics_router
from voice_engine.adapters.inbound.http.v1.routes.pins import pins_router
from voice_engine.adapters.inbound.http.v1.routes.processing import processing_router
from voice_engine.adapters.inbound.http.v1.routes.recordings import recordings_router
from voice_engine.adapters.inbound.http.v1.routes.transcriptions import transcriptions_router
from voice_engine.adapters.inbound.http.v1.routes.use_cases import use_cases_router
from voice_engine.core.config import Settings, get_settings
from voice_engine.core.dependencies import (
    build_audio_ingestion_service,
    build_audio_storage,
    build_auth_service,
    build_form_service,
    build_khata_service,
    build_list_service,
    build_llm_integration_service,
    build_pin_service,
    build_processing_service,
    build_recording_service,
    build_stt_provider,
    build_template_import_service,
    build_transcription_service,
    build_use_case_registry,
)
from voice_engine.core.exceptions import register_exception_handlers
from voice_engine.core.logging import configure_logging
from voice_engine.infrastructure.monitoring.metrics import InMemoryMetricsCollector
from voice_engine.infrastructure.persistence.sqlite_bootstrap import initialize_sqlite_database

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    active_settings = settings or get_settings()
    configure_logging(active_settings.log_level)

    storage = build_audio_storage(active_settings)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        logger.info(
            "Starting %s v%s (env=%s)",
            active_settings.app_name,
            active_settings.app_version,
            active_settings.app_env,
        )
        removed = storage.cleanup_stale_files(
            max_age_seconds=active_settings.audio_temp_retention_seconds
        )
        if removed > 0:
            logger.info("Removed %d stale temporary audio file(s) on startup.", removed)
        await _app.state.recording_service.reconcile_startup_state()
        await _app.state.processing_service.reconcile_startup_state()
        yield
        await _app.state.processing_service.shutdown(timeout_seconds=10.0)
        await _app.state.recording_service.shutdown(timeout_seconds=10.0)
        logger.info("Shutting down %s", active_settings.app_name)

    application = FastAPI(
        title=active_settings.app_name,
        version=active_settings.app_version,
        description=(
            "Reusable, provider-independent Voice Engine service for the Scalar platform."
        ),
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )
    application.state.settings = active_settings
    worker_instance_id = f"wrk_{uuid4().hex[:16]}"
    sqlite_lock = RLock()
    initialize_sqlite_database(active_settings.sqlite_db_path, lock=sqlite_lock)
    application.state.worker_instance_id = worker_instance_id

    audio_ingestion_service = build_audio_ingestion_service(active_settings, storage=storage)
    stt_provider = build_stt_provider(active_settings, storage_reader=storage)
    application.state.audio_ingestion_service = audio_ingestion_service
    application.state.stt_provider = stt_provider
    transcription_service = build_transcription_service(
        active_settings,
        audio_ingestion=audio_ingestion_service,
        provider=stt_provider,
    )
    application.state.transcription_service = transcription_service
    application.state.auth_service = build_auth_service(
        active_settings,
        initialize_schema=False,
    )
    llm_service = build_llm_integration_service(active_settings)
    application.state.llm_service = llm_service
    application.state.use_case_registry = build_use_case_registry(
        active_settings,
        llm_service=llm_service,
    )
    application.state.list_service = build_list_service(
        active_settings,
        sqlite_lock=sqlite_lock,
        initialize_schema=False,
    )
    application.state.recording_service = build_recording_service(
        active_settings,
        transcription_service=transcription_service,
        worker_instance_id=worker_instance_id,
        sqlite_lock=sqlite_lock,
        initialize_schema=False,
    )
    application.state.processing_service = build_processing_service(
        active_settings,
        recording_service=application.state.recording_service,
        list_service=application.state.list_service,
        use_case_registry=application.state.use_case_registry,
        worker_instance_id=worker_instance_id,
        sqlite_lock=sqlite_lock,
        initialize_schema=False,
    )
    application.state.form_service = build_form_service(
        active_settings,
        recording_service=application.state.recording_service,
        llm_service=llm_service,
        sqlite_lock=sqlite_lock,
    )
    application.state.pin_service = build_pin_service(active_settings, sqlite_lock=sqlite_lock)
    application.state.khata_service = build_khata_service(
        active_settings,
        recording_service=application.state.recording_service,
        llm_service=llm_service,
        sqlite_lock=sqlite_lock,
    )
    application.state.template_import_service = build_template_import_service(
        active_settings,
        sqlite_lock=sqlite_lock,
        provider=getattr(llm_service, "provider", None),
    )
    application.state.rate_limiter = InMemoryRateLimiter(
        max_requests=active_settings.rate_limit_requests,
        window_seconds=active_settings.rate_limit_window_seconds,
        max_tracked_clients=active_settings.rate_limit_max_tracked_clients,
    )
    application.state.metrics = InMemoryMetricsCollector()

    # Starlette executes middleware in reverse registration order; add innermost first.
    application.add_middleware(
        RequestSizeLimitMiddleware,
        max_body_bytes=active_settings.request_max_body_size_bytes,
        upload_timeout_seconds=active_settings.upload_timeout_seconds,
    )
    application.add_middleware(SecurityHeadersMiddleware)
    application.add_middleware(RequestIDMiddleware)
    if active_settings.cors_allowed_origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=list(active_settings.cors_allowed_origins),
            allow_credentials=active_settings.cors_allow_credentials,
            allow_methods=list(active_settings.cors_allowed_methods),
            allow_headers=list(active_settings.cors_allowed_headers),
            expose_headers=["X-Request-ID", "Retry-After"],
        )

    register_exception_handlers(application)

    # Mount operational probes at root and versioned routes under /api/v1.
    application.include_router(health_router)
    application.include_router(health_router, prefix=active_settings.api_v1_prefix)
    application.include_router(metrics_router)
    application.include_router(transcriptions_router, prefix=active_settings.api_v1_prefix)
    application.include_router(auth_router, prefix=active_settings.api_v1_prefix)
    application.include_router(use_cases_router, prefix=active_settings.api_v1_prefix)
    application.include_router(lists_router, prefix=active_settings.api_v1_prefix)
    application.include_router(recordings_router, prefix=active_settings.api_v1_prefix)
    application.include_router(processing_router, prefix=active_settings.api_v1_prefix)
    application.include_router(forms_router, prefix=active_settings.api_v1_prefix)
    application.include_router(pins_router, prefix=active_settings.api_v1_prefix)
    application.include_router(khata_router, prefix=active_settings.api_v1_prefix)

    return application


app = create_app()
