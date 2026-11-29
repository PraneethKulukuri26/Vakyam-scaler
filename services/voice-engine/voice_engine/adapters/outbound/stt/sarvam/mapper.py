"""Response and option mappers for the Sarvam Saaras v4 STT adapter."""

from typing import Any

from voice_engine.domain.transcription.entities import (
    ProviderTranscript,
    TranscriptSegment,
)
from voice_engine.domain.transcription.exceptions import (
    ProviderInvalidRequestError,
    ProviderResponseError,
)
from voice_engine.domain.transcription.schemas import TranscriptionMode

SARVAM_LANGUAGE_MAP: dict[str, str] = {
    "hi": "hi-IN",
    "bn": "bn-IN",
    "kn": "kn-IN",
    "ml": "ml-IN",
    "mr": "mr-IN",
    "or": "od-IN",
    "od": "od-IN",
    "pa": "pa-IN",
    "ta": "ta-IN",
    "te": "te-IN",
    "en": "en-IN",
    "gu": "gu-IN",
    "as": "as-IN",
    "ur": "ur-IN",
    "ne": "ne-IN",
    "kok": "kok-IN",
    "ks": "ks-IN",
    "sd": "sd-IN",
    "sa": "sa-IN",
    "sat": "sat-IN",
    "mni": "mni-IN",
    "brx": "brx-IN",
    "mai": "mai-IN",
    "doi": "doi-IN",
}

SARVAM_MODE_MAP: dict[TranscriptionMode, str] = {
    TranscriptionMode.TRANSCRIBE: "transcribe",
    TranscriptionMode.VERBATIM: "verbatim",
    TranscriptionMode.CODEMIX: "codemix",
    TranscriptionMode.TRANSLITERATE: "translit",
    TranscriptionMode.TRANSLATE: "translate",
}


def map_language_to_sarvam(language: str | None, *, auto_detect_language: bool = True) -> str:
    """Map provider-independent language option to a Sarvam BCP-47 code or 'unknown'."""
    if not language:
        if not auto_detect_language:
            raise ProviderInvalidRequestError(
                "An explicit language is required when auto_detect_language is disabled."
            )
        return "unknown"

    cleaned = language.strip()
    lowered = cleaned.lower()
    if not cleaned or lowered in {"auto", "unknown"}:
        return "unknown"

    if lowered in SARVAM_LANGUAGE_MAP:
        return SARVAM_LANGUAGE_MAP[lowered]

    if "-" in cleaned:
        lang_part, region_part = cleaned.split("-", 1)
        if lang_part.lower() == "or":
            return f"od-{region_part.upper()}"
        return f"{lang_part.lower()}-{region_part.upper()}"

    return cleaned


def map_mode_to_sarvam(mode: TranscriptionMode) -> str:
    """Map canonical TranscriptionMode to Sarvam's `mode` parameter."""
    mapped = SARVAM_MODE_MAP.get(mode)
    if mapped is None:
        raise ProviderInvalidRequestError(f"Unsupported Sarvam transcription mode '{mode}'.")
    return mapped


def _parse_timestamps(raw_timestamps: Any) -> tuple[TranscriptSegment, ...] | None:
    """Parse Sarvam's parallel-list `timestamps` object into millisecond segments.

    Sarvam REST `with_timestamps=true` returns `timestamps` containing parallel
    lists `words` (phrase/sentence chunks), `start_time_seconds`, and
    `end_time_seconds`. Missing/null timestamps return None without fabrication.
    """
    if raw_timestamps is None:
        return None
    if not isinstance(raw_timestamps, dict):
        raise ProviderResponseError("Sarvam response 'timestamps' must be a JSON object.")

    chunks = raw_timestamps.get("words")
    starts = raw_timestamps.get("start_time_seconds")
    ends = raw_timestamps.get("end_time_seconds")

    if not isinstance(chunks, list) or not isinstance(starts, list) or not isinstance(ends, list):
        raise ProviderResponseError(
            "Sarvam 'timestamps' must contain list fields "
            "'words', 'start_time_seconds', and 'end_time_seconds'."
        )

    if not (len(chunks) == len(starts) == len(ends)):
        raise ProviderResponseError("Sarvam 'timestamps' parallel lists have mismatched lengths.")

    if not chunks:
        return None

    parsed: list[TranscriptSegment] = []
    for chunk_text, start_sec, end_sec in zip(chunks, starts, ends, strict=True):
        if not isinstance(chunk_text, str):
            raise ProviderResponseError("Sarvam 'timestamps.words' entries must be strings.")
        if (
            isinstance(start_sec, bool)
            or isinstance(end_sec, bool)
            or not isinstance(start_sec, int | float)
            or not isinstance(end_sec, int | float)
        ):
            raise ProviderResponseError(
                "Sarvam timestamp start/end seconds must be numeric values."
            )
        try:
            parsed.append(
                TranscriptSegment(
                    text=chunk_text,
                    start_ms=round(float(start_sec) * 1000),
                    end_ms=round(float(end_sec) * 1000),
                )
            )
        except ValueError as exc:
            raise ProviderResponseError(
                "Sarvam timestamp intervals are invalid or out of order."
            ) from exc

    return tuple(parsed)


def map_sarvam_response(
    payload: dict[str, Any],
    *,
    model: str,
    latency_ms: int,
) -> ProviderTranscript:
    """Convert raw Sarvam SpeechToTextResponse JSON to canonical ProviderTranscript."""
    transcript = payload.get("transcript")
    if not isinstance(transcript, str):
        raise ProviderResponseError("Sarvam response missing required string field 'transcript'.")

    raw_lang = payload.get("language_code")
    detected_language = str(raw_lang) if isinstance(raw_lang, str) and raw_lang.strip() else None

    raw_prob = payload.get("language_probability")
    language_confidence: float | None = None
    if isinstance(raw_prob, int | float) and not isinstance(raw_prob, bool):
        prob_val = float(raw_prob)
        if not (0.0 <= prob_val <= 1.0):
            raise ProviderResponseError(
                "Sarvam response 'language_probability' is outside [0.0, 1.0]."
            )
        language_confidence = prob_val

    raw_req_id = payload.get("request_id")
    request_id = str(raw_req_id) if isinstance(raw_req_id, str) and raw_req_id.strip() else None

    segments = _parse_timestamps(payload.get("timestamps"))

    return ProviderTranscript(
        transcript=transcript,
        detected_language=detected_language,
        language_confidence=language_confidence,
        segments=segments,
        provider_name="sarvam",
        provider_model=model,
        latency_ms=latency_ms,
        request_id=request_id,
    )
