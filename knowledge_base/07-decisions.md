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

**Status:** Plivo chosen. Telnyx documented as future failover.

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

**Status:** Pipecat. Pinned to `0.0.108` (latest 0.0.x at time of decision).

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

**Status:** Working. Pipecat venv only needed when actually running calls.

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

**Status:** Working.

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

## Reverse decisions (things we deliberately did NOT do)

| Did NOT do | Why |
|---|---|
| Use OpenAI Realtime API | $0.06/min audio in + $0.24/min audio out — 30× our cost |
| Self-host Whisper / Piper | GPU costs > savings at our volume; ops overhead |
| Use LangChain | Overkill for one prompt; another moving part |
| Use Vapi/Retell platform | Per-minute platform fee on top of providers — defeats the cost target |
| Use MongoDB | Postgres maps cleanly to our data; better tooling |
| Build native iOS/Android | Web dashboard sufficient for HR ops |
| Add Hindi/regional TTS now | English-only requirement; would 2× TTS cost |
| Use Vercel-hosted backend | Backends with WebSockets need long-lived processes; serverless = wrong tool |
