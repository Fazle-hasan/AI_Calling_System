# Current Implementation State

> **Active implementation correction, June 4, 2026:** live calls currently use
> **Twilio Media Streams + Pipecat + Gemini Live**, not Vapi. Vapi configuration
> and database naming remain as migration residue. Smallest.ai is used only by
> `/tts/preview`, not live calls. See Decision 15.

> Snapshot as of June 2, 2026 — after the Plivo→Vapi migration (Decision 14).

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
| Outbound call trigger (POST /calls/trigger, /calls/quick, /calls/batch) | ✅ | `src/api/calls.py` |
| Vapi webhook handler (POST /vapi/webhook) | ✅ | `src/api/calls.py` |
| `verify_vapi_webhook` shared-secret check | ✅ | `src/security.py` |
| `require_api_key` auth dependency | ✅ | `src/security.py` |
| Vapi REST client (place_call, hangup) | ✅ | `src/telephony/vapi_client.py` |
| Lead listing + dashboard analytics | ✅ | `src/api/leads.py` |
| Logs API (tail/grep/by-call) | ✅ | `src/api/logs.py` |
| `/transcribe` endpoint (Gemini batch STT) | ✅ | `src/api/transcribe.py` |
| `/chat/*` browser chat with Gemini | ✅ | `src/api/chat.py` |
| `/tts/voices` + `/tts/preview` (Smallest/Deepgram preview only) | ✅ | `src/api/tts.py` |
| Logging system (loguru, files, JSON, request middleware) | ✅ | `src/logging_config.py` |
| Lead qualifier (Gemini → JSON schema) | ✅ | `src/agent/qualifier.py` |
| Audio-based qualifier (Gemini reads recording) | ✅ | `src/agent/qualifier.py::qualify_call_from_audio` |
| Gemini batch STT helper | ✅ | `src/agent/gemini_stt.py::transcribe_*` |
| System prompt + opening lines | ✅ | `src/agent/prompts.py` |

### Vapi side (configured in dashboard, not in our repo)

| Item | Status | Where |
|---|:---:|---|
| Assistant (system prompt, model, transcriber, voice) | ⚙️ Configure in Vapi dashboard | `VAPI_ASSISTANT_ID` |
| Phone number (DID) | ⚙️ Buy/import in Vapi dashboard | `VAPI_PHONE_NUMBER_ID` |
| Server URL → our `/vapi/webhook` | ⚙️ Set on assistant Advanced → Server URL | with `X-Webhook-Secret` header |
| VAD / barge-in / interruption / recording | ⚙️ Built-in, configured on assistant | — |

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
| Talk page: phone call + browser chat | ✅ | `app/call/page.tsx` |
| Sidebar navigation (lucide icons) | ✅ | `components/Sidebar.tsx` |
| Voice toggle (label maps to Vapi assistant override) | ✅ | `components/VoiceToggle.tsx` |
| Dark theme + glassmorphism cards | ✅ | `app/globals.css` |
| Auto-refresh on dashboards (every 2–15 sec) | ✅ | `@tanstack/react-query` |

### Infrastructure

| Item | Status | Where |
|---|:---:|---|
| Backend Dockerfile | ✅ | `backend/Dockerfile` |
| Frontend Dockerfile | ✅ | `frontend/Dockerfile` |
| `docker-compose.yml` (one-command up) | ✅ | root |
| Local launcher scripts (start/stop/restart, PIDs in `.run/`, logs in `logs/`) | ✅ | `start_services.sh`, `stop_services.sh`, `restart_services.sh` |
| Postgres schema | ✅ | `supabase/migrations/001_init.sql` |
| Plivo→Vapi rename migration | ✅ | `supabase/migrations/002_plivo_to_vapi.sql` |
| Daily/error log rotation | ✅ | `backend/src/logging_config.py` |
| Log gzip compression after rotation | ✅ | loguru built-in |

## What's running locally right now

| Process | URL |
|---|---|
| Backend (uvicorn --reload, `.venv`) | http://localhost:8000 |
| Frontend (next dev) | http://localhost:3000 |

Backend app logs at `backend/logs/{app,error,calls}.{log,jsonl}`; launcher script stdout at `logs/backend-*.log` and `logs/frontend-*.log` with `backend.log` / `frontend.log` symlinks to the latest.

## What's stubbed but not wired

| Item | Reason |
|---|---|
| ATS / CRM webhook out (HubSpot, Lever, Zoho) | Not implemented |
| DNCR / TRAI DND check before dial | Compliance; not implemented |
| Scheduled batch calls (APScheduler) | `apscheduler` is in requirements; no scheduler module wired |
| Auth on the dashboard | TODO before any production use |
| Recording fetch / re-host | Today the `recording_url` is whatever Vapi/its TTS provider returns |

## What's documented but optional

| Item | When to add |
|---|---|
| Multiple Vapi assistants for voice A/B | When ready to compare voices/transcribers — map via `VAPI_ASSISTANT_OVERRIDES` |
| pgvector RAG for company FAQ | When agent needs to answer arbitrary questions |
| BYO Twilio/Telnyx under Vapi | If we need direct telephony cost control |
| Sentry / Prometheus / Loki | Before production |

## Outstanding TODOs (priority-ranked)

1. **Get the keys.** Vapi (api key, assistant id, phone number id), Supabase, Gemini.
2. **Run Supabase migrations.** `001_init.sql` for fresh DBs; `002_plivo_to_vapi.sql` for upgrades (idempotent — safe on both).
3. **Configure the Vapi assistant.** System prompt with `{{candidate_name}}`/`{{company_name}}`/etc. variables, transcriber, voice, server URL.
4. **Set up ngrok or Cloudflare Tunnel** so Vapi can reach `/vapi/webhook` from the public internet.
5. **First end-to-end test call** to your own phone.
6. **Generate `VAPI_WEBHOOK_SECRET`** and add `X-Webhook-Secret` to the assistant's Server URL headers (before going to production).
7. **Add auth on the dashboard** (Supabase Auth or simple API-key middleware) — required before production.

## Known issues / gotchas

| Issue | Where | Workaround |
|---|---|---|
| `gemini-2.0-flash` deprecates June 1, 2026 | env, config | Default switched to `gemini-2.5-flash-lite` |
| `google-generativeai` package itself deprecated | qualifier, gemini_stt | Migrated to modern `google-genai` SDK |
| Frontend Next.js 14.2.18 has security advisory | frontend/package.json | Upgrade to latest 14.x or move to 15 (planned) |
| Vapi cost model differs from the old self-orchestrated stack | `knowledge_base/04-costs.md` | Cost xlsx needs to be rebuilt; markdown has new indicative numbers |
| INR conversion in `end-of-call-report` uses a hard-coded ₹84/USD | `api/calls.py::_handle_end_of_call` | Update or move to a live FX lookup if precision matters |

## Verified ports

| Port | Service |
|---|---|
| 8000 | Backend FastAPI |
| 3000 | Frontend Next.js |
| 5432 | Postgres (when self-hosted) |
