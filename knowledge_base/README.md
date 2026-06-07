# Knowledge Base

> **Active implementation correction, June 4, 2026:** outbound live calls use
> Twilio Media Streams + Pipecat + Gemini Live. Read Decision 15 before relying
> on older Vapi-specific sections.

This folder is the **single source of truth** for the AI Calling Agent project. It contains every decision made, every provider chosen, and the rationale behind them.

If memory is lost (AI session reset, new team member, you returning after months), start here.

## Read order

1. **[01-project.md](./01-project.md)** — what this project is, who it's for, the budget, the goal.
2. **[02-architecture.md](./02-architecture.md)** — high-level system design, points to the draw.io diagram.
3. **[03-tech-stack.md](./03-tech-stack.md)** — every technology used, why, and what alternatives were considered.
4. **[04-costs.md](./04-costs.md)** — pricing model. **The pre-Vapi verified breakdown is stale** — see Decision 14 in 07-decisions.md.
5. **[05-current-state.md](./05-current-state.md)** — what's built, what works, what's stubbed, what's pending.
6. **[06-setup.md](./06-setup.md)** — exact steps to bring the system up from a fresh clone.
7. **[07-decisions.md](./07-decisions.md)** — chronological log of important decisions and why they were made.
8. **[providers/](./providers/)** — one file per external service. Start with [providers/vapi.md](./providers/vapi.md); [providers/plivo.md](./providers/plivo.md) is kept as historical reference only.

## TL;DR for a returning AI

You are continuing work on an AI voice agent for **BPO inbound + outbound hiring calls** in India.

- **Volume:** 50 calls/day × 3 min ≈ 4,500 min/month (= 1,500 calls/month)
- **Stack (June 2026, post Decision 14):** **Vapi** owns the live pipeline (telephony + STT + LLM + TTS + VAD + barge-in + recording). Our backend is FastAPI handling Vapi REST triggers + `POST /vapi/webhook` events. Post-call qualifier + browser chat + batch transcribe all use **Gemini 2.5 Flash Lite**. Persistence: **Supabase Postgres**. Dashboard: **Next.js 14**.
- **Cost:** the old ₹15K/month target was built on the self-orchestrated stack and no longer applies — see [04-costs.md](./04-costs.md) for the indicative Vapi-era numbers.
- **Repo location:** `/Users/fazle.husain/Downloads/Projects/ai_calling_agent/`

## Most-asked questions

- *"What handles the live call?"* → Vapi assistant (configured in Vapi dashboard). Our backend just triggers calls and receives webhooks. See [providers/vapi.md](./providers/vapi.md).
- *"Where's the system prompt?"* → `backend/src/agent/prompts.py` — copy it into the Vapi assistant's System Prompt field; reference variables as `{{candidate_name}}`, `{{company_name}}`, etc.
- *"What model is the post-call qualifier using?"* → `gemini-2.5-flash-lite` (2.0-flash deprecates June 1, 2026). See [03-tech-stack.md](./03-tech-stack.md).
- *"How do I add a second voice for A/B?"* → Create a second Vapi assistant, map both via `VAPI_ASSISTANT_OVERRIDES` env var.
- *"How do I run this locally?"* → See [06-setup.md](./06-setup.md) or the `./start_services.sh` helper at the repo root.
- *"Why did we drop Plivo + Pipecat?"* → See [07-decisions.md Decision 14](./07-decisions.md#decision-14--replace-plivo--pipecat-with-vapi-full-platform-swap).

## When to update this folder

Update the relevant `.md` here whenever:

- A provider's pricing or model changes.
- A new dependency is added or version pinned.
- A non-trivial decision is made (capture in `07-decisions.md`).
- The implementation state changes materially (capture in `05-current-state.md`).

> **Rule:** If a future "you" or AI would ask the question, the answer goes here.

## Repo structure (for reference)

```
ai_calling_agent/
├── backend/              FastAPI + Loguru (Vapi REST client + webhook handler)
├── frontend/             Next.js 14 + Tailwind
├── supabase/migrations/  001_init.sql, 002_plivo_to_vapi.sql
├── docs/architecture.drawio
├── knowledge_base/       (you are here)
├── logs/                 Launcher stdout/stderr (timestamped + symlinks)
├── start_services.sh / stop_services.sh / restart_services.sh
├── docker-compose.yml
├── .env / .env.example
├── README.md             Public-facing project README
└── SETUP.md              Quick-start guide
```
