"""Automated tests for provider adapters, error isolation, credentials, and runner."""

from __future__ import annotations

import json
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import groq as groq_sdk
import httpx
import sarvamai

from benchmark.report import format_terminal_report
from benchmark.runner import run_benchmark
from config.settings import Settings, load_settings
from providers.base import normalize_language_for_groq, normalize_language_for_sarvam
from providers.groq_provider import GroqProvider
from providers.sarvam_provider import SarvamProvider


def _create_wav(path: Path, duration_seconds: float = 1.0) -> Path:
    sample_rate = 16000
    frames = int(sample_rate * duration_seconds)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00" * frames)
    return path


def test_language_normalization_helpers() -> None:
    assert normalize_language_for_sarvam(None) == "unknown"
    assert normalize_language_for_sarvam("auto") == "unknown"
    assert normalize_language_for_sarvam("te") == "te-IN"
    assert normalize_language_for_sarvam("ml") == "ml-IN"
    assert normalize_language_for_sarvam("hi") == "hi-IN"
    assert normalize_language_for_sarvam("or") == "od-IN"
    assert normalize_language_for_sarvam("ta-IN") == "ta-IN"

    assert normalize_language_for_groq(None) is None
    assert normalize_language_for_groq("auto") is None
    assert normalize_language_for_groq("te") == "te"
    assert normalize_language_for_groq("te-IN") == "te"
    assert normalize_language_for_groq("ml-IN") == "ml"
    assert normalize_language_for_groq("hi-IN") == "hi"


def test_missing_api_keys_return_structured_failure(tmp_path: Path) -> None:
    wav_path = _create_wav(tmp_path / "clip.wav")

    sarvam = SarvamProvider(api_key=None)
    groq = GroqProvider(api_key="")

    s_res = sarvam.transcribe(wav_path)
    g_res = groq.transcribe(wav_path)

    assert s_res.success is False
    assert s_res.error_type == "MissingCredentials"
    assert "SARVAM_API_KEY" in (s_res.error or "")

    assert g_res.success is False
    assert g_res.error_type == "MissingCredentials"
    assert "GROQ_API_KEY" in (g_res.error or "")


def test_settings_validate_credentials_detects_missing_keys(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("SARVAM_API_KEY=\nGROQ_API_KEY=gsk_test_value\n", encoding="utf-8")

    settings = load_settings(env_path=env_file, results_dir=tmp_path / "results")
    missing = settings.validate_credentials()

    assert "sarvam" in missing
    assert "groq" not in missing
    assert settings.credential_status() == {
        "sarvam_configured": False,
        "groq_configured": True,
    }


def test_sarvam_provider_rejects_audio_exceeding_30s_without_truncating(tmp_path: Path) -> None:
    wav_path = _create_wav(tmp_path / "too_long.wav", duration_seconds=31.0)
    mock_client = MagicMock()
    provider = SarvamProvider(
        api_key="sarvam_secret_key",
        client_factory=lambda **_: mock_client,
    )

    result = provider.transcribe(wav_path)

    assert result.success is False
    assert result.error_type == "AudioConstraintExceeded"
    assert "30.00s" in (result.error or "")
    mock_client.speech_to_text.transcribe.assert_not_called()


def test_sarvam_provider_success_and_baseline_omits_keyterms(tmp_path: Path) -> None:
    wav_path = _create_wav(tmp_path / "hi.wav", duration_seconds=1.0)
    fake_response = SimpleNamespace(
        transcript="नमस्ते दुनिया",
        language_code="hi-IN",
        language_probability=0.97,
        request_id="req_123",
        segments=[SimpleNamespace(text="नमस्ते दुनिया", start=0.0, end=1.0)],
    )
    mock_client = MagicMock()
    mock_client.speech_to_text.transcribe.return_value = fake_response

    provider = SarvamProvider(
        api_key="sarvam_secret_key",
        client_factory=lambda **_: mock_client,
    )
    result = provider.transcribe(wav_path, language="hi")

    assert result.success is True
    assert result.provider == "sarvam"
    assert result.model == "saaras:v4"
    assert result.transcript == "नमस्ते दुनिया"
    assert result.language == "hi-IN"
    assert result.segments == [{"text": "नमस्ते दुनिया", "start": 0.0, "end": 1.0}]
    assert result.metadata["request_id"] == "req_123"

    call_kwargs = mock_client.speech_to_text.transcribe.call_args.kwargs
    assert call_kwargs["model"] == "saaras:v4"
    assert call_kwargs["mode"] == "transcribe"
    assert call_kwargs["language_code"] == "hi-IN"
    assert "keyterms" not in call_kwargs


def test_groq_provider_success_and_no_prompt_or_translation(tmp_path: Path) -> None:
    wav_path = _create_wav(tmp_path / "te.wav", duration_seconds=1.0)
    fake_response = SimpleNamespace(
        text="నమస్కారం",
        language="te",
        duration=1.0,
        segments=[{"id": 0, "start": 0.0, "end": 1.0, "text": "నమస్కారం"}],
        model_dump=lambda: {
            "text": "నమస్కారం",
            "language": "te",
            "duration": 1.0,
            "segments": [{"id": 0, "start": 0.0, "end": 1.0, "text": "నమస్కారం"}],
        },
    )
    mock_client = MagicMock()
    mock_client.audio.transcriptions.create.return_value = fake_response

    provider = GroqProvider(
        api_key="groq_secret_key",
        client_factory=lambda **_: mock_client,
    )
    result = provider.transcribe(wav_path, language="te", keyterms=["IgnoredTerm"])

    assert result.success is True
    assert result.provider == "groq"
    assert result.model == "whisper-large-v3-turbo"
    assert result.transcript == "నమస్కారం"
    assert result.language == "te"
    assert result.metadata["duration"] == 1.0
    assert result.metadata["keyterms_ignored"] is True

    call_kwargs = mock_client.audio.transcriptions.create.call_args.kwargs
    assert call_kwargs["model"] == "whisper-large-v3-turbo"
    assert call_kwargs["response_format"] == "verbose_json"
    assert call_kwargs["temperature"] == 0.0
    assert call_kwargs["language"] == "te"
    assert "prompt" not in call_kwargs


def test_provider_failure_isolation_runs_second_provider_and_saves_reports(tmp_path: Path) -> None:
    wav_path = _create_wav(tmp_path / "codemix.wav", duration_seconds=1.0)
    ref_path = tmp_path / "codemix.txt"
    ref_path.write_text("నమస్కారం world", encoding="utf-8")

    failing_sarvam_client = MagicMock()
    failing_sarvam_client.speech_to_text.transcribe.side_effect = sarvamai.TooManyRequestsError(
        body={"message": "rate limit"}
    )

    working_groq_client = MagicMock()
    working_groq_client.audio.transcriptions.create.return_value = SimpleNamespace(
        text="నమస్కారం world",
        language="te",
        duration=1.0,
        segments=[],
    )

    sarvam = SarvamProvider(
        api_key="sarvam_secret_12345",
        client_factory=lambda **_: failing_sarvam_client,
    )
    groq = GroqProvider(
        api_key="groq_secret_67890",
        client_factory=lambda **_: working_groq_client,
    )

    settings = Settings(
        sarvam_api_key="sarvam_secret_12345",
        groq_api_key="groq_secret_67890",
        results_dir=tmp_path / "results",
    )

    run_result = run_benchmark(
        wav_path,
        language="te",
        reference_path=ref_path,
        settings=settings,
        providers=[sarvam, groq],
    )

    assert run_result.providers["sarvam"].result.success is False
    assert run_result.providers["sarvam"].result.error_type == "RateLimitError"
    assert run_result.providers["sarvam"].metrics.wer is None

    assert run_result.providers["groq"].result.success is True
    assert run_result.providers["groq"].metrics.wer == 0.0
    assert run_result.providers["groq"].metrics.cer == 0.0

    assert run_result.json_report_path is not None
    assert run_result.markdown_report_path is not None

    json_text = Path(run_result.json_report_path).read_text(encoding="utf-8")
    md_text = Path(run_result.markdown_report_path).read_text(encoding="utf-8")
    terminal_text = format_terminal_report(run_result)

    # Ensure no secrets leak into saved JSON, Markdown, or terminal report.
    for output in (json_text, md_text, terminal_text):
        assert "sarvam_secret_12345" not in output
        assert "groq_secret_67890" not in output

    parsed = json.loads(json_text)
    assert parsed["audio_sha256"] == run_result.audio_metadata.sha256
    assert parsed["providers"]["sarvam"]["success"] is False
    assert parsed["providers"]["groq"]["success"] is True
    assert "## 5. Manual Evaluation" in md_text
    assert "N/A" in terminal_text


def test_groq_timeout_error_handling(tmp_path: Path) -> None:
    wav_path = _create_wav(tmp_path / "timeout.wav")
    mock_client = MagicMock()
    request = httpx.Request("POST", "https://api.groq.com/openai/v1/audio/transcriptions")
    mock_client.audio.transcriptions.create.side_effect = groq_sdk.APITimeoutError(
        request=request
    )

    provider = GroqProvider(
        api_key="groq_secret",
        client_factory=lambda **_: mock_client,
    )
    result = provider.transcribe(wav_path)

    assert result.success is False
    assert result.error_type == "TimeoutError"
