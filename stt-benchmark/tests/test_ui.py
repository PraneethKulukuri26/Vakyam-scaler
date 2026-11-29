"""Automated tests for the local voice-recording web UI server."""

from __future__ import annotations

import base64
import io
import json
import threading
import urllib.error
import urllib.request
import wave
from pathlib import Path
from unittest.mock import patch

import pytest

from app import create_handler, handle_benchmark_payload
from benchmark.metrics import TextAccuracyMetrics
from benchmark.runner import BenchmarkRunResult, ProviderBenchmarkEntry
from config.settings import Settings
from providers.base import TranscriptionResult
from utils.audio import AudioMetadata


def _make_wav_bytes(duration_seconds: float = 0.5) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x00\x00" * int(16000 * duration_seconds))
    return buf.getvalue()


def test_handle_benchmark_payload_saves_audio_and_calls_runner(tmp_path: Path) -> None:
    wav_bytes = _make_wav_bytes()
    settings = Settings(
        sarvam_api_key="sarvam_secret",
        groq_api_key="groq_secret",
        results_dir=tmp_path / "results",
    )

    fake_run_result = BenchmarkRunResult(
        test_id="bench_ui_test",
        timestamp_iso="2026-11-28T08:00:00+00:00",
        timestamp_slug="20261128_080000",
        audio_metadata=AudioMetadata(
            filename="mic.wav",
            file_path=str(tmp_path / "mic.wav"),
            format="wav",
            file_size_bytes=len(wav_bytes),
            file_size_mb=0.015,
            sha256="abc123",
            duration_seconds=0.5,
            sample_rate_hz=16000,
            channels=1,
            bit_depth=16,
        ),
        original_audio_path=str(tmp_path / "mic.wav"),
        preprocessed_audio_path=None,
        language_config={"mode": "explicit", "requested_language": "te"},
        reference_supplied=True,
        reference_path=str(tmp_path / "mic.txt"),
        reference_text="నమస్కారం",
        preprocessing_seconds=0.01,
        total_elapsed_seconds=0.5,
        providers={
            "sarvam": ProviderBenchmarkEntry(
                result=TranscriptionResult(
                    provider="sarvam",
                    model="saaras:v4",
                    success=True,
                    transcript="నమస్కారం",
                    language="te-IN",
                    latency_seconds=0.25,
                ),
                metrics=TextAccuracyMetrics(0.0, 0.0, None, None),
            )
        },
        json_report_path=str(tmp_path / "results" / "bench.json"),
        markdown_report_path=str(tmp_path / "results" / "bench.md"),
    )

    with patch("app.run_benchmark", return_value=fake_run_result) as mock_run:
        response = handle_benchmark_payload(
            {
                "filename": "mic_recording.wav",
                "audio_base64": base64.b64encode(wav_bytes).decode("ascii"),
                "language": "te",
                "mode": "transcribe",
                "reference_text": "నమస్కారం",
            },
            settings=settings,
            samples_dir=tmp_path / "recordings",
        )

    assert mock_run.called
    saved_audio = Path(response["saved_audio_path"])
    assert saved_audio.exists()
    assert saved_audio.read_bytes() == wav_bytes
    assert response["result"]["test_id"] == "bench_ui_test"
    assert "sarvam_secret" not in json.dumps(response)
    assert "groq_secret" not in json.dumps(response)


def test_http_server_health_index_and_validation(tmp_path: Path) -> None:
    from http.server import ThreadingHTTPServer

    settings = Settings(
        sarvam_api_key="test_key_only",
        groq_api_key=None,
        results_dir=tmp_path / "results",
    )
    handler_cls = create_handler(settings=settings, samples_dir=tmp_path / "recordings")
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/") as resp:
            assert resp.status == 200
            html = resp.read().decode("utf-8")
            assert "Start Recording" in html

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health") as resp:
            assert resp.status == 200
            health = json.loads(resp.read().decode("utf-8"))
            assert health == {"sarvam_configured": True, "groq_configured": False}

        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/benchmark",
            data=json.dumps({"filename": "bad.txt", "audio_base64": "YWJj"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            urllib.request.urlopen(req)
        assert exc_info.value.code == 400
    finally:
        server.shutdown()
        server.server_close()
