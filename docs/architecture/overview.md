# Scalar Platform — Architecture Overview

## 1. Purpose

**Scalar** is a voice-first application platform built for Indian-language and code-mixed workflows across diverse real-world domains (household surveys, kirana stores, mechanic workshops, field operations, and voice-driven form filling).

The platform separates **speech recognition mechanics** from **vocabulary intelligence** and **domain/business workflows**, allowing multiple consumer applications to share a single, reliable Voice Engine without coupling to a specific STT vendor or web framework.

---

## 2. Long-Term Layered Architecture

```text
                Consumer Applications
         (Survey App, Kirana App, Mechanic App)
                         |
             Versioned API / Contracts
                         |
             Vocabulary Intelligence
         (Domain keyterms, bias dictionaries)
                         |
              Processing / Domain Logic
         (Form extraction, workflow state)
                         |
                  Voice Engine
    (Audio validation, orchestration, canonical output)
                         |
                 STT Provider Layer
        (Provider-independent STTProvider port)
                         |
              Sarvam / Other Providers
```

### Layer Responsibilities

1. **Consumer Applications:** Domain-specific mobile/web clients built for end users. They call versioned HTTP APIs and never interact with STT vendor SDKs.
2. **Versioned API / Contracts:** Stable public JSON/multipart contracts (`/api/v1/...`) that insulate clients from internal refactoring or vendor switches.
3. **Vocabulary Intelligence (Future Layer):** Supplies domain-specific keyterm hints or post-processing dictionaries without polluting the Voice Engine core.
4. **Processing / Domain Logic (Future Layer):** Interprets transcripts into structured actions (form fields, inventory items, inspection notes).
5. **Voice Engine (`services/voice-engine`):** Independently deployable service that accepts audio, validates media, delegates transcription via an abstract STT port, measures latency, and returns canonical transcription output + metadata.
6. **STT Provider Layer:** Outbound adapters implementing the Voice Engine's `STTProvider` contract (starting with Sarvam Saaras v4 in Phase 3).

---

## 3. Relationship to `stt-benchmark`

`stt-benchmark/` at the repository root is an **independent experimental evaluation tool** used to benchmark STT providers (Sarvam Saaras v4 vs Groq Whisper Large v3 Turbo) on sample audio. It is **not** imported by or packaged inside the Voice Engine runtime container.
