"""Header-only audio format & metadata inspector backed by existing Voice Engine validators."""

from voice_engine.application.audio.ports import (
    AudioFormatDetector,
    AudioMetadataExtractor,
    AudioValidator,
)
from voice_engine.application.recordings.dto import InspectedRecordingAudio
from voice_engine.domain.audio.value_objects import AudioStorageRef
from voice_engine.infrastructure.recordings.local_storage import LocalDurableRecordingStorage


class LocalRecordingAudioInspector:
    """Reuses Voice Engine format detection & metadata parsing without loading whole files."""

    def __init__(
        self,
        *,
        storage: LocalDurableRecordingStorage,
        validator: AudioValidator,
        format_detector: AudioFormatDetector,
        metadata_extractor: AudioMetadataExtractor,
    ) -> None:
        self._storage = storage
        self._validator = validator
        self._format_detector = format_detector
        self._metadata_extractor = metadata_extractor

    def sanitize_filename(self, raw_filename: str) -> str:
        """Sanitize incoming filename metadata."""
        return self._validator.sanitize_filename(raw_filename)

    def validate_pre_ingest(
        self,
        *,
        safe_filename: str,
        declared_mime_type: str | None,
        declared_size_bytes: int | None,
    ) -> None:
        """Run pre-upload format/size/MIME checks."""
        self._validator.validate_pre_ingest(
            safe_filename=safe_filename,
            declared_mime_type=declared_mime_type,
            declared_size_bytes=declared_size_bytes,
        )

    def inspect_and_validate(
        self,
        *,
        storage_key: str,
        file_size_bytes: int,
        safe_filename: str,
        declared_mime_type: str | None,
    ) -> InspectedRecordingAudio:
        """Inspect container magic bytes and stream headers from durable file path."""
        final_path, _ = self._storage.resolve_contained_paths(storage_key)
        ref = AudioStorageRef(
            storage_id=storage_key,
            location=str(final_path),
            file_size_bytes=file_size_bytes,
            sha256="",
            cleanup_owner="recording_storage",
        )
        detected = self._format_detector.detect(ref)
        self._validator.validate_detected_format(
            safe_filename=safe_filename,
            declared_mime_type=declared_mime_type,
            detected_format=detected.format,
        )
        metadata = self._metadata_extractor.extract(ref, detected.format)
        self._validator.validate_metadata(
            file_size_bytes=file_size_bytes,
            metadata=metadata,
        )
        return InspectedRecordingAudio(
            detected_format=detected.format,
            mime_type=detected.mime_type,
            duration_ms=metadata.duration_ms,
            sample_rate=metadata.sample_rate,
            channels=metadata.channels,
            bit_depth=metadata.bit_depth,
        )
