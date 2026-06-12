# AI Calling Agent — BPO Hiring

A production-ready AI voice agent for **inbound + outbound hiring calls** in India. The active outbound voice pipeline uses **Twilio Media Streams + Pipecat + Gemini Live**; we own the recruiter logic, candidate database, and dashboard.

> Vapi references and the `vapi_call_id` database field remain as migration residue. See `knowledge_base/07-decisions.md` Decision 15.

## What it does

- Upload a CSV of candidate phone numbers → agent calls them.
- Handles inbound callbacks on the same Vapi number.
- Holds a natural English conversation: pitches the BPO role, answers questions, collects qualifying info (experience, CTC, notice period, location, shift).
- After each call, classifies the candidate as **interested lead / maybe / not interested** with structured fields (Gemini-powered post-call qualifier).
- Stores transcripts + qualifications in **Supabase Postgres**.
- Web dashboard (Next.js) to upload CSVs, browse candidates, trigger calls, A/B test voices, view leads, tail logs.

## At-a-glance cost

Vapi bundles telephony + STT + LLM + TTS into a single per-minute fee plus passthrough provider charges. See [`knowledge_base/04-costs.md`](./knowledge_base/04-costs.md) for the up-to-date model — the previously-quoted ₹15K/month figure was built on a self-orchestrated stack and no longer applies after the Plivo→Vapi swap.

> The 9-sheet xlsx workbook (`knowledge_base/cost_breakdown.xlsx`) reflects the old stack and needs to be rebuilt in Vapi terms.

## Tech stack

| Layer | Choice |
|---|---|
| Voice platform | **Vapi** (telephony + STT + LLM + TTS bundled) |
| Post-call qualifier | Google Gemini 2.5 Flash Lite |
| Browser chat + batch transcribe | Google Gemini 2.5 Flash Lite |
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

# 2. Backend (Terminal 1)
cd backend
python -m venv .venv

# On Mac/Linux:
source .venv/bin/activate
# On Windows:
# .\.venv\Scripts\activate

pip install -r requirements.txt
python -m uvicorn src.main:app --reload --port 8000

# 3. Frontend (Terminal 2)
cd frontend
npm install
npm run dev    # http://localhost:3000
```

For real phone calls you also need a Vapi account, a phone number, and an assistant configured in the dashboard, plus a public HTTPS URL (ngrok or your domain) so Vapi can POST webhooks to `/vapi/webhook`. Full setup → [`SETUP.md`](./SETUP.md) or [`knowledge_base/06-setup.md`](./knowledge_base/06-setup.md).

---

## Usage

1. Open `http://localhost:3000`.
2. **Candidates → Upload CSV** (required columns: `name`, `phone` in E.164 format).
3. Select one or many → choose voice → click **Call Now** or **Schedule Batch**.
4. Watch the live status; click a row to see transcript + lead qualification.
5. **Dashboard** shows lead funnel, voice A/B performance, daily volume.
6. Inbound calls are matched to known candidates by caller ID.

---

## STT / TTS

Live-call STT, LLM, and TTS are all configured **inside the Vapi assistant** (dashboard). The dashboard's voice toggle picks between Vapi assistants via `VAPI_ASSISTANT_OVERRIDES` (e.g. one assistant per voice for A/B testing).

The `/transcribe` and `/chat/transcribe` endpoints use Gemini for batch transcription of uploaded audio — unrelated to live calls.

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
├── backend/                 ← FastAPI (Vapi REST client + webhook handler)
├── frontend/                ← Next.js 14
├── supabase/migrations/
├── docker-compose.yml
├── .env.example
└── .editorconfig
```

## License

MIT
