"""Encapsulated async HTTPX client for Sarvam Speech-to-Text REST API."""

import json
from collections.abc import Sequence
from typing import Any, BinaryIO

import httpx

from voice_engine.adapters.outbound.stt.sarvam.exceptions import map_sarvam_http_error
from voice_engine.domain.transcription.exceptions import (
    ProviderConfigurationError,
    ProviderResponseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)


class SarvamClient:
    """Async HTTP client targeting Sarvam's `/speech-to-text` REST endpoint."""

    def __init__(
        self,
        *,
        api_key: str | None,
        base_url: str = "https://api.sarvam.ai",
        model: str = "saaras:v4",
        timeout_seconds: float = 60.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._api_key = api_key.strip() if api_key else None
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._timeout_seconds = timeout_seconds
        self._transport = transport

    @property
    def model(self) -> str:
        """Return configured Sarvam model identifier."""
        return self._model

    async def transcribe_file(
        self,
        *,
        file_stream: BinaryIO,
        filename: str,
        mime_type: str,
        mode: str,
        language_code: str,
        with_timestamps: bool = False,
        keyterms: Sequence[str] | None = None,
    ) -> dict[str, Any]:
        """Submit an audio stream to POST /speech-to-text and return parsed JSON."""
        if not self._api_key:
            raise ProviderConfigurationError(
                "SARVAM_API_KEY is required to invoke the Sarvam STT provider."
            )

        form_data: dict[str, str] = {
            "model": self._model,
            "mode": mode,
            "language_code": language_code,
        }
        if with_timestamps:
            form_data["with_timestamps"] = "true"
        if keyterms:
            form_data["keyterms"] = json.dumps(list(keyterms))

        headers = {"api-subscription-key": self._api_key}
        files = {"file": (filename, file_stream, mime_type)}

        try:
            async with httpx.AsyncClient(
                base_url=self._base_url,
                timeout=self._timeout_seconds,
                transport=self._transport,
            ) as client:
                response = await client.post(
                    "/speech-to-text",
                    headers=headers,
                    data=form_data,
                    files=files,
                )
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError("Sarvam STT request timed out.") from exc
        except httpx.HTTPError as exc:
            raise ProviderUnavailableError(
                "Failed to reach Sarvam STT API due to a network error."
            ) from exc

        if not (200 <= response.status_code < 300):
            try:
                error_payload: Any = response.json()
            except ValueError:
                error_payload = None
            raise map_sarvam_http_error(response.status_code, error_payload)

        try:
            payload = response.json()
        except ValueError as exc:
            raise ProviderResponseError(
                "Sarvam STT API returned invalid JSON.",
                details={"status_code": response.status_code},
            ) from exc

        if not isinstance(payload, dict):
            raise ProviderResponseError(
                "Sarvam STT API returned a non-object JSON payload.",
                details={"status_code": response.status_code},
            )

        return payload
