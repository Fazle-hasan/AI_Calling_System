# Tech Stack

> **Active implementation correction, June 4, 2026:** outbound live calls use
> Twilio Media Streams + Pipecat + Gemini Live native audio. Vapi sections below
> describe the previous intended migration. See Decision 15.

Every technology used and the reason it was chosen over alternatives.

## Voice pipeline — Vapi (bundled platform)

The live-call stack — telephony, STT, LLM, TTS, VAD, barge-in, recording — runs entirely inside **Vapi**. We configure an Assistant in the Vapi dashboard (system prompt, model, voice, transcriber) and trigger calls via `POST /call`. Vapi posts transcript / status / end-of-call events back to `POST /vapi/webhook`.

- **Why:** removes ~10 files of pipecat orchestration + transport code, plus a second venv we maintained just to dodge a protobuf conflict (`pipecat-ai` needed `protobuf>=6`, `google-genai` needed `<6`). Single dashboard for telephony + voice models. Built-in barge-in, VAD, recording, function calling.
- **Trade-off:** Vapi adds a per-minute platform fee on top of the underlying STT/LLM/TTS provider costs (the same reason we previously *rejected* it — see [`07-decisions.md`](./07-decisions.md) Decision 14 for why we reversed course).

**Inside the assistant config (we don't manage these directly):**
- STT: Deepgram Nova-3 recommended for Indian English (Vapi exposes many providers).
- LLM: pick per assistant — GPT-4o-mini, Gemini, Claude Haiku, etc.
- TTS: pick per assistant — ElevenLabs, Cartesia, PlayHT, Smallest.ai, Deepgram Aura.

**Multiple voices for A/B testing:** create multiple Vapi assistants, map them via `VAPI_ASSISTANT_OVERRIDES` env var (JSON dict of provider label → assistantId). The dashboard's voice toggle picks the right one.

## Post-call AI — Gemini 2.5 Flash Lite

- **Why:** the qualifier runs *after* the call ends, on the stored transcript. Cheap, fast, structured-JSON-friendly via `response_schema`. Same model is reused by the browser-chat agent and the `/transcribe` batch endpoint.
- **Pricing (Apr 2026):** $0.10/M input, $0.40/M output. Audio in: $0.30/M tokens (~₹0.017 per minute of audio).
- **SDK:** `google-genai` (the modern one; `google-generativeai` is deprecated).
- **Deprecation note:** old `gemini-2.0-flash` shuts off **June 1, 2026** — we use `gemini-2.5-flash-lite` as the drop-in replacement.

## Backend

| Component | Choice | Why |
|---|---|---|
| Web framework | **FastAPI** + Uvicorn | Async-native, Pydantic-driven validation, OpenAPI auto-docs |
| Validation | **Pydantic v2** | Strict types, JSON schema generation |
| Settings | **pydantic-settings** | `.env` loading with multi-path search, soft validation |
| Database client | **supabase-py** + `asyncpg` (planned) | REST client now; raw asyncpg for hot paths later |
| Vapi client | **httpx** | Plain REST against `api.vapi.ai` — no provider SDK needed |
| LLM SDK | **google-genai** | Modern SDK; old `google-generativeai` deprecated |
| Logging | **loguru** | Structured + rotating; sinks to `app.log`, `error.log`, `calls.jsonl` |
| HTTP client | **httpx** | Async-native, used everywhere |

## Frontend

| Component | Choice | Why |
|---|---|---|
| Framework | **Next.js 14** (App Router) | React + SSR + great DX |
| Styling | **Tailwind CSS** | Fast, dark theme in `app/globals.css` |
| Components | **lucide-react** + custom (no shadcn) | Light dep tree |
| Data | **@tanstack/react-query** | Auto-refetch, caching |
| HTTP | **axios** | Easy multipart uploads |
| Charts | **recharts** | Used on dashboard |
| Notifications | **sonner** | Modern toast lib |
| File upload | **react-dropzone** | CSV upload UX |

## Database — Supabase Postgres

- Free tier handles MVP volume.
- Schema: `candidates`, `calls`, `transcripts`, `lead_qualifications`, `call_batches`, `call_batch_items`, plus a `v_daily_call_stats` view.
- See `supabase/migrations/001_init.sql` and `002_plivo_to_vapi.sql`.

## Infra

| Layer | Choice | Why |
|---|---|---|
| Containerization | **Docker** + docker-compose | Single command up |
| Hosting (production) | **Hetzner CX22** or **DO BLR1** | Cheap, low-latency to India |
| Public URL (dev) | **ngrok** or **cloudflared** | Needed so Vapi can POST webhooks to us |
| Monitoring (planned) | OpenTelemetry → Prometheus+Grafana, Loki, Sentry | All in architecture diagram |

## Why we did NOT choose

| Tool | Reason for rejection |
|---|---|
| Self-orchestrated stack (Plivo + Pipecat + Deepgram + Gemini + Smallest TTS) | Removed in the Vapi migration — see Decision 14. Saved ~10 files of glue code and the dual-venv protobuf workaround. |
| OpenAI Realtime API (direct) | Vapi can wrap it, but using it directly forfeits voice provider flexibility |
| LangChain / LangGraph | Overkill for one qualifier prompt |
| Twilio | If we ever need a phone-number provider directly, Plivo is cheaper in India — but Vapi handles this via its number layer |
| MongoDB / Firebase | Postgres relational model fits perfectly |
| Vercel-hosted backend | Webhook handler is fine on serverless, but we already package as Docker |
