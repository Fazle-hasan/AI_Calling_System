# AI Calling Agent — BPO Hiring

A production-ready AI voice agent for **inbound + outbound hiring calls** in India. Built for a **₹15,000/month** budget at ~4,500 min/month (50 calls/day × 3 min).

## What it does

- Upload a CSV of candidate phone numbers → agent calls them.
- Handles inbound callbacks on the same Plivo number.
- Holds a natural English conversation: pitches the BPO role, answers questions, collects qualifying info (experience, CTC, notice period, location, shift).
- After each call, classifies the candidate as **interested lead / maybe / not interested** with structured fields.
- Stores transcripts + qualifications in **Supabase Postgres**.
- Web dashboard (Next.js) to upload CSVs, browse candidates, trigger calls, A/B test voices, view leads, tail logs.

## At-a-glance cost (verified April 2026)

| | |
|---|---:|
| Per minute (all-in) | **₹2.19** |
| Per 3-min call | **₹6.58** |
| Per month (1,500 calls / 4,500 min) | **₹9,876** |
| Buffer under budget | **~₹5,124/mo** |

Full breakdown: open `knowledge_base/cost_breakdown.xlsx` (9-sheet model) or read [`knowledge_base/04-costs.md`](./knowledge_base/04-costs.md).

## Tech stack

| Layer | Choice |
|---|---|
| Telephony | Plivo (India local DIDs) |
| STT | Deepgram Nova-3 (primary) · Gemini 2.5 Live (fallback) |
| LLM | Google Gemini 2.5 Flash Lite |
| TTS | Smallest.ai Lightning V2 (primary) · Deepgram Aura-2 (fallback) |
| Voice orchestration | Pipecat (Python, lazy-imported, separate venv) |
| Backend | FastAPI · Loguru · pydantic-settings · supabase-py |
| Frontend | Next.js 14 App Router · Tailwind · TanStack Query |
| Database | Supabase Postgres |
| Deploy | Docker Compose (one-command) |

Why each choice: [`knowledge_base/03-tech-stack.md`](./knowledge_base/03-tech-stack.md).

---

## For AI agents and contributors

Start here:

1. **[`AGENTS.md`](./AGENTS.md)** — universal AI-onboarding (Cursor, Claude Code, Aider, etc. all read this).
2. **[`CONTRIBUTING.md`](./CONTRIBUTING.md)** — human-friendly contribution guide.
3. **[`.cursor/rules/`](./.cursor/rules/)** — modular Cursor rules auto-attached by file pattern.
4. **[`knowledge_base/`](./knowledge_base/)** — the source of truth for everything (project intent, architecture, costs, decisions, providers).

If you change a provider, model, dependency, schema, or env var, update the relevant knowledge base file. Rules in `.cursor/rules/knowledge-base.mdc` describe what goes where.

---

## Quick start (5 minutes)

```bash
# 1. Configure
cp .env.example .env
# Edit .env — Tier 1 (just GOOGLE_API_KEY) is enough for partial dry-run

# 2. Backend
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn src.main:app --reload --port 8000

# 3. Frontend (new terminal)
cd frontend
npm install
npm run dev    # http://localhost:3000
```

Live calls also need a separate venv (protobuf conflict — see [`knowledge_base/07-decisions.md`](./knowledge_base/07-decisions.md)):

```bash
cd backend
python3 -m venv .venv-voice
source .venv-voice/bin/activate
pip install -r requirements-voice.txt
```

Full setup (Plivo, ngrok, Supabase migration, etc.) → [`SETUP.md`](./SETUP.md) or [`knowledge_base/06-setup.md`](./knowledge_base/06-setup.md).

---

## Usage

1. Open `http://localhost:3000`.
2. **Candidates → Upload CSV** (required columns: `name`, `phone` in E.164 format).
3. Select one or many → choose voice → click **Call Now** or **Schedule Batch**.
4. Watch the live status; click a row to see transcript + lead qualification.
5. **Dashboard** shows lead funnel, voice A/B performance, daily volume.
6. Inbound calls are matched to known candidates by caller ID.

---

## STT options

Both wired up:

- **Deepgram Nova-3 (default live)** — lowest latency, best Indian-English accuracy.
- **Gemini 2.5 Flash Lite (fallback / batch)** — single-provider stack, cheaper unit cost. Used by `/transcribe` endpoint and as live fallback when Deepgram is unset.

Pick: lowest latency → Deepgram. Single API key → Gemini. Recordings only → Gemini batch.

---

## Project layout

```
.
├── AGENTS.md                ← AI onboarding (read first)
├── README.md                ← you are here
├── CONTRIBUTING.md
├── CHANGELOG.md
├── SETUP.md
├── .cursor/rules/           ← Cursor IDE rules
├── knowledge_base/          ← source of truth (markdown + xlsx)
├── docs/architecture.drawio ← scalable architecture diagram
├── backend/                 ← FastAPI + Pipecat
├── frontend/                ← Next.js 14
├── supabase/migrations/
├── docker-compose.yml
├── .env.example
└── .editorconfig
```

## License

MIT
