# Scalar Voice Engine (`services/voice-engine`)

The **Scalar Voice Engine** is a reusable, domain-agnostic Python/FastAPI service responsible for accepting audio and returning canonical transcriptions with metadata.

> **Current Stage:** Phase 8 Complete — Production Deployment and Release (multi-stage production image, `compose.production.yaml`, Nginx TLS reverse-proxy config, CI/release verification, and operations/rollback runbook in [production-deployment.md](../../docs/deployment/production-deployment.md)).

---

## Responsibilities

- Expose versioned HTTP APIs under `/api/v1` (plus `/health` for infrastructure probes).
- Validate incoming audio content, enforce configurable limits, extract metadata, and manage temporary storage safely.
- Encapsulate STT vendor integrations behind the provider-independent `STTProvider` contract.

---

## Module Structure

```text
services/voice-engine/
├── voice_engine/
│   ├── main.py                              # FastAPI bootstrap & composition root
│   ├── core/
│   │   ├── config.py                        # Pydantic Settings (service, audio limits, STT provider)
│   │   ├── logging.py                       # Timestamped logging + secret redaction filter
│   │   ├── errors.py                        # Pure Python ScalarBaseError hierarchy
│   │   ├── exceptions.py                    # FastAPI exception handlers + re-exports
│   │   └── dependencies.py                  # DI wiring (AudioIngestionService & build_stt_provider)
│   ├── domain/
│   │   ├── audio/                           # AudioInput, AudioFormat, AudioMetadata, AudioStorageRef, exceptions
│   │   └── transcription/                   # STTProvider, ProviderTranscript, TranscriptionOptions, ProviderCapabilities, exceptions
│   ├── application/
│   │   ├── audio/                           # AudioIngestionService, IncomingAudioDTO, ports (incl. AudioStorageReader)
│   │   └── transcription/                   # TranscriptionService, TranscriptionRequest, TranscriptionResult, AudioIngestor port
│   ├── adapters/
│   │   ├── inbound/http/
│   │   │   ├── middleware.py                # Request ID, security headers & streaming body-size limit
│   │   │   ├── security.py                  # Constant-time API-key auth & hashed client identity
│   │   │   ├── rate_limiter.py              # Bounded per-process fixed-window LRU rate limiter
│   │   │   ├── error_mapper.py              # HTTP status & sanitized error envelope mapping
│   │   │   └── v1/
│   │   │       ├── routes/                  # /health, /ready, /metrics, /api/v1/transcriptions
│   │   │       └── schemas/                 # HealthResponse, ReadinessResponse, TranscriptionResponse, ErrorResponse
│   │   └── outbound/stt/sarvam/             # SarvamClient, SarvamProvider, mapper, exceptions
│   └── infrastructure/
│       ├── audio/                           # Format detector, validator, metadata extractor, temp storage + stale cleanup
│       └── monitoring/                      # Low-cardinality in-memory Prometheus metrics collector
├── evaluation/
│   ├── dataset.py                           # JSON/JSONL manifest schema & relative path validator
│   ├── metrics.py                           # Configurable RAW/NORMALIZED WER, CER, and RTF scoring
│   ├── runner.py                            # Offline fake-provider & gated live-Sarvam evaluator
│   ├── reports.py                           # JSON, CSV, and Markdown evaluation report writers
│   ├── cli.py                               # `python -m evaluation.cli validate|run`
│   └── datasets/dev_fixture/                # Labeled synthetic multilingual development fixture
├── tests/
│   ├── conftest.py
│   ├── audio_fixtures.py                    # Synthetic WAV/MP3/M4A/FLAC test builders
│   ├── architecture/                        # AST layer-boundary & circular-import invariants
│   ├── evaluation/                          # Manifest, WER/CER, normalization, runner & CLI tests
│   ├── performance/                         # Single-container latency, RTF, memory & disk benchmarks
│   ├── unit/
│   └── integration/
└── pyproject.toml
```

---

## Configuration

Settings are loaded via `pydantic-settings` from environment variables (and `services/voice-engine/.env` injected by Docker Compose):

| Variable | Default | Description |
|---|---|---|
| `APP_NAME` | `Scalar Voice Engine` | Service title reported in OpenAPI and `/health` |
| `APP_ENV` | `development` | Environment (`development`, `staging`, `production`, `test`) |
| `APP_VERSION` | `0.1.0` | Service version |
| `LOG_LEVEL` | `INFO` | Logging verbosity (`DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`) |
| `API_V1_PREFIX` | `/api/v1` | URL prefix for versioned endpoints |
| `AUDIO_MAX_FILE_SIZE_MB` | `25` | Maximum allowed upload size in MiB |
| `AUDIO_MAX_DURATION_SECONDS` | `300` | Maximum allowed audio duration in seconds |
| `AUDIO_TEMP_DIRECTORY` | `/tmp/scalar-audio` | Server-controlled temporary audio storage directory |
| `AUDIO_ALLOWED_FORMATS` | `wav,mp3,m4a,flac` | Comma-separated allowlist of accepted formats |
| `STT_PROVIDER` | `sarvam` | Active STT provider identifier |
| `SARVAM_API_KEY` | *(empty)* | Sarvam subscription key (required only when invoking live Sarvam API) |
| `SARVAM_MODEL` | `saaras:v4` | Sarvam STT model identifier |
| `SARVAM_BASE_URL` | `https://api.sarvam.ai` | Sarvam REST API base URL |
| `STT_REQUEST_TIMEOUT_SECONDS` | `60` | HTTP request timeout for STT provider calls |
| `UPLOAD_TIMEOUT_SECONDS` | `30` | Timeout for receiving incoming HTTP request upload body |
| `HTTP_REQUEST_TIMEOUT_SECONDS` | `75` | Outer processing timeout guarding transcription orchestration |
| `REQUEST_MAX_BODY_SIZE_MB` | `26` | Hard HTTP request body limit (MiB) enforced in middleware |
| `AUDIO_TEMP_RETENTION_SECONDS` | `3600` | Age threshold for single-container startup stale audio cleanup |
| `AUTH_ENABLED` | `false` | Require Bearer / `X-API-Key` auth (mandatory in `production`) |
| `ALLOW_UNAUTHENTICATED_PRODUCTION` | `false` | Explicit opt-in allowing unauthenticated `production` on trusted networks |
| `VOICE_ENGINE_API_KEYS` | *(empty)* | Comma-separated API keys (required when `AUTH_ENABLED=true`) |
| `AUTH_REQUIRE_FOR_HEALTH` | `false` | Require API key for `/health` and `/ready` when auth is enabled |
| `TRUSTED_PROXY_CIDRS` | *(empty)* | Trusted reverse-proxy CIDRs permitted to set `X-Forwarded-For` |
| `RATE_LIMIT_ENABLED` | `true` | Enable per-process fixed-window rate limiting on `/api/v1/transcriptions` |
| `RATE_LIMIT_REQUESTS` | `60` | Requests allowed per client per window |
| `RATE_LIMIT_WINDOW_SECONDS` | `60` | Rate-limit window length in seconds |
| `RATE_LIMIT_MAX_TRACKED_CLIENTS` | `10000` | Maximum client buckets kept in bounded LRU state |
| `CORS_ALLOWED_ORIGINS` | *(empty)* | Comma-separated allowed CORS origins (empty disables CORS headers) |
| `CORS_ALLOW_CREDENTIALS` | `false` | Allow CORS credentials (incompatible with `"*"` origin) |

### Sarvam Credential Setup

Set `SARVAM_API_KEY` inside `services/voice-engine/.env` (never commit real keys). Unit and mocked integration tests run without any API key.

---

## Audio Formats & Validation Rules

Supported allowlist: **`wav`**, **`mp3`**, **`m4a`**, **`flac`**.
Original audio bytes are never modified or truncated. Sarvam's synchronous `/speech-to-text` endpoint accepts at most 30 seconds per request, so recordings longer than that (up to `AUDIO_MAX_DURATION_SECONDS`, default 300 s) are split automatically: `SilenceAwareAudioChunker` decodes the audio with FFmpeg to 16 kHz mono, measures loudness in 20 ms frames, cuts inside the longest pause near each ~27 s boundary (adaptive silence threshold, 300 ms minimum pause), skips silent pieces, transcribes the pieces with bounded concurrency (`STT_CHUNK_CONCURRENCY`, default 3), and joins the text in order. Disable with `LONG_AUDIO_CHUNKING_ENABLED=false`.

---

## Local Development via Docker Compose

Run all commands from the `scalar/` root directory:

```powershell
docker compose up --build -d
docker compose logs -f voice-engine
```

---

## Endpoints

- `GET /health` & `GET /api/v1/health` — Lightweight liveness probes
- `GET /ready` & `GET /api/v1/ready` — Component readiness checks (temp storage writability + provider config)
- `GET /metrics` — Low-cardinality Prometheus operational metrics
- `POST /api/v1/transcriptions` — Multipart audio transcription (`file`, optional `language`, `auto_detect_language`, `mode`, `include_segments`, JSON `vocabulary_hints`, `session_id`)
- `GET /docs` — Interactive Swagger OpenAPI documentation

Example request:

```bash
curl -X POST http://localhost:8000/api/v1/transcriptions \
  -F "file=@sample.wav;type=audio/wav" \
  -F "language=te" \
  -F "mode=transcribe" \
  -F "include_segments=true" \
  -F 'vocabulary_hints=["Hyderabad","Scalar"]'
```

Note: Audio longer than 30 seconds is split at pauses and transcribed in pieces (see Audio Formats & Validation Rules). Streaming transcription is not supported.

---

## Testing, Evaluation & Linting

Run mocked unit, integration, architecture, fault-injection, performance, and evaluation suites inside Docker (no API key required; see [testing-and-evaluation.md](../../docs/architecture/testing-and-evaluation.md)):

```powershell
docker compose exec -T voice-engine pytest -v
docker compose exec -T voice-engine pytest -m architecture -v
docker compose exec -T voice-engine pytest -m performance -s -v
docker compose exec -T voice-engine pytest -m evaluation -v
docker compose exec -T voice-engine python -m evaluation.cli validate --manifest evaluation/datasets/dev_fixture/manifest.json
docker compose exec -T voice-engine python -m evaluation.cli run --manifest evaluation/datasets/dev_fixture/manifest.json --output-dir /tmp/scalar-eval-reports
docker compose exec -T voice-engine ruff check .
docker compose exec -T voice-engine ruff format --check .
```

### Optional Real Sarvam Integration Test

The live Sarvam integration test in `tests/integration/test_sarvam_integration.py` is skipped by default. To run it explicitly with a valid key:

```powershell
docker compose exec -e RUN_REAL_PROVIDER_TESTS=1 -e SARVAM_API_KEY=your_key voice-engine pytest tests/integration/test_sarvam_integration.py -v
```
