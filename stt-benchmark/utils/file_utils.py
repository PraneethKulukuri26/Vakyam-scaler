"""File handling, hashing, serialization, and secret sanitization utilities."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

SENSITIVE_KEY_FRAGMENTS = (
    "api_key",
    "apikey",
    "api_subscription_key",
    "authorization",
    "secret",
    "token",
    "password",
)


def calculate_sha256(file_path: str | Path, chunk_size: int = 65536) -> str:
    """Compute the hexadecimal SHA-256 checksum of a file without loading it all in memory."""
    path = Path(file_path)
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def ensure_directory(path: str | Path) -> Path:
    """Create a directory (and parents) if it does not exist and return its Path."""
    target = Path(path)
    target.mkdir(parents=True, exist_ok=True)
    return target


def read_text_file(file_path: str | Path) -> str:
    """Read a UTF-8 text file (handling optional UTF-8 BOM) and return its contents."""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Text file not found: {path}")
    if not path.is_file():
        raise ValueError(f"Path is not a file: {path}")
    return path.read_text(encoding="utf-8-sig")


def sanitize_for_output(value: Any) -> Any:
    """Recursively redact any dictionary keys that look like API keys or secrets."""
    if isinstance(value, dict):
        sanitized: dict[str, Any] = {}
        for key, item in value.items():
            key_lower = str(key).lower()
            if any(fragment in key_lower for fragment in SENSITIVE_KEY_FRAGMENTS):
                sanitized[str(key)] = "[REDACTED]"
            else:
                sanitized[str(key)] = sanitize_for_output(item)
        return sanitized
    if isinstance(value, list):
        return [sanitize_for_output(item) for item in value]
    if isinstance(value, tuple):
        return [sanitize_for_output(item) for item in value]
    return value


def write_json(path: str | Path, data: Any) -> Path:
    """Serialize data to UTF-8 JSON with sensitive fields redacted."""
    target = Path(path)
    ensure_directory(target.parent)
    cleaned = sanitize_for_output(data)
    target.write_text(
        json.dumps(cleaned, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    return target


def write_text(path: str | Path, content: str) -> Path:
    """Write UTF-8 text content to a file, creating parent directories if needed."""
    target = Path(path)
    ensure_directory(target.parent)
    target.write_text(content, encoding="utf-8")
    return target
