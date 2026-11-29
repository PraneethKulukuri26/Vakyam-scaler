"""Groq Whisper Large v3 Turbo STT provider integration."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import groq
from groq import Groq

from providers.base import (
    BaseSTTProvider,
    TranscriptionResult,
    normalize_language_for_groq,
)
from utils.audio import (
    AudioMetadata,
    AudioValidationError,
    check_provider_audio_constraints,
    validate_audio_file,
)
from utils.file_utils import sanitize_for_output


def _serialize_model(obj: Any) -> Any:
    """Safely convert a Groq response object to plain Python primitives."""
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
    """Extract segment dictionaries safely from Groq verbose_json output."""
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
                    "id": getattr(item, "id", None),
                    "start": getattr(item, "start", None),
                    "end": getattr(item, "end", None),
                    "text": getattr(item, "text", None),
                }
            )
    return normalized


def _format_groq_error(exc: groq.GroqError) -> tuple[str, str]:
    """Map Groq SDK exceptions to clear error types and messages."""
    status = getattr(exc, "status_code", None)
    status_note = f" (status={status})" if status is not None else ""

    if isinstance(exc, (groq.AuthenticationError, groq.PermissionDeniedError)):
        return "AuthenticationError", f"Groq authentication failed{status_note}: {exc}"
    if isinstance(exc, groq.RateLimitError):
        return "RateLimitError", f"Groq rate limit exceeded{status_note}: {exc}"
    if isinstance(exc, groq.APITimeoutError):
        return "TimeoutError", f"Groq request timed out: {exc}"
    if isinstance(exc, groq.APIConnectionError):
        return "NetworkError", f"Groq connection error: {exc}"
    if isinstance(exc, (groq.BadRequestError, groq.UnprocessableEntityError)):
        return "InvalidRequestError", f"Groq rejected audio or parameters{status_note}: {exc}"
    if isinstance(exc, groq.InternalServerError):
        return "ServerError", f"Groq server error{status_note}: {exc}"
    if isinstance(exc, groq.APIStatusError):
        return "ApiError", f"Groq API error{status_note}: {exc}"
    return "GroqError", f"Groq SDK error: {exc}"


class GroqProvider(BaseSTTProvider):
    """Benchmark adapter for Groq Whisper Large v3 Turbo transcription API."""

    name = "groq"

    def __init__(
        self,
        api_key: Optional[str],
        *,
        model: str = "whisper-large-v3-turbo",
        temperature: float = 0.0,
        timeout_seconds: float = 60.0,
        max_file_size_bytes: int = 25 * 1024 * 1024,
        client_factory: Any = None,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.temperature = temperature
        self.timeout_seconds = timeout_seconds
        self.max_file_size_bytes = max_file_size_bytes
        self._client_factory = client_factory or Groq

    def _build_client(self) -> Any:
        return self._client_factory(
            api_key=self.api_key,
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
        """Transcribe audio in the spoken language via Groq audio.transcriptions.create."""
        if not self.api_key:
            return TranscriptionResult(
                provider=self.name,
                model=self.model,
                success=False,
                error=(
                    "Missing GROQ_API_KEY. Set GROQ_API_KEY in .env or "
                    "environment variables."
                ),
                error_type="MissingCredentials",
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
            provider_name="Groq Whisper",
            max_duration_seconds=None,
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
                    "max_file_size_bytes": self.max_file_size_bytes,
                    "audio_size_bytes": metadata.file_size_bytes,
                },
            )

        groq_language = normalize_language_for_groq(language)

        kwargs: Dict[str, Any] = {
            "model": self.model,
            "response_format": "verbose_json",
            "temperature": self.temperature,
        }
        if groq_language is not None:
            kwargs["language"] = groq_language

        start_time = time.perf_counter()
        try:
            client = self._build_client()
            with path.open("rb") as audio_file:
                kwargs["file"] = audio_file
                response = client.audio.transcriptions.create(**kwargs)
            latency_seconds = round(time.perf_counter() - start_time, 4)
        except groq.GroqError as exc:
            latency_seconds = round(time.perf_counter() - start_time, 4)
            err_type, err_msg = _format_groq_error(exc)
            return TranscriptionResult(
                provider=self.name,
                model=self.model,
                success=False,
                latency_seconds=latency_seconds,
                error=err_msg,
                error_type=err_type,
            )
        except OSError as exc:
            latency_seconds = round(time.perf_counter() - start_time, 4)
            return TranscriptionResult(
                provider=self.name,
                model=self.model,
                success=False,
                latency_seconds=latency_seconds,
                error=f"Failed to read audio file for Groq request: {exc}",
                error_type="FileReadError",
            )
        except Exception as exc:
            latency_seconds = round(time.perf_counter() - start_time, 4)
            return TranscriptionResult(
                provider=self.name,
                model=self.model,
                success=False,
                latency_seconds=latency_seconds,
                error=f"Unexpected Groq provider error: {exc}",
                error_type=type(exc).__name__,
            )

        raw_dict = _serialize_model(response)
        transcript = getattr(response, "text", None)
        if transcript is None and isinstance(raw_dict, dict):
            transcript = raw_dict.get("text")

        detected_language = getattr(response, "language", None)
        if detected_language is None and isinstance(raw_dict, dict):
            detected_language = raw_dict.get("language")

        duration = getattr(response, "duration", None)
        if duration is None and isinstance(raw_dict, dict):
            duration = raw_dict.get("duration")

        raw_segments = getattr(response, "segments", None)
        if raw_segments is None and isinstance(raw_dict, dict):
            raw_segments = raw_dict.get("segments")
        segments = _normalize_segments(raw_segments)

        metadata_dict: Dict[str, Any] = {
            "requested_language": groq_language or "auto",
            "temperature": self.temperature,
            "response_format": "verbose_json",
            "duration": duration,
            "keyterms_ignored": bool(keyterms),
            "mode_ignored": mode is not None,
            "raw_response": sanitize_for_output(raw_dict),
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
