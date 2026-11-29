# Scalar Voice Engine — Testing Strategy & STT Evaluation Framework (Phase 7)

## 1. Seven-Category Testing Architecture

Tests under [`services/voice-engine/tests/`](../../services/voice-engine/tests/) and evaluation tooling under [`services/voice-engine/evaluation/`](../../services/voice-engine/evaluation/) execute cleanly inside Docker Compose without paid network calls by default:

1. **Unit Testing (`tests/unit/`, `@pytest.mark.unit`)**: Audio validation/metadata/storage, provider adapter construction & error mapping, transcription orchestration, security/rate limiting, and WER/CER math.
2. **Integration Testing (`tests/integration/test_phase7_e2e_workflow.py`, etc., `@pytest.mark.integration`)**: Full HTTP multipart ingestion -> domain capability checks -> deterministic fake `STTProvider` -> canonical JSON response -> temporary storage deletion.
3. **API Contract Testing (`tests/integration/test_transcriptions_api.py`, `@pytest.mark.contract`)**: Request validation, canonical response/error schemas (`400`, `401`, `408`, `413`, `415`, `422`, `429`, `500`, `502`, `503`, `504`), and `X-Request-ID` headers.
4. **Architecture Regression Testing (`tests/architecture/test_architecture_invariants.py`, `@pytest.mark.architecture`)**: AST dependency checks (`domain/`, `application/`, inbound vs outbound isolation), schema leakage prevention, centralized provider wiring, application-owned temp cleanup, and circular-import graph checks.
5. **Security & Reliability Testing (`tests/integration/test_phase6_hardening.py`, `tests/integration/test_phase7_fault_injection.py`, `@pytest.mark.security_reliability`)**: API-key constant-time checks, proxy-aware rate limiting, upload body size & reception timeouts, fault injection (429, 402, 5xx, invalid JSON, timeout, disk error, cancellation), restart resets, and zero log leakage.
6. **Performance Benchmarking (`tests/performance/test_phase7_performance.py`, `@pytest.mark.performance`)**: Single-container deterministic fake-provider measurements of ingestion latency, processing latency, RTF, `tracemalloc` peak memory, CPU time, temp disk peak usage, concurrent bursts, and oversized rejection overhead.
7. **STT Quality Evaluation (`evaluation/`, `tests/evaluation/`, `@pytest.mark.evaluation`)**: Manifest validation, configurable WER/CER/RTF computation, language/condition grouping, fake-provider offline runner, opt-in live Sarvam gate (`@pytest.mark.live_provider`), and JSON/CSV/Markdown reporting.

`stt-benchmark/` remains an independent benchmark project at the repository root and is preserved untouched.

---

## 2. Evaluation Dataset Manifest Format

Manifests support **JSON** (`samples` array) and **JSONL** (optional header metadata JSON object + per-sample JSON lines). Each sample defines:

- `sample_id` (unique non-empty identifier)
- `audio_path` (strictly relative path inside manifest root; `..` traversal rejected)
- `audio_format` (`wav`, `mp3`, `m4a`, `flac`)
- `duration_ms` (`> 0`)
- `language` (e.g., `te`, `hi`, `ta`, `kn`, `ml`, `en`, `hi-en`, `te-en`)
- `dialect` *(optional)*
- `recording_condition` *(optional, e.g. `clean_synthetic`, `noisy`, `telephony`)*
- `mode` (`transcribe`, `verbatim`, `codemix`, `translit`, `translate`)
- `is_code_mixed` (`bool`) & `expected_languages` *(optional array)*
- `reference_transcript` (preserved verbatim; never auto-translated)
- `notes` *(optional)*

---

## 3. Dataset Provenance & Privacy Rules

- The built-in [`dev_fixture`](../../services/voice-engine/evaluation/datasets/dev_fixture/manifest.json) (`is_synthetic_fixture: true`, `CC0-1.0`) consists strictly of programmatically synthesized 16 kHz mono PCM WAV files paired with reference strings across Telugu, Hindi, Tamil, Kannada, Malayalam, English, Hinglish, and Tenglish.
- **Zero private recordings, copyrighted datasets, or API keys** are stored in the repository.
- Synthetic fixture outputs verify schema, Unicode normalization, pipeline execution, and reporting mechanics only; **do not claim real-world speech recognition accuracy from synthetic fixtures**.

---

## 4. Metric Definitions & Normalization Policy

- **Word Error Rate (WER):** `WER = (S + D + I) / N` where `S` = substitutions, `D` = deletions, `I` = insertions, and `N` = reference word count. Empty references (`N = 0`) return `rate = None` (never divide by zero); non-empty references with empty hypotheses yield `WER = 1.0` (`D = N`).
- **Character Error Rate (CER):** Same edit-distance formulation computed over Unicode characters (`S_c`, `D_c`, `I_c`, `N_c`).
- **Real-Time Factor (RTF):** `processing_latency_ms / audio_duration_ms` (`None` if duration `<= 0`).
- **Raw vs Normalized Views:** Both metrics are reported separately on every run:
  - `RAW_PRESET`: Applies Unicode `NFC` canonicalization and collapses whitespace (`lowercase=False`, `strip_punctuation=False`, `normalize_digits="none"`), preserving casing, punctuation, numerals, and code-mixed scripts.
  - `NORMALIZED_PRESET`: Applies `NFC`, lowercasing, Unicode punctuation category stripping (`P*`), and whitespace collapsing. Non-ASCII digit conversion (`normalize_digits="ascii"`) is opt-in.
- Code-mixed (`codemix`), transliteration (`translit`), and translation (`translate`) samples preserve their explicit `mode` counts so translation/transliteration runs are never conflated with ordinary transcription WER.

---

## 5. Docker Compose Commands

Run from `D:\Praneeth_works\Hackerthon\scalar`:

```powershell
# Full Voice Engine suite (skips opt-in paid live tests by default)
docker compose exec -T voice-engine pytest -v

# Individual categories
docker compose exec -T voice-engine pytest tests/unit -v
docker compose exec -T voice-engine pytest tests/integration/test_phase7_e2e_workflow.py -v
docker compose exec -T voice-engine pytest -m architecture -v
docker compose exec -T voice-engine pytest -m security_reliability -v
docker compose exec -T voice-engine pytest -m performance -s -v
docker compose exec -T voice-engine pytest -m evaluation -v

# Linting & formatting
docker compose exec -T voice-engine ruff check .
docker compose exec -T voice-engine ruff format --check .

# Validate evaluation manifest and run offline fake-provider evaluation
docker compose exec -T voice-engine python -m evaluation.cli validate --manifest evaluation/datasets/dev_fixture/manifest.json
docker compose exec -T voice-engine python -m evaluation.cli run --manifest evaluation/datasets/dev_fixture/manifest.json --output-dir /tmp/scalar-eval-reports
```

### Opt-In Live Sarvam Evaluation & Tests

Live API tests and evaluation are strictly opt-in, incur upstream quota usage, and are never triggered automatically:

```powershell
# Opt-in Sarvam integration smoke test
docker compose exec -T -e RUN_REAL_PROVIDER_TESTS=1 -e SARVAM_API_KEY=<key> voice-engine pytest tests/integration/test_sarvam_integration.py -v

# Opt-in live evaluation (use --max-samples to cap spend on larger corpora)
docker compose exec -T -e RUN_LIVE_EVALUATION=1 -e SARVAM_API_KEY=<key> voice-engine python -m evaluation.cli run --manifest <manifest.json> --live --max-samples 5 --output-dir /tmp/scalar-live-eval
```

---

## 6. Performance Methodology & Limitations

- Performance benchmarks measure single-container framework overhead (`AudioIngestionService`, `TranscriptionService`, FastAPI ASGI middleware stack, memory allocations via `tracemalloc`, process CPU time, and temporary disk lifecycle) using `_ZeroWaitFakeProvider`.
- **Fake-provider latency and RTF must never be mixed with live Sarvam network latency or real speech accuracy.**
- Single-container concurrency benchmarks (`asyncio.gather`) verify request isolation and cleanup within one worker process and do not claim multi-instance horizontal scalability.
