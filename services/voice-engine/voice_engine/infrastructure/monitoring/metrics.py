"""In-memory low-cardinality operational metrics collector."""

from __future__ import annotations

from collections import Counter
from threading import Lock


class InMemoryMetricsCollector:
    """Thread-safe low-cardinality metrics store with Prometheus text rendering.

    Note: Counters and latency/size aggregates live strictly in process memory and
    reset whenever the service worker restarts.
    """

    MAX_SERIES = 1000

    def __init__(self, *, max_series: int = MAX_SERIES) -> None:
        self._lock = Lock()
        self._max_series = max(1, max_series)
        self._http_requests_total: Counter[tuple[str, str, str]] = Counter()
        self._transcriptions_total: Counter[tuple[str, str, str, str]] = Counter()
        self._transcription_latency_sum_ms: float = 0.0
        self._transcription_latency_count: int = 0
        self._audio_size_sum_bytes: int = 0
        self._audio_size_count: int = 0

    def record_http_request(self, *, method: str, path: str, status_code: int) -> None:
        """Increment total HTTP request count for bounded route labels."""
        status_group = f"{status_code // 100}xx"
        key = (method.upper(), path, status_group)
        with self._lock:
            if key not in self._http_requests_total and (
                len(self._http_requests_total) >= self._max_series
            ):
                key = ("OTHER", "/other", status_group)
            self._http_requests_total[key] += 1

    def record_transcription(
        self,
        *,
        provider: str,
        outcome: str,
        error_category: str,
        latency_ms: float,
        audio_size_bytes: int | None = None,
    ) -> None:
        """Record transcription outcome, error category, latency, and size."""
        key = (provider, outcome, error_category, "sync")
        with self._lock:
            if key not in self._transcriptions_total and (
                len(self._transcriptions_total) >= self._max_series
            ):
                key = (provider, outcome, "OTHER", "sync")
            self._transcriptions_total[key] += 1
            self._transcription_latency_sum_ms += max(0.0, latency_ms)
            self._transcription_latency_count += 1
            if audio_size_bytes is not None and audio_size_bytes >= 0:
                self._audio_size_sum_bytes += audio_size_bytes
                self._audio_size_count += 1

    def snapshot(self) -> dict[str, object]:
        """Return a structured snapshot of current metric totals."""
        with self._lock:
            avg_latency_ms = (
                round(self._transcription_latency_sum_ms / self._transcription_latency_count, 2)
                if self._transcription_latency_count > 0
                else 0.0
            )
            return {
                "http_requests_total": dict(self._http_requests_total),
                "transcriptions_total": dict(self._transcriptions_total),
                "transcription_latency_sum_ms": round(self._transcription_latency_sum_ms, 2),
                "transcription_latency_count": self._transcription_latency_count,
                "transcription_latency_avg_ms": avg_latency_ms,
                "audio_size_sum_bytes": self._audio_size_sum_bytes,
                "audio_size_count": self._audio_size_count,
            }

    def render_prometheus(self) -> str:
        """Render collected metrics in Prometheus text exposition format (0.0.4)."""
        with self._lock:
            http_counts = dict(self._http_requests_total)
            tx_counts = dict(self._transcriptions_total)
            latency_sum = self._transcription_latency_sum_ms
            latency_count = self._transcription_latency_count
            size_sum = self._audio_size_sum_bytes
            size_count = self._audio_size_count

        lines: list[str] = [
            "# HELP scalar_http_requests_total Total HTTP requests by route and status class.",
            "# TYPE scalar_http_requests_total counter",
        ]
        for (method, path, status_class), count in sorted(http_counts.items()):
            lines.append(
                "scalar_http_requests_total{"
                f'method="{method}",path="{path}",status_class="{status_class}"'
                f"}} {count}"
            )

        lines.extend(
            [
                "# HELP scalar_transcriptions_total Total transcriptions by provider and outcome.",
                "# TYPE scalar_transcriptions_total counter",
            ]
        )
        for (provider, outcome, error_category, mode), count in sorted(tx_counts.items()):
            lines.append(
                "scalar_transcriptions_total{"
                f'provider="{provider}",outcome="{outcome}",'
                f'error_category="{error_category}",mode="{mode}"'
                f"}} {count}"
            )

        lines.extend(
            [
                "# HELP scalar_transcription_latency_ms_sum Sum of request latencies in ms.",
                "# TYPE scalar_transcription_latency_ms_sum counter",
                f"scalar_transcription_latency_ms_sum {latency_sum:.2f}",
                "# HELP scalar_transcription_latency_ms_count Count of recorded latencies.",
                "# TYPE scalar_transcription_latency_ms_count counter",
                f"scalar_transcription_latency_ms_count {latency_count}",
                "# HELP scalar_transcription_audio_bytes_sum Sum of uploaded audio sizes in bytes.",
                "# TYPE scalar_transcription_audio_bytes_sum counter",
                f"scalar_transcription_audio_bytes_sum {size_sum}",
                "# HELP scalar_transcription_audio_bytes_count Count of uploaded audio sizes.",
                "# TYPE scalar_transcription_audio_bytes_count counter",
                f"scalar_transcription_audio_bytes_count {size_count}",
            ]
        )
        return "\n".join(lines) + "\n"
