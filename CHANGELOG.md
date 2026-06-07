# Changelog

All notable changes to this project are tracked here. Format follows [Keep a Changelog](https://keepachangelog.com).

## [Unreleased]

### Fixed
- Repaired the active Twilio Media Streams + Pipecat + Gemini Live call path: use a Live-capable model, enable audio input, initialize the serializer with the real stream SID, trigger a supported opening frame, persist transcripts, and enforce the duration cap.
- Added Twilio status and recording callbacks.
- Windows launcher now starts the configured ngrok tunnel automatically.
- Prevented third-party HTTP debug logging from writing authorization headers to local logs.

### Changed
- Added `GEMINI_LIVE_MODEL` and `GEMINI_LIVE_VOICE`; `GEMINI_MODEL` remains the batch/chat/qualifier model.
- Restored and pinned `pipecat-ai[google,websocket]` for the active custom Twilio voice pipeline.

## [1.0.0] — 2026-06-02

### Changed (BREAKING)
- **Full voice-platform swap: Plivo + Pipecat + Deepgram-live + Gemini-live + Smallest-TTS → Vapi.** Live STT, LLM, TTS, VAD, barge-in, and recording are now configured inside a Vapi Assistant in the dashboard; our backend triggers calls via Vapi's REST API and receives events via a single `POST /vapi/webhook`. See `knowledge_base/07-decisions.md` Decision 14 for the rationale.
- **Schema:** `calls.plivo_call_uuid` → `calls.vapi_call_id`. Migration: `supabase/migrations/002_plivo_to_vapi.sql` (idempotent).
- **Env vars:** `PLIVO_AUTH_ID`, `PLIVO_AUTH_TOKEN`, `PLIVO_FROM_NUMBER` → `VAPI_API_KEY`, `VAPI_ASSISTANT_ID`, `VAPI_PHONE_NUMBER_ID`, `VAPI_WEBHOOK_SECRET`, optional `VAPI_ASSISTANT_OVERRIDES`.
- **Backend deps:** removed `plivo`, `websockets`, `audioop-lts` from `requirements.txt`. `requirements-voice.txt` and the `.venv-voice` venv are gone — Vapi makes both obsolete.
- **Webhook security:** Plivo's HMAC-SHA1/SHA256 signature verification replaced with a shared-secret header (`X-Webhook-Secret`) check, configured on the assistant's Server URL headers in the Vapi dashboard.
- **Decisions 1, 2, 3, and 9 marked SUPERSEDED** in the decisions log.
- **Cost model:** the verified ₹15K/month figure from `knowledge_base/04-costs.md` no longer holds — Vapi's platform fee changes the unit economics. `cost_breakdown.xlsx` needs to be rebuilt; the markdown has new indicative numbers in USD/INR.

### Added
- `backend/src/telephony/vapi_client.py` — httpx wrapper around `POST https://api.vapi.ai/call` and `PATCH /call/:id`.
- `POST /vapi/webhook` endpoint with dispatch on `message.type` for `status-update`, `transcript`, `end-of-call-report`, `assistant-request` (inbound).
- `verify_vapi_webhook` dependency in `security.py` (constant-time compare on `X-Webhook-Secret`).
- `supabase/migrations/002_plivo_to_vapi.sql` — renames the provider-call-id column.
- `start_services.sh`, `stop_services.sh`, `restart_services.sh` — local launcher scripts; logs land in `logs/`.

### Removed
- `backend/src/telephony/plivo_client.py`
- `backend/src/agent/pipeline.py`, `backend/src/agent/plivo_transport.py`
- The `GeminiLiveSTT` class inside `agent/gemini_stt.py` (batch transcribe functions kept — still used by `/transcribe` and `/chat/transcribe`)
- `backend/requirements-voice.txt`
- The `WebSocket /ws/plivo/{call_id}` route in `main.py`
- The `/plivo/answer`, `/plivo/hangup`, `/plivo/inbound` webhook endpoints
- `verify_plivo_signature` in `security.py`

### Survives unchanged
- Gemini-powered post-call qualifier (`agent/qualifier.py`)
- Browser-chat agent (`api/chat.py`)
- `/transcribe` + `/chat/transcribe` (Gemini batch STT)
- Candidate / call / lead / analytics / logs endpoints
- Frontend dashboard (only `plivo_call_uuid` → `vapi_call_id` in the Call type and one copy line on the call page)

## [0.4.0] — 2026-04-30

### Added
- `AGENTS.md` at project root — universal AI-onboarding guide.
- `.cursor/rules/` with 6 modular rules (project overview, backend Python, frontend Next.js, voice pipeline, costs, knowledge base, secrets).
- `CONTRIBUTING.md` for human contributors.
- `.editorconfig` for cross-editor consistency.
- `CHANGELOG.md` (this file).

### Changed
- `README.md` reorganized as a canonical entry point with clear paths to deeper docs.

### Fixed
- KB doc bug: `PLIVO_PHONE_NUMBER` corrected to `PLIVO_FROM_NUMBER` (matches actual env var).
- KB doc bug: `NEXT_PUBLIC_API_BASE` corrected to `NEXT_PUBLIC_API_URL`.
- KB doc bug: Deepgram TTS voice corrected from `aura-2-asteria-en` to `aura-2-amalthea-en` (matches code).
- KB doc bug: Deepgram STT/TTS env-var configurability flagged as TODO; values are currently hardcoded in `pipeline.py`.

## [0.3.0] — 2026-04-29

### Added
- `knowledge_base/` folder with 9 topic markdown files + 6 provider deep-dives + `cost_breakdown.xlsx` workbook + `build_cost_excel.py` generator.
- Cost workbook contains 9 sheets explaining per-second → per-year cost from first principles.

## [0.2.0] — 2026-04-28

### Added
- Gemini integration:
  - Live STT fallback (`GeminiMultimodalLiveSTTService`) when Deepgram is unset.
  - Batch STT helpers (`gemini_stt.transcribe_bytes` / `transcribe_file`).
  - `/transcribe` endpoint for testing.
  - Audio-aware qualifier (`qualifier.qualify_call_from_audio`).
- Loguru-based structured logging (`app.log`, `error.log`, `calls.jsonl`) with rotation.
- Logs viewer page in frontend (`/logs`).
- Logs API (`/logs`, `/logs/{name}`, `/logs/by-call/{id}`).
- `.env.example` reorganized into Tier 0–3 with explicit required/optional markers.

### Changed
- Default Gemini model: `gemini-2.0-flash` → `gemini-2.5-flash-lite` (2.0-flash deprecates June 1, 2026).
- SDK migration: `google-generativeai` → `google-genai`.
- Settings made tolerant: all third-party keys default to `""`; `validate_keys()` logs missing integrations.
- Supabase client made lazy: returns 503 cleanly if unconfigured.

## [0.1.0] — 2026-04-27

### Added
- FastAPI backend with REST endpoints for candidates, calls, leads, analytics.
- Pipecat-based voice pipeline (Plivo transport, Deepgram STT, Smallest.ai/Aura TTS, Gemini LLM).
- Custom `SmallestTTSService` (Smallest.ai integration).
- Custom `PlivoTransport` (μ-law 8kHz ↔ Pipecat frames).
- Post-call lead qualifier with structured-JSON output (Gemini).
- Next.js 14 dashboard: candidates, calls, leads, upload, dashboard with charts.
- Voice A/B toggle (Smallest.ai vs Aura).
- Supabase schema: candidates, calls, transcripts, lead_qualifications, call_batches.
- `docker-compose.yml` for one-command up.
- `docs/architecture.drawio` — multi-layer scalable architecture diagram.
- `SETUP.md` — step-by-step quick start.

### Architecture decisions
- Pipecat in separate venv (`requirements-voice.txt`) to dodge protobuf conflict with `google-genai`.
- Lazy-import pipecat in `pipeline.py` so REST API boots without it.
- Provider fallback chains: Deepgram → Gemini Live (STT), Smallest.ai → Aura (TTS).
