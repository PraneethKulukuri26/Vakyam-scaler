"""Canonical public HTTP v1 schemas for transcription requests and responses."""

from pydantic import BaseModel, Field

from voice_engine.application.transcription.dto import TranscriptionResult


class PublicAudioMetadata(BaseModel):
    """Sanitized public audio metadata excluding internal storage paths."""

    audio_id: str = Field(..., description="Unique identifier for the validated audio input.")
    original_filename: str = Field(..., description="Sanitized original filename metadata.")
    format: str = Field(..., description="Detected audio container/format (wav, mp3, m4a, flac).")
    mime_type: str = Field(..., description="Canonical MIME type derived from content detection.")
    file_size_bytes: int = Field(..., ge=1, description="Uploaded audio size in bytes.")
    duration_ms: int | None = Field(
        default=None, description="Detected audio duration in milliseconds, if available."
    )
    sample_rate: int | None = Field(
        default=None, description="Audio sample rate in Hz, if available."
    )
    channels: int | None = Field(default=None, description="Audio channel count, if available.")
    bit_depth: int | None = Field(
        default=None,
        description="PCM bit depth when applicable; null for lossy codecs such as MP3.",
    )


class SegmentResponse(BaseModel):
    """Canonical phrase/sentence-level timestamped segment in milliseconds."""

    text: str = Field(..., description="Recognized text chunk for this interval.")
    start_ms: int = Field(..., ge=0, description="Segment start offset in milliseconds.")
    end_ms: int = Field(..., ge=0, description="Segment end offset in milliseconds.")


class TranscriptionData(BaseModel):
    """Canonical public transcription payload."""

    transcription_id: str = Field(..., description="Unique transcription execution identifier.")
    session_id: str | None = Field(
        default=None, description="Client-provided session identifier, when supplied."
    )
    transcript: str = Field(..., description="Recognized speech text in raw provider form.")
    detected_language: str | None = Field(
        default=None, description="Detected or resolved BCP-47 language code, if returned."
    )
    language_confidence: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Optional provider language identification confidence in [0.0, 1.0].",
    )
    segments: list[SegmentResponse] | None = Field(
        default=None,
        description=(
            "Optional phrase/sentence-level timestamped segments in milliseconds, "
            "present only when requested and returned by the provider."
        ),
    )
    provider_name: str = Field(..., description="Configured STT provider identifier.")
    provider_model: str = Field(..., description="STT model identifier executed.")
    provider_latency_ms: int = Field(
        ..., ge=0, description="Upstream STT provider call latency in milliseconds."
    )
    processing_latency_ms: int = Field(
        ...,
        ge=0,
        description="Total Voice Engine orchestration latency (ingestion + STT) in milliseconds.",
    )
    audio_metadata: PublicAudioMetadata = Field(
        ..., description="Validated audio metadata without internal storage references."
    )
    request_id: str | None = Field(
        default=None,
        description="Provider or correlation request identifier, when available.",
    )


class TranscriptionResponse(BaseModel):
    """Top-level canonical success envelope for POST /api/v1/transcriptions."""

    success: bool = True
    data: TranscriptionData

    model_config = {
        "json_schema_extra": {
            "example": {
                "success": True,
                "data": {
                    "transcription_id": "tr_8f3a12bc940e41d7",
                    "session_id": "sess_field_01",
                    "transcript": "నమస్కారం, ఈ రోజు హైదరాబాద్ వాతావరణం బాగుంది.",
                    "detected_language": "te-IN",
                    "language_confidence": 0.97,
                    "segments": [
                        {
                            "text": "నమస్కారం, ఈ రోజు హైదరాబాద్ వాతావరణం బాగుంది.",
                            "start_ms": 0,
                            "end_ms": 2840,
                        }
                    ],
                    "provider_name": "sarvam",
                    "provider_model": "saaras:v4",
                    "provider_latency_ms": 620,
                    "processing_latency_ms": 642,
                    "audio_metadata": {
                        "audio_id": "aud_19c4d2e07a114f5e",
                        "original_filename": "telugu_sample.wav",
                        "format": "wav",
                        "mime_type": "audio/wav",
                        "file_size_bytes": 90924,
                        "duration_ms": 2840,
                        "sample_rate": 16000,
                        "channels": 1,
                        "bit_depth": 16,
                    },
                    "request_id": "req_4f8a12b9c0e14d72",
                },
            }
        }
    }

    @classmethod
    def from_application_result(
        cls,
        result: TranscriptionResult,
        *,
        correlation_id: str | None = None,
    ) -> "TranscriptionResponse":
        """Map canonical application TranscriptionResult to the public HTTP contract."""
        segments = (
            [
                SegmentResponse(
                    text=seg.text,
                    start_ms=seg.start_ms,
                    end_ms=seg.end_ms,
                )
                for seg in result.segments
            ]
            if result.segments is not None
            else None
        )
        return cls(
            success=True,
            data=TranscriptionData(
                transcription_id=result.transcription_id,
                session_id=result.session_id,
                transcript=result.transcript,
                detected_language=result.detected_language,
                language_confidence=result.language_confidence,
                segments=segments,
                provider_name=result.provider_name,
                provider_model=result.provider_model,
                provider_latency_ms=result.provider_latency_ms,
                processing_latency_ms=result.processing_latency_ms,
                audio_metadata=PublicAudioMetadata(**result.audio_metadata),
                request_id=result.request_id or correlation_id,
            ),
        )
