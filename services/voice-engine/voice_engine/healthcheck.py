"""Container healthcheck script supporting optional authenticated health probes safely."""

from __future__ import annotations

import os
import sys
import urllib.error
import urllib.request


def run_healthcheck(url: str = "http://127.0.0.1:8000/health", timeout: float = 3.0) -> int:
    """Probe the local health endpoint using env-supplied key only if health auth is enabled."""
    request = urllib.request.Request(url)
    auth_enabled = os.environ.get("AUTH_ENABLED", "").strip().lower() == "true"
    auth_health = os.environ.get("AUTH_REQUIRE_FOR_HEALTH", "").strip().lower() == "true"

    if auth_enabled and auth_health:
        raw_keys = os.environ.get("VOICE_ENGINE_API_KEYS", "")
        keys = [item.strip() for item in raw_keys.split(",") if item.strip()]
        if keys:
            request.add_header("X-API-Key", keys[0])

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return 0 if 200 <= response.status < 300 else 1
    except (OSError, urllib.error.URLError):
        return 1


if __name__ == "__main__":
    sys.exit(run_healthcheck())
