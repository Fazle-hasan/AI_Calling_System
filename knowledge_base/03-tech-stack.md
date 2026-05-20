# Tech Stack

Every technology used and the reason it was chosen over alternatives.

## Voice & AI services

### Telephony — Plivo

- **Why:** cheapest India outbound rate (₹0.74/min); native AudioStream WebSocket; cheap DIDs (₹250/mo).
- **Alternatives considered:**
  - Twilio: 30%+ more expensive in India, similar features.
  - Telnyx: similar pricing; planned as a failover at scale (architecture has it).
  - Exotel / Knowlarity / Ozonetel: Indian-native, deeper IVR features, but lock-in and pricier per-minute.
- **Verdict:** Plivo for primary; Telnyx for failover when scaling.

### STT — Deepgram Nova-3 (primary), Gemini Live (fallback)

- **Why Deepgram:** lowest latency (<200ms), best Indian-English accuracy, $0.0077/min (₹0.65/min PAYG).
- **Why Gemini fallback:** single-provider stack option; saves having to manage another API key; comparable cost (~₹0.49/min raw audio in).
- **Alternatives considered:**
  - Whisper (OpenAI): higher latency, more expensive.
  - AssemblyAI: similar price to Deepgram but worse Indian-English.
  - Smallest.ai Pulse Realtime: ₹0.68/min, slightly more than Deepgram, but kept as a future option.
- **Verdict:** Deepgram default; Gemini auto-fallback if Deepgram key missing.

### LLM — Gemini 2.5 Flash Lite

- **Why:** native audio support (lets us replace STT with same vendor if needed), $0.10/M input + $0.40/M output (cheapest reliable LLM), drop-in replacement for the deprecated 2.0-flash.
- **Alternatives considered:**
  - GPT-4o-mini: $0.15/$0.60 per M, similar cost, no native audio.
  - Llama 3.x via Groq: cheaper still but less reliable function calling for our qualifier JSON schema.
  - Claude Haiku: more expensive ($0.25/$1.25), better at long context (overkill here).
- **Verdict:** Gemini Flash Lite. Both the live conversation AND post-call qualifier use the same model.
- **Deprecation note:** `gemini-2.0-flash` shuts off **June 1, 2026**. Migrated to `gemini-2.5-flash-lite` (same price, drop-in).

### TTS — Smallest.ai Lightning V2 (primary), Deepgram Aura-2 (fallback)

- **Why Smallest.ai:** cheapest TTS at ₹1.70/1k chars; native Indian voices (`emily`, `arjun`, `diya`, `raj`, `isha`); ~100ms latency.
- **Why Aura fallback:** if Smallest.ai is down/unset and Deepgram is configured anyway (since it's our STT), we get free fallback.
- **Alternatives considered:**
  - ElevenLabs Flash v2.5: $0.05/1k chars (₹4.25), 75ms latency, best voice quality. Worth premium for VIP candidates only.
  - Google Cloud TTS: not free, separate billing, less natural for Indian English.
  - Azure TTS: comparable, more setup.
- **Verdict:** Smallest.ai for default; ElevenLabs as future opt-in for hot leads only.

## Voice pipeline orchestration

### Pipecat (Python)

- **Why:** open-source real-time voice pipeline, supports our entire stack out of the box, handles VAD + barge-in + interruption detection.
- **Alternatives considered:**
  - LiveKit Agents (Python or JS): comparable, heavier deployment, requires LiveKit infra.
  - Custom code with raw WebSockets: too much work for too little gain.
  - Vapi / Retell AI / Bland AI: managed platforms, ₹0.05-0.20/min platform fee on top of provider costs (negates our savings).
- **Verdict:** Pipecat in Python. Pinned to `0.0.108`. Lazy-imported (separate venv) due to protobuf conflict with `google-genai`.

## Backend

| Component | Choice | Why |
|---|---|---|
| Web framework | **FastAPI** + Uvicorn | Async-native, websocket support, Pydantic-driven validation, OpenAPI auto-docs |
| Validation | **Pydantic v2** | Strict types, json schema generation, plays nice with FastAPI |
| Settings | **pydantic-settings** | `.env` loading with multi-path search, soft validation |
| Database client | **supabase-py** + `asyncpg` (planned) | REST client now; raw asyncpg for hot paths later |
| Telephony SDK | **plivo** (official) | Plivo XML helpers + REST client |
| LLM SDK | **google-genai** (NOT `google-generativeai`!) | Modern SDK; old one deprecated |
| Logging | **loguru** | Better than stdlib; structured + rotating; sinks to `app.log`, `error.log`, `calls.jsonl` |
| Audio handling | **audioop** (stdlib) | μ-law ↔ PCM conversion, sample-rate change |
| HTTP client | **httpx** | Async-native, used by Smallest.ai TTS service |

## Frontend

| Component | Choice | Why |
|---|---|---|
| Framework | **Next.js 14** (App Router) | React + SSR + great DX, Vercel-ready |
| Styling | **Tailwind CSS** | Fast, dark theme baked in `app/globals.css` |
| Components | **lucide-react** icons + custom (no shadcn) | Kept dependency tree light |
| Data | **@tanstack/react-query** | Auto-refetch, caching, the only sane choice |
| HTTP | **axios** | Easy, supports FormData uploads cleanly |
| Charts | **recharts** | Lightweight; used on dashboard |
| Notifications | **sonner** | Modern toast lib |
| File upload | **react-dropzone** | CSV upload UX |

## Database — Supabase Postgres

- Free tier handles MVP volume.
- Schema: `candidates`, `calls`, `transcripts`, `lead_qualifications`, `call_batches`, `call_batch_items`, plus a `v_daily_call_stats` view.
- See `supabase/migrations/001_init.sql`.
- Row-level security + Auth available later for multi-tenant.

## Infra

| Layer | Choice | Why |
|---|---|---|
| Containerization | **Docker** + docker-compose | Single command up; Dockerfiles in backend/ and frontend/ |
| Hosting (production) | **Hetzner CX22** (Germany) or **DO BLR1** (Bangalore) | Cheap, low-latency to India |
| Public URL (dev) | **ngrok** or **cloudflared** | Required for Plivo to reach our webhooks |
| Monitoring (planned) | OpenTelemetry → Prometheus+Grafana, Loki, Sentry | All in architecture diagram |
| CI/CD (planned) | GitHub Actions → ArgoCD/Flux | Architecture has it; not implemented yet |

## Why we did NOT choose

| Tool | Reason for rejection |
|---|---|
| OpenAI Realtime API | $0.06/min audio in + $0.24/min audio out — 30× more expensive than our stack |
| Whisper.cpp self-hosted | GPU costs > savings at our volume; ops overhead |
| LangChain / LangGraph | Overkill for one prompt; another moving part to maintain |
| Celery | RabbitMQ/Redis Streams cleaner for our needs; smaller dep |
| Flask | FastAPI strictly better for async + websockets |
| MongoDB / Firebase | Postgres relational model fits perfectly; better tooling |
| Twilio | 30% more expensive in India |
