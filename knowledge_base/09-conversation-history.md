# Conversation History — Key Threads

> **Note (June 2026):** entries below pre-date the Plivo→Vapi migration. The "split pipecat into two venvs" thread in particular describes a problem that no longer exists after [Decision 14](./07-decisions.md#decision-14--replace-plivo--pipecat-with-vapi-full-platform-swap).

Reference for understanding *why* certain code looks the way it does. If you (or a future AI) want the full ground truth, the JSONL transcript is at:

```
/Users/fazle.husain/.cursor/projects/Users-fazle-husain-Downloads-Projects-ai-calling-agent/agent-transcripts/dd759809-ae52-4a80-be57-382e4975755d/dd759809-ae52-4a80-be57-382e4975755d.jsonl
```

## Origin story (chronological)

1. User asked: *"Build the cheapest AI calling agent."*
2. Pivoted to: *"Medium load: 50 calls/day, 3 min each, ₹15k/month budget."*
3. Specialized to: *BPO inbound + outbound hiring in India, English, open conversation with light scripting.*
4. Asked for: CSV upload UI, Supabase Postgres, lead-vs-not classification, both voices A/B testable, draw.io architecture for scale.
5. Asked to: run locally, add logs, integrate Gemini for STT, fix deprecated model, document costs, build a knowledge base.

## User's environment

- macOS 24.3.0
- Bash shell
- Workspace: `/Users/fazle.husain/Downloads/Projects/ai_calling_agent/`
- Not initialized as a git repo (was a deliberate test workspace).
- User had only **Gemini API key** at last check; needs to add Plivo / Supabase / Deepgram / Smallest.ai for full live calling.

## User's preferences (observed)

- Likes detailed cost breakdowns to the rupee.
- Wants an "open conversation" agent (not strict IVR scripts).
- Prefers cost over premium quality (Smallest.ai over ElevenLabs).
- Wants the system to "scale up" but starts small (1,500 calls/mo).
- Asks for everything to be saved into knowledge files for memory recovery — strong signal they value durable documentation.

## Conversation milestones

### Milestone A — Stack selection (cost study)

User asked for the cheapest viable stack. After comparing platform-managed (Vapi, Retell, Bland, Air.ai) vs DIY, we chose DIY. Settled on:

- Plivo (telephony)
- Deepgram (STT)
- Gemini 2.0-flash → later 2.5-flash-lite (LLM + qualifier)
- Smallest.ai Lightning V2 (TTS)
- Pipecat (orchestrator)
- Supabase (DB)

This came in at ~₹10k/mo, well under the ₹15k budget.

### Milestone B — UI + DB + qualifier

Requested: web UI with CSV upload, Supabase Postgres, lead classifier. Built:
- Next.js 14 dashboard with 8 pages.
- Supabase migration with 6 tables + 1 view.
- Gemini-powered qualifier producing strict JSON.

### Milestone C — Architecture diagram

Requested a "detailed scalable" diagram. Built `docs/architecture.drawio` with 7 layers, capacity targets table, and explicit failover paths.

### Milestone D — Local run + logging

Asked to run locally. Backend ran fine in standalone venv but pipecat install kept failing. Eventually split into two venvs (see Decision 3). Added loguru-based logging with three sinks (`app.log`, `error.log`, `calls.jsonl`) plus a UI page to view them.

### Milestone E — Gemini STT migration

User noticed `gemini-2.0-flash` was deprecated. Migrated to `gemini-2.5-flash-lite`. Also added Gemini as STT fallback (live + batch). Migrated SDK from `google-generativeai` to `google-genai`.

### Milestone F — Cost verification

User asked to verify costs from official sources. Found two errors in earlier estimates:
- Plivo DID was ₹250/mo not ₹400/mo.
- Gemini LLM was ~₹0.018/call not ~₹0.06/call.
Updated all docs with verified numbers (see `04-costs.md`).

### Milestone G — Knowledge base (this folder)

User: *"create a knowledge base folder and put all these things there to use after if we lose the memory"* — and here we are.

## Known unknowns

| Question | Why it matters | How to resolve |
|---|---|---|
| Smallest.ai exact pricing unit ($/10k chars vs $/1k chars) | Affects cost forecast 10× | Check first invoice or Smallest.ai contract |
| Plivo India regulatory compliance for cold-call campaigns | DNCR / TRAI rules around outbound | Confirm with Plivo sales before scaling beyond 1k calls/day |
| Deepgram Indian-English accent accuracy in production | Affects conversion if STT is sloppy | Run a 100-call pilot and review transcripts |
| Whether HR really needs Hindi support | Doubles TTS provider need | Pilot in English first; add Hindi if dropouts spike |

## Resume instructions for a future AI

1. Read `README.md` here (knowledge_base) for navigation.
2. Read `01-project.md` to (re-)understand requirements.
3. Read `05-current-state.md` to see what's built.
4. Read `04-costs.md` to ground any cost discussions.
5. Pick up from the user's most recent message.

If user says "what was the model again?" → `gemini-2.5-flash-lite`.
If user says "did we pick Twilio or Plivo?" → Plivo.
If user says "show me the cost" → quote ₹1.99/min, ₹5.97/3-min call, ₹9,805/mo.
If user asks anything not in this folder → search the JSONL transcript above.
