"""Single-container performance benchmarks for the synchronous Voice Engine pipeline."""

import asyncio
import io
import json
import os
import time
import tracemalloc
from pathlib import Path
from typing import Any

import httpx
import pytest
from voice_engine.application.audio.dto import IncomingAudioDTO
from voice_engine.application.transcription.dto import TranscriptionRequest
from voice_engine.application.transcription.service import TranscriptionService
from voice_engine.core.config import Settings
from voice_engine.core.dependencies import build_audio_ingestion_service, build_audio_storage
from voice_engine.domain.audio.entities import AudioInput
from voice_engine.domain.transcription.entities import ProviderTranscript
from voice_engine.domain.transcription.schemas import (
    ProviderCapabilities,
    TranscriptionMode,
    TranscriptionOptions,
)
from voice_engine.main import create_app

from tests.audio_fixtures import build_wav_bytes

pytestmark = [pytest.mark.performance]


class _ZeroWaitFakeProvider:
    """Fast deterministic fake provider to isolate Voice Engine framework & I/O overhead."""

    def __init__(self, *, simulated_delay_seconds: float = 0.0) -> None:
        self._delay = simulated_delay_seconds
        self._capabilities = ProviderCapabilities(
            provider_name="fake-perf",
            model="fake-perf-v1",
            supports_auto_language=True,
            supports_segments=False,
            supports_vocabulary_hints=False,
            max_duration_ms=30_000,
            supported_modes=frozenset({TranscriptionMode.TRANSCRIBE}),
        )

    @property
    def capabilities(self) -> ProviderCapabilities:
        return self._capabilities

    async def transcribe(
        self,
        audio: AudioInput,
        options: TranscriptionOptions | None = None,
    ) -> ProviderTranscript:
        if self._delay > 0:
            await asyncio.sleep(self._delay)
        return ProviderTranscript(
            transcript="perf ok",
            detected_language="en",
            language_confidence=1.0,
            segments=None,
            provider_name=self._capabilities.provider_name,
            provider_model=self._capabilities.model,
            latency_ms=round(self._delay * 1000),
        )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("label", "duration_seconds"),
    [
        ("small_0.5s", 0.5),
        ("medium_10s", 10.0),
        ("near_limit_29.5s", 29.5),
    ],
)
async def test_single_container_pipeline_overhead_latency_memory_and_disk(
    tmp_path: Path,
    label: str,
    duration_seconds: float,
) -> None:
    settings = Settings(_env_file=None, audio_temp_directory=tmp_path)
    storage = build_audio_storage(settings)
    ingestion = build_audio_ingestion_service(settings, storage=storage)
    provider = _ZeroWaitFakeProvider()
    service = TranscriptionService(audio_ingestion=ingestion, provider=provider)
    wav_bytes = build_wav_bytes(duration_seconds=duration_seconds)

    tracemalloc.start()
    cpu_start = time.process_time()
    wall_start = time.perf_counter()

    peak_disk_bytes = 0
    t_ingest_start = time.perf_counter()
    async with ingestion.ingest_context(
        IncomingAudioDTO(
            stream=io.BytesIO(wav_bytes),
            original_filename=f"{label}.wav",
            declared_mime_type="audio/wav",
            declared_size_bytes=len(wav_bytes),
        )
    ) as audio_input:
        ingest_ms = round((time.perf_counter() - t_ingest_start) * 1000, 3)
        stored_path = Path(audio_input.file_reference.location)
        if stored_path.exists():
            peak_disk_bytes = stored_path.stat().st_size

    # Verify full TranscriptionService timing cleanly
    t_e2e_start = time.perf_counter()
    result = await service.transcribe(
        TranscriptionRequest(
            audio=IncomingAudioDTO(
                stream=io.BytesIO(wav_bytes),
                original_filename=f"{label}.wav",
                declared_mime_type="audio/wav",
                declared_size_bytes=len(wav_bytes),
            ),
            language="en",
        )
    )
    e2e_ms = round((time.perf_counter() - t_e2e_start) * 1000, 3)
    cpu_ms = round((time.process_time() - cpu_start) * 1000, 3)
    _, peak_mem_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    rtf = round(e2e_ms / (duration_seconds * 1000), 6)
    assert result.transcript == "perf ok"
    assert peak_disk_bytes == len(wav_bytes)
    assert list(tmp_path.iterdir()) == []
    assert rtf < 1.0
    assert peak_mem_bytes < 50 * 1024 * 1024  # < 50 MiB traced Python allocation

    record: dict[str, Any] = {
        "benchmark_type": "fake_provider_single_container",
        "case": label,
        "duration_ms": int(duration_seconds * 1000),
        "payload_bytes": len(wav_bytes),
        "ingestion_ms": ingest_ms,
        "provider_latency_ms": result.provider_latency_ms,
        "end_to_end_ms": e2e_ms,
        "rtf": rtf,
        "cpu_ms": cpu_ms,
        "peak_memory_mib": round(peak_mem_bytes / (1024 * 1024), 4),
        "peak_temp_disk_bytes": peak_disk_bytes,
        "wall_total_ms": round((time.perf_counter() - wall_start) * 1000, 3),
    }
    print(f"PERF_SAMPLE={json.dumps(record)}")
    out_dir = os.getenv("SCALAR_PERF_OUTPUT_DIR")
    if out_dir:
        target = Path(out_dir)
        target.mkdir(parents=True, exist_ok=True)
        (target / f"perf_{label}.json").write_text(json.dumps(record, indent=2), encoding="utf-8")


@pytest.mark.asyncio
async def test_concurrent_http_requests_and_oversized_rejection_overhead(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        audio_temp_directory=tmp_path,
        auth_enabled=False,
        rate_limit_enabled=False,
        audio_max_file_size_mb=0.05,
        request_max_body_size_mb=0.06,
    )
    app = create_app(settings)
    storage = build_audio_storage(settings)
    ingestion = build_audio_ingestion_service(settings, storage=storage)
    app.state.transcription_service = TranscriptionService(
        audio_ingestion=ingestion,
        provider=_ZeroWaitFakeProvider(simulated_delay_seconds=0.01),
    )

    small_wav = build_wav_bytes(duration_seconds=0.5)
    oversized_bytes = b"RIFF" + (b"\x00" * (80 * 1024))

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        t0 = time.perf_counter()
        ok_responses = await asyncio.gather(
            *[
                client.post(
                    "/api/v1/transcriptions",
                    files={"file": (f"c{i}.wav", small_wav, "audio/wav")},
                )
                for i in range(8)
            ]
        )
        concurrent_ms = round((time.perf_counter() - t0) * 1000, 3)

        bad_resp = await client.post(
            "/api/v1/transcriptions",
            files={"file": ("oversized.wav", oversized_bytes, "audio/wav")},
        )

    assert all(r.status_code == 200 for r in ok_responses)
    assert bad_resp.status_code == 413
    assert list(tmp_path.iterdir()) == []
    summary = {
        "concurrency": 8,
        "total_ms": concurrent_ms,
        "oversized_status": bad_resp.status_code,
    }
    print(f"PERF_CONCURRENT={json.dumps(summary)}")
