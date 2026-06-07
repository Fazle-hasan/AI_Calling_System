# Decisions Log

Chronological record of every non-obvious decision and the reasoning behind it. Reference for future "why is this like this?" moments.

---

## Decision 1 — Use Plivo, not Twilio, for telephony

**When:** project kickoff
**Why:**
- Plivo IN local mobile is **₹0.74/min** vs Twilio's ~₹1.10/min — 33% cheaper.
- Plivo has native AudioStream WebSocket protocol (μ-law base64); Twilio does too (Media Streams) but the price difference makes Plivo the obvious win for India.
- DID rental ₹250/mo at Plivo vs $1.15/mo (~₹95) at Twilio — actually Twilio is cheaper here, but minute rates dominate at our volume.

**Alternatives considered:** Twilio (more expensive), Telnyx (similar price; saved as failover), Exotel (Indian-native but pricier per-minute and lock-in).

**Status:** **SUPERSEDED by Decision 14** (June 2026). Plivo replaced with Vapi as the full voice platform.

---

## Decision 2 — Use Pipecat for voice orchestration

**When:** project kickoff
**Why:**
- Open source. No platform fee on top of provider costs.
- Handles VAD (Silero), barge-in, interruption, frame routing out of the box.
- Python — same language as backend, easy mental model.
- Plays nicely with all our chosen providers (Deepgram, Gemini, custom TTS).

**Alternatives considered:**
- LiveKit Agents — comparable, heavier deployment.
- Vapi / Retell / Bland — managed but ₹0.05–0.20/min platform tax = negates our savings.
- Custom raw-WebSocket code — too much rebuild.

**Status:** **SUPERSEDED by Decision 14.** Pipecat removed; live pipeline now runs inside Vapi.

---

## Decision 3 — Split pipecat into a separate venv

**When:** during first install attempt
**Why:**
- `pipecat-ai==0.0.108` requires `protobuf>=6.31.1`.
- `google-generativeai` requires `protobuf<6.0.0` (transitively via `google-ai-generativelanguage`).
- pip can't resolve both.
- Splitting matches the production architecture anyway: REST API and voice workers are separate processes (see `docs/architecture.drawio`).

**Implementation:**
- `backend/requirements.txt` — main app, NO pipecat.
- `backend/requirements-voice.txt` — pipecat + minimal needed bits.
- `backend/src/agent/pipeline.py` — pipecat imported lazily inside the function.
- Server boots cleanly without pipecat installed; only WS handler errors out (with a helpful message).

**Status:** **SUPERSEDED by Decision 14.** Both venvs collapsed back into a single `.venv` once pipecat was removed.

---

## Decision 4 — Use Smallest.ai Lightning V2 as primary TTS

**When:** TTS selection
**Why:**
- Cheapest TTS at $0.020/1k chars (₹1.70/1k) — beats Aura-2 (₹2.55) and ElevenLabs Flash (₹4.25).
- Native Indian voices (`emily`, `arjun`, `diya`, etc.) — important for BPO call authenticity.
- ~100ms latency, fast enough.
- Indian company → easier support across timezones if issues arise.

**Alternatives considered:**
- Deepgram Aura-2 (₹2.55/1k) — kept as auto-fallback when Smallest.ai key is missing but Deepgram one is set.
- ElevenLabs Flash v2.5 (₹4.25/1k) — premium quality, 75ms latency, kept as future opt-in for VIP candidates.

**Status:** Smallest.ai Lightning V2 wired as primary. Aura fallback automatic.

---

## Decision 5 — Migrate from `gemini-2.0-flash` to `gemini-2.5-flash-lite`

**When:** April 2026 (after deprecation notice surfaced)
**Why:**
- `gemini-2.0-flash` is being shut off **June 1, 2026** by Google.
- `gemini-2.5-flash-lite` is the official drop-in replacement: same pricing ($0.10/$0.40 per M tokens), better quality, native audio support.
- Native audio support means we can use Gemini for STT in single-provider stacks.

**Status:** Migrated. Default in `.env`, `.env.example`, and `config.py`.

---

## Decision 6 — Migrate SDK from `google-generativeai` to `google-genai`

**When:** April 2026 (when migrating models)
**Why:**
- `google-generativeai` package is officially deprecated by Google.
- `google-genai` is the modern SDK with better audio handling, function-calling, and live-API support.
- Better forward compatibility — old SDK will eventually break.

**Implementation:**
- `requirements.txt` updated.
- `backend/src/agent/qualifier.py` rewritten to use new SDK.
- `backend/src/agent/gemini_stt.py` newly written using new SDK.
- Old SDK uninstalled.

**Status:** Migrated.

---

## Decision 7 — Make settings keys all optional with empty defaults

**When:** during first run
**Why:**
- pydantic-settings will hard-fail at startup if a required field is missing.
- That's a terrible dev experience for a project where you incrementally add keys (Tier 1, 2, 3 in `.env`).
- Better: server boots, a `validate_keys()` function logs which integrations are missing, endpoints that need a missing service return clean 503.

**Implementation:** All keys defaulted to `""` in `Settings`. `validate_keys()` runs in lifespan startup.

**Status:** Working. Server boots even with totally empty `.env`.

---

## Decision 8 — Three-path `.env` loader

**When:** during first run, when backend ran from `backend/` but `.env` was at project root
**Why:**
- We sometimes run `uvicorn` from `backend/`, sometimes via Docker (cwd=`/app`).
- `.env` should be findable regardless.

**Implementation:** `_candidate_env_files()` in `config.py` checks (in order): cwd, `backend/.env`, project-root `.env`.

**Status:** Working.

---

## Decision 9 — Provider fallback chain in pipeline.py

**When:** when adding Gemini STT support
**Why:**
- User started with only Gemini key. Should still be able to make calls.
- Chain: Deepgram (preferred) → Gemini Live (fallback) → fail with clear error.
- Same for TTS: Smallest.ai (preferred) → Deepgram Aura (fallback) → fail.

**Implementation:** `_build_tts()` and the conditional `if s.deepgram_api_key:` block in `pipeline.py`.

**Status:** **SUPERSEDED by Decision 14.** Fallback chain now lives inside the Vapi assistant config, not our code.

---

## Decision 10 — Lazy Supabase client

**When:** during first run
**Why:**
- Server should boot without Supabase configured.
- But hot endpoints shouldn't pay per-request init cost.

**Implementation:** `@lru_cache`-decorated `supabase()` function. First call without keys raises `HTTPException(503)`.

**Status:** Working.

---

## Decision 11 — Loguru everywhere; structured call events to JSONL

**When:** when user asked for log files
**Why:**
- File rotation, level routing, and structured logs — loguru gets these right out of the box.
- `app.log` (everything), `error.log` (ERR+ kept 90 days), `calls.jsonl` (one JSON per call event for grep / shipping).
- Per-request middleware adds `request_id` for cross-layer correlation.

**Implementation:** `backend/src/logging_config.py` plus a custom JSON sink for `calls.jsonl`.

**Status:** Working. Logs visible at http://localhost:3000/logs.

---

## Decision 12 — Verify all costs from official sources, document deltas

**When:** when user asked for cost verification
**Why:**
- Earlier estimates were close but had a few errors (Plivo DID off by ₹150/mo, Gemini LLM off by 10×).
- Better to have official numbers in writing so future updates are easy.

**Status:** All pricing verified against official URLs. See `04-costs.md` for sources and verification results.

---

## Decision 13 — Knowledge base folder

**When:** today (April 29, 2026)
**Why:**
- AI sessions can lose context.
- New team members will join.
- Capturing decisions + rationales in markdown files (this folder) makes the system self-documenting.

**Status:** Created `knowledge_base/` with README + 7 topic files + `providers/` deep-dives.

---

## Decision 14 — Replace Plivo + Pipecat with Vapi (full platform swap)

**When:** June 2026
**Why we reversed Decisions 1, 2, 3, and 9:**

The original architecture self-orchestrated the voice stack (Plivo telephony → custom `PlivoTransport` over WebSocket → Pipecat → Deepgram STT → Gemini LLM → Smallest TTS) to dodge the per-minute platform fee that managed platforms like Vapi/Retell charge. That bet hit a wall:

- **Maintenance burden disproportionate to call volume.** Custom μ-law transport, VAD tuning, barge-in handling, recording stitching, hangup webhooks — every one a footgun. ~10 files of glue code for what's effectively undifferentiated infra.
- **The protobuf split (Decision 3) was load-bearing tech debt.** Two venvs, a lazy import, and a separate Docker target just so `pipecat-ai` (needs `protobuf>=6`) and `google-genai` (needs `<6`) could coexist. Every dep upgrade risked breaking the wall.
- **No live A/B across model/voice/transcriber combos.** Swapping STT or TTS provider meant editing `pipeline.py` and redeploying. Vapi lets us spin up a new assistant with a different stack in 30 seconds.
- **Cost math changed.** Vapi's platform fee is real (~$0.05/min ≈ ₹4.25/min), but the engineering hours we were spending on the voice pipeline cost more than the platform fee at our volume.

**What we removed:**
- `backend/src/telephony/plivo_client.py`
- `backend/src/agent/pipeline.py`, `plivo_transport.py`
- The `GeminiLiveSTT` class inside `gemini_stt.py` (batch transcribe functions kept — still used by `/transcribe` and `/chat/transcribe`)
- `backend/requirements-voice.txt` + the `.venv-voice` venv
- `pipecat-ai`, `plivo`, `audioop-lts`, `websockets` from `requirements.txt`
- The `WebSocket /ws/plivo/{call_id}` handler in `main.py`
- The `/plivo/answer`, `/plivo/hangup`, `/plivo/inbound` webhook endpoints
- HMAC signature verification in `security.py`

**What we added:**
- `backend/src/telephony/vapi_client.py` — thin httpx wrapper around `POST https://api.vapi.ai/call` and `PATCH /call/:id`
- A single `POST /vapi/webhook` endpoint in `api/calls.py` that dispatches on `message.type` (`status-update`, `transcript`, `end-of-call-report`, `assistant-request`)
- `verify_vapi_webhook` in `security.py` — constant-time compare on the shared-secret header (Vapi has no built-in HMAC; the pattern is a custom header configured on the assistant's server URL)
- Vapi config block in `config.py`: `vapi_api_key`, `vapi_assistant_id`, `vapi_phone_number_id`, `vapi_webhook_secret`, `vapi_api_base`, `vapi_assistant_overrides`
- Supabase migration `002_plivo_to_vapi.sql` — renames `calls.plivo_call_uuid` to `calls.vapi_call_id` (idempotent)

**What survives unchanged:**
- Gemini-powered post-call qualifier (`agent/qualifier.py`)
- Browser chat (`api/chat.py`) — still uses Gemini directly
- `/transcribe` and `/chat/transcribe` (Gemini batch STT)
- Candidate / call / lead / analytics / logs endpoints
- Frontend dashboard — only types and a single copy line changed

**Trade-offs we accepted:**
- Monthly cost at 4,500 min/month rises from ~₹9,800 to ~₹33,000 (see [`04-costs.md`](./04-costs.md)) — the original ₹15K/month budget needs to be revisited or the volume needs to grow into a Vapi committed-pricing tier.
- Less per-component control: TTS choice, VAD thresholds, barge-in sensitivity all move into the Vapi dashboard.
- Vendor concentration: if Vapi has an outage, calls stop. (Mitigation: BYO Twilio/Telnyx number under Vapi means we can swap the transport later without losing the assistant config.)

**Status:** Migrated. Decision 1 (Plivo), Decision 2 (Pipecat), Decision 3 (dual venv), and Decision 9 (fallback chain) marked SUPERSEDED.

---

## Decision 15 - Repair and retain the active Twilio + Gemini Live pipeline

**When:** June 4, 2026

**Why:** The source tree had already diverged from Decision 14 and was placing
calls through Twilio. Returning to Vapi would require another provider migration,
while the immediate request was to repair the Twilio call that rang and failed.

**Active live-call architecture:**
- Twilio places outbound calls and opens a bidirectional Media Stream.
- Pipecat converts Twilio mu-law audio and connects it to Gemini Live native audio.
- `GEMINI_LIVE_MODEL` is separate from `GEMINI_MODEL`; the latter remains for
  browser chat, batch transcription, and post-call qualification.
- Smallest.ai remains preview-only because using it live would also require a
  separate streaming STT and text-LLM pipeline.

**Operational requirement:** `PUBLIC_BACKEND_URL` must remain publicly reachable.
The Windows launcher starts the configured ngrok domain automatically.

**Known migration residue:** the provider call ID column remains named
`vapi_call_id`, and several older Vapi documents still need a full rewrite.

**Status:** Active.

---

## Reverse decisions (things we deliberately did NOT do)

| Did NOT do | Why |
|---|---|
| Use OpenAI Realtime API directly | Vapi can wrap it; going direct forfeits voice/transcriber flexibility |
| Self-host Whisper / Piper | GPU costs > savings at our volume; ops overhead |
| Use LangChain | Overkill for one prompt; another moving part |
| Stay on the self-orchestrated stack | See Decision 14 — engineering time on Pipecat glue exceeded the savings |
| Use MongoDB | Postgres maps cleanly to our data; better tooling |
| Build native iOS/Android | Web dashboard sufficient for HR ops |
| Add Hindi/regional TTS now | English-only requirement |
| Use Vercel-hosted backend | Webhook handler is fine on serverless, but we already package as Docker |
