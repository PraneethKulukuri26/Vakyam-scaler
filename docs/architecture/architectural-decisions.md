# Architectural Decisions Record (ADR)

## ADR-001: Modular Monolith Service Before Splitting Microservices

- **Context:** Scalar will eventually support audio validation, STT provider routing, vocabulary intelligence, and domain workflows.
- **Decision:** Build the Voice Engine as a single independently deployable FastAPI service structured internally with Hexagonal (Ports & Adapters) modules (`core`, `domain`, `application`, `adapters`, `infrastructure`).
- **Rationale:** Avoids network hops, serialization overhead, and operational complexity (Kafka/RabbitMQ/Redis) until actual scaling boundaries emerge.
- **Alternatives Considered:** Separate microservices for audio preprocessing, provider gateway, and orchestration — rejected as premature overengineering.

---

## ADR-002: Docker Compose at Repository Root as Primary Dev Workflow

- **Context:** Developers work on Windows/macOS/Linux hosts with varying local Python versions (e.g., host Python 3.10 vs target Python 3.11+).
- **Decision:** Standardize execution around a root `Dockerfile` (`python:3.11-slim`) and `compose.dev.yaml` with source bind-mounts for `services/voice-engine/voice_engine` and `tests` plus `uvicorn --reload`.
- **Rationale:** Guarantees Python 3.11 runtime parity, isolates dependencies from `stt-benchmark`, and enables one-command startup (`docker compose up --build -d`) and in-container testing (`docker compose exec voice-engine pytest`).
- **Alternatives Considered:** Host-only `.venv` setup — rejected due to Python version drift and inconsistent developer environments.

---

## ADR-003: Preserving `stt-benchmark/` as a Separate Evaluation Project

- **Context:** `stt-benchmark/` already exists with provider comparison scripts, sample clips, and benchmark results.
- **Decision:** Keep `stt-benchmark/` intact at the `scalar` root and exclude it from the Voice Engine Docker build context via `.dockerignore`.
- **Rationale:** Prevents coupling production service images to experimental benchmarking tools, sample WAV files, or benchmark UI dependencies.
- **Alternatives Considered:** Moving `stt-benchmark` inside `services/` or sharing runtime code — rejected to avoid breaking existing evaluation workflows and mixing concerns.

---

## ADR-004: Isolated Environment File for Voice Engine (`services/voice-engine/.env`) — superseded

- **Context:** The root `.env` file holds benchmark provider keys (`SARVAM_API_KEY`, `GROQ_API_KEY`), while the Voice Engine service must remain isolated from unrelated benchmark credentials.
- **Decision:** Configure `compose.dev.yaml` to load `./services/voice-engine/.env`, keep root `.env` untouched, and use Pydantic `SettingsConfigDict(extra="ignore")` as defense-in-depth.
- **Rationale:** Prevents benchmark secrets from entering the Voice Engine container while keeping configuration explicit per service.
- **Alternatives Considered:** Sharing root `.env` across both projects — rejected to preserve credential isolation.

---

- **Superseded (Nov 2026):** the project now uses a single root `.env` (template `.env.example`) for every service; compose files load `./.env` with `required: false`, and production uses root `.env.production`.

## ADR-005: Python Stdlib Healthcheck in Container Image

- **Context:** `python:3.11-slim` does not ship `curl` or `wget` by default.
- **Decision:** Implement both `Dockerfile` `HEALTHCHECK` and `compose.dev.yaml` `healthcheck` using `python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"`.
- **Rationale:** Keeps the container image minimal and free of extra OS packages while ensuring Docker health checks work reliably.
- **Alternatives Considered:** Installing `curl` via `apt-get` — rejected to minimize image size and attack surface.

---

## ADR-006: Stdlib `wave` + `mutagen` for Phase 2 Metadata Extraction (No FFmpeg Yet)

- **Context:** Phase 2 requires validating and extracting metadata (duration, sample rate, channels, optional bit depth) for `wav`, `mp3`, `m4a`, and `flac` without modifying audio.
- **Decision:** Use Python standard-library `wave` (with `mutagen.wave.WAVE` fallback) for WAV and `mutagen==1.47.0` for MP3, M4A, and FLAC, paired with an explicit `MagicByteFormatDetector`.
- **Rationale:** Pure Python, lightweight, supports all four target formats without OS `apt` dependencies, and leaves source audio untouched.
- **Alternatives Considered:** `soundfile` (lacks M4A/AAC) and `ffmpeg`/`ffprobe` (~150+ MB container overhead).

---

## ADR-007: Streaming Temporary Storage with Caller Cleanup Ownership

- **Context:** Large audio uploads must not be buffered entirely into RAM, concurrent requests must stay isolated, and temp files must not be deleted while future STT providers read them.
- **Decision:** Stream uploads in 64 KB chunks via `AudioTemporaryStorage.save_stream` using UUID filenames (`aud_<uuid><ext>`). `AudioIngestionService.ingest()` cleans up on failure and transfers cleanup ownership to the caller on success.
- **Rationale:** Prevents memory exhaustion, path traversal, and cross-request interference.

---

## ADR-008: Pure Python `core/errors.py` Below `domain/`

- **Context:** Domain audio and transcription exceptions must integrate with centralized FastAPI exception handlers without importing FastAPI inside `domain/`.
- **Decision:** Place the pure Python `ScalarBaseError` hierarchy in `voice_engine/core/errors.py` and re-export from `core/exceptions.py`.
- **Rationale:** Maintains one unified exception hierarchy while keeping `domain/` framework-free.

---

## ADR-009: Encapsulated `httpx` Client Over Third-Party `sarvamai` SDK in Voice Engine

- **Context:** The Voice Engine needs an async, easily testable Sarvam Saaras v4 adapter for `POST https://api.sarvam.ai/speech-to-text` without leaking vendor classes or pulling unrelated SDK modules (LLM chat, voice cloning, websockets, Pydantic v1/v2 shims).
- **Decision:** Implement `SarvamClient` directly over `httpx==0.28.1` (`httpx.AsyncClient` with injectable `httpx.AsyncBaseTransport`) rather than installing `sarvamai` inside `services/voice-engine`.
- **Rationale:** `httpx` is already pinned in `pyproject.toml`, supports native async multipart file streaming, enables deterministic HTTP-level testing via `httpx.MockTransport` without monkeypatching SDK internals, and eliminates transitive dependency bloat.
- **Alternatives Considered:** Installing `sarvamai` SDK inside `services/voice-engine` — rejected because only a single REST multipart endpoint is required in Phase 3 and `httpx` already handles it cleanly.

---

## ADR-010: Read-Only `AudioStorageReader` Port, Capability Duration Constraints, and Error Taxonomy

- **Context:** STT adapters must stream audio from temporary storage without owning cleanup or assuming local paths; providers differ in support for modes, hints, and maximum synchronous audio duration (e.g., Sarvam REST 30s vs Phase 2's 300s ingestion cap); billing/quota exhaustion (HTTP 402) must not be conflated with transient 5xx outages.
- **Decision:** Inject read-only `AudioStorageReader` (`open(ref)`) into `SarvamProvider`; expose optional `max_duration_ms` on `ProviderCapabilities` (keeping Sarvam's `30_000` ms constant inside the Sarvam adapter, never in `domain/`); use `with_timestamps=true` and map Sarvam's `timestamps` phrase/sentence chunks to millisecond `TranscriptSegment`s; classify HTTP 402 / `insufficient_quota_error` as `ProviderQuotaExceededError` distinct from transient `ProviderUnavailableError`.
- **Rationale:** Enforces cleanup ownership at interface level, rejects >30s synchronous clips before network calls without silent truncation/splitting (deferring long audio to a future Batch/long-audio provider strategy), and keeps future Phase 6 retry logic from retrying billing failures.
- **Alternatives Considered:** Passing `AudioTemporaryStorage` with `delete()` to adapters, placing vendor duration limits in `domain/`, or mapping HTTP 402 to `ProviderUnavailableError` — all rejected.

---

## ADR-011: Explicit Provider Selection Without Silent Fallback

- **Context:** Composition root wires the active `STTProvider` from `STT_PROVIDER`.
- **Decision:** Validate `STT_PROVIDER` at settings load and raise `ProviderConfigurationError` in `build_stt_provider()` for any unrecognized provider name, with zero automatic fallback.
- **Rationale:** Prevents silent routing surprises in production; adding a new provider only requires registering its adapter and branch in `build_stt_provider()`.

---

## ADR-012: Constant-Time Shared API Keys & Bounded In-Memory Rate Limiting (Phase 6)

- **Context:** Controlled deployments need authentication, abuse protection, and request bounds without introducing Redis, databases, or an identity service.
- **Decision:** Implement constant-time SHA-256 + `hmac.compare_digest` verification across configured `VOICE_ENGINE_API_KEYS` (`AUTH_ENABLED`), paired with a thread-safe per-process `InMemoryRateLimiter` protocol using a fixed window and bounded LRU `OrderedDict` (`RATE_LIMIT_MAX_TRACKED_CLIENTS`).
- **Rationale:** Zero new infrastructure dependencies, deterministic memory bounds, and interface abstraction (`RateLimiter` protocol) allowing seamless replacement by Redis when horizontal multi-worker scaling is needed.
- **Alternatives Considered:** OAuth2/JWT user accounts or provisioning Redis prematurely in a single-instance modular monolith — deferred until Phase 8+ distributed deployment.

---

## ADR-013: Explicit No-Automatic-Retry Policy for Synchronous Transcription Requests

- **Context:** STT vendor outages can cause transient HTTP 502/503/504 responses; automated retries could hide transient issues or create side effects.
- **Decision:** Do **not** automatically retry failed `POST /api/v1/transcriptions` requests or upstream Sarvam STT HTTP calls in Phase 6.
- **Rationale:** Audio streams are potentially multi-megabyte and billed per upstream call; automatic retries risk duplicate billing, exceeding the outer `HTTP_REQUEST_TIMEOUT_SECONDS` budget, and blocking worker concurrency. Clients receive canonical `503`/`504` responses (with `Retry-After` when available) and control retry backoff themselves.
