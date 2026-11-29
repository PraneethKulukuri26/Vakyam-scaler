"""Unit tests for Phase 6 security, rate limiting, stale temp cleanup, and metrics."""

import ipaddress
import os
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from pydantic import SecretStr
from starlette.requests import Request
from voice_engine import healthcheck
from voice_engine.adapters.inbound.http.rate_limiter import InMemoryRateLimiter
from voice_engine.adapters.inbound.http.security import (
    derive_client_identity,
    extract_api_key,
    resolve_client_ip,
    verify_constant_time_api_key,
)
from voice_engine.core.config import Settings
from voice_engine.infrastructure.audio.temporary_storage import LocalTemporaryAudioStorage
from voice_engine.infrastructure.monitoring.metrics import InMemoryMetricsCollector


def _make_request(
    headers: list[tuple[bytes, bytes]] | None = None,
    client_host: str = "127.0.0.1",
) -> Request:
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/v1/transcriptions",
        "headers": headers or [],
        "client": (client_host, 50000),
        "scheme": "http",
        "server": ("testserver", 80),
    }
    return Request(scope)


def test_extract_api_key_supports_x_api_key_and_bearer() -> None:
    req_x = _make_request(headers=[(b"x-api-key", b"  sk_test_123  ")])
    assert extract_api_key(req_x) == "sk_test_123"

    req_bearer = _make_request(headers=[(b"authorization", b"bearer token_abc")])
    assert extract_api_key(req_bearer) == "token_abc"

    req_empty = _make_request(headers=[(b"authorization", b"Bearer   ")])
    assert extract_api_key(req_empty) is None

    req_basic = _make_request(headers=[(b"authorization", b"Basic dXNlcjpwYXNz")])
    assert extract_api_key(req_basic) is None


def test_verify_constant_time_api_key() -> None:
    configured = [SecretStr("alpha-key-001"), SecretStr("beta-key-002")]
    assert verify_constant_time_api_key("alpha-key-001", configured) is True
    assert verify_constant_time_api_key("beta-key-002", configured) is True
    assert verify_constant_time_api_key("wrong-key", configured) is False
    assert verify_constant_time_api_key("", configured) is False
    assert verify_constant_time_api_key(None, configured) is False
    assert verify_constant_time_api_key("alpha-key-001", []) is False


def test_derive_client_identity_never_returns_raw_key_and_prevents_unauth_evasion(
    tmp_path: Path,
) -> None:
    secret = "super-secret-client-api-key"
    req_key = _make_request(
        headers=[(b"x-api-key", secret.encode("utf-8"))],
        client_host="10.20.30.40",
    )
    authed_settings = Settings(
        _env_file=None,
        audio_temp_directory=tmp_path,
        auth_enabled=True,
        voice_engine_api_keys=secret,
    )
    identity = derive_client_identity(req_key, settings=authed_settings)
    assert identity.startswith("key:")
    assert secret not in identity

    # When AUTH_ENABLED=false, unverified X-API-Key cannot rotate rate-limit buckets.
    unauthed_settings = Settings(_env_file=None, audio_temp_directory=tmp_path, auth_enabled=False)
    assert derive_client_identity(req_key, settings=unauthed_settings) == "ip:10.20.30.40"

    req_ip = _make_request(client_host="10.20.30.40")
    assert derive_client_identity(req_ip, settings=unauthed_settings) == "ip:10.20.30.40"


def test_resolve_client_ip_proxy_trust_and_spoofing_protection() -> None:
    trusted = (
        ipaddress.ip_network("10.0.0.0/8"),
        ipaddress.ip_network("172.16.0.0/12"),
    )

    # Direct connection with no forwarding header
    direct = _make_request(client_host="203.0.113.10")
    assert resolve_client_ip(direct, trusted) == "203.0.113.10"

    # Untrusted peer sending spoofed X-Forwarded-For -> ignored
    untrusted_xff = _make_request(
        headers=[(b"x-forwarded-for", b"198.51.100.99")],
        client_host="203.0.113.10",
    )
    assert resolve_client_ip(untrusted_xff, trusted) == "203.0.113.10"

    # No trusted proxy configured -> XFF ignored even from private IP
    assert (
        resolve_client_ip(
            _make_request(headers=[(b"x-forwarded-for", b"198.51.100.99")], client_host="10.0.0.5"),
            (),
        )
        == "10.0.0.5"
    )

    # Trusted proxy with single client IP
    trusted_xff = _make_request(
        headers=[(b"x-forwarded-for", b"198.51.100.42")],
        client_host="10.0.0.5",
    )
    assert resolve_client_ip(trusted_xff, trusted) == "198.51.100.42"

    # Spoofed left-most IP + multiple trusted proxies -> picks right-most untrusted hop
    multi_hop_spoofed = _make_request(
        headers=[(b"x-forwarded-for", b"9.9.9.9, 198.51.100.77, 172.16.1.20")],
        client_host="10.0.0.5",
    )
    assert resolve_client_ip(multi_hop_spoofed, trusted) == "198.51.100.77"

    # X-Real-IP fallback when X-Forwarded-For is absent
    x_real = _make_request(headers=[(b"x-real-ip", b"198.51.100.55")], client_host="10.0.0.5")
    assert resolve_client_ip(x_real, trusted) == "198.51.100.55"


def test_in_memory_rate_limiter_enforces_quota_expiry_and_bounded_lru() -> None:
    now = [100.0]
    limiter = InMemoryRateLimiter(
        max_requests=2,
        window_seconds=10,
        max_tracked_clients=2,
        clock=lambda: now[0],
    )

    d1 = limiter.check("client-a")
    d2 = limiter.check("client-a")
    d3 = limiter.check("client-a")

    assert (d1.allowed, d1.remaining) == (True, 1)
    assert (d2.allowed, d2.remaining) == (True, 0)
    assert d3.allowed is False
    assert d3.retry_after_seconds == 10

    # Advancing time past the window resets quota.
    now[0] = 110.5
    d4 = limiter.check("client-a")
    assert (d4.allowed, d4.remaining) == (True, 1)

    # Bounded LRU client cache evicts oldest when exceeding max_tracked_clients=2.
    limiter.check("client-b")
    limiter.check("client-c")
    assert limiter.tracked_client_count == 2


def test_temporary_storage_check_writable_and_conservative_stale_cleanup(
    tmp_path: Path,
) -> None:
    storage = LocalTemporaryAudioStorage(tmp_path)
    assert storage.check_writable() is True

    blocking_file = tmp_path / "not_a_dir"
    blocking_file.write_text("x", encoding="utf-8")
    broken_storage = LocalTemporaryAudioStorage(blocking_file)
    assert broken_storage.check_writable() is False

    # Create stale matching file, fresh matching file, unrelated stale file, and directory.
    stale_audio = tmp_path / f"aud_{'a' * 32}.wav"
    fresh_audio = tmp_path / f"aud_{'b' * 32}.mp3"
    unrelated_file = tmp_path / "keep_me.wav"
    nested_dir = tmp_path / f"aud_{'c' * 32}"
    stale_audio.write_bytes(b"stale")
    fresh_audio.write_bytes(b"fresh")
    unrelated_file.write_bytes(b"unrelated")
    nested_dir.mkdir()

    old_ts = time.time() - 7200
    os.utime(stale_audio, (old_ts, old_ts))
    os.utime(unrelated_file, (old_ts, old_ts))

    with pytest.raises(ValueError, match="non-negative"):
        storage.cleanup_stale_files(max_age_seconds=-1)

    removed = storage.cleanup_stale_files(max_age_seconds=3600)
    assert removed == 1
    assert not stale_audio.exists()
    assert fresh_audio.exists()
    assert unrelated_file.exists()
    assert nested_dir.exists()


def test_in_memory_metrics_collector_renders_prometheus_text() -> None:
    collector = InMemoryMetricsCollector()
    collector.record_http_request(method="POST", path="/api/v1/transcriptions", status_code=200)
    collector.record_http_request(method="POST", path="/api/v1/transcriptions", status_code=422)
    collector.record_transcription(
        provider="sarvam",
        outcome="success",
        error_category="none",
        latency_ms=123.4,
        audio_size_bytes=2048,
    )

    snap = collector.snapshot()
    assert snap["transcription_latency_count"] == 1
    assert snap["audio_size_sum_bytes"] == 2048

    text = collector.render_prometheus()
    assert (
        'scalar_http_requests_total{method="POST",'
        'path="/api/v1/transcriptions",status_class="2xx"} 1' in text
    )
    assert (
        'scalar_transcriptions_total{provider="sarvam",outcome="success",'
        'error_category="none",mode="sync"} 1' in text
    )
    assert "scalar_transcription_latency_ms_sum 123.40" in text


def test_temporary_storage_cleanup_skips_symlinks_and_handles_os_errors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    temp_dir = tmp_path / "audio_tmp"
    temp_dir.mkdir()
    outside_target = tmp_path / "outside_important.wav"
    outside_target.write_bytes(b"keep-outside")

    symlink_audio = temp_dir / f"aud_{'d' * 32}.wav"
    try:
        symlink_audio.symlink_to(outside_target)
    except OSError:
        symlink_audio = None  # Windows host without symlink privilege if run outside Docker.

    stale_audio = temp_dir / f"aud_{'e' * 32}.wav"
    stale_audio.write_bytes(b"stale")
    old_ts = time.time() - 7200
    os.utime(stale_audio, (old_ts, old_ts))

    storage = LocalTemporaryAudioStorage(temp_dir)
    removed = storage.cleanup_stale_files(max_age_seconds=3600)
    assert removed == 1
    assert outside_target.exists()
    if symlink_audio is not None:
        assert symlink_audio.is_symlink()

    # Simulate OSError during unlink -> returns cleanly without crashing startup.
    stale_err = temp_dir / f"aud_{'f' * 32}.wav"
    stale_err.write_bytes(b"locked")
    os.utime(stale_err, (old_ts, old_ts))

    def _raise_perm(self: Path, missing_ok: bool = False) -> None:
        raise PermissionError("locked")

    monkeypatch.setattr(Path, "unlink", _raise_perm)
    assert storage.cleanup_stale_files(max_age_seconds=3600) == 0


def test_metrics_collector_thread_safety_and_series_cap() -> None:
    collector = InMemoryMetricsCollector(max_series=3)

    def _worker(idx: int) -> None:
        for j in range(50):
            collector.record_http_request(
                method="POST",
                path=f"/r{(idx + j) % 10}",
                status_code=200,
            )
            collector.record_transcription(
                provider="sarvam",
                outcome="success",
                error_category=f"ERR_{(idx + j) % 10}",
                latency_ms=10.0,
                audio_size_bytes=100,
            )

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(_worker, range(4)))

    snap = collector.snapshot()
    assert snap["transcription_latency_count"] == 200
    assert snap["audio_size_sum_bytes"] == 20_000
    assert len(snap["http_requests_total"]) <= 4
    assert len(snap["transcriptions_total"]) <= 4


def test_healthcheck_attaches_env_key_only_when_auth_health_enabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured_headers: list[dict[str, str]] = []

    class _FakeResp:
        status = 200

        def __enter__(self) -> "_FakeResp":
            return self

        def __exit__(self, *_args: object) -> None:
            return None

    def _fake_urlopen(req: urllib.request.Request, timeout: float = 3.0) -> _FakeResp:
        captured_headers.append(dict(req.header_items()))
        return _FakeResp()

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("AUTH_REQUIRE_FOR_HEALTH", "false")
    monkeypatch.setenv("VOICE_ENGINE_API_KEYS", "hc-secret-1,hc-secret-2")
    assert healthcheck.run_healthcheck() == 0
    assert "X-api-key" not in captured_headers[-1]

    monkeypatch.setenv("AUTH_REQUIRE_FOR_HEALTH", "true")
    assert healthcheck.run_healthcheck() == 0
    assert captured_headers[-1].get("X-api-key") == "hc-secret-1"

    monkeypatch.setattr(urllib.request, "urlopen", MagicMock(side_effect=OSError("down")))
    assert healthcheck.run_healthcheck() == 1
