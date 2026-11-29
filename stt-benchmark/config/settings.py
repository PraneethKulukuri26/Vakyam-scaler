"""Configuration and environment loading for the STT benchmarking tool."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    """Application settings loaded from environment variables."""

    sarvam_api_key: Optional[str]
    groq_api_key: Optional[str]
    sarvam_model: str = "saaras:v4"
    sarvam_mode: str = "transcribe"
    groq_model: str = "whisper-large-v3-turbo"
    groq_temperature: float = 0.0
    request_timeout_seconds: float = 60.0
    sarvam_max_duration_seconds: float = 30.0
    sarvam_max_file_size_bytes: int = 25 * 1024 * 1024
    groq_max_file_size_bytes: int = 25 * 1024 * 1024
    results_dir: Path = PROJECT_ROOT / "results"

    def validate_credentials(self) -> Dict[str, str]:
        """Return helpful error messages for any missing provider credentials."""
        missing: Dict[str, str] = {}
        if not self.sarvam_api_key:
            missing["sarvam"] = (
                "Missing SARVAM_API_KEY. Set SARVAM_API_KEY in your .env file "
                "or environment variables to benchmark Sarvam Saaras v4."
            )
        if not self.groq_api_key:
            missing["groq"] = (
                "Missing GROQ_API_KEY. Set GROQ_API_KEY in your .env file "
                "or environment variables to benchmark Groq Whisper Large v3 Turbo."
            )
        return missing

    def credential_status(self) -> Dict[str, bool]:
        """Return boolean presence of provider credentials without exposing keys."""
        return {
            "sarvam_configured": bool(self.sarvam_api_key),
            "groq_configured": bool(self.groq_api_key),
        }


def load_settings(
    env_path: Optional[Path] = None,
    results_dir: Optional[Path] = None,
) -> Settings:
    """Load settings from .env file(s) and process environment variables."""
    if env_path is not None:
        if env_path.exists():
            load_dotenv(dotenv_path=env_path, override=False)
    else:
        for candidate in (PROJECT_ROOT / ".env", PROJECT_ROOT.parent / ".env"):
            if candidate.exists():
                load_dotenv(dotenv_path=candidate, override=False)
        load_dotenv(override=False)

    sarvam_key = (os.getenv("SARVAM_API_KEY") or "").strip() or None
    groq_key = (os.getenv("GROQ_API_KEY") or "").strip() or None

    return Settings(
        sarvam_api_key=sarvam_key,
        groq_api_key=groq_key,
        results_dir=results_dir if results_dir is not None else PROJECT_ROOT / "results",
    )
