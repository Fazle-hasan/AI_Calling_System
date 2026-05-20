# Smallest.ai

## Why

- Cheapest TTS we found at **$0.020/1k chars** (Lightning V2).
- Native Indian voices that sound natural for BPO calls.
- Indian company → easier business hours support overlap.
- ~100 ms latency, fast enough for real-time conversation.

## Account

- Console: https://waves.smallest.ai
- Sign up, verify email, navigate to **API Keys**.

## Credentials

| Var | Source |
|---|---|
| `SMALLEST_API_KEY` | Dashboard → API Keys |
| `SMALLEST_VOICE_ID` | Dashboard → Voices (default: `emily`) |

## Voices we use

| Voice ID | Description |
|---|---|
| `emily` | Default. Female, warm, Indian-English. Good for first contact. |
| `arjun` | Male, professional, clear. Good for outbound role pitches. |
| `diya` | Female, younger, friendly. Good for casual screens. |
| `raj` | Male, mature. |
| `isha` | Female, neutral accent. |

A/B test which one converts better in your funnel.

## Pricing (verified April 2026 from https://smallest.ai/pricing)

| Service | Price |
|---|---:|
| Lightning V2 TTS | $0.020/10k chars |
| Lightning V3.1 TTS (newer) | $0.025/10k chars |
| Pulse Realtime STT | $0.008/min |
| Pulse Batch STT | $0.005/min |

Wait — re-reading the official page, the unit there is **per 10k chars**, not per 1k. Verify before final invoice.

In ₹ (Lightning V2 at $0.020/10k chars = $0.002/1k chars × ₹85 = ₹0.17/1k chars).

> **Pricing-unit ambiguity:** double-check this in the contract or invoice before scaling. Our cost spreadsheet uses the more conservative ₹1.70/1k chars assumption (10× higher). At the lower rate (₹0.17/1k), monthly TTS bill drops from ₹2,700 to ₹270 — even better but verify first.

## Models

| Model | Use case |
|---|---|
| Lightning V2 | Production default — best price/perf |
| Lightning V3.1 | Use when you want higher quality at slightly more $$ |
| Pulse Realtime | Live STT, alternative to Deepgram |
| Pulse Batch | Post-call STT for QA |

## API endpoint

```
POST https://waves-api.smallest.ai/api/v1/lightning-large/get_speech
Authorization: Bearer <SMALLEST_API_KEY>
Content-Type: application/json

{
  "text": "Hello, this is Emily from XYZ BPO...",
  "voice_id": "emily",
  "sample_rate": 24000,
  "speed": 1.0,
  "format": "wav"
}
```

Returns audio bytes (WAV by default).

## Pipecat integration (custom)

We wrote a custom Pipecat TTS service since there's no built-in:

| File | Purpose |
|---|---|
| `backend/src/agent/tts_smallest.py` | `SmallestTTSService` extending Pipecat's `WordTTSService` |

It chunks long sentences, streams bytes through Pipecat's frame system, handles backpressure during interruptions.

## Gotchas

| Gotcha | Note |
|---|---|
| Pricing unit ambiguity | Verify $0.020 is per 10k or per 1k chars before contract |
| Sample rate | We request 24 kHz; transport down-samples to 8 kHz μ-law for Plivo |
| No partial streaming | TTS returns whole utterance; for longer responses, chunk by sentence |
| Voice IDs are case-sensitive | `emily` works, `Emily` may not |
| Free tier limited | Move to paid plan for production volume |
| Latency | 100-150 ms; Pipecat's barge-in helps cover this |

## Failover

If Smallest.ai is down, our pipeline auto-falls back to **Deepgram Aura-2** (provided `DEEPGRAM_API_KEY` is set, which it always will be for STT anyway).

Logic in `backend/src/agent/pipeline.py::_build_tts()`.

## Cost at our volume

Assuming 350 chars/min agent speech, 4,500 min/mo:
- Total chars/mo = 1,575,000
- At $0.020/10k chars = $3.15/mo ≈ **₹268/mo**
- At $0.020/1k chars = $31.50/mo ≈ **₹2,680/mo**

Either way, well within budget.

## Future: ElevenLabs as premium tier

For VIP candidates or A/B testing, we can swap to ElevenLabs Flash v2.5 ($0.05/1k chars; ₹4.25/1k):
- 75 ms latency (vs 100 ms).
- More natural voices.
- Multi-lingual easier.
- Costs ~₹4,000/mo extra at full volume — only justify for hot leads.
