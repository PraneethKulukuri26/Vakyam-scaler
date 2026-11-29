"""Public versioned transcription HTTP endpoint (inbound adapter)."""

import asyncio
import json
import logging
import time
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile, status

from voice_engine.adapters.inbound.http.error_mapper import map_scalar_error_to_http
from voice_engine.adapters.inbound.http.rate_limiter import enforce_rate_limit
from voice_engine.adapters.inbound.http.security import require_api_key
from voice_engine.adapters.inbound.http.v1.schemas.common import ErrorResponse
from voice_engine.adapters.inbound.http.v1.schemas.transcription import TranscriptionResponse
from voice_engine.application.audio.dto import IncomingAudioDTO
from voice_engine.application.transcription.dto import TranscriptionRequest
from voice_engine.core.dependencies import SettingsDep, TranscriptionServiceDep
from voice_engine.core.errors import ApplicationError, RequestTimeoutError, ScalarBaseError
from voice_engine.domain.transcription.schemas import TranscriptionMode
from voice_engine.infrastructure.monitoring.metrics import InMemoryMetricsCollector

logger = logging.getLogger(__name__)

transcriptions_router = APIRouter(tags=["Transcriptions"])

_TRANSCRIPTION_DESCRIPTION = """
Transcribe an uploaded audio file using the configured STT provider.

### Supported Input & Current Limits
- **Accepted formats:** `wav`, `mp3`, `m4a`, `flac` (verified via content signatures).
- **Maximum upload size:** Configured via `AUDIO_MAX_FILE_SIZE_MB` (default `25 MB`).
- **Synchronous duration limit:** Current synchronous Sarvam REST integration accepts audio
  up to **30 seconds (`30,000 ms`)**; longer clips are rejected with `422`. Streaming and
  long-audio Batch processing are not supported in this phase.
- **`vocabulary_hints` format:** Optional JSON-encoded array of strings,
  e.g. `["Hyderabad", "Scalar"]`.
- **Segments:** When `include_segments=true` and supported by the provider, returns
  phrase/sentence-level chunks in milliseconds (not word-level timestamps).

### Example `curl`
```bash
curl -X POST http://localhost:8000/api/v1/transcriptions \\
  -H "Authorization: Bearer <API_KEY>" \\
  -F "file=@sample.wav;type=audio/wav" \\
  -F "language=te" \\
  -F "mode=transcribe" \\
  -F "include_segments=true" \\
  -F 'vocabulary_hints=["Hyderabad","Scalar"]'
```
"""


def _parse_vocabulary_hints(raw_hints: str | None) -> tuple[str, ...] | None:
    """Parse and validate JSON-encoded string array for multipart vocabulary_hints."""
    if raw_hints is None:
        return None
    cleaned = raw_hints.strip()
    if not cleaned:
        return None

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ApplicationError(
            "Field 'vocabulary_hints' must be a valid JSON array of strings.",
            error_code="INVALID_VOCABULARY_HINTS",
            status_code=422,
        ) from exc

    if not isinstance(parsed, list) or not all(isinstance(item, str) for item in parsed):
        raise ApplicationError(
            "Field 'vocabulary_hints' must be a JSON array of strings.",
            error_code="INVALID_VOCABULARY_HINTS",
            status_code=422,
        )

    return tuple(parsed)


@transcriptions_router.post(
    "/transcriptions",
    response_model=TranscriptionResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_api_key), Depends(enforce_rate_limit)],
    summary="Transcribe uploaded audio",
    description=_TRANSCRIPTION_DESCRIPTION,
    responses={
        400: {"model": ErrorResponse, "description": "Empty audio or malformed request."},
        401: {"model": ErrorResponse, "description": "Missing or invalid API key."},
        408: {"model": ErrorResponse, "description": "Client audio upload stalled or timed out."},
        413: {"model": ErrorResponse, "description": "Audio file exceeds size limit."},
        415: {"model": ErrorResponse, "description": "Unsupported audio format or MIME type."},
        422: {
            "model": ErrorResponse,
            "description": (
                "Validation failure, format mismatch, corrupt audio, duration exceeded, "
                "or unsupported provider capability."
            ),
        },
        429: {"model": ErrorResponse, "description": "Client request rate limit exceeded."},
        500: {"model": ErrorResponse, "description": "Unexpected internal error."},
        502: {
            "model": ErrorResponse,
            "description": (
                "Upstream STT provider authentication/configuration failure, "
                "quota exhaustion, or invalid provider response."
            ),
        },
        503: {
            "model": ErrorResponse,
            "description": "Upstream provider unavailable/rate-limited or storage failure.",
        },
        504: {
            "model": ErrorResponse,
            "description": "Request or upstream STT provider processing timed out.",
        },
    },
)
async def create_transcription(
    request: Request,
    settings: SettingsDep,
    transcription_service: TranscriptionServiceDep,
    file: Annotated[
        UploadFile,
        File(description="Audio file to transcribe (wav, mp3, m4a, flac)."),
    ],
    language: Annotated[
        str | None,
        Form(description="Optional spoken language code (e.g. 'te', 'ml', 'hi', 'te-IN')."),
    ] = None,
    auto_detect_language: Annotated[
        bool,
        Form(description="Allow automatic language detection when language is omitted."),
    ] = True,
    mode: Annotated[
        TranscriptionMode,
        Form(description="Canonical transcription output mode."),
    ] = TranscriptionMode.TRANSCRIBE,
    include_segments: Annotated[
        bool,
        Form(description="Include phrase/sentence-level timestamped segments if supported."),
    ] = False,
    vocabulary_hints: Annotated[
        str | None,
        Form(description="Optional JSON-encoded array of hint strings, e.g. '[\"Scalar\"]'."),
    ] = None,
    session_id: Annotated[
        str | None,
        Form(max_length=128, description="Optional client session correlation identifier."),
    ] = None,
) -> TranscriptionResponse:
    """Accept multipart upload, delegate to TranscriptionService, and return JSON."""
    started_at = time.monotonic()
    correlation_id: str | None = getattr(request.state, "request_id", None)
    metrics: InMemoryMetricsCollector | None = getattr(request.app.state, "metrics", None)
    provider_name = settings.stt_provider
    provider_model = (
        settings.sarvam_model if settings.stt_provider.strip().lower() == "sarvam" else "unknown"
    )
    outcome = "failure"
    error_category = "none"
    http_status = status.HTTP_200_OK
    audio_duration_ms: int | None = None
    file_size_bytes: int | None = (
        file.size if isinstance(file.size, int) and file.size >= 0 else None
    )

    try:
        parsed_hints = _parse_vocabulary_hints(vocabulary_hints)
        cleaned_session_id = session_id.strip() if isinstance(session_id, str) else None
        if cleaned_session_id == "":
            cleaned_session_id = None

        app_request = TranscriptionRequest(
            audio=IncomingAudioDTO(
                stream=file.file,
                original_filename=file.filename or "unnamed_audio",
                declared_mime_type=file.content_type,
                declared_size_bytes=file.size,
            ),
            language=language,
            auto_detect_language=auto_detect_language,
            mode=mode,
            include_segments=include_segments,
            vocabulary_hints=parsed_hints,
            session_id=cleaned_session_id,
        )

        try:
            result = await asyncio.wait_for(
                transcription_service.transcribe(app_request),
                timeout=settings.http_request_timeout_seconds,
            )
        except TimeoutError as exc:
            error_category = "REQUEST_TIMEOUT"
            http_status = status.HTTP_504_GATEWAY_TIMEOUT
            raise RequestTimeoutError() from exc

        outcome = "success"
        provider_name = result.provider_name
        provider_model = result.provider_model
        duration_val = result.audio_metadata.get("duration_ms")
        audio_duration_ms = duration_val if isinstance(duration_val, int) else None
        size_val = result.audio_metadata.get("file_size_bytes")
        if isinstance(size_val, int):
            file_size_bytes = size_val
        return TranscriptionResponse.from_application_result(
            result,
            correlation_id=correlation_id,
        )
    except asyncio.CancelledError:
        error_category = "CLIENT_CANCELLED"
        http_status = 499
        raise
    except ScalarBaseError as exc:
        error_category = exc.error_code
        http_status = map_scalar_error_to_http(exc).status_code
        raise
    except Exception:
        error_category = "INTERNAL_ERROR"
        http_status = status.HTTP_500_INTERNAL_SERVER_ERROR
        raise
    finally:
        await file.close()
        latency_ms = round((time.monotonic() - started_at) * 1000, 2)
        if metrics is not None:
            metrics.record_http_request(
                method="POST",
                path="/api/v1/transcriptions",
                status_code=http_status,
            )
            metrics.record_transcription(
                provider=provider_name,
                outcome=outcome,
                error_category=error_category,
                latency_ms=latency_ms,
                audio_size_bytes=file_size_bytes,
            )

        log_extra = {
            "request_id": correlation_id or "-",
            "endpoint": "/api/v1/transcriptions",
            "processing_latency_ms": latency_ms,
            "provider_name": provider_name,
            "provider_model": provider_model,
            "success": outcome == "success",
            "error_category": error_category,
            "audio_duration_ms": audio_duration_ms,
            "file_size_bytes": file_size_bytes,
        }
        summary = (
            f"transcription_request endpoint=/api/v1/transcriptions "
            f"success={outcome == 'success'} status={http_status} "
            f"provider={provider_name} model={provider_model} "
            f"latency_ms={latency_ms} error_category={error_category} "
            f"duration_ms={audio_duration_ms} size_bytes={file_size_bytes}"
        )
        if outcome == "success":
            logger.info(summary, extra=log_extra)
        else:
            logger.warning(summary, extra=log_extra)
