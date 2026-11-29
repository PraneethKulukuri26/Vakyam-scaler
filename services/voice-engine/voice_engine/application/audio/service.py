"""Application service coordinating audio validation, inspection, and temp storage."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import uuid4

from voice_engine.application.audio.dto import IncomingAudioDTO
from voice_engine.application.audio.ports import (
    AudioFormatDetector,
    AudioMetadataExtractor,
    AudioTemporaryStorage,
    AudioValidator,
)
from voice_engine.domain.audio.entities import AudioInput


class AudioIngestionService:
    """Coordinates provider-independent audio validation, metadata extraction, and storage.

    Cleanup ownership:
    - On failure during `ingest()`, this service deletes any created temporary file
      before propagating the exception.
    - On success, ownership of the temporary file transfers to the caller, which must
      call `await service.cleanup(audio_input)` (or use `ingest_context()`) once
      downstream consumption completes.
    """

    def __init__(
        self,
        *,
        storage: AudioTemporaryStorage,
        validator: AudioValidator,
        format_detector: AudioFormatDetector,
        metadata_extractor: AudioMetadataExtractor,
        max_file_size_bytes: int,
    ) -> None:
        self._storage = storage
        self._validator = validator
        self._format_detector = format_detector
        self._metadata_extractor = metadata_extractor
        self._max_file_size_bytes = max_file_size_bytes

    async def ingest(self, request: IncomingAudioDTO) -> AudioInput:
        """Validate, store, inspect, and package incoming audio as an AudioInput."""
        safe_filename = self._validator.sanitize_filename(request.original_filename)
        self._validator.validate_pre_ingest(
            safe_filename=safe_filename,
            declared_mime_type=request.declared_mime_type,
            declared_size_bytes=request.declared_size_bytes,
        )

        # Derive a controlled storage suffix strictly from sanitized filename if valid;
        # format detection still inspects actual bytes rather than trusting suffix.
        dot_idx = safe_filename.rfind(".")
        suffix = safe_filename[dot_idx:].lower() if dot_idx != -1 else ""

        storage_ref = await self._storage.save_stream(
            request.stream,
            suffix=suffix,
            max_bytes=self._max_file_size_bytes,
        )

        try:
            detected = self._format_detector.detect(storage_ref)
            self._validator.validate_detected_format(
                safe_filename=safe_filename,
                declared_mime_type=request.declared_mime_type,
                detected_format=detected.format,
            )
            metadata = self._metadata_extractor.extract(storage_ref, detected.format)
            self._validator.validate_metadata(
                file_size_bytes=storage_ref.file_size_bytes,
                metadata=metadata,
            )
        except BaseException:
            await self._storage.delete(storage_ref)
            raise

        return AudioInput(
            audio_id=f"aud_{uuid4().hex}",
            file_reference=storage_ref,
            original_filename=safe_filename,
            detected_format=detected.format,
            mime_type=detected.mime_type,
            file_size_bytes=storage_ref.file_size_bytes,
            duration_ms=metadata.duration_ms,
            sample_rate=metadata.sample_rate,
            channels=metadata.channels,
            bit_depth=metadata.bit_depth,
        )

    async def cleanup(self, audio_input: AudioInput) -> None:
        """Release temporary storage associated with an ingested AudioInput."""
        await self._storage.delete(audio_input.file_reference)

    @asynccontextmanager
    async def ingest_context(self, request: IncomingAudioDTO) -> AsyncIterator[AudioInput]:
        """Context manager guaranteeing temporary file cleanup after downstream usage."""
        audio_input = await self.ingest(request)
        try:
            yield audio_input
        finally:
            await self.cleanup(audio_input)
