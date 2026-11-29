# Voice Engine — Internal Architecture & Dependency Rules

## 1. Design Philosophy

The Scalar Voice Engine follows a **modular hexagonal (ports-and-adapters) architecture** inside a single deployable FastAPI service:

- **Loose coupling:** Inbound HTTP routes, application orchestration, domain contracts, and outbound STT adapters can evolve or be replaced independently.
- **High cohesion:** Each module owns one responsibility (configuration, logging, exception mapping, audio validation, format detection, metadata extraction, temporary storage, or STT provider translation).
- **Dependency inversion:** Source code dependencies point inward toward `domain/` contracts.
- **No overengineering:** Cohesive Python packages inside one service instead of premature microservices, message brokers, or databases.

---

## 2. Dependency Direction

```text
Inbound Adapters (adapters/inbound/http/v1)
        │
        ▼
Application Layer (application/audio, application/transcription)
        │
        ▼
Domain Contracts (domain/audio, domain/transcription)
        ▲
        │
Outbound Adapters (adapters/outbound/stt/sarvam) & Infrastructure (infrastructure/audio, monitoring)
```

### Strict Rules

1. **`domain/`** must have **zero imports** from `fastapi`, `httpx`, `mutagen`, `sarvamai`, `pydantic_settings`, or `adapters/`.
2. **`application/`** depends only on `domain/` contracts and pure `core/errors.py` abstractions—never directly on FastAPI `Request`/`Response`, concrete storage implementations, HTTP clients, or vendor SDKs.
3. **`adapters/inbound/http/`** translates HTTP requests into application DTOs and canonical HTTP schemas; it contains no transcription or vendor logic.
4. **`adapters/outbound/stt/`** implements `domain.transcription.ports.STTProvider`, isolates vendor HTTP/SDK calls, and maps vendor payloads/errors into canonical domain models and `ProviderError` subclasses.
5. **`infrastructure/audio/`** implements application-layer audio ports (`AudioTemporaryStorage`, `AudioStorageReader`, `AudioFormatDetector`, `AudioMetadataExtractor`, `AudioValidator`).
6. **`core/`** provides cross-cutting foundations: Pydantic `Settings`, pure-Python `errors.py`, FastAPI exception handlers (`exceptions.py`), structured logging with secret redaction (`logging.py`), and composition-root dependency injection (`dependencies.py`).
7. **`main.py`** is strictly a bootstrap/composition module (`create_app()`).

---

## 3. Phase 2 Audio Input & Validation Architecture

### Pipeline

```text
IncomingAudioDTO ──► AudioPolicyValidator ──► LocalTemporaryAudioStorage
        ──► MagicByteFormatDetector ──► AudioPolicyValidator ──► MutagenMetadataExtractor ──► AudioInput
```

### Canonical `AudioInput` Contract (`domain/audio/entities.py`)

- `audio_id: str`, `file_reference: AudioStorageRef`, `original_filename: str`, `detected_format: AudioFormat`, `mime_type: str`, `file_size_bytes: int`, `duration_ms: int | None`, `sample_rate: int | None`, `channels: int | None`, `bit_depth: int | None`.
- `AudioInput.to_public_metadata()` omits `file_reference.location`.

---

## 4. Phase 3 STT Provider Integration Architecture

### `STTProvider` Contract (`domain/transcription/ports.py`)

```python
class STTProvider(Protocol):
    @property
    def capabilities(self) -> ProviderCapabilities: ...

    async def transcribe(
        self,
        audio: AudioInput,
        options: TranscriptionOptions | None = None,
    ) -> ProviderTranscript: ...
```

### Canonical Transcription Models (`domain/transcription/`)

- `TranscriptionMode`: `transcribe`, `verbatim`, `codemix`, `translit`, `translate`
- `TranscriptionOptions`: `language`, `auto_detect_language`, `mode`, `include_segments`, `vocabulary_hints`
- `ProviderCapabilities`: `provider_name`, `model`, `supports_auto_language`, `supports_segments`, `supports_vocabulary_hints`, `supported_modes`, `max_duration_ms`
- `TranscriptSegment`: `text`, `start_ms`, `end_ms` (phrase/sentence-level chunk timestamps in milliseconds; word-level timestamps are not claimed)
- `ProviderTranscript`: `transcript`, `detected_language`, `language_confidence`, `segments`, `provider_name`, `provider_model`, `latency_ms`, `request_id` (nullable metadata never fabricated)

### Sarvam Saaras v4 Adapter (`adapters/outbound/stt/sarvam/`)

- `client.py` (`SarvamClient`): Encapsulates async `httpx.AsyncClient` calls to `POST https://api.sarvam.ai/speech-to-text` with `api-subscription-key` header, multipart file upload, and `with_timestamps=true` when segments are requested.
- `mapper.py`: Maps ISO/BCP-47 language hints (`unknown` for auto-detect), `TranscriptionMode`, and raw Sarvam `timestamps` (`words`, `start_time_seconds`, `end_time_seconds`) into canonical `ProviderTranscript` + millisecond `TranscriptSegment` tuples while preserving raw transcript text unmodified.
- `exceptions.py`: Translates Sarvam HTTP status codes and error codes into `ProviderAuthenticationError`, `ProviderQuotaExceededError` (HTTP 402 / `insufficient_quota_error`), `ProviderRateLimitError`, `ProviderTimeoutError`, `ProviderUnavailableError`, `ProviderInvalidRequestError`, `ProviderResponseError`, and `ProviderConfigurationError`.
- `provider.py` (`SarvamProvider`): Declares `max_duration_ms=30_000` on `ProviderCapabilities` and rejects longer audio with `ProviderInvalidRequestError` before any HTTP request (no truncation or silent splitting; longer audio requires a future long-audio provider strategy), reads audio strictly through `AudioStorageReader.open()`, and returns `ProviderTranscript`.

### Storage Access & Lifecycle Ownership

`SarvamProvider` receives read-only `AudioStorageReader` (not `AudioTemporaryStorage`), opens the stream in an `async with` block so file handles close reliably even on network/mapping failure, and **never** deletes temporary audio. Cleanup remains exclusively owned by the application caller (`AudioIngestionService.ingest_context()` / `cleanup()`).

### Provider Selection (`core/dependencies.py` & `main.py`)

`create_app()` constructs reusable `AudioIngestionService`, `STTProvider`, and `TranscriptionService` instances once per application lifecycle on `app.state`. `build_stt_provider(settings)` selects the provider from `settings.stt_provider` (`sarvam` in Phase 3/4) and fails immediately with `ProviderConfigurationError` on unsupported values without silent fallback.

---

## 5. Phase 4 Transcription Orchestration Architecture

### Workflow (`application/transcription/service.py`)

```text
TranscriptionRequest (audio: IncomingAudioDTO + options + optional session_id)
        │
        ▼
1. Build & validate canonical `TranscriptionOptions`
        │
        ▼
2. Option Capability Check against `STTProvider.capabilities`
        │   - Checks mode, auto-language detection, segments, vocabulary hints (fails fast before disk I/O)
        ▼
3. `async with audio_ingestion.ingest_context(request.audio) as audio_input:`
        │
        ├──► 4. Audio Duration Capability Check (`audio_input.duration_ms <= capabilities.max_duration_ms`)
        │
        ├──► 5. `await provider.transcribe(audio_input, options)`
        │
        └──► 6. Deterministic Temporary File Cleanup (on success, error, timeout, or cancellation)
        │
        ▼
7. Canonical `TranscriptionResult`
```

### Responsibilities & Exclusions

- **`TranscriptionService`** depends strictly on `AudioIngestor` and `STTProvider` protocols—zero imports from FastAPI, HTTPX, Sarvam, or concrete storage.
- **Capability validation:** Rejects unsupported modes, auto-language requests, segments, vocabulary hints, unverified durations (when `max_duration_ms` is set), and durations exceeding `max_duration_ms` with `UnsupportedProviderCapabilityError` (HTTP 422), without silently ignoring options or truncating audio.
- **Error preservation:** Propagates `AudioValidationError`, `UnsupportedProviderCapabilityError`, and `ProviderError` subclasses (`ProviderAuthenticationError`, `ProviderQuotaExceededError`, `ProviderRateLimitError`, `ProviderTimeoutError`, `ProviderUnavailableError`, `ProviderInvalidRequestError`, `ProviderResponseError`) without flattening or masking them.
- **Exclusions (Phase 4/5):** No WebSocket/streaming, no automatic retry/failover (Phase 6), no Batch/long-audio splitting, and no persistence/queues.

---

## 6. Phase 5 Public REST API and Contracts

### Endpoint: `POST /api/v1/transcriptions`

- **Inbound adapter:** [routes/transcriptions.py](../../services/voice-engine/voice_engine/adapters/inbound/http/v1/routes/transcriptions.py) accepts `multipart/form-data` (`file`, `language`, `auto_detect_language`, `mode`, `include_segments`, `vocabulary_hints` JSON array, `session_id`), maps to `TranscriptionRequest`, delegates to `TranscriptionServiceDep`, and guarantees `await file.close()` in `finally:`.
- **Response contract:** `TranscriptionResponse` (`success: true`, `data: TranscriptionData` with `PublicAudioMetadata`, excluding internal `file_reference` / `location` / `storage_id` / raw vendor payloads).
- **Error mapping & envelope:** [error_mapper.py](../../services/voice-engine/voice_engine/adapters/inbound/http/error_mapper.py) translates domain/application/provider errors to canonical HTTP statuses (`400`, `413`, `415`, `422`, `502`, `503`, `504`, `500`) inside `ErrorResponse` (`success: false`, `error: {code, message, request_id, details}`), including FastAPI `RequestValidationError`s.
- **Correlation IDs:** [middleware.py](../../services/voice-engine/voice_engine/adapters/inbound/http/middleware.py) (`RequestIDMiddleware`) validates/bounds client `X-Request-ID` headers (`^[A-Za-z0-9._-]{1,64}$`) or generates `req_<hex>`, binds it to `request_id_ctx` for logs, includes it in error payloads, and emits `X-Request-ID` on every response.

---

## 7. Phase 6 Reliability, Security, and Observability Hardening

### Inbound Middleware Stack (`main.py` & `adapters/inbound/http/`)

Registered outermost-to-innermost:

1. **Restrictive CORS (`CORSMiddleware`)**: Enabled only when `CORS_ALLOWED_ORIGINS` is explicitly populated; wildcards with credentials are rejected at config validation time.
2. **Correlation IDs (`RequestIDMiddleware`)**: Ensures every response—including middleware-level `413` and unhandled `500` errors—carries `X-Request-ID`.
3. **Security Headers (`SecurityHeadersMiddleware`)**: Attaches `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, and `Cache-Control: no-store`.
4. **Upload Body Size & Reception Timeout Guard (`RequestSizeLimitMiddleware`)**: Rejects oversized multipart requests early via `Content-Length` AND enforces an exact byte counter plus `UPLOAD_TIMEOUT_SECONDS` reception deadline across streaming `receive()` chunks (`413 PAYLOAD_TOO_LARGE` / `408 UPLOAD_TIMEOUT`). Edge reverse proxies (Nginx/ALB) should also enforce `client_body_timeout` for slowloris protection.

### Endpoint Guards, Auth Defaults, Proxies & Timeouts

- **Fail-Closed Production Auth (`config.py`, `security.py`)**: Development (`APP_ENV=development`) defaults to open access for convenience, whereas `APP_ENV=production` refuses startup unless `AUTH_ENABLED=true` with non-empty `VOICE_ENGINE_API_KEYS` (or explicit `ALLOW_UNAUTHENTICATED_PRODUCTION=true` for an isolated trusted internal network). Verification hashes keys with SHA-256 and `hmac.compare_digest` across all configured keys.
- **Health vs Operational Auth (`healthcheck.py`, `routes/metrics.py`)**: `POST /api/v1/transcriptions` and `GET /metrics` always enforce `require_api_key` when `AUTH_ENABLED=true`. `GET /health` and `/ready` remain available to runtime probes by default (`AUTH_REQUIRE_FOR_HEALTH=false`); when `AUTH_REQUIRE_FOR_HEALTH=true`, container health checks invoke `python -m voice_engine.healthcheck`, reading `VOICE_ENGINE_API_KEYS` strictly from process environment without baking secrets into Docker image layers or CLI arguments.
- **Proxy-Aware Client Identity (`security.py`, `TRUSTED_PROXY_CIDRS`)**: When `TRUSTED_PROXY_CIDRS` is empty or the immediate TCP peer is outside trusted CIDRs, `X-Forwarded-For` and `X-Real-IP` are ignored (`ip:<peer>`). When connected from a trusted proxy, `X-Forwarded-For` is parsed right-to-left skipping trusted proxy hops so spoofed left-most headers cannot evade rate limits.
- **Timeout Boundaries**:
  1. `UPLOAD_TIMEOUT_SECONDS` (`30s` default): Request-body upload reception timeout (`408 UPLOAD_TIMEOUT`).
  2. `REQUEST_MAX_BODY_SIZE_MB` (`26 MiB` default): Hard HTTP body byte limit (`413 PAYLOAD_TOO_LARGE`).
  3. `HTTP_REQUEST_TIMEOUT_SECONDS` (`75s` default): Orchestration & transcription-processing deadline (`504 REQUEST_TIMEOUT`), cancelling the task, releasing `httpx` sockets/connections, and deleting temp audio before returning (`asyncio.CancelledError` propagates cleanly).
  4. `STT_REQUEST_TIMEOUT_SECONDS` (`60s` default): Outbound provider HTTP request timeout (`504 PROVIDER_TIMEOUT`).
- **Bounded Rate Limiting (`rate_limiter.py`)**: Single-instance per-process fixed-window `InMemoryRateLimiter` backed by an LRU `OrderedDict` (`RATE_LIMIT_MAX_TRACKED_CLIENTS`), returning `429 RATE_LIMIT_EXCEEDED` with `Retry-After` and `X-RateLimit-*` headers.
- **No Automatic Retries:** Retries on synchronous multipart audio transcription are intentionally omitted in Phase 6 to prevent duplicate billing and bounded-latency violations; transient upstream failures return `503`/`504`.

### Health, Readiness, Cleanup & Metrics

- **`GET /health` & `/api/v1/health`**: Lightweight liveness probe returning process metadata.
- **`GET /ready` & `/api/v1/ready`**: Verifies local temporary directory write/delete capability (`check_writable()`) and provider credential configuration without making paid network calls or leaking secrets/paths (`200` vs `503`).
- **Stale Temp Cleanup (`temporary_storage.py`)**: `cleanup_stale_files(max_age_seconds=AUDIO_TEMP_RETENTION_SECONDS)` runs at startup on single-container local storage only (must not run on shared multi-instance storage without active-file ownership/locking), does not follow symlinks or traverse nested directories, and deletes only regular files matching `^aud_[0-9a-f]{32}(\.[a-z0-9]{1,8})?$`.
- **Observability (`infrastructure/monitoring/metrics.py` & `GET /metrics`)**: Low-cardinality in-memory counters (`scalar_http_requests_total`, `scalar_transcriptions_total`, `scalar_transcription_latency_ms_*`, `scalar_transcription_audio_bytes_*`) capped at `MAX_SERIES=1000` rendered in Prometheus text format without storing transcripts, filenames, request IDs, API keys, or session IDs. Counters reset on process restart.
