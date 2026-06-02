# Deepgram

> **Status (June 2026):** No longer wired into the live call path. STT/TTS during calls is configured **inside the Vapi assistant** ([Decision 14](../07-decisions.md#decision-14--replace-plivo--pipecat-with-vapi-full-platform-swap)) — pick Deepgram there if you want it. The Pipecat code snippets below are kept as historical reference. Our dashboard's `/tts/voices` and `/tts/preview` endpoints still hit Deepgram directly for **previews only**.

## Why

- Lowest-latency real-time STT (typically <200 ms).
- Best accuracy on Indian-English accents in our spot-checks.
- Decent TTS (Aura-2) as a backup option.
- Ships with $200 of free credits — perfect for dev/MVP.

## Account

- Console: https://console.deepgram.com
- Region: choose `us-east-1` or `eu-central-1` (no India region today; latency to BLR ~110-150 ms).

## Credentials

| Var | Source |
|---|---|
| `DEEPGRAM_API_KEY` | Console → API Keys → Create new |

Single key works for both STT and TTS.

## Pricing (verified April 2026 from https://deepgram.com/pricing)

| Service | PAYG | Growth (~$4k/yr commit) | Notes |
|---|---:|---:|---|
| Nova-3 Monolingual STT | $0.0077/min | $0.0065/min | English-only; what we use |
| Nova-3 Multilingual STT | $0.0092/min | $0.0078/min | If we add Hindi later |
| Nova-2 STT | $0.0058/min | $0.0049/min | Older; cheaper but less accurate |
| Aura-2 TTS | $0.030/1k chars | $0.027/1k chars | Newer voices |
| Aura-1 TTS | $0.0150/1k chars | $0.0135/1k chars | Cheaper, fewer voices |
| Voice Agent API (full bundle) | $0.075/min | — | Don't use; we orchestrate ourselves |

## Models we use

Currently hardcoded in `backend/src/agent/pipeline.py` (not env-configurable yet — TODO):

| Service | Value | Why |
|---|---|---|
| STT | `nova-3` | Best accuracy + speed for English |
| TTS | `aura-2-amalthea-en` | Used only as TTS fallback |

Other Aura-2 voices: `aura-2-asteria-en`, `aura-2-luna-en`, `aura-2-stella-en`, etc. See https://developers.deepgram.com/docs/aura-tts.

> If you want voice/model selection without code changes, surface `DEEPGRAM_MODEL` and `DEEPGRAM_TTS_MODEL` env vars in `config.py` and read them in `pipeline.py`. Skipped for v1 to keep the env surface small.

## STT integration

Pipecat ships with built-in Deepgram support. We just pass the API key:

```python
from pipecat.services.deepgram.stt import DeepgramSTTService
stt = DeepgramSTTService(api_key=settings.deepgram_api_key, model="nova-3-general")
```

Streaming over WebSocket; partial results available; we use final transcripts only for LLM input.

## TTS integration (fallback only)

```python
from pipecat.services.deepgram.tts import DeepgramTTSService
tts = DeepgramTTSService(api_key=settings.deepgram_api_key, voice="aura-2-asteria-en")
```

Outputs PCM 24 kHz; transport down-samples to 8 kHz μ-law for Plivo.

## Endpoints

- WebSocket STT: `wss://api.deepgram.com/v1/listen`
- HTTP STT (batch): `https://api.deepgram.com/v1/listen`
- TTS: `https://api.deepgram.com/v1/speak`

## Gotchas

| Gotcha | Note |
|---|---|
| Free credits expire | $200 starts ticking on signup; use it or lose it |
| No India region | ~150 ms latency added; acceptable for now |
| Punctuation flags | Default off — we set `punctuate=true&smart_format=true` for cleaner transcripts |
| VAD interaction | Pipecat handles VAD with Silero; Deepgram VAD is okay but Silero is more accurate |
| Audio format | Deepgram accepts most things; we send PCM 16 kHz |

## Cost at our volume

4,500 min/month × $0.0077 = $34.65/mo ≈ **₹2,945/mo** (PAYG).
Worth committing to Growth tier ($4k annual = ~₹28k/mo across all services) once we're past 10k calls/month.
