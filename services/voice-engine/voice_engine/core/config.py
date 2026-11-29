"""Environment-driven application configuration using Pydantic Settings."""

import ipaddress
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

SUPPORTED_AUDIO_FORMATS: frozenset[str] = frozenset({"wav", "mp3", "m4a", "flac"})
SUPPORTED_STT_PROVIDERS: frozenset[str] = frozenset({"sarvam"})
SUPPORTED_LLM_PROVIDERS: frozenset[str] = frozenset({"gemini"})


class Settings(BaseSettings):
    """Application settings loaded from environment variables and optional .env files."""

    model_config = SettingsConfigDict(
        # Single project-wide env file at the repo root (services/voice-engine/../../.env).
        # In Docker, compose injects the same file via env_file, so this is only for local runs.
        env_file=str(Path(__file__).resolve().parents[3] / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Scalar Voice Engine"
    app_env: Literal["development", "staging", "production", "test"] = "development"
    app_version: str = "0.1.0"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    api_v1_prefix: str = "/api/v1"

    # Audio input & validation limits (Phase 2)
    audio_max_file_size_mb: float = Field(default=25.0, gt=0)
    audio_max_duration_seconds: float = Field(default=300.0, gt=0)
    audio_temp_directory: Path = Path("/tmp/scalar-audio")
    audio_temp_retention_seconds: int = Field(default=3600, ge=60)
    audio_allowed_formats: list[str] | str = Field(
        default_factory=lambda: ["wav", "mp3", "m4a", "flac"]
    )

    # STT provider configuration (Phase 3)
    stt_provider: str = "sarvam"
    sarvam_api_key: SecretStr | None = None
    sarvam_model: str = "saaras:v4"
    sarvam_base_url: str = "https://api.sarvam.ai"
    stt_request_timeout_seconds: float = Field(default=60.0, gt=0)
    # Recordings longer than the provider limit are split at pauses and transcribed in pieces.
    long_audio_chunking_enabled: bool = True
    stt_chunk_concurrency: int = Field(default=3, ge=1, le=8)

    # Phase 6: Security, request limits, rate limiting, and CORS
    auth_enabled: bool = False
    allow_unauthenticated_production: bool = False
    voice_engine_api_keys: list[SecretStr] | str = Field(default_factory=list)
    auth_require_for_health: bool = False
    trusted_proxy_cidrs: list[str] | str = Field(default_factory=list)

    # SQLite persistence & user authentication sessions
    sqlite_db_path: Path = Path("/tmp/scalar-data/vakyam.db")
    auth_session_ttl_hours: int = Field(default=168, ge=1)

    # Durable workspace recording storage (Phase 2)
    recording_storage_backend: Literal["local"] = "local"
    recording_storage_directory: Path = Path("/tmp/scalar-data/recordings")

    # Phase 3 Intelligence & Processing Engine settings
    llm_provider: str = "gemini"
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.1-flash-lite"
    llm_request_timeout_seconds: float = Field(default=15.0, gt=0)
    llm_max_retries: int = Field(default=2, ge=0, le=5)
    llm_retry_base_delay_seconds: float = Field(default=0.5, ge=0.0, le=30.0)
    processing_request_timeout_seconds: float = Field(default=50.0, gt=0)
    processing_clarification_ttl_seconds: int = Field(default=7 * 24 * 60 * 60, ge=60)
    processing_max_clarification_rounds: int = Field(default=5, ge=1)
    processing_default_list_title: str = Field(default="Voice List", min_length=1, max_length=120)

    upload_timeout_seconds: float = Field(default=30.0, gt=0)
    request_max_body_size_mb: float = Field(default=26.0, gt=0)
    http_request_timeout_seconds: float = Field(default=75.0, gt=0)

    rate_limit_enabled: bool = True
    rate_limit_requests: int = Field(default=60, ge=1)
    rate_limit_window_seconds: int = Field(default=60, ge=1)
    rate_limit_max_tracked_clients: int = Field(default=10000, ge=1)

    cors_allowed_origins: list[str] | str = Field(default_factory=list)
    cors_allow_credentials: bool = False
    cors_allowed_methods: list[str] | str = Field(
        default_factory=lambda: ["GET", "POST", "PUT", "DELETE", "OPTIONS"]
    )
    cors_allowed_headers: list[str] | str = Field(
        default_factory=lambda: ["Authorization", "Content-Type", "X-API-Key", "X-Request-ID"]
    )

    @field_validator("log_level", mode="before")
    @classmethod
    def _normalize_log_level(cls, value: str) -> str:
        if isinstance(value, str):
            return value.strip().upper()
        return value

    @field_validator("app_env", mode="before")
    @classmethod
    def _normalize_app_env(cls, value: str) -> str:
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("api_v1_prefix")
    @classmethod
    def _validate_api_prefix(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned.startswith("/"):
            raise ValueError("API_V1_PREFIX must start with '/'")
        return cleaned.rstrip("/") or "/api/v1"

    @field_validator("audio_temp_directory", "recording_storage_directory")
    @classmethod
    def _validate_temp_directory(cls, value: Path) -> Path:
        if not str(value).strip():
            raise ValueError("Storage directory setting must not be empty")
        return value

    @field_validator("audio_allowed_formats", mode="before")
    @classmethod
    def _parse_allowed_formats(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            items = [item.strip().lower().lstrip(".") for item in value.split(",") if item.strip()]
        elif isinstance(value, list):
            items = [str(item).strip().lower().lstrip(".") for item in value if str(item).strip()]
        else:
            raise ValueError("AUDIO_ALLOWED_FORMATS must be a comma-separated string or list")

        if not items:
            raise ValueError("AUDIO_ALLOWED_FORMATS must contain at least one format")

        unknown = [item for item in items if item not in SUPPORTED_AUDIO_FORMATS]
        if unknown:
            raise ValueError(
                f"Unsupported format(s) in AUDIO_ALLOWED_FORMATS: {', '.join(unknown)}. "
                f"Supported formats: {', '.join(sorted(SUPPORTED_AUDIO_FORMATS))}"
            )
        return list(dict.fromkeys(items))

    @field_validator("voice_engine_api_keys", mode="before")
    @classmethod
    def _parse_api_keys(cls, value: str | list[str] | list[SecretStr]) -> list[SecretStr]:
        if isinstance(value, str):
            raw_items = [item.strip() for item in value.split(",") if item.strip()]
            return [SecretStr(item) for item in raw_items]
        if isinstance(value, list):
            parsed: list[SecretStr] = []
            for item in value:
                if isinstance(item, SecretStr):
                    if item.get_secret_value().strip():
                        parsed.append(item)
                elif isinstance(item, str) and item.strip():
                    parsed.append(SecretStr(item.strip()))
            return parsed
        raise ValueError("VOICE_ENGINE_API_KEYS must be a comma-separated string or list")

    @field_validator(
        "cors_allowed_origins",
        "cors_allowed_methods",
        "cors_allowed_headers",
        "trusted_proxy_cidrs",
        mode="before",
    )
    @classmethod
    def _parse_csv_list(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        raise ValueError("Expected comma-separated string or list of strings")

    @field_validator("trusted_proxy_cidrs")
    @classmethod
    def _validate_trusted_proxy_cidrs(cls, value: list[str]) -> list[str]:
        for item in value:
            try:
                ipaddress.ip_network(item, strict=False)
            except ValueError as exc:
                raise ValueError(
                    f"Invalid IP or CIDR entry in TRUSTED_PROXY_CIDRS: '{item}'"
                ) from exc
        return value

    @field_validator("stt_provider")
    @classmethod
    def _validate_stt_provider(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if cleaned not in SUPPORTED_STT_PROVIDERS:
            raise ValueError(
                f"Unsupported STT_PROVIDER '{value}'. "
                f"Supported providers: {', '.join(sorted(SUPPORTED_STT_PROVIDERS))}"
            )
        return cleaned

    @field_validator("llm_provider")
    @classmethod
    def _validate_llm_provider(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if cleaned not in SUPPORTED_LLM_PROVIDERS:
            raise ValueError(
                f"Unsupported LLM_PROVIDER '{value}'. "
                f"Supported providers: {', '.join(sorted(SUPPORTED_LLM_PROVIDERS))}"
            )
        return cleaned

    @field_validator("sarvam_api_key", "gemini_api_key", mode="before")
    @classmethod
    def _blank_key_to_none(cls, value: str | SecretStr | None) -> str | SecretStr | None:
        if isinstance(value, str):
            cleaned = value.strip()
            # Empty or an unedited .env.example placeholder means "key not set".
            if not cleaned or cleaned.lower().startswith(("your-", "<", "changeme")):
                return None
        return value

    @field_validator("sarvam_model", "sarvam_base_url", "gemini_model")
    @classmethod
    def _non_empty_string(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Provider model and base URL must not be empty")
        return cleaned

    @model_validator(mode="after")
    def _validate_security_and_limits(self) -> "Settings":
        if (
            self.app_env == "production"
            and not self.auth_enabled
            and not self.allow_unauthenticated_production
        ):
            raise ValueError(
                "Production mode requires AUTH_ENABLED=true with VOICE_ENGINE_API_KEYS configured "
                "(or explicit ALLOW_UNAUTHENTICATED_PRODUCTION=true for isolated trusted networks)"
            )
        if self.auth_enabled and not self.voice_engine_api_keys:
            raise ValueError(
                "VOICE_ENGINE_API_KEYS must contain at least one key when AUTH_ENABLED=true"
            )
        if self.cors_allow_credentials and "*" in self.cors_allowed_origins:
            raise ValueError(
                "Wildcard '*' in CORS_ALLOWED_ORIGINS is prohibited when "
                "CORS_ALLOW_CREDENTIALS=true"
            )
        if self.request_max_body_size_mb < self.audio_max_file_size_mb:
            raise ValueError("REQUEST_MAX_BODY_SIZE_MB must be >= AUDIO_MAX_FILE_SIZE_MB")
        if self.llm_request_timeout_seconds >= self.processing_request_timeout_seconds:
            raise ValueError(
                "LLM_REQUEST_TIMEOUT_SECONDS must be strictly less than "
                "PROCESSING_REQUEST_TIMEOUT_SECONDS"
            )
        cleaned_default_title = self.processing_default_list_title.strip()
        if not cleaned_default_title:
            raise ValueError("PROCESSING_DEFAULT_LIST_TITLE must not be empty")
        self.processing_default_list_title = cleaned_default_title
        return self

    @property
    def effective_processing_timeout_seconds(self) -> float:
        """Processing orchestration timeout bounded cleanly inside HTTP request timeout."""
        return min(self.processing_request_timeout_seconds, self.http_request_timeout_seconds)

    @property
    def effective_llm_timeout_seconds(self) -> float:
        """LLM provider timeout strictly below effective processing timeout."""
        proc_timeout = self.effective_processing_timeout_seconds
        if self.llm_request_timeout_seconds < proc_timeout:
            return self.llm_request_timeout_seconds
        return max(proc_timeout * 0.8, 0.001)

    @property
    def trusted_proxy_networks(
        self,
    ) -> tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]:
        """Parsed CIDR networks authorized to supply forwarding headers."""
        return tuple(ipaddress.ip_network(item, strict=False) for item in self.trusted_proxy_cidrs)

    @property
    def audio_max_file_size_bytes(self) -> int:
        """Maximum permitted audio upload size in bytes."""
        return int(self.audio_max_file_size_mb * 1024 * 1024)

    @property
    def audio_max_duration_ms(self) -> int:
        """Maximum permitted audio duration in milliseconds."""
        return int(self.audio_max_duration_seconds * 1000)

    @property
    def request_max_body_size_bytes(self) -> int:
        """Maximum permitted HTTP request body size in bytes."""
        return int(self.request_max_body_size_mb * 1024 * 1024)


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
