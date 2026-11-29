# Indian Languages STT Benchmarking Tool

An independent, reproducible Python benchmarking tool to evaluate **Sarvam AI (`saaras:v4`)** and **Groq (`whisper-large-v3-turbo`)** side-by-side on the exact same audio input for Indian-language speech, regional accents, and code-mixed conversations.

---

## 1. Project Objective

Evaluate and compare STT transcription quality, language detection, and API latency between:

1. **Sarvam AI — Saaras v4** (`model="saaras:v4"`, `mode="transcribe"`)
2. **Groq — Whisper Large v3 Turbo** (`model="whisper-large-v3-turbo"`, `response_format="verbose_json"`, `temperature=0.0`)

Both providers receive the **exact same audio file**, run **sequentially**, preserve **raw unmodified transcripts**, and isolate failures so that one provider failing never stops the other.

---

## 2. Architecture

```text
stt-benchmark/
├── benchmark.py               # CLI entrypoint (argparse)
├── requirements.txt           # Dependencies
├── .gitignore                 # Excludes .env, results/*, samples/*
├── config/
│   └── settings.py            # Environment & provider constraint configuration
├── providers/
│   ├── base.py                # Unified BaseSTTProvider & TranscriptionResult schema
│   ├── sarvam_provider.py     # Sarvam Saaras v4 official SDK adapter
│   └── groq_provider.py       # Groq Whisper Large v3 Turbo official SDK adapter
├── benchmark/
│   ├── metrics.py             # Levenshtein WER & CER (Unicode/Indic-safe)
│   ├── runner.py              # Sequential execution, timing, JSON/MD saving
│   └── report.py              # Terminal comparison table & Markdown generator
├── utils/
│   ├── audio.py               # Validation, metadata extraction, SHA-256, optional ffmpeg prep
│   └── file_utils.py          # File I/O, hashing, and secret redaction
├── samples/                   # Place local test audio & .txt references here
├── results/                   # Generated benchmark_<timestamp>.json & .md
└── tests/                     # Mocked pytest unit & integration tests
```

Key design principles:
- **Provider isolation:** `SarvamProvider` and `GroqProvider` are independent adapters implementing `BaseSTTProvider.transcribe(...)` and returning a standardized `TranscriptionResult`.
- **No silent audio mutation:** Input audio is validated and hashed (`SHA-256`) without trimming, resampling, or converting. Optional conversion (`--preprocess-wav`) is explicit and preserves the original file.
- **No transcript normalization/translation:** Raw transcripts are preserved; speech is transcribed in the spoken language.
- **Secret safety:** API keys are loaded via `.env` / environment variables and are never logged or serialized into results.

---

## 3. Installation

Requires **Python 3.10+**.

```bash
cd stt-benchmark
python -m venv .venv
```

Activate the virtual environment:
- **Windows (PowerShell):**
  ```powershell
  .venv\Scripts\Activate.ps1
  ```
- **macOS / Linux:**
  ```bash
  source .venv/bin/activate
  ```

Install dependencies:

```bash
pip install -r requirements.txt
```

---

## 4. API-Key Configuration

Keys are read from the project-root `.env` (copy the root `.env.example` to `.env`) — set `SARVAM_API_KEY` and `GROQ_API_KEY` there:

```env
SARVAM_API_KEY=your_sarvam_api_key
GROQ_API_KEY=your_groq_api_key
```

> `.env` is excluded from Git via `.gitignore`. Never commit API keys or paste them into command outputs or report files.

If one API key is missing, the tool prints a clear warning, records `MissingCredentials` for that provider, and still executes the other provider.

---

## 5. How to Run the Benchmark

### Option A: Voice Recorder Web UI

Launch the local web interface to record directly from your microphone (encoded as 16 kHz mono WAV), optionally enter a ground-truth reference transcript, and view the side-by-side comparison immediately:

```bash
python app.py
```

Open `http://127.0.0.1:8000/` in your browser (it opens automatically unless `--no-browser` is passed). Recordings are saved unchanged in `samples/recordings/`, and reports are saved in `results/`.

### Option B: Command-Line Interface (CLI)

Run with automatic language detection (default):

```bash
python benchmark.py samples/test_audio.wav
```

Specify a spoken language hint (mapped automatically to Sarvam BCP-47 like `te-IN` and Groq ISO-639-1 like `te`):

```bash
python benchmark.py samples/test_audio.wav --language te
python benchmark.py samples/test_audio.wav --language ml
python benchmark.py samples/test_audio.wav --language hi
```

Include a UTF-8 ground-truth reference transcript for WER and CER:

```bash
python benchmark.py samples/test_audio.wav --reference samples/test_audio.txt
```

View all options:

```bash
python benchmark.py --help
```

Optional flags:
- `--mode {transcribe,verbatim,codemix,translit}` — Sarvam transcription mode (default: `transcribe`).
- `--output-dir PATH` — Custom output directory (default: `results/`).
- `--preprocess-wav` — Explicitly convert audio to 16 kHz mono PCM WAV (requires `ffmpeg` on `PATH`), leaving the original file untouched and submitting the converted WAV to both providers.

---

## 6. Supported Audio Formats and Restrictions

Accepted formats supported by both providers:
- Primary formats: **WAV, MP3, M4A, FLAC**
- Additional mutually supported formats: **OGG, WEBM, MP4**

Provider limits enforced before submission (without silent truncation):
- **Sarvam AI Synchronous REST (`/speech-to-text`):** Maximum **30 seconds** duration per request (and 25 MB payload guard). Files exceeding 30 seconds are reported cleanly as `AudioConstraintExceeded` instead of being silently truncated.
- **Groq Whisper REST (`/audio/transcriptions`):** Maximum **25 MB** direct upload size (Free Tier limit; Developer Tier supports up to 100 MB).

---

## 7. Supplying a Reference Transcript

Create a UTF-8 `.txt` file containing the exact spoken reference text (in the target script, e.g., Telugu, Malayalam, Hindi, or code-mixed text) and pass it via `--reference`:

```bash
python benchmark.py samples/telugu_clip.wav --language te --reference samples/telugu_clip.txt
```

If no reference transcript is supplied (or if the reference file is empty), WER and CER are displayed as `N/A` rather than `0`.

---

## 8. Explanation of WER and CER

- **Word Error Rate (WER):**
  $$\text{WER} = \frac{S + D + I}{N_{\text{words}}}$$
  where $S$ = substitutions, $D$ = deletions, $I$ = insertions, and $N_{\text{words}}$ = number of words in the reference transcript.
- **Character Error Rate (CER):**
  $$\text{CER} = \frac{S_c + D_c + I_c}{N_{\text{chars}}}$$
  computed over characters using Levenshtein edit distance. CER is especially informative for agglutinative Indian languages (such as Malayalam, Telugu, and Tamil) and mixed-script text where minor inflectional or spacing differences inflate WER.

Both metrics preserve raw transcript casing, punctuation, and Indic script characters (only applying Unicode NFC canonicalization and whitespace trimming for CER).

---

## 9. How Results Are Saved

Each run generates two timestamped files in `results/`:

- `results/benchmark_<timestamp>.json` — Complete machine-readable record containing `test_id`, `timestamp`, `audio_filename`, `audio_sha256`, `audio_metadata`, `language_config`, `timing` (preprocessing vs API request latencies vs total elapsed), per-provider results, raw provider metadata, WER/CER breakdowns, and error details if a request failed.
- `results/benchmark_<timestamp>.md` — Human-readable report containing run metadata, timing breakdown, comparison table, full transcripts, and a **Manual Evaluation** checklist covering:
  - Correctly recognised words
  - Incorrectly recognised words
  - Names and locations
  - Numbers and quantities
  - Code-switching
  - Accent-related errors
  - Missing words
  - Hallucinated words

---

## 10. Running Automated Tests

Tests use mocked provider clients and do not require API keys or make network calls:

```bash
pytest -v
```

---

## 11. Known Limitations

- **Latency variability:** API latency varies based on network conditions, provider load, audio duration, and server location.
- **Sarvam synchronous 30-second cap:** The synchronous REST endpoint only accepts clips up to 30 seconds. Longer recordings require Sarvam's asynchronous Batch API or Streaming API, which are outside this initial synchronous benchmark.
- **Groq language codes:** Whisper accepts ISO-639-1 two-letter codes; some regional languages supported by Sarvam (e.g., Odia/`od-IN` or Santali/`sat-IN`) may not be explicitly listed in Groq's language parameter enum when specifying `--language`.
- **No keyterm prompting by default:** Keyterms are intentionally omitted in baseline runs so both providers are compared fairly out of the box.
