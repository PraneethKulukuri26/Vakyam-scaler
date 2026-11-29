"""Unit tests for environment-driven Pydantic Settings configuration."""

from pathlib import Path

import pytest
from pydantic import ValidationError
from voice_engine.core.config import Settings


def test_default_settings_load_without_provider_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in (
        "APP_NAME",
        "APP_ENV",
        "APP_VERSION",
        "LOG_LEVEL",
        "API_V1_PREFIX",
        "AUDIO_MAX_FILE_SIZE_MB",
        "AUDIO_MAX_DURATION_SECONDS",
        "AUDIO_TEMP_DIRECTORY",
        "AUDIO_ALLOWED_FORMATS",
        "STT_PROVIDER",
        "SARVAM_API_KEY",
        "SARVAM_MODEL",
        "STT_REQUEST_TIMEOUT_SECONDS",
    ):
        monkeypatch.delenv(key, raising=False)

    settings = Settings(_env_file=None)
    assert settings.app_name == "Scalar Voice Engine"
    assert settings.app_env == "development"
    assert settings.app_version == "0.1.0"
    assert settings.log_level == "INFO"
    assert settings.api_v1_prefix == "/api/v1"
    assert settings.audio_max_file_size_mb == 25.0
    assert settings.audio_max_file_size_bytes == 25 * 1024 * 1024
    assert settings.audio_max_duration_seconds == 300.0
    assert settings.audio_max_duration_ms == 300_000
    assert settings.audio_temp_directory == Path("/tmp/scalar-audio")
    assert settings.audio_allowed_formats == ["wav", "mp3", "m4a", "flac"]
    assert settings.stt_provider == "sarvam"
    assert settings.sarvam_api_key is None
    assert settings.sarvam_model == "saaras:v4"
    assert settings.stt_request_timeout_seconds == 60.0


def test_settings_ignore_unrelated_env_vars_and_parse_audio_and_stt_env(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "unrelated_key")
    monkeypatch.setenv("APP_ENV", "Staging")
    monkeypatch.setenv("LOG_LEVEL", "debug")
    monkeypatch.setenv("API_V1_PREFIX", "/api/v1/")
    monkeypatch.setenv("AUDIO_MAX_FILE_SIZE_MB", "10")
    monkeypatch.setenv("AUDIO_MAX_DURATION_SECONDS", "120")
    monkeypatch.setenv("AUDIO_ALLOWED_FORMATS", "wav, flac, mp3")
    monkeypatch.setenv("STT_PROVIDER", "Sarvam")
    monkeypatch.setenv("SARVAM_API_KEY", "   ")

    settings = Settings(_env_file=None)
    assert settings.app_env == "staging"
    assert settings.log_level == "DEBUG"
    assert settings.api_v1_prefix == "/api/v1"
    assert settings.audio_max_file_size_bytes == 10 * 1024 * 1024
    assert settings.audio_max_duration_ms == 120_000
    assert settings.audio_allowed_formats == ["wav", "flac", "mp3"]
    assert settings.stt_provider == "sarvam"
    assert settings.sarvam_api_key is None


def test_invalid_api_prefix_audio_limits_and_provider_raise_validation_error() -> None:
    with pytest.raises(ValidationError, match="API_V1_PREFIX"):
        Settings(_env_file=None, api_v1_prefix="api/v1")

    with pytest.raises(ValidationError):
        Settings(_env_file=None, audio_max_file_size_mb=0)

    with pytest.raises(ValidationError):
        Settings(_env_file=None, audio_max_duration_seconds=-5)

    with pytest.raises(ValidationError, match="AUDIO_ALLOWED_FORMATS"):
        Settings(_env_file=None, audio_allowed_formats="wav,ogg")

    with pytest.raises(ValidationError, match="STT_PROVIDER"):
        Settings(_env_file=None, stt_provider="unknown_provider")


def test_phase6_security_and_resource_guard_settings_validation() -> None:
    with pytest.raises(ValidationError, match="VOICE_ENGINE_API_KEYS"):
        Settings(_env_file=None, auth_enabled=True, voice_engine_api_keys="")

    with pytest.raises(ValidationError, match="CORS_ALLOW_CREDENTIALS"):
        Settings(
            _env_file=None,
            cors_allowed_origins="*",
            cors_allow_credentials=True,
        )

    with pytest.raises(ValidationError, match="REQUEST_MAX_BODY_SIZE_MB"):
        Settings(
            _env_file=None,
            audio_max_file_size_mb=25,
            request_max_body_size_mb=10,
        )

    parsed = Settings(
        _env_file=None,
        auth_enabled=True,
        voice_engine_api_keys="k1, k2",
        cors_allowed_origins="https://app.example, https://studio.example",
        rate_limit_enabled=True,
        rate_limit_requests=30,
        rate_limit_window_seconds=60,
        http_request_timeout_seconds=75,
        audio_temp_retention_seconds=1800,
    )
    assert [k.get_secret_value() for k in parsed.voice_engine_api_keys] == ["k1", "k2"]
    assert parsed.cors_allowed_origins == ["https://app.example", "https://studio.example"]
    assert parsed.request_max_body_size_bytes == 26 * 1024 * 1024


def test_production_requires_auth_by_default_and_validates_proxy_and_upload_timeout() -> None:
    with pytest.raises(ValidationError, match="Production mode requires AUTH_ENABLED=true"):
        Settings(_env_file=None, app_env="production")

    with pytest.raises(ValidationError, match="VOICE_ENGINE_API_KEYS"):
        Settings(
            _env_file=None,
            app_env="production",
            auth_enabled=True,
            voice_engine_api_keys="  ,  ",
        )

    prod_authed = Settings(
        _env_file=None,
        app_env="production",
        auth_enabled=True,
        voice_engine_api_keys="prod-secret-key",
        trusted_proxy_cidrs="10.0.0.0/8,127.0.0.1/32",
        upload_timeout_seconds=15.0,
    )
    assert prod_authed.auth_enabled is True
    assert len(prod_authed.trusted_proxy_networks) == 2
    assert prod_authed.upload_timeout_seconds == 15.0

    prod_trusted_net = Settings(
        _env_file=None,
        app_env="production",
        auth_enabled=False,
        allow_unauthenticated_production=True,
    )
    assert prod_trusted_net.allow_unauthenticated_production is True

    with pytest.raises(ValidationError, match="TRUSTED_PROXY_CIDRS"):
        Settings(_env_file=None, trusted_proxy_cidrs="not-a-cidr")

    with pytest.raises(ValidationError):
        Settings(_env_file=None, upload_timeout_seconds=0)
