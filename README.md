# Vakyam — Just say it.

**Vakyam is a voice-first record keeper for India.** Shopkeepers, field workers and families speak naturally — in Hindi, Telugu, Tamil, English or a mix of them — and Vakyam turns that speech into structured records: a credit book (udhaar khata), shopping lists and survey forms.

> “रामू, दो किलो चीनी, अस्सी रुपये उधार। और लक्ष्मी ने पाँच सौ pay कर दिए।”
> → **Ramu +₹80 credit** (sugar 2 kg) · **Lakshmi −₹500 paid** · balances updated.

- **Live demo:** https://vakyam-esp.duckdns.org (sign up with any email; voice works over HTTPS)
- **Demo video (1:46):** https://youtu.be/LBz4I28HkRk
- **Pitch deck (PDF):** [pitch/Vakyam-Pitch-Deck.pdf](pitch/Vakyam-Pitch-Deck.pdf)

---

## Run it (one command)

**Prerequisite:** [Docker Desktop](https://www.docker.com/products/docker-desktop/) (or Docker Engine + Compose v2).

```bash
git clone https://github.com/PraneethKulukuri26/Vakyam-scaler.git
cd Vakyam-scaler
docker compose up --build
```

Open **http://localhost:3500**. The first build downloads the base images and takes about 3 minutes (internet needed); later starts take seconds.

- **No API keys or `.env` file are needed to start.** The app, sign-up, onboarding, workspaces, credit book, lists and forms library all open and work.
- Turning speech or free text into entries needs the AI keys; without them the app shows a clear message instead of failing, e.g. *“AI key not set. Add GEMINI_API_KEY to the root .env file to enable this feature.”*
- Stop with `Ctrl+C` or `docker compose down`. Add `-v` (`docker compose down -v`) to also wipe the saved data.

### Explore the ready-made demo account

On first start the stack creates a demo account full of sample data, so you can explore every feature without setting anything up. On the sign-in page tap **Use the demo account**, or sign in with:

| Email | Password |
|---|---|
| `demo@vakyam.app` | `VakyamDemo2026` |

It contains one workspace per use case:

| Workspace | What's inside |
|---|---|
| **Srinivas Kirana Store** | Credit book with 8 customers and ~20 entries over the last 10 days (Hindi, Telugu and English items, credits, payments, an advance), a shareable customer statement, and a *Restock from wholesaler* list |
| **Home Groceries** | *Weekly groceries*, *Diwali shopping* and *Medicine for Amma* lists, partly ticked off |
| **Anganwadi Survey – Kondapur** | Three household surveys (two submitted, one draft whose numbers don't add up, so follow-up questions show) and a custom *Child Nutrition & Growth Register* imported from an ODK-style XLSForm, with two filled forms |
| **Lakshmi Tailors** | Measurement forms for three customers (shirt, pant, blouse, kurta) |

Feel free to add your own entries. The demo is created only once and never overwritten; to start it fresh, run `docker compose down -v` and `docker compose up`. Set `DEMO_SEED_ENABLED=false` in `.env` to skip it.

### First steps in the app

1. Click **Get started**, enter any email or mobile number, then choose a password (8+ characters) — this creates a local account.
2. Answer the three short onboarding steps (language, work type) and click **Save Preferences & Continue**.
3. Create your first workspace: tap a quick pick such as **Main Shop**, then **Create Workspace**.
4. Inside the workspace:
   - **Credit book:** tap **+** → **Credit book**, then **Speak** or **Type instead** (e.g. *“Ramu 2 kg sugar 80 rupees on credit”*).
   - **List:** tap **Speak** at the bottom (e.g. *“2 kg rice, 1 litre oil”*).
   - **Survey form:** tap **+** → **Household survey**, or **Say what the form should ask** / **Photo or PDF of a paper form**.
   - Without API keys these show *“AI key not set…”* / *“Speech key not set…”*; everything else keeps working.

### Enable voice + AI (optional)

```bash
cp .env.example .env
# edit .env (project root) and set:
#   SARVAM_API_KEY=...   (speech-to-text, https://www.sarvam.ai)
#   GEMINI_API_KEY=...   (understanding, https://aistudio.google.com)
docker compose up -d --force-recreate
```

---

## What it does

| Product | What you do | What Vakyam does |
|---|---|---|
| **Credit book (udhaar khata)** | Say who took what, or who paid — in any mix of languages | Finds each customer, records credit/payment with items, updates balances, keeps the exact words as proof, one-tap **Undo** |
| **Asks instead of guessing** | Leave something out (“Ramesh took 1 kg sugar”) | Asks one short question (“How much did Ramesh take?”) — it never invents money amounts |
| **WhatsApp statements** | Tap **Share** on a customer | Sends a link; the customer opens their live statement in a browser — no app install |
| **Lists** | “2 kg rice, 1 litre oil, 6 eggs” | Builds or updates a shopping / stock / to-do list; tick items by voice |
| **Instant survey forms** | Describe the form out loud, **photo a paper form**, or import an **ODK / KoboToolbox / SurveyCTO XLSForm** | Builds a draft form (sections, repeating groups, field types) for a quick check, then field workers **fill it by speaking**; answers that don't add up get a follow-up question |

---

## Architecture

```text
 Browser (phone or desktop)
        │  http://localhost:3500
        ▼
 ┌──────────────────────────┐        ┌──────────────────────────────────────────┐
 │ web  (nginx)             │  /api  │ voice-engine  (FastAPI, Python 3.11)     │
 │ React + Vite build       ├───────▶│ audio validation · STT orchestration     │
 │ apps/landing-page        │        │ credit book · lists · forms · auth       │
 └──────────────────────────┘        │ SQLite on a Docker volume                │
                                     └───────┬──────────────────────┬───────────┘
                                             │ adapter              │ adapter
                                             ▼                      ▼
                                   Speech-to-text            Language understanding
                                   Sarvam saaras (STT)       Google Gemini (structured JSON)
```

- **Provider-independent:** STT and LLM providers sit behind adapter interfaces (`voice_engine/adapters/outbound/`), so a vendor can be swapped without touching the apps.
- **Structured validation:** every AI result is validated against a schema before anything is written; money is never guessed.
- **Graceful without keys:** missing keys produce a 503 “not configured” response, never a crash.
- Only port **3500** is published (set `WEB_PORT` in `.env` to change it); the API is reachable through it at `/api/v1/...`.

Deeper design notes: [docs/architecture](docs/architecture/overview.md) · [Voice Engine](docs/architecture/voice-engine.md) · [ADRs](docs/architecture/architectural-decisions.md) · [Roadmap](docs/architecture/implementation-roadmap.md)

---

## Project structure

```text
.
├── docker-compose.yml          # ← one-command start: web (port 3500) + voice-engine
├── Dockerfile                  # voice-engine image (production + development targets)
├── apps/landing-page/          # React web app (Dockerfile + nginx.conf)
├── services/voice-engine/      # FastAPI backend (+ tests, evaluation datasets)
├── compose.dev.yaml            # backend dev stack with hot reload (API on :8000)
├── compose.production.yaml     # hardened production stack
├── deploy/nginx/               # reverse-proxy config for a VM deployment
├── docs/                       # architecture, ADRs, deployment, research
├── stt-benchmark/              # standalone Sarvam vs Groq STT benchmark (not used at runtime)
├── pitch/                      # pitch deck source (deck.html) and PDF (node pitch/build.mjs)
└── video/                      # scripts that produced the demo video from the real app
```

---

## Configuration

There is **one** environment file for the whole project: `.env` at the repo root. [`.env.example`](.env.example) lists **every** variable the project reads, with its default value and placeholder keys. All settings have safe defaults — copy [`.env.example`](.env.example) to `.env` only if you want to add keys or change something. Both `docker-compose.yml` and `compose.dev.yaml` read it; the app starts fine without it.

| Variable | Default | Purpose |
|---|---|---|
| `SARVAM_API_KEY` | _(empty)_ | Speech-to-text. Without it, voice input replies “not configured”. |
| `GEMINI_API_KEY` | _(empty)_ | Credit book / list / form understanding. |
| `SARVAM_MODEL` | `saaras:v4` | STT model. |
| `GEMINI_MODEL` | see `.env.example` | LLM model. |
| `AUTH_ENABLED` | `false` | API-key protection for the engine's own API. |
| `RATE_LIMIT_REQUESTS` | `60` per minute | Per-client rate limit. |

Production deployments use `.env.production` at the root (template: [`.env.production.example`](.env.production.example)) via `compose.production.yaml`.

---

## Development

```bash
# Backend with hot reload (API + Swagger at http://localhost:8000/docs)
docker compose -f compose.dev.yaml up --build -d

# Frontend dev server (proxies /api to :8000)
npm --prefix apps/landing-page install
npm --prefix apps/landing-page run dev        # http://localhost:5173

# Tests and lint (inside the dev container)
docker compose -f compose.dev.yaml exec voice-engine pytest
docker compose -f compose.dev.yaml exec voice-engine ruff check .
```

Both stacks use the same Compose project name, so stop one (`docker compose down`) before starting the other.

---

## What it depends on

| Dependency | Used for | If it gets expensive or goes down |
|---|---|---|
| **Sarvam** (saaras STT) | Indian-language and code-mixed speech-to-text | Swap the STT adapter (e.g. Groq Whisper — see `stt-benchmark/`); typed input keeps working |
| **Google Gemini** (Flash Lite) | Turning text into validated, structured actions | Swap the LLM adapter; schemas and validation stay the same |
| **SQLite** | Local storage on a Docker volume | Repository interfaces allow moving to Postgres |

---

## Troubleshooting

- **Build fails with `lookup registry-1.docker.io: no such host`:** Docker Desktop's network was not ready (common right after Docker starts). Wait a few seconds and run `docker compose up --build` again.
- **Port 3500 already in use:** create a `.env` with e.g. `WEB_PORT=3600` (or copy `.env.example` and edit `WEB_PORT`), then run `docker compose up -d` again.
- **Voice says “not configured”:** add keys as described in *Enable voice + AI*, then `docker compose up -d --force-recreate`.
- **Microphone blocked:** browsers only allow the mic on `localhost` or HTTPS — open the app via `http://localhost:3500`, not a LAN IP.
