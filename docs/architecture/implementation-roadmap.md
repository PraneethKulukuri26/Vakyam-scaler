# Scalar Voice Engine — Implementation Roadmap

**Phases 1 through 8** are implemented and verified. All initial Voice Engine phases are complete.

---

## Phase 1 — Project Foundation and Docker Setup *(Implemented)*

- **Objective:** Establish a complete, executable, Docker-first FastAPI foundation at the `scalar` root.
- **Deliverables:**
  - Root `Dockerfile`, `compose.dev.yaml`, `.dockerignore`, `.gitignore`, `.env.example`
  - `services/voice-engine` Python 3.11+ project (`pyproject.toml` with FastAPI, Uvicorn, Pydantic v2, Pydantic Settings, HTTPX, Pytest, Ruff)
  - Core foundations: `config.py`, `logging.py` (with secret redaction), `exceptions.py`, `dependencies.py`
  - Health endpoints: `GET /health` and `GET /api/v1/health` + OpenAPI/Swagger (`/docs`)
  - Initial unit and integration smoke tests + architecture docs

---

## Phase 2 — Audio Input and Validation *(Implemented)*

- **Objective:** Build a provider-independent audio input pipeline.
- **Deliverables:**
  - Canonical `AudioInput` domain entity, `AudioFormat`, `AudioMetadata`, `AudioStorageRef`, and pure Python `domain/audio/exceptions.py`
  - Streaming temporary storage (`LocalTemporaryAudioStorage`) with UUID filenames, path-traversal protection, and explicit cleanup ownership
  - Magic-byte content detection (`MagicByteFormatDetector`) for `wav`, `mp3`, `m4a`, `flac` and policy validator (`AudioPolicyValidator`) enforcing size, duration, extension, and MIME rules
  - Header/stream metadata extraction (`MutagenMetadataExtractor` using stdlib `wave` + `mutagen`) without modifying source audio
  - Application-layer `AudioIngestionService` + `IncomingAudioDTO` + ports, independent of FastAPI and concrete audio libraries
  - Unit and integration tests executed inside Docker Compose

---

## Phase 3 — STT Provider Integration *(Implemented)*

- **Objective:** Implement a replaceable provider architecture starting with Sarvam Saaras v4.
- **Deliverables:**
  - Domain `STTProvider` protocol, `ProviderCapabilities`, `TranscriptionOptions`, `TranscriptionMode`, `ProviderTranscript`, `TranscriptSegment`, and provider error hierarchy
  - Read-only `AudioStorageReader` port so providers never own temporary file cleanup
  - `adapters/outbound/stt/sarvam/` (`client.py` via `httpx`, `provider.py`, `mapper.py`, `exceptions.py`)
  - Centralized `build_stt_provider()` provider selection in `core/dependencies.py`
  - Mocked unit/integration tests plus gated real Sarvam integration test

---

## Phase 4 — Transcription Orchestration *(Implemented)*

- **Objective:** Implement the provider-independent transcription use case in `application/transcription/`.
- **Deliverables:**
  - `TranscriptionService`, `TranscriptionRequest`, `TranscriptionResult`, and `AudioIngestor` protocol
  - Upfront `ProviderCapabilities` validation (`UnsupportedProviderCapabilityError`) for modes, auto-language detection, segments, vocabulary hints, and max duration
  - End-to-end latency measurement, deterministic temporary audio cleanup on success/failure/timeout/cancellation, and reusable lifecycle DI wiring via `main.py` & `core/dependencies.py`

---

## Phase 5 — Public REST API and Contracts *(Implemented)*

- **Objective:** Expose versioned transcription endpoints (`POST /api/v1/transcriptions`).
- **Deliverables:**
  - Versioned multipart request handling (`file`, optional `language`, `auto_detect_language`, `mode`, `include_segments`, JSON `vocabulary_hints`, `session_id`)
  - Canonical `TranscriptionResponse` schema without leaking internal storage paths or raw vendor structures
  - Consistent HTTP status codes (`400`, `413`, `415`, `422`, `500`, `502`, `503`, `504`) and `ErrorResponse` contracts
  - Bounded `X-Request-ID` correlation middleware (`RequestIDMiddleware`) and OpenAPI/Swagger examples

---

## Phase 6 — Reliability, Security, and Observability *(Implemented)*

- **Objective:** Harden the service for controlled deployment and real-world traffic.
- **Deliverables:**
  - Constant-time API-key authentication (`AUTH_ENABLED`, `VOICE_ENGINE_API_KEYS`, `AUTH_REQUIRE_FOR_HEALTH`) and restrictive CORS configuration
  - Bounded per-process rate limiting (`InMemoryRateLimiter` with LRU `OrderedDict` eviction), streaming body-size middleware (`REQUEST_MAX_BODY_SIZE_MB`), and outer execution timeout (`HTTP_REQUEST_TIMEOUT_SECONDS`)
  - Explicit no-retry policy on synchronous transcription POST uploads, security response headers (`--no-server-header`), and startup stale temporary audio cleanup (`AUDIO_TEMP_RETENTION_SECONDS`)
  - Readiness probes (`GET /ready`, `GET /api/v1/ready`), safe structured request telemetry, and low-cardinality Prometheus metrics (`GET /metrics`)

---

## Phase 7 — Testing and Evaluation *(Implemented)*

- **Objective:** Comprehensive automated quality and regression validation.
- **Deliverables:**
  - Seven-category test architecture (`unit`, `integration`, `contract`, `architecture`, `security_reliability`, `performance`, `evaluation`) with opt-in live Sarvam gating (`@pytest.mark.live_provider`)
  - Automated architecture boundary checks (`tests/architecture/test_architecture_invariants.py`) and fault-injection suite (`tests/integration/test_phase7_fault_injection.py`)
  - Provider-independent evaluation framework (`evaluation/`: JSON/JSONL manifest validator, RAW vs NORMALIZED WER/CER/RTF scoring, Indian-language & code-mixed fixture, JSON/CSV/Markdown reporters, and CLI)
  - Single-container performance benchmarks (`tests/performance/test_phase7_performance.py`) preserving `stt-benchmark/` untouched
  - Documentation in [testing-and-evaluation.md](./testing-and-evaluation.md)

---

## Phase 8 — Deployment and Release *(Implemented)*

- **Objective:** Prepare a production-ready deployment profile and repeatable release process.
- **Deliverables:**
  - Multi-stage, multi-target `Dockerfile` (`production` target excluding tests, evaluation fixtures, `.env`, and dev tools; pinned Python 3.11 digest; UID `10001` non-root user)
  - Separate `compose.dev.yaml` (development) and `compose.production.yaml` (`--workers 1`, no `--reload`, `read_only: true`, `cap_drop: ALL`, named `scalar_audio_tmp` volume, internal `expose: ["8000"]`, resource limits)
  - Reverse proxy TLS configuration template ([deploy/nginx/voice-engine.conf](../../deploy/nginx/voice-engine.conf)), production env template ([.env.production.example](../../services/voice-engine/.env.production.example)), CI/release scripts (`.github/workflows/voice-engine-ci.yml`, `scripts/release-verify.*`), and operational/rollback runbook ([production-deployment.md](../deployment/production-deployment.md))
