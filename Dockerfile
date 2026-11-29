# Multi-stage, multi-target Dockerfile for Scalar Voice Engine.
# Pinned Python 3.11 Debian slim digest verified on local Docker runtime.
ARG PYTHON_BASE_IMAGE=python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34

FROM ${PYTHON_BASE_IMAGE} AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app

WORKDIR /app

# FFmpeg decodes any uploaded format to 16 kHz mono PCM before long recordings are split.
RUN apt-get update     && apt-get install -y --no-install-recommends ffmpeg     && rm -rf /var/lib/apt/lists/*

RUN addgroup --system --gid 10001 appuser \
    && adduser --system --uid 10001 --ingroup appuser appuser \
    && mkdir -p /tmp/scalar-audio /tmp/scalar-data \
    && chown -R appuser:appuser /app /tmp/scalar-audio /tmp/scalar-data


FROM base AS builder

COPY services/voice-engine/pyproject.toml services/voice-engine/README.md /build/
COPY services/voice-engine/voice_engine /build/voice_engine

RUN pip wheel --no-cache-dir --wheel-dir /wheels /build


FROM base AS production

COPY --from=builder /wheels /wheels
RUN pip install --no-cache-dir --no-index --find-links=/wheels /wheels/*.whl \
    && rm -rf /wheels \
    && chown -R appuser:appuser /app /tmp/scalar-audio /tmp/scalar-data

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -m voice_engine.healthcheck || exit 1

CMD ["uvicorn", "voice_engine.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--no-server-header", "--timeout-keep-alive", "5", "--timeout-graceful-shutdown", "30"]


FROM base AS development

COPY services/voice-engine/ /app/
RUN pip install --no-cache-dir -e ".[dev]" \
    && chown -R appuser:appuser /app /tmp/scalar-audio /tmp/scalar-data

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -m voice_engine.healthcheck || exit 1

CMD ["uvicorn", "voice_engine.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-server-header", "--timeout-keep-alive", "5"]
