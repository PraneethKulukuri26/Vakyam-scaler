"""Integration and architecture-boundary tests for AudioIngestionService."""

import ast
import io
from pathlib import Path

import pytest
from voice_engine.application.audio.dto import IncomingAudioDTO
from voice_engine.application.audio.service import AudioIngestionService
from voice_engine.core.config import Settings
from voice_engine.core.dependencies import build_audio_ingestion_service
from voice_engine.domain.audio.exceptions import (
    AudioDurationExceededError,
    AudioFormatMismatchError,
    AudioStorageError,
    CorruptAudioError,
    MetadataExtractionError,
)
from voice_engine.domain.audio.value_objects import AudioFormat

from tests.audio_fixtures import (
    build_flac_bytes,
    build_m4a_bytes,
    build_mp3_bytes,
    build_wav_bytes,
)


def _build_test_service(
    tmp_path: Path,
    *,
    max_file_size_mb: float = 1.0,
    max_duration_seconds: float = 10.0,
) -> AudioIngestionService:
    settings = Settings(
        _env_file=None,
        audio_temp_directory=tmp_path / "scalar-audio",
        audio_max_file_size_mb=max_file_size_mb,
        audio_max_duration_seconds=max_duration_seconds,
        audio_allowed_formats=["wav", "mp3", "m4a", "flac"],
    )
    return build_audio_ingestion_service(settings)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("filename", "mime", "payload", "expected_format"),
    [
        ("speech.wav", "audio/wav", build_wav_bytes(duration_seconds=0.5), AudioFormat.WAV),
        ("speech.mp3", "audio/mpeg", build_mp3_bytes(frame_count=10), AudioFormat.MP3),
        ("speech.flac", "audio/flac", build_flac_bytes(duration_seconds=0.5), AudioFormat.FLAC),
        ("speech.m4a", "audio/mp4", build_m4a_bytes(duration_seconds=0.5), AudioFormat.M4A),
    ],
)
async def test_audio_ingestion_produces_canonical_audio_input_and_cleans_up(
    tmp_path: Path,
    filename: str,
    mime: str,
    payload: bytes,
    expected_format: AudioFormat,
) -> None:
    service = _build_test_service(tmp_path)
    dto = IncomingAudioDTO(
        stream=io.BytesIO(payload),
        original_filename=f"../../uploads/{filename}",
        declared_mime_type=mime,
        declared_size_bytes=len(payload),
    )

    async with service.ingest_context(dto) as audio_input:
        assert audio_input.audio_id.startswith("aud_")
        assert audio_input.original_filename == filename
        assert audio_input.detected_format == expected_format
        assert audio_input.file_size_bytes == len(payload)
        assert audio_input.duration_ms is not None and audio_input.duration_ms > 0
        assert Path(audio_input.file_reference.location).exists()
        # Original audio bytes remain untouched on disk.
        assert Path(audio_input.file_reference.location).read_bytes() == payload

        public = audio_input.to_public_metadata()
        assert "location" not in public
        assert audio_input.file_reference.location not in str(public)

    # Context exit guarantees temporary file cleanup.
    assert not Path(audio_input.file_reference.location).exists()


@pytest.mark.asyncio
async def test_audio_ingestion_cleans_up_temp_file_on_validation_and_corrupt_failures(
    tmp_path: Path,
) -> None:
    temp_dir = tmp_path / "scalar-audio"
    service = _build_test_service(tmp_path, max_duration_seconds=0.2)

    # 1. Corrupt WAV cleaned up automatically
    with pytest.raises(CorruptAudioError):
        await service.ingest(
            IncomingAudioDTO(
                stream=io.BytesIO(b"RIFF\x10\x00\x00\x00WAVEbroken"),
                original_filename="broken.wav",
                declared_mime_type="audio/wav",
            )
        )
    assert list(temp_dir.iterdir()) == []

    # 2. Extension vs signature mismatch cleaned up automatically
    with pytest.raises(AudioFormatMismatchError):
        await service.ingest(
            IncomingAudioDTO(
                stream=io.BytesIO(build_wav_bytes()),
                original_filename="fake.mp3",
                declared_mime_type=None,
            )
        )
    assert list(temp_dir.iterdir()) == []

    # 3. Duration exceeded cleaned up automatically
    with pytest.raises(AudioDurationExceededError):
        await service.ingest(
            IncomingAudioDTO(
                stream=io.BytesIO(build_wav_bytes(duration_seconds=1.0)),
                original_filename="too_long.wav",
                declared_mime_type="audio/wav",
            )
        )
    assert list(temp_dir.iterdir()) == []


@pytest.mark.asyncio
async def test_audio_ingestion_cleans_up_on_metadata_and_handles_storage_failure(
    tmp_path: Path,
) -> None:
    temp_dir = tmp_path / "scalar-audio"

    class _FailingExtractor:
        def extract(self, ref, detected_format):
            raise MetadataExtractionError("Simulated parser crash")

    class _FailingStorage:
        async def save_stream(self, stream, *, suffix="", max_bytes):
            raise AudioStorageError("Disk unavailable")

        async def delete(self, ref):
            return None

    base_service = _build_test_service(tmp_path)
    failing_meta_service = AudioIngestionService(
        storage=base_service._storage,
        validator=base_service._validator,
        format_detector=base_service._format_detector,
        metadata_extractor=_FailingExtractor(),
        max_file_size_bytes=1024 * 1024,
    )

    with pytest.raises(MetadataExtractionError):
        await failing_meta_service.ingest(
            IncomingAudioDTO(
                stream=io.BytesIO(build_wav_bytes()),
                original_filename="ok.wav",
                declared_mime_type="audio/wav",
            )
        )
    assert list(temp_dir.iterdir()) == []

    failing_storage_service = AudioIngestionService(
        storage=_FailingStorage(),
        validator=base_service._validator,
        format_detector=base_service._format_detector,
        metadata_extractor=base_service._metadata_extractor,
        max_file_size_bytes=1024 * 1024,
    )
    with pytest.raises(AudioStorageError):
        await failing_storage_service.ingest(
            IncomingAudioDTO(
                stream=io.BytesIO(build_wav_bytes()),
                original_filename="ok.wav",
                declared_mime_type="audio/wav",
            )
        )


def test_domain_and_application_layers_have_zero_framework_or_provider_imports() -> None:
    package_root = Path(__file__).resolve().parents[2] / "voice_engine"
    forbidden_roots = {
        "fastapi",
        "starlette",
        "mutagen",
        "sarvamai",
        "groq",
        "httpx",
        "pydantic_settings",
    }
    for layer in ("domain", "application"):
        for py_file in (package_root / layer).rglob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".", 1)[0]
                        assert top not in forbidden_roots, f"{py_file} imports {top}"
                        assert not alias.name.startswith("voice_engine.infrastructure")
                        assert not alias.name.startswith("voice_engine.adapters")
                elif isinstance(node, ast.ImportFrom) and node.module:
                    top = node.module.split(".", 1)[0]
                    assert top not in forbidden_roots, f"{py_file} imports {top}"
                    assert not node.module.startswith("voice_engine.infrastructure")
                    assert not node.module.startswith("voice_engine.adapters")
