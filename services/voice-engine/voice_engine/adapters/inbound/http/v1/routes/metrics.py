"""Operational Prometheus metrics HTTP endpoint."""

from fastapi import APIRouter, Depends, Request, Response, status

from voice_engine.adapters.inbound.http.security import require_api_key
from voice_engine.adapters.inbound.http.v1.schemas.common import ErrorResponse
from voice_engine.infrastructure.monitoring.metrics import InMemoryMetricsCollector

metrics_router = APIRouter(tags=["Observability"])


@metrics_router.get(
    "/metrics",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_api_key)],
    responses={
        401: {"model": ErrorResponse, "description": "Missing or invalid API key."},
    },
    summary="Prometheus operational metrics",
    description="Returns low-cardinality in-memory service metrics in Prometheus text format.",
)
async def get_metrics(request: Request) -> Response:
    """Expose low-cardinality operational metrics without PII or transcript content."""
    collector: InMemoryMetricsCollector | None = getattr(request.app.state, "metrics", None)
    if collector is None:
        collector = InMemoryMetricsCollector()
        request.app.state.metrics = collector

    return Response(
        content=collector.render_prometheus(),
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )
