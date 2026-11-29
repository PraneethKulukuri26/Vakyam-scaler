"""Single-instance, bounded in-memory rate limiter for inbound HTTP routes."""

import math
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from fastapi import Request, Response

from voice_engine.adapters.inbound.http.security import derive_client_identity
from voice_engine.core.dependencies import SettingsDep
from voice_engine.core.errors import RateLimitExceededError


@dataclass(frozen=True)
class RateLimitDecision:
    """Result of evaluating a client request against rate-limit policy."""

    allowed: bool
    limit: int
    remaining: int
    retry_after_seconds: int


class RateLimiter(Protocol):
    """Abstraction allowing future replacement (e.g., distributed Redis limiter)."""

    def check(self, client_key: str) -> RateLimitDecision:
        """Evaluate and record one request for `client_key`."""
        ...


class InMemoryRateLimiter:
    """Per-process, bounded fixed-window rate limiter using an LRU OrderedDict.

    Note: Limits apply per worker process only and are not shared across replicas.
    """

    def __init__(
        self,
        *,
        max_requests: int,
        window_seconds: int,
        max_tracked_clients: int = 10000,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self._max_requests = max_requests
        self._window_seconds = window_seconds
        self._max_tracked_clients = max_tracked_clients
        self._clock = clock or time.monotonic
        self._lock = threading.Lock()
        self._buckets: OrderedDict[str, tuple[int, float]] = OrderedDict()

    @property
    def tracked_client_count(self) -> int:
        """Return number of currently tracked client entries."""
        with self._lock:
            return len(self._buckets)

    def _evict_expired(self, now: float) -> None:
        expired_keys = [key for key, (_, expires_at) in self._buckets.items() if expires_at <= now]
        for key in expired_keys:
            self._buckets.pop(key, None)

    def check(self, client_key: str) -> RateLimitDecision:
        """Check whether `client_key` is within quota and update bounded bucket state."""
        now = self._clock()
        with self._lock:
            entry = self._buckets.get(client_key)
            if entry is not None:
                count, expires_at = entry
                if expires_at <= now:
                    self._buckets.pop(client_key, None)
                    entry = None

            if entry is None:
                if len(self._buckets) >= self._max_tracked_clients:
                    self._evict_expired(now)
                while len(self._buckets) >= self._max_tracked_clients:
                    self._buckets.popitem(last=False)

                expires_at = now + self._window_seconds
                self._buckets[client_key] = (1, expires_at)
                return RateLimitDecision(
                    allowed=True,
                    limit=self._max_requests,
                    remaining=max(0, self._max_requests - 1),
                    retry_after_seconds=0,
                )

            count, expires_at = entry
            self._buckets.move_to_end(client_key)
            if count >= self._max_requests:
                retry_after = max(1, math.ceil(expires_at - now))
                return RateLimitDecision(
                    allowed=False,
                    limit=self._max_requests,
                    remaining=0,
                    retry_after_seconds=retry_after,
                )

            new_count = count + 1
            self._buckets[client_key] = (new_count, expires_at)
            return RateLimitDecision(
                allowed=True,
                limit=self._max_requests,
                remaining=max(0, self._max_requests - new_count),
                retry_after_seconds=0,
            )


async def enforce_rate_limit(
    request: Request,
    response: Response,
    settings: SettingsDep,
) -> None:
    """FastAPI dependency enforcing per-process rate limits when RATE_LIMIT_ENABLED=true."""
    if not settings.rate_limit_enabled:
        return

    limiter: RateLimiter | None = getattr(request.app.state, "rate_limiter", None)
    if limiter is None:
        return

    decision = limiter.check(derive_client_identity(request, settings=settings))
    response.headers["X-RateLimit-Limit"] = str(decision.limit)
    response.headers["X-RateLimit-Remaining"] = str(decision.remaining)

    if not decision.allowed:
        raise RateLimitExceededError(retry_after_seconds=decision.retry_after_seconds)
