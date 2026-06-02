# Architecture Summary

> **⚠️ STALE (June 2026).** The diagrams and component table below describe the pre-Vapi self-orchestrated stack (Plivo + Pipecat + Deepgram + Smallest.ai). After [Decision 14](./07-decisions.md#decision-14--replace-plivo--pipecat-with-vapi-full-platform-swap) the live call path collapses to:
>
> ```
> HR → Next.js → FastAPI → Vapi REST  → PSTN → candidate
>                  ▲                 ▼
>                  └── /vapi/webhook ◀── Vapi (status / transcript / end-of-call)
>                                          │
>                                          ▼ (background)
>                                   Gemini qualifier → Supabase
> ```
>
> The pipecat/transport/WebSocket layers in the legacy diagram below are gone. `docs/architecture.drawio` still needs to be redrawn.

> **Visual (legacy):** open `docs/architecture.drawio` in [draw.io](https://app.diagrams.net) for the detailed multi-layer diagram with capacity planning table — note it predates Decision 14.

## Core data flow — one outbound call

```
┌──────────────┐   ┌─────────┐   ┌──────────────┐   ┌─────────────────┐
│ HR clicks    │──▶│ Next.js │──▶│  FastAPI     │──▶│ Plivo REST API  │
│ "Call now"   │   │  UI     │   │  /calls/     │   │ (place_call)    │
└──────────────┘   └─────────┘   │  trigger     │   └────────┬────────┘
                                 │              │            │
                                 │ writes call  │            ▼
                                 │ row to PG    │   ┌────────────────┐
                                 └──────────────┘   │ Phone rings on │
                                                    │ candidate side │
                                                    └────────┬───────┘
                                                             │ answer
                                                             ▼
                                                    ┌────────────────┐
                                                    │ Plivo POSTs to │
                                                    │ /plivo/answer  │
                                                    └────────┬───────┘
                                                             │ XML <Stream>
                                                             ▼
                                                    ┌────────────────┐
                                                    │ Plivo opens    │
                                                    │ WebSocket to   │
                                                    │ /ws/plivo/{id} │
                                                    └────────┬───────┘
                                                             │ μ-law 8kHz
                                                             ▼
   ┌─────────────────────────────────────────────────────────────────┐
   │  Pipecat Pipeline (in voice worker)                             │
   │                                                                 │
   │  PlivoTransport.in → VAD → Deepgram STT → Gemini LLM →          │
   │   TTS (Smallest/Aura) → PlivoTransport.out                      │
   │                                                                 │
   │  Transcripts written to Postgres in real-time                   │
   └─────────────────────────────────────────────────────────────────┘
                                                             │ hangup
                                                             ▼
                                                    ┌────────────────┐
                                                    │ /plivo/hangup  │
                                                    │ → bg task →    │
                                                    │ qualifier.py   │
                                                    │ (Gemini JSON)  │
                                                    │ → save lead    │
                                                    └────────────────┘
```

## Layers (matches the draw.io diagram)

1. **Client** — HR browser (Next.js dashboard), candidate's phone (PSTN), optional ATS.
2. **Edge** — Cloudflare DNS+CDN, nginx/API Gateway, Plivo Cloud (multiple India DIDs).
3. **Application** — Frontend pods (Next.js), REST API (FastAPI, stateless), Voice Workers (Pipecat with sticky-session WS).
4. **Async** — Redis (cache), Job queue (RabbitMQ/Redis Streams), Beat scheduler, Dispatcher / Qualifier / Recording / Webhook workers.
5. **Data** — PgBouncer → Postgres primary → Read replica(s); Object storage (S3) for recordings; pgvector for RAG knowledge base.
6. **External AI/Telephony** — Deepgram, Gemini, Smallest.ai, Plivo, Telnyx (failover), DNCR/DND check.
7. **Observability** — OpenTelemetry → Prometheus+Grafana, Loki, Sentry, Alertmanager, Vault, Audit log.

## Key architectural patterns

### Lazy-loaded heavy dependencies
Pipecat is imported inside the WebSocket handler, not at module load. This means:
- Server boots even if pipecat isn't installed
- Pipecat lives in its own venv (`requirements-voice.txt`) to dodge protobuf conflicts with `google-genai`

### Provider fallback chain
- **STT:** `Deepgram` (if key) → `Gemini Live` (fallback) → fail
- **TTS:** `Smallest.ai` (if key) → `Deepgram Aura` (if Deepgram key) → fail
- All chosen by environment variables, no code changes needed.

### Stateless API + sticky voice workers
- REST API pods are stateless → easy horizontal scale by CPU/req-rate.
- Voice workers (WS audio) need session affinity → sticky-session at LB.
- One voice worker pod handles ~50 concurrent calls (CPU-bound on STT).

### Auto-fallback for keys
Settings has all keys as optional with defaults of `""`. Startup `validate_keys()` logs which integrations are missing. Endpoints that need an integration return clean 503 instead of crashing.

## Capacity targets

| Tier | Volume | Voice workers | Postgres | DIDs | Cost/mo |
|---|---|---:|---|---:|---:|
| MVP (today) | ~50 calls/day | 1 | Supabase free | 1 | ~₹10k |
| Mid | ~5,000 calls/day | 3-5 | Supabase Pro | 5-10 | ~₹1L |
| High | ~50,000 calls/day | 40-60 | Self-hosted PG + 2 replicas | 50-100 + Telnyx failover | ~₹9-10L |

Detail in `docs/architecture.drawio` (Capacity Targets table at bottom).

## What changes when you scale

- **Voice workers:** HPA on `concurrent_calls` metric. Add nodes; pod size 2 vCPU / 2 GB RAM.
- **Postgres:** vertical first; partition `transcripts` table by month; archive >6mo to S3 Glacier; add 1-2 read replicas for analytics.
- **DID pool:** round-robin across N numbers; per-DID hourly throttle to dodge carrier blocks; multi-provider failover (Plivo + Telnyx).
- **Region:** prefer BLR1 / Mumbai for sub-100ms RTT to Indian carriers.

## Component repo location

| Component | Path |
|---|---|
| FastAPI app | `backend/src/main.py` |
| Pipecat pipeline | `backend/src/agent/pipeline.py` |
| Plivo transport | `backend/src/agent/plivo_transport.py` |
| Custom Smallest.ai TTS | `backend/src/agent/tts_smallest.py` |
| Gemini STT module | `backend/src/agent/gemini_stt.py` |
| Lead qualifier | `backend/src/agent/qualifier.py` |
| Postgres schema | `supabase/migrations/001_init.sql` |
| Logging | `backend/src/logging_config.py` |
| Frontend dashboard | `frontend/app/page.tsx` |
| Frontend logs viewer | `frontend/app/logs/page.tsx` |
