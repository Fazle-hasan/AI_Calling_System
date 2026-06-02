# Cost Analysis — Vapi era

> **Status (June 2026):** the verified per-component INR cost model documented here previously is no longer the live stack. After the Plivo→Vapi migration (Decision 14), all live-call costs are denominated in USD and paid through Vapi's bundled pricing.
>
> The companion spreadsheet `knowledge_base/cost_breakdown.xlsx` reflects the old stack and **needs to be rebuilt manually** in Vapi terms. Until then, treat the numbers below as planning estimates — not verified.

---

## Pricing model overview

Vapi charges a **per-minute platform fee** on top of pass-through provider costs:

| Layer | Who bills you |
|---|---|
| Platform orchestration | Vapi |
| Telephony (number rental + per-minute call) | Vapi (Twilio passthrough by default), or BYO Twilio/Telnyx number with your own keys |
| STT | The underlying provider (Deepgram, Whisper, Gemini, etc.) — billed via Vapi or directly depending on integration mode |
| LLM | Same |
| TTS | Same |

**Indicative Vapi platform fee:** ~$0.05/min (₹4.25 at ₹85/USD). Vapi publishes the live rate at https://vapi.ai/pricing — verify before committing.

## Indicative 3-min outbound call (USD)

| Layer | Provider (typical) | Rate | 3-min cost |
|---|---|---:|---:|
| Vapi platform | Vapi | ~$0.05/min | $0.15 |
| Telephony (IN local mobile) | Twilio via Vapi | ~$0.012/min | $0.036 |
| STT | Deepgram Nova-3 | $0.0077/min | $0.023 |
| LLM | GPT-4o-mini (~300 tokens in / 600 out per call) | ~$0.0005/call | ~$0.0005 |
| TTS | ElevenLabs Flash v2.5 (~1050 chars) | $0.050/1k chars | $0.053 |
| **Total** | | | **~$0.26** |
| **Per minute** | | | **~$0.087** |

**In INR (≈₹85/USD):** ₹22 per 3-min call, ~₹7.4/min. At 4,500 min/month that lands at **~₹33,300/month** — substantially above the original ₹15K/month target on the self-orchestrated stack. The trade-off is real: see Decision 14 for the reasoning.

## Levers to bring monthly cost down

| Lever | Estimated savings | How |
|---|---:|---|
| Switch TTS to Smallest.ai inside the Vapi assistant | -$0.04/call (~₹15/call) | $0.020/1k chars vs $0.050/1k chars |
| Use Gemini Flash Lite as the assistant LLM | -$0.001/call | Cheaper than GPT-4o-mini at our token sizes |
| Bring your own Twilio number (BYO) | Varies | Sometimes cheaper depending on volume tier |
| Cap call duration at the assistant level | Linear | Same hard cap we use in `MAX_CALL_DURATION_SECONDS` |
| Negotiate Vapi committed pricing at volume | ~10–20% | At 30k+ calls/month |

## Provider pricing references

- **Vapi platform fee:** https://vapi.ai/pricing
- **Deepgram (STT/TTS):** https://deepgram.com/pricing
- **Gemini (LLM/post-call):** https://ai.google.dev/gemini-api/docs/pricing
- **Smallest.ai (TTS):** https://smallest.ai/pricing
- **ElevenLabs (TTS):** https://elevenlabs.io/pricing
- **OpenAI (LLM):** https://openai.com/pricing

## Cost-control rules implemented

| Rule | Where | Why |
|---|---|---|
| `MAX_CALL_DURATION_SECONDS=420` (7 min hard cap) | `config.py`; also set on Vapi assistant | Caps runaway calls in two layers |
| `do_not_call` status auto-skipped | `api/calls.py` | Avoid re-calling refusals |
| Post-call qualifier uses Gemini Flash Lite (cheapest) | `agent/qualifier.py` | Negligible per-call cost |
| Cost stored per-call | `calls.cost_inr` | Vapi reports `cost` (USD) in the end-of-call payload; we convert at ₹84/USD (rough; update for accuracy) |

## What to do next on costs

1. **Run a real call**, capture the `cost` field Vapi puts on the end-of-call report, and recalibrate the model above.
2. **Rebuild `cost_breakdown.xlsx`** with the new layering (Vapi fee + STT + LLM + TTS rows).
3. **Decide on the new monthly budget target.** The original ₹15K/month assumed self-orchestrated pricing; with Vapi's platform fee included, a realistic target at 4,500 min/month is closer to ₹30–40K/month unless we push down TTS choice or strike a committed deal.
