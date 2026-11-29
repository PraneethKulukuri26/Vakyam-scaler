"""Inbound HTTP API-key authentication and proxy-aware client identity helpers."""

import hashlib
import hmac
import ipaddress
from collections.abc import Sequence

from fastapi import Request
from pydantic import SecretStr

from voice_engine.core.config import Settings
from voice_engine.core.dependencies import SettingsDep
from voice_engine.core.errors import UnauthorizedError

ProxyNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network
ParsedIP = ipaddress.IPv4Address | ipaddress.IPv6Address


def extract_api_key(request: Request) -> str | None:
    """Extract bearer token or X-API-Key header without logging or storing secrets."""
    x_api_key = request.headers.get("X-API-Key")
    if x_api_key and x_api_key.strip():
        return x_api_key.strip()

    auth_header = request.headers.get("Authorization")
    if auth_header:
        parts = auth_header.strip().split(None, 1)
        if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1].strip():
            return parts[1].strip()

    return None


def verify_constant_time_api_key(
    candidate: str | None,
    configured_keys: Sequence[SecretStr],
) -> bool:
    """Verify candidate key against all configured keys in constant time."""
    if not candidate or not configured_keys:
        return False

    candidate_digest = hashlib.sha256(candidate.encode("utf-8")).digest()
    matched = False
    # Always iterate all configured keys without early return to avoid timing leaks.
    for secret in configured_keys:
        expected_digest = hashlib.sha256(secret.get_secret_value().encode("utf-8")).digest()
        if hmac.compare_digest(candidate_digest, expected_digest):
            matched = True
    return matched


def _parse_ip(raw_host: str | None) -> ParsedIP | None:
    if not raw_host:
        return None
    cleaned = raw_host.strip()
    if cleaned.startswith("[") and "]" in cleaned:
        cleaned = cleaned[1 : cleaned.index("]")]
    elif cleaned.count(":") == 1 and "." in cleaned:
        # Handle IPv4:port format if passed by a proxy.
        cleaned = cleaned.split(":", 1)[0]
    try:
        return ipaddress.ip_address(cleaned)
    except ValueError:
        return None


def _is_trusted_ip(address: ParsedIP | None, trusted_networks: Sequence[ProxyNetwork]) -> bool:
    if address is None or not trusted_networks:
        return False
    return any(address in network for network in trusted_networks)


def resolve_client_ip(
    request: Request,
    trusted_networks: Sequence[ProxyNetwork] = (),
) -> str:
    """Resolve client IP safely, trusting forwarding headers only from trusted proxies.

    When no trusted proxy CIDR matches the immediate peer connection, forwarding headers
    (``X-Forwarded-For``, ``X-Real-IP``) are ignored to prevent spoofing. When connected
    via trusted proxies, ``X-Forwarded-For`` is scanned right-to-left skipping trusted
    proxy hops so spoofed left-most client values are ignored.
    """
    peer_host = request.client.host if request.client and request.client.host else None
    if not peer_host:
        return "unknown"

    peer_ip = _parse_ip(peer_host)
    if not _is_trusted_ip(peer_ip, trusted_networks):
        return str(peer_ip) if peer_ip is not None else peer_host

    xff_header = request.headers.get("X-Forwarded-For")
    if xff_header:
        hops = [part.strip() for part in xff_header.split(",") if part.strip()]
        for raw_hop in reversed(hops):
            hop_ip = _parse_ip(raw_hop)
            if hop_ip is None:
                # Reject malformed XFF chain safely back to the verified trusted peer.
                break
            if not _is_trusted_ip(hop_ip, trusted_networks):
                return str(hop_ip)

    x_real_ip = _parse_ip(request.headers.get("X-Real-IP"))
    if x_real_ip is not None and not _is_trusted_ip(x_real_ip, trusted_networks):
        return str(x_real_ip)

    return str(peer_ip) if peer_ip is not None else peer_host


def derive_client_identity(
    request: Request,
    *,
    settings: Settings | None = None,
) -> str:
    """Return a safe, bounded client identifier for rate limiting (never raw secrets)."""
    if settings is not None and settings.auth_enabled:
        api_key = extract_api_key(request)
        if api_key:
            return f"key:{hashlib.sha256(api_key.encode('utf-8')).hexdigest()[:16]}"

    trusted_networks = settings.trusted_proxy_networks if settings is not None else ()
    return f"ip:{resolve_client_ip(request, trusted_networks)}"


async def require_api_key(
    request: Request,
    settings: SettingsDep,
) -> None:
    """Enforce API-key authentication on protected routes when AUTH_ENABLED=true."""
    if not settings.auth_enabled:
        return

    candidate = extract_api_key(request)
    if not verify_constant_time_api_key(candidate, settings.voice_engine_api_keys):
        raise UnauthorizedError()


async def require_health_api_key(
    request: Request,
    settings: SettingsDep,
) -> None:
    """Optionally enforce API-key authentication on health/readiness endpoints."""
    if not settings.auth_enabled or not settings.auth_require_for_health:
        return

    candidate = extract_api_key(request)
    if not verify_constant_time_api_key(candidate, settings.voice_engine_api_keys):
        raise UnauthorizedError()
