# Current Implementation State

> Snapshot as of April 29, 2026.

## What's wired and works

### Backend (FastAPI)

| Module | Status | File |
|---|:---:|---|
| HTTP server boots cleanly with no keys | ✅ | `src/main.py` |
| Health check `GET /health` | ✅ | `src/main.py` |
| Settings loads from `.env` (3 search paths) | ✅ | `src/config.py` |
| Startup `validate_keys()` logs missing integrations | ✅ | `src/config.py` |
| Supabase client (lazy, returns 503 if unconfigured) | ✅ | `src/db.py` |
| Candidates CRUD + CSV/XLSX upload (libphonenumber validation) | ✅ | `src/api/candidates.py` |
| Outbound call trigger | ✅ | `src/api/calls.py` |
| Batch call trigger | ✅ | `src/api/calls.py` |
| Plivo answer/hangup webhooks | ✅ | `src/api/calls.py` |
| Plivo inbound webhook (caller-ID lookup) | ✅ | `src/api/calls.py` |
| Lead listing + dashboard analytics | ✅ | `src/api/leads.py` |
| Logs API (tail/grep/by-call) | ✅ | `src/api/logs.py` |
| `/transcribe` endpoint (Gemini batch STT) | ✅ | `src/api/transcribe.py` |
| Logging system (loguru, files, JSON, request middleware) | ✅ | `src/logging_config.py` |
| Lead qualifier (Gemini → JSON schema) | ✅ | `src/agent/qualifier.py` |
| Audio-based qualifier (Gemini reads recording) | ✅ | `src/agent/qualifier.py::qualify_call_from_audio` |
| Gemini batch STT helper | ✅ | `src/agent/gemini_stt.py::transcribe_*` |
| Gemini Live STT class | ✅ | `src/agent/gemini_stt.py::GeminiLiveSTT` |
| System prompt + opening lines | ✅ | `src/agent/prompts.py` |
| Smallest.ai TTS Pipecat service | ✅ | `src/agent/tts_smallest.py` |
| Plivo ↔ Pipecat audio transport | ✅ | `src/agent/plivo_transport.py` |
| Voice pipeline (Pipecat) | ✅ | `src/agent/pipeline.py` |
| Pipecat lazy import (server boots without it) | ✅ | `src/agent/pipeline.py` |
| Provider fallback chain (Deepgram → Gemini Live, Smallest.ai → Aura) | ✅ | `src/agent/pipeline.py` |

### Frontend (Next.js 14)

| Page / feature | Status | File |
|---|:---:|---|
| Dashboard (KPIs + line chart + voice A/B bar chart) | ✅ | `app/page.tsx` |
| Upload CSV (drag-drop, validation, error display) | ✅ | `app/upload/page.tsx` |
| Candidates list (search, filter, batch select, voice toggle) | ✅ | `app/candidates/page.tsx` |
| Candidate detail (profile, history, call now) | ✅ | `app/candidates/[id]/page.tsx` |
| Calls list (live-updating) | ✅ | `app/calls/page.tsx` |
| Call detail (chat-style transcript, lead card, recording) | ✅ | `app/calls/[id]/page.tsx` |
| Leads (filterable grid) | ✅ | `app/leads/page.tsx` |
| Logs viewer (live tail, grep, structured calls table) | ✅ | `app/logs/page.tsx` |
| Sidebar navigation (lucide icons) | ✅ | `components/Sidebar.tsx` |
| Voice A/B toggle (Smallest.ai ↔ Deepgram Aura) | ✅ | `components/VoiceToggle.tsx` |
| Dark theme + glassmorphism cards | ✅ | `app/globals.css` |
| Auto-refresh on dashboards (every 2-15 sec) | ✅ | `@tanstack/react-query` |

### Infrastructure

| Item | Status | Where |
|---|:---:|---|
| Backend Dockerfile | ✅ | `backend/Dockerfile` |
| Frontend Dockerfile | ✅ | `frontend/Dockerfile` |
| `docker-compose.yml` (one-command up) | ✅ | root |
| Postgres schema migration | ✅ | `supabase/migrations/001_init.sql` |
| Daily/error log rotation | ✅ | `backend/src/logging_config.py` |
| Log gzip compression after rotation | ✅ | loguru built-in |
| `.gitignore` excludes `.env`, `logs/`, `node_modules/`, etc. | ✅ | root |

### Documentation

| Item | Status | File |
|---|:---:|---|
| Public README | ✅ | `README.md` |
| Step-by-step setup guide | ✅ | `SETUP.md` |
| Architecture diagram (10+ layers, capacity table) | ✅ | `docs/architecture.drawio` |
| Knowledge base | ✅ | `knowledge_base/` (this folder) |
| Tier-based `.env` (clear required vs optional) | ✅ | `.env.example` |

## What's running locally right now

| Process | PID file | URL |
|---|---|---|
| Backend (uvicorn --reload) | foreground watchfiles | http://localhost:8000 |
| Frontend (next dev) | foreground | http://localhost:3000 |

Logs at `backend/logs/{app,error,calls}.{log,jsonl}` — also viewable at http://localhost:3000/logs.

## What's stubbed but not wired

| Item | Reason |
|---|---|
| ATS / CRM webhook out (HubSpot, Lever, Zoho) | Architecture has it; not implemented |
| DNCR / TRAI DND check before dial | Compliance; tag in architecture |
| Scheduled batch calls (APScheduler) | `apscheduler` is in requirements; no scheduler module wired yet |
| Voice worker as separate process / k8s pod | Architecture has it; today shares process with REST API |
| Auth on the dashboard | TODO before any production use |
| Recording transcoding & S3 upload | Architecture has it; recordings go to Plivo's URL today |

## What's documented but optional

| Item | When to add |
|---|---|
| ElevenLabs Flash v2.5 as a third TTS choice | When client requests premium voice quality |
| Smallest.ai Pulse as alternate STT | If you want single-vendor for STT+TTS |
| pgvector RAG for company FAQ | When agent needs to answer arbitrary questions |
| Multi-region deploy | When latency to non-Indian numbers matters |
| Sentry / Prometheus / Loki | Before production |

## Outstanding TODOs (priority-ranked)

1. **Get the keys.** User has only Gemini today. Needs Plivo + Deepgram + Supabase + Smallest.ai for full functionality. Steps in `06-setup.md`.
2. **Run Supabase migration.** SQL file ready at `supabase/migrations/001_init.sql`.
3. **Set up ngrok or Cloudflare Tunnel** to expose backend to Plivo webhooks during dev.
4. **Install voice pipeline venv:** `python -m venv .venv-voice && source .venv-voice/bin/activate && pip install -r backend/requirements-voice.txt`. Required for live calls.
5. **First end-to-end test call** to user's own phone.
6. **Add auth** (Supabase Auth or simple API-key middleware) — should not run in production without this.

## Known issues / gotchas

| Issue | Where | Workaround |
|---|---|---|
| `pipecat-ai` requires `protobuf>=6` but `google-genai` allows `<6` ⇒ install conflict | requirements split | Two venvs: `requirements.txt` (no pipecat) + `requirements-voice.txt` (pipecat) |
| `pipecat-ai` API drift between minor versions | `agent/pipeline.py` | Lazy imports + try/except + clear error message; pinned to 0.0.108 |
| `gemini-2.0-flash` deprecates June 1, 2026 | env, config | Default switched to `gemini-2.5-flash-lite` |
| `google-generativeai` package itself deprecated | qualifier, gemini_stt | Migrated to modern `google-genai` SDK |
| Frontend Next.js 14.2.18 has security advisory | frontend/package.json | Upgrade to latest 14.x or move to 15 (planned) |
| Plivo audio stream protocol can change subtly | `plivo_transport.py` | Well-commented; ~170 lines; tweak field names if Plivo rev's the spec |

## Verified ports

| Port | Service |
|---|---|
| 8000 | Backend FastAPI |
| 3000 | Frontend Next.js |
| 5432 | Postgres (when self-hosted) |
| 6379 | Redis (when added) |
