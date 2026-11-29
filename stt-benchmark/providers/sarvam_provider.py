"""Sarvam AI Saaras v4 STT provider integration."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
import sarvamai
from sarvamai import SarvamAI
from sarvamai.core.api_error import ApiError

from providers.base import (
    BaseSTTProvider,
    TranscriptionResult,
    normalize_language_for_sarvam,
)
from utils.audio import (
    AudioMetadata,
    AudioValidationError,
    check_provider_audio_constraints,
    validate_audio_file,
)
from utils.file_utils import sanitize_for_output

ALLOWED_SARVAM_TRANSCRIPTION_MODES = {"transcribe", "verbatim", "translit", "codemix"}


def _serialize_model(obj: Any) -> Any:
    """Safely convert a Pydantic/SDK response object to plain Python primitives."""
    if obj is None:
        return None
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    if hasattr(obj, "dict"):
        return obj.dict()
    if isinstance(obj, dict):
        return dict(obj)
    return str(obj)


def _normalize_segments(raw_segments: Any) -> List[Dict[str, Any]]:
    """Extract segment dictionaries safely from Sarvam response segments."""
    if not raw_segments:
        return []
    normalized: List[Dict[str, Any]] = []
    for item in raw_segments:
        if isinstance(item, dict):
            normalized.append(dict(item))
        elif hasattr(item, "model_dump"):
            normalized.append(item.model_dump())
        else:
            normalized.append(
                {
                    "text": getattr(item, "text", None),
                    "start": getattr(item, "start", None),
                    "end": getattr(item, "end", None),
                }
            )
    return normalized


def _format_api_error(exc: ApiError) -> tuple[str, str]:
    """Map Sarvam ApiError subclasses to clear error type and message."""
    status = getattr(exc, "status_code", None)
    body = getattr(exc, "body", None)
    detail = f" (status={status}, body={body})" if status is not None else ""

    if isinstance(exc, (sarvamai.UnauthorizedError, sarvamai.ForbiddenError)):
        return "AuthenticationError", f"Sarvam authentication failed{detail}"
    if isinstance(exc, sarvamai.TooManyRequestsError):
        return "RateLimitError", f"Sarvam rate limit exceeded{detail}"
    if isinstance(exc, (sarvamai.RequestTimeoutError, sarvamai.GatewayTimeoutError)):
        return "TimeoutError", f"Sarvam request timed out{detail}"
    if isinstance(exc, sarvamai.ContentTooLargeError):
        return "PayloadTooLargeError", f"Sarvam rejected audio payload as too large{detail}"
    if isinstance(exc, (sarvamai.BadRequestError, sarvamai.UnprocessableEntityError)):
        return "InvalidRequestError", f"Sarvam rejected audio or parameters{detail}"
    if isinstance(
        exc,
        (
            sarvamai.InternalServerError,
            sarvamai.BadGatewayError,
            sarvamai.ServiceUnavailableError,
        ),
    ):
        return "ServerError", f"Sarvam server error{detail}"
    return "ApiError", f"Sarvam API error{detail}"


class SarvamProvider(BaseSTTProvider):
    """Benchmark adapter for Sarvam AI Saaras v4 synchronous REST speech-to-text."""

    name = "sarvam"

    def __init__(
        self,
        api_key: Optional[str],
        *,
        model: str = "saaras:v4",
        default_mode: str = "transcribe",
        timeout_seconds: float = 60.0,
        max_duration_seconds: float = 30.0,
        max_file_size_bytes: int = 25 * 1024 * 1024,
        client_factory: Any = None,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.default_mode = default_mode
        self.timeout_seconds = timeout_seconds
        self.max_duration_seconds = max_duration_seconds
        self.max_file_size_bytes = max_file_size_bytes
        self._client_factory = client_factory or SarvamAI

    def _build_client(self) -> Any:
        return self._client_factory(
            api_subscription_key=self.api_key,
            timeout=self.timeout_seconds,
        )

    def transcribe(
        self,
        audio_path: str | Path,
        *,
        language: Optional[str] = None,
        mode: Optional[str] = None,
        keyterms: Optional[List[str]] = None,
        audio_metadata: Optional[AudioMetadata] = None,
    ) -> TranscriptionResult:
        """Transcribe audio via Sarvam Saaras v4 synchronous REST endpoint."""
        if not self.api_key:
            return TranscriptionResult(
                provider=self.name,
                model=self.model,
                success=False,
                error=(
                    "Missing SARVAM_API_KEY. Set SARVAM_API_KEY in .env or "
                    "environment variables."
                ),
                error_type="MissingCredentials",
            )

        selected_mode = (mode or self.default_mode).strip().lower()
        if selected_mode not in ALLOWED_SARVAM_TRANSCRIPTION_MODES:
            return TranscriptionResult(
                provider=self.name,
                model=self.model,
                success=False,
                error=(
                    f"Unsupported transcription mode '{selected_mode}' for benchmark "
                    f"(translation is disabled). Allowed modes: "
                    f"{sorted(ALLOWED_SARVAM_TRANSCRIPTION_MODES)}"
                ),
                error_type="InvalidConfiguration",
            )

        path = Path(audio_path)
        try:
            metadata = audio_metadata or validate_audio_file(path)
        except AudioValidationError as exc:
            return TranscriptionResult(
                provider=self.name,
                model=self.model,
                success=False,
                error=str(exc),
                error_type="InvalidAudio",
            )

        constraint_error = check_provider_audio_constraints(
            metadata,
            provider_name="Sarvam Saaras v4",
            max_duration_seconds=self.max_duration_seconds,
            max_file_size_bytes=self.max_file_size_bytes,
        )
        if constraint_error:
            return TranscriptionResult(
                provider=self.name,
                model=self.model,
                success=False,
                error=constraint_error,
                error_type="AudioConstraintExceeded",
                metadata={
                    "max_duration_seconds": self.max_duration_seconds,
                    "audio_duration_seconds": metadata.duration_seconds,
                    "audio_size_bytes": metadata.file_size_bytes,
                },
            )

        sarvam_language = normalize_language_for_sarvam(language)

        kwargs: Dict[str, Any] = {
            "model": self.model,
            "mode": selected_mode,
            "language_code": sarvam_language,
            "timestamp_granularity": "segment",
        }
        if keyterms:
            kwargs["keyterms"] = list(keyterms)

        start_time = time.perf_counter()
        try:
            client = self._build_client()
            with path.open("rb") as audio_file:
                kwargs["file"] = audio_file
                response = client.speech_to_text.transcribe(**kwargs)
            latency_seconds = round(time.perf_counter() - start_time, 4)
        except ApiError as exc:
            latency_seconds = round(time.perf_counter() - start_time, 4)
            err_type, err_msg = _format_api_error(exc)
            return TranscriptionResult(
                provider=self.name,
                model=self.model,
                success=False,
                latency_seconds=latency_seconds,
                error=err_msg,
                error_type=err_type,
            )
        except httpx.TimeoutException as exc:
            latency_seconds = round(time.perf_counter() - start_time, 4)
            return TranscriptionResult(
                provider=self.name,
                model=self.model,
                success=False,
                latency_seconds=latency_seconds,
                error=f"Sarvam request timed out: {exc}",
                error_type="TimeoutError",
            )
        except httpx.HTTPError as exc:
            latency_seconds = round(time.perf_counter() - start_time, 4)
            return TranscriptionResult(
                provider=self.name,
                model=self.model,
                success=False,
                latency_seconds=latency_seconds,
                error=f"Sarvam network/HTTP error: {exc}",
                error_type="NetworkError",
            )
        except OSError as exc:
            latency_seconds = round(time.perf_counter() - start_time, 4)
            return TranscriptionResult(
                provider=self.name,
                model=self.model,
                success=False,
                latency_seconds=latency_seconds,
                error=f"Failed to read audio file for Sarvam request: {exc}",
                error_type="FileReadError",
            )
        except Exception as exc:
            latency_seconds = round(time.perf_counter() - start_time, 4)
            return TranscriptionResult(
                provider=self.name,
                model=self.model,
                success=False,
                latency_seconds=latency_seconds,
                error=f"Unexpected Sarvam provider error: {exc}",
                error_type=type(exc).__name__,
            )

        transcript = getattr(response, "transcript", None)
        detected_language = getattr(response, "language_code", None)
        segments = _normalize_segments(getattr(response, "segments", None))

        metadata_dict: Dict[str, Any] = {
            "mode": selected_mode,
            "requested_language": sarvam_language,
            "request_id": getattr(response, "request_id", None),
            "language_probability": getattr(response, "language_probability", None),
            "keyterms_used": bool(keyterms),
            "raw_response": sanitize_for_output(_serialize_model(response)),
        }

        return TranscriptionResult(
            provider=self.name,
            model=self.model,
            success=True,
            transcript=transcript,
            language=detected_language,
            latency_seconds=latency_seconds,
            segments=segments,
            metadata=metadata_dict,
        )
