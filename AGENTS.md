# AGENTS.md

> **Read this file first.** It is the canonical entry point for any AI agent (Cursor, Claude Code, Aider, Cline, Copilot Workspace, OpenAI Codex, etc.) or human contributor working on this codebase.

## Project in one paragraph

This is an **AI voice agent for BPO hiring calls in India**. It calls candidates from an HR-uploaded CSV, holds a natural English conversation in real-time over the phone, classifies them as interested/not-interested, and stores everything in Postgres for HR review on a web dashboard. Budget target: **₹15,000/month**. Verified actual cost: **~₹9,876/month** at 1,500 calls × 3 min.

> **Active implementation override, June 4, 2026:** live calls currently use
> **Twilio Media Streams + Pipecat + Gemini Live native audio**. Smallest.ai is
> preview-only. Vapi references and the `vapi_call_id` database name are migration
> residue; see Decision 15.

## Repo map

```
ai_calling_agent/
├── AGENTS.md              ← you are here
├── README.md              ← public-facing project README
├── CONTRIBUTING.md        ← humans read this
├── CHANGELOG.md           ← track significant changes
├── SETUP.md               ← step-by-step quick start
├── .cursor/rules/         ← Cursor IDE rules (auto-attached by file glob)
├── knowledge_base/        ← THE SOURCE OF TRUTH for context (read first!)
│   ├── README.md          ← navigation index
│   ├── 01-project.md      ← requirements & scope
│   ├── 02-architecture.md ← system design
│   ├── 03-tech-stack.md   ← tech choices + rationales
│   ├── 04-costs.md        ← verified pricing
│   ├── 05-current-state.md← what's wired, what's stubbed
│   ├── 06-setup.md        ← end-to-end setup
│   ├── 07-decisions.md    ← decision log
│   ├── 08-troubleshooting.md
│   ├── 09-conversation-history.md
│   ├── providers/         ← per-vendor deep-dives
│   ├── build_cost_excel.py← regenerate cost workbook
│   └── cost_breakdown.xlsx← 9-sheet cost model
├── docs/
│   └── architecture.drawio← scalable architecture diagram
├── backend/               ← FastAPI + Loguru
│   ├── src/
│   │   ├── main.py        ← FastAPI app, lifespan, middleware
│   │   ├── config.py      ← Settings (pydantic) + validate_keys()
│   │   ├── db.py          ← Supabase client (lazy, returns 503 if unset)
│   │   ├── logging_config.py
│   │   ├── api/           ← REST endpoints (one file per resource — incl. /vapi/webhook)
│   │   ├── agent/         ← Gemini batch STT + post-call qualifier + prompts
│   │   └── telephony/     ← Vapi REST client (vapi_client.py)
│   ├── requirements.txt   ← all backend deps; live voice pipeline runs in Vapi
│   └── Dockerfile
├── frontend/              ← Next.js 14 + Tailwind
│   ├── app/               ← App-router pages
│   ├── components/        ← Shared React components
│   ├── lib/api.ts         ← axios + endpoint definitions
│   └── Dockerfile
├── supabase/migrations/   ← SQL migrations
├── docker-compose.yml
└── .env.example           ← env var template (also see .env)
```

## What you must read before changing anything

1. **`knowledge_base/README.md`** → 30-second TL;DR
2. **`knowledge_base/05-current-state.md`** → what's wired vs stubbed (so you don't duplicate work)
3. **`knowledge_base/07-decisions.md`** → why things are the way they are (so you don't reverse a deliberate decision)
4. The relevant `.cursor/rules/*.mdc` for the area you're editing

## How to run the project

```bash
cp .env.example .env                    # then fill in keys (Tier 1 = Gemini only is enough for partial run)

cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn src.main:app --reload --port 8000

# Separate terminal:
cd frontend
npm install
npm run dev                             # http://localhost:3000
```

Live phone calls additionally require a Vapi account (assistant + phone number) and a public HTTPS URL (ngrok in dev) so Vapi can reach `POST /vapi/webhook`.

Full guide: `SETUP.md` and `knowledge_base/06-setup.md`.

## How to verify your changes

| Check | Command |
|---|---|
| Python syntax | `python3 -m compileall -q backend/src` |
| Backend imports | `cd backend && source .venv/bin/activate && python -c "from src.main import app; print(len(app.routes))"` |
| TypeScript | `cd frontend && npx tsc --noEmit` |
| Linter | (no errors should be introduced — Cursor's built-in linter runs automatically) |
| Docker config | `docker compose config --quiet` |
| Excel regenerates | `python3 knowledge_base/build_cost_excel.py` |

## Coding conventions (TL;DR — full rules in `.cursor/rules/`)

### Python (backend)

- Type hints required on public functions and class methods.
- Use `loguru.logger`, never `print` and never `logging.getLogger` directly.
- Settings access: `from .config import get_settings; s = get_settings()`. Never read `os.environ` directly.
- Database access: `from . import db` then `db.append_transcript(...)` etc. Never call `supabase()` from a hot path without try/except (it raises 503 if unconfigured).
- New API endpoints: one resource per file under `backend/src/api/`, register the router in `backend/src/main.py`.
- Use `pydantic.BaseModel` for request/response bodies (FastAPI auto-validates + auto-OpenAPI).
- Live voice currently runs through Twilio Media Streams + Pipecat + Gemini Live. Keep Pipecat imports lazy and use `GEMINI_LIVE_MODEL`, not the batch `GEMINI_MODEL`.

### TypeScript (frontend)

- Functional components only. No classes.
- Server-side queries: use `@tanstack/react-query` with the `endpoints` defined in `frontend/lib/api.ts`. Never inline `axios.get()`.
- Styling: Tailwind utility classes. Dark theme is default (see `app/globals.css`).
- New API call: add it to `frontend/lib/api.ts` first, with a TypeScript type for the response.
- Never hard-code `http://localhost:8000` — use `process.env.NEXT_PUBLIC_API_URL` (already wired in `lib/api.ts`).

### General

- **Never commit secrets.** `.env` is git-ignored; `.env.example` is the template.
- **Never break the cost model.** If you swap a provider, update `knowledge_base/04-costs.md` AND `knowledge_base/build_cost_excel.py` AND regenerate the xlsx.
- **Never edit `docs/architecture.drawio` by hand** — open it in [draw.io](https://app.diagrams.net) instead.
- Comments explain WHY, not WHAT. Don't narrate what the code does.
- Keep functions small. If a function is over ~80 lines, consider splitting.

## Things you must NOT do without explicit user request

| Don't | Why |
|---|---|
| Replace Gemini with OpenAI / Claude in the qualifier | Cost: Gemini is 5-30× cheaper for our token shape. See `04-costs.md`. |
| Switch the live-call provider again | The active Twilio + Gemini Live path is recorded in Decision 15; another provider migration requires an explicit request. |
| Add LangChain / LangGraph | Overkill for one prompt. Adds a moving part. |
| Add `pipecat-ai` to `requirements.txt` | Removed in Decision 14. Will reintroduce the protobuf conflict and ~10 files of glue code. |
| Re-introduce `google-generativeai` (the old SDK) | Deprecated. Use `google-genai`. |
| Use `gemini-2.0-flash` | Deprecates June 1, 2026. Use `gemini-2.5-flash-lite`. |
| Skip the `validate_keys()` startup log | Used to detect missing-config issues fast. |
| Change `MAX_CALL_DURATION_SECONDS` default above 600 | Runaway-call cost protection. |

## When in doubt

| Question | Where to find the answer |
|---|---|
| "What model are we using?" | `knowledge_base/03-tech-stack.md` or `.env.example` |
| "Why did we pick X over Y?" | `knowledge_base/07-decisions.md` |
| "How much does Z cost?" | `knowledge_base/cost_breakdown.xlsx` or `knowledge_base/04-costs.md` |
| "Is X already implemented?" | `knowledge_base/05-current-state.md` |
| "How do I set up locally?" | `knowledge_base/06-setup.md` or `SETUP.md` |
| "How do I make a new API endpoint?" | `.cursor/rules/backend.mdc` |
| "How do I add a new dashboard page?" | `.cursor/rules/frontend.mdc` |
| "Y is broken, what do I check?" | `knowledge_base/08-troubleshooting.md` |
| "What was I told earlier in the session?" | `knowledge_base/09-conversation-history.md` |

## Updating the knowledge base

If you make a non-trivial change, update the relevant file(s):

| Change type | Files to update |
|---|---|
| New dependency | `backend/requirements.txt` + `knowledge_base/03-tech-stack.md` |
| New API endpoint | the new file under `api/` + `frontend/lib/api.ts` (if frontend uses it) + `knowledge_base/05-current-state.md` |
| New env var | `.env.example` + `backend/src/config.py` + relevant `knowledge_base/providers/*.md` |
| Pricing change | `knowledge_base/04-costs.md` + `knowledge_base/build_cost_excel.py` (constants at top) + regenerate `cost_breakdown.xlsx` |
| Schema change | `supabase/migrations/00X_description.sql` (new file) + `knowledge_base/providers/supabase.md` |
| Big architectural decision | `knowledge_base/07-decisions.md` (append a new numbered entry) + `docs/architecture.drawio` if it changes the diagram |
| Bug fix that surprised you | `knowledge_base/08-troubleshooting.md` |

## Glossary

- **DID** — Direct Inward Dialing number (the phone number candidates see / call back).
- **Assistant (Vapi)** — a Vapi-side bundle of system prompt + model + transcriber + voice + first-message that handles one call. Identified by a UUID (`VAPI_ASSISTANT_ID`).
- **phoneNumberId (Vapi)** — UUID for a Vapi-managed phone number; the `from` side of outbound calls and the inbound entry point.
- **Server URL (Vapi)** — the HTTPS URL we expose for Vapi to POST events to (`/vapi/webhook`); configured on the assistant.
- **VAD / barge-in / TTS / STT** — configured *inside* the Vapi assistant. Don't manage these in our code.
- **LLM (post-call)** — Gemini 2.5 Flash Lite, used only by `agent/qualifier.py` after the call ends.
- **Qualifier** — the post-call function that turns the transcript into a structured JSON lead record.
- **BPO** — Business Process Outsourcing (the kind of company doing the hiring).
- **Lead** — a candidate with `interest_level=high` (hot) or `medium` worth following up.

## Final reminder for AIs

You are reading this because the user wants this project to remain coherent across many AI sessions. Update this file (and `knowledge_base/`) when you change something material. Future-you will thank you.
