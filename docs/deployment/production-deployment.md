# Scalar Voice Engine — Production Deployment, Operations & Release Runbook

> **Scope:** Provider-neutral Linux VM Docker Compose deployment for the Scalar Voice Engine (Phases 1–8). No cloud vendor, domain name, or IP address is assumed, and **no live production deployment has been provisioned automatically**.

---

## 1. Deployment Topology & Worker Decisions

- **Single-Instance Topology (`--workers 1`):** `compose.production.yaml` runs a single non-root Uvicorn worker (`UID/GID 10001`) behind a reverse proxy (`nginx` / TLS terminator) on an isolated internal Docker bridge network (`scalar_internal`). Port `8000` is declared via `expose` only (not published to `0.0.0.0`).
- **Why Single Worker (`--workers 1`) in Phase 8:** `InMemoryRateLimiter` and `InMemoryMetricsCollector` maintain per-process in-memory state. Increasing `--workers` or running multiple container replicas without first introducing a shared state backend (e.g., Redis) would fragment rate-limit quotas (`N * RATE_LIMIT_REQUESTS`), split Prometheus scrape counters, and share local temporary storage across processes.
- **Availability Limitation:** A single-container `docker compose up -d` recreation or restart incurs a brief connection drop (`start_period: 10s`); **zero-downtime rolling updates are not supported** in this single-instance topology.

---

## 2. Reverse Proxy, TLS & Timeout Alignment

See [deploy/nginx/voice-engine.conf](../../deploy/nginx/voice-engine.conf) for the reference Nginx configuration:

| Layer | Parameter | Value | Purpose |
|---|---|---|---|
| Edge Proxy (`nginx`) | `client_max_body_size` | `26m` | Matches `REQUEST_MAX_BODY_SIZE_MB=26`; rejects before proxying without silent truncation |
| Edge Proxy (`nginx`) | `client_body_timeout` | `30s` | Matches `UPLOAD_TIMEOUT_SECONDS=30` for stalled upload protection |
| Edge Proxy (`nginx`) | `proxy_request_buffering` | `on` | Buffers upload at Nginx so slow client links do not occupy the single Uvicorn worker |
| Edge Proxy (`nginx`) | `proxy_read_timeout` | `80s` | Exceeds `HTTP_REQUEST_TIMEOUT_SECONDS=75s` so Voice Engine emits canonical `504` JSON |
| Voice Engine ASGI | `UPLOAD_TIMEOUT_SECONDS` | `30s` | Enforces reception deadline across streaming `receive()` chunks (`408 UPLOAD_TIMEOUT`) |
| Voice Engine ASGI | `REQUEST_MAX_BODY_SIZE_MB` | `26 MiB` | Hard body limit (`413 PAYLOAD_TOO_LARGE`) above `25 MiB` audio max |
| Voice Engine Orchestration | `HTTP_REQUEST_TIMEOUT_SECONDS` | `75s` | Bounds ingestion + provider processing (`504 REQUEST_TIMEOUT`) |
| Outbound HTTPX (`SarvamClient`) | `STT_REQUEST_TIMEOUT_SECONDS` | `60s` | Bounds Sarvam `/speech-to-text` HTTP request (`504 PROVIDER_TIMEOUT_ERROR`) |
| Sarvam Synchronous API | `SARVAM_SYNC_MAX_DURATION_MS` | `30,000 ms` | Rejects > 30s audio upfront with HTTP `422` |

`X-Forwarded-For` and `X-Real-IP` headers are honored **only** when the immediate TCP peer IP falls inside `TRUSTED_PROXY_CIDRS` (`127.0.0.1/32,172.16.0.0/12,10.0.0.0/8` in production template). Never expose Uvicorn port `8000` publicly when a reverse proxy is active.

---

## 3. Temporary Storage Lifecycle (`scalar_audio_tmp`)

- **Choice:** Dedicated Docker named volume `scalar_audio_tmp:/tmp/scalar-audio` paired with `read_only: true` root filesystem and bounded `tmpfs` `/tmp` (`64m`).
- **Why Named Volume:** Compatible with `read_only: true`, avoids eating container RAM (preserving the `512m` `mem_limit`), inherits `appuser` (`10001:10001`) ownership cleanly, and lets operators audit/clean leftover files across crashes.
- **Lifecycle:** Files are streamed under `aud_<uuid>.<ext>`, never modified, cleaned immediately on success, error, timeout, or task cancellation, and stale files older than `AUDIO_TEMP_RETENTION_SECONDS` (`3600s`) are purged at container startup. Startup cleanup must **never** run over shared multi-instance storage without file ownership/locking.

---

## 4. Health, Readiness & Metrics Behavior

- `GET /health` & `GET /api/v1/health`: Lightweight liveness (`200 ok`), left open by default (`AUTH_REQUIRE_FOR_HEALTH=false`) so Docker runtime liveness checks work without exposing secrets; if `AUTH_REQUIRE_FOR_HEALTH=true`, `python -m voice_engine.healthcheck` reads `VOICE_ENGINE_API_KEYS` from process environment without CLI flags or baked secrets.
- `GET /ready` & `GET /api/v1/ready`: Checks local temp directory writability and provider credentials **without** making paid Sarvam calls. Returns `200 ready` or `503 not_ready` (`missing_credentials`, `unsupported_provider`, or `temporary_storage: error`) during startup failures or disk issues.
- `GET /metrics`: Always protected by API-key authentication when `AUTH_ENABLED=true`. Exposes low-cardinality Prometheus metrics in process memory (resets on restart).

---

## 5. Initial Deployment Procedure (Linux VM)

1. **Host Prerequisites:** Linux VM (Ubuntu 22.04/24.04 or Debian 12+), Docker Engine `>= 24`, Docker Compose plugin `v2`, UFW/firewall permitting ports `80/443` only (blocking `8000`).
2. **Checkout & Env Setup:**
   ```bash
   cp services/voice-engine/.env.production.example services/voice-engine/.env.production
   chmod 600 services/voice-engine/.env.production
   ```
   Edit `services/voice-engine/.env.production` (or inject via host secret manager) setting real `SARVAM_API_KEY`, high-entropy `VOICE_ENGINE_API_KEYS` (`>= 32` random bytes), `CORS_ALLOWED_ORIGINS`, and `TRUSTED_PROXY_CIDRS`. Verify `APP_ENV=production` and `AUTH_ENABLED=true`.
3. **TLS Certificates & Nginx Setup:** Place `fullchain.pem` and `privkey.pem` under `./deploy/nginx/certs/` (`chmod 600` on `privkey.pem`), or install [deploy/nginx/voice-engine.conf](../../deploy/nginx/voice-engine.conf) into host `/etc/nginx/sites-available/`.
4. **Build Immutable Release Image & Start:**
   ```bash
   export VOICE_ENGINE_IMAGE_TAG=0.1.0
   ./scripts/release-verify.sh "${VOICE_ENGINE_IMAGE_TAG}"
   docker compose -f compose.production.yaml up -d
   # Or with containerized Nginx proxy profile once TLS certs exist:
   # docker compose -f compose.production.yaml --profile proxy up -d
   ```
5. **Verify Health, Auth & Controlled Smoke Test:**
   ```bash
   docker compose -f compose.production.yaml ps
   # Confirm unauthenticated call returns 401:
   curl -i https://<your-host>/api/v1/transcriptions
   # Confirm authenticated metrics returns 200:
   curl -fsS -H "Authorization: Bearer <API_KEY>" https://<your-host>/metrics | head
   # Confirm authenticated upload works (incurs 1 real Sarvam call ONLY if explicitly run):
   curl -fsS -H "Authorization: Bearer <API_KEY>" -F "file=@sample.wav;type=audio/wav" https://<your-host>/api/v1/transcriptions
   ```

---

## 6. Updates & Rollback Procedures

### Deploying Updates
1. Retain the currently running image tag (`docker tag scalar-voice-engine:0.1.0 scalar-voice-engine:rollback-0.1.0`) and back up `services/voice-engine/.env.production` outside git.
2. Build/pull the new immutable tag (e.g., `VOICE_ENGINE_IMAGE_TAG=0.2.0`), run `./scripts/release-verify.sh 0.2.0`, and deploy:
   ```bash
   VOICE_ENGINE_IMAGE_TAG=0.2.0 docker compose -f compose.production.yaml up -d
   ```
3. Watch `docker compose -f compose.production.yaml ps` and logs (`docker compose -f compose.production.yaml logs --tail=50 voice-engine`) until `STATUS` becomes `(healthy)` and `/ready` reports `ready`.

### Rollback Procedure
1. Restore previous environment config if modified, and re-deploy the retained tag:
   ```bash
   VOICE_ENGINE_IMAGE_TAG=0.1.0 docker compose -f compose.production.yaml up -d
   ```
2. Verify `/health`, `/ready`, and authenticated `/metrics` return `200`.
3. **Cleaning Crashed-Container Temp Files:** Normally startup `cleanup_stale_files()` purges orphaned `aud_*` files older than `AUDIO_TEMP_RETENTION_SECONDS`. To clear crashed temp files immediately while `voice-engine` is stopped:
   ```bash
   docker compose -f compose.production.yaml stop voice-engine
   docker run --rm -v scalar_audio_tmp:/tmp/scalar-audio alpine find /tmp/scalar-audio -maxdepth 1 -type f -name 'aud_*' -delete
   docker compose -f compose.production.yaml start voice-engine
   ```

---

## 7. Day-2 Operations Runbook

- **View sanitized logs:** `docker compose -f compose.production.yaml logs -f --tail=100 voice-engine`
- **Check metrics:** `docker exec scalar-voice-engine-prod python -c "import os, urllib.request; r=urllib.request.Request('http://127.0.0.1:8000/metrics', headers={'X-API-Key': os.environ['VOICE_ENGINE_API_KEYS'].split(',')[0]}); print(urllib.request.urlopen(r).read().decode())"`
- **Check CPU, memory & disk usage:** `docker stats --no-stream scalar-voice-engine-prod` and `docker system df -v | grep scalar_audio_tmp`
- **Zero-downtime-within-restart API key rotation:**
  1. Append the new key (`VOICE_ENGINE_API_KEYS=old_key,new_key`), recreate `voice-engine`.
  2. Migrate callers to `new_key`.
  3. Remove `old_key` (`VOICE_ENGINE_API_KEYS=new_key`), recreate `voice-engine`.
- **Responding to Sarvam failures:**
  - `PROVIDER_QUOTA_EXCEEDED` (`502`): Inspect Sarvam billing quota; top up credits; verify `/ready` stays `200` (local config/storage).
  - `PROVIDER_RATE_LIMIT_ERROR` / `PROVIDER_UNAVAILABLE_ERROR` (`503`) or `PROVIDER_TIMEOUT_ERROR` (`504`): Inspect latency/error counts on `/metrics`, check Sarvam API status, and verify callers apply backoff (Voice Engine does not auto-retry).

---

## 8. Production Security & Release Readiness Checklist

| Item | Status | Evidence / Notes |
|---|---|---|
| Authentication enabled (`AUTH_ENABLED=true`) & fail-closed in `production` | **Verified** | Enforced in `config.py`; tested in `test_config.py` & live prod container (`AUTH_401_OK`) |
| Multiple API key rotation supported cleanly | **Verified** | Tested both `prod_key_alpha` and `prod_key_beta` on running prod container |
| `TRUSTED_PROXY_CIDRS` configured & XFF spoofing prevented | **Verified** | Verified in `test_security_and_rate_limiter.py` & `test_phase6_hardening.py` |
| TLS active on public reverse proxy | **Deferred** | Reference [voice-engine.conf](../../deploy/nginx/voice-engine.conf) ready; requires live VM & domain certs at deploy time |
| CORS restricted (`CORS_ALLOWED_ORIGINS` explicit, no `*` with credentials) | **Verified** | Validated in `config.py` & tested in `test_phase6_hardening.py` |
| Request body size (`26 MiB`) & upload timeout (`30s`) enforced | **Verified** | Verified `413 PAYLOAD_TOO_LARGE` in prod container & `408 UPLOAD_TIMEOUT` in integration tests |
| Rate limiting enabled (`InMemoryRateLimiter`) | **Verified** | Verified `429 RATE_LIMIT_EXCEEDED` and process-restart behavior |
| `/metrics` protected by API-key auth | **Verified** | Verified `401` unauthenticated / `200` authenticated in live prod container |
| Secrets excluded from image (`.env`, keys, tests, datasets, dev deps) | **Verified** | Built prod image (`68.25 MB`) verified: zero `.env`, `/app/tests`, `/app/evaluation`, `pytest`, or `ruff` |
| Non-root runtime (`appuser` UID `10001`), `read_only: true`, `cap_drop: ALL` | **Verified** | Verified `uid=10001` and `READ_ONLY_ROOTFS_OK` inside live prod container |
| No `--reload` in production command (`--workers 1 --no-server-header`) | **Verified** | Configured in `Dockerfile` & `compose.production.yaml` |
| Internal port `8000` not exposed publicly (`expose: ["8000"]` only) | **Verified** | `docker compose ps` showed `8000/tcp` internal only (no host port binding) |
| Dedicated temporary storage writable (`scalar_audio_tmp`) | **Verified** | Verified `TEMP_STORAGE_WRITABLE_OK` under `read_only: true` |
| Health (`/health`) & readiness (`/ready`) functioning without Sarvam spend | **Verified** | Verified `200 OK` + container `(healthy)` status + restart recovery |
| Logs sanitized (no keys, audio bytes, transcripts, or internal paths) | **Verified** | Tested in `test_phase6_hardening.py` & `test_phase7_fault_injection.py` |
| Docker resource limits applied (`mem_limit: 512m`, `cpus: 1.0`, `pids_limit: 128`) | **Verified** | Configured and booted in `compose.production.yaml` |
| Immutable rollback image tag retained & tested | **Deferred** | Tagging & CI workflow ready; registry push intentionally not performed without authorization |
