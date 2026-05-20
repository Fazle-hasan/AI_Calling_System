# Knowledge Base

This folder is the **single source of truth** for the AI Calling Agent project. It contains every decision made, every cost verified, every provider chosen, and the rationale behind them.

If memory is lost (AI session reset, new team member, you returning after months), start here.

## Read order

1. **[01-project.md](./01-project.md)** — what this project is, who it's for, the budget, the goal.
2. **[02-architecture.md](./02-architecture.md)** — high-level system design, points to the draw.io diagram.
3. **[03-tech-stack.md](./03-tech-stack.md)** — every technology used, why, and what alternatives were considered.
4. **[04-costs.md](./04-costs.md)** — **VERIFIED** pricing as of April 2026. Per-call, per-minute, per-month breakdowns.
5. **[05-current-state.md](./05-current-state.md)** — what's built, what works, what's stubbed, what's pending.
6. **[06-setup.md](./06-setup.md)** — exact steps to bring the system up from a fresh clone.
7. **[07-decisions.md](./07-decisions.md)** — chronological log of important decisions and why they were made.
8. **[providers/](./providers/)** — one file per external service with API specifics, gotchas, pricing.

## TL;DR for a returning AI

You are continuing work on an AI voice agent for **BPO inbound + outbound hiring calls** in India.

- **Budget:** ₹15,000/month
- **Volume:** 50 calls/day × 3 min ≈ 4,500 min/month (= 1,500 calls/month)
- **Verified cost:** ~₹9,805/month — comfortably under budget
- **Per-minute cost:** ₹1.99
- **Per-call cost (3 min):** ₹5.97
- **Stack:** Plivo (telephony) + Deepgram (STT) + Gemini 2.5 Flash Lite (LLM + qualifier + fallback STT) + Smallest.ai (TTS) + Supabase (DB) + Pipecat (orchestration) + FastAPI + Next.js
- **Repo location:** `/Users/fazle.husain/Downloads/Projects/ai_calling_agent/`

## Most-asked questions

- *"What model are we using?"* → `gemini-2.5-flash-lite` (since the 2.0-flash deprecates June 1, 2026). See [03-tech-stack.md](./03-tech-stack.md#llm).
- *"Can Gemini do STT?"* → Yes, three ways. See [providers/gemini.md](./providers/gemini.md).
- *"What's the cheapest TTS?"* → Smallest.ai Lightning V2 at ₹1.70/1k chars. See [04-costs.md](./04-costs.md#tts-comparison).
- *"How do I run this locally?"* → See [06-setup.md](./06-setup.md).
- *"Why did we split pipecat into a separate venv?"* → Protobuf version conflict with `google-genai`. See [07-decisions.md](./07-decisions.md#decision-1-split-voice-pipeline-into-separate-venv).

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
├── backend/              FastAPI + Pipecat + Loguru
├── frontend/             Next.js 14 + Tailwind + shadcn-style components
├── supabase/             SQL migrations
├── docs/
│   └── architecture.drawio   Detailed scalable architecture diagram
├── knowledge_base/       (you are here)
├── docker-compose.yml
├── .env / .env.example
├── README.md             Public-facing project README
└── SETUP.md              Quick-start guide
```
