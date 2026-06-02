# ElevenLabs (optional)

> **Status (June 2026):** With Vapi owning the live pipeline ([Decision 14](../07-decisions.md#decision-14--replace-plivo--pipecat-with-vapi-full-platform-swap)), enabling ElevenLabs is a dashboard toggle on the Vapi assistant — no code change needed. The Pipecat snippet below is historical.

## Why we'd add it

- **Best voice quality** in the industry today (April 2026).
- **75 ms latency** with Flash v2.5 — fastest commercially available.
- Smooth multi-lingual support (Hindi, Tamil, Telugu) without separate models.

## Why it's not in the default stack

- **2.5× more expensive** than Smallest.ai per character.
- Quality difference is mostly noticeable for narration / VIP outreach, not typical BPO screening.
- Smallest.ai's Indian voices are already "good enough" for our use case.

## Pricing

| Model | $/1k chars | ₹/1k chars |
|---|---:|---:|
| Flash v2.5 | $0.050 | ₹4.25 |
| Multilingual v2 | $0.100 | ₹8.50 |
| Conversational AI | platform pricing | varies |

## When to enable

- For "hot leads" (`interest_level=high`) on outbound follow-up.
- When user demands premium voice quality.
- For multi-lingual campaigns (Hindi-mixed conversation).

## How to wire (skeleton)

1. Add to `.env`:
   ```
   ELEVENLABS_API_KEY=...
   ELEVENLABS_VOICE_ID=...
   ```
2. Add a Pipecat ElevenLabs TTS branch in `pipeline.py::_build_tts()`:
   ```python
   if voice == "eleven" and settings.elevenlabs_api_key:
       from pipecat.services.elevenlabs.tts import ElevenLabsTTSService
       return ElevenLabsTTSService(api_key=settings.elevenlabs_api_key, voice_id=settings.elevenlabs_voice_id)
   ```
3. Surface "Premium" toggle in frontend's VoiceToggle component.

## Cost impact

If used for ALL calls (4,500 min/mo, 350 chars/min):
- 1,575,000 chars × $0.050/1k = **$78.75/mo ≈ ₹6,690/mo**
- vs Smallest.ai ₹2,680/mo → **₹4,000/mo more**

If used for top 10% of calls (premium tier):
- ~₹400/mo additional — easily justifiable for high-value leads.
