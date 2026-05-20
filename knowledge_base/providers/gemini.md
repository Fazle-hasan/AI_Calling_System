# Gemini (Google AI Studio)

## Roles

We use Gemini for **three** things:

1. **LLM** — main conversation brain in real-time calls.
2. **Lead qualifier** — post-call structured-output classifier.
3. **STT (optional)** — fallback if Deepgram is missing; also for batch transcription of recordings.

## Account

- Console: https://aistudio.google.com/app/apikey
- Region: global; pick the project you want billing under.
- Free tier is generous; paid tier starts billing your linked GCP project.

## Credentials

| Var | Source |
|---|---|
| `GOOGLE_API_KEY` | aistudio.google.com → Get API Key |
| `GEMINI_MODEL` | `gemini-2.5-flash-lite` (current default) |

## Models we use

| Use case | Model | Why |
|---|---|---|
| Live conversation | `gemini-2.5-flash-lite` | Cheapest reliable; fast; good function calling |
| Post-call qualification | `gemini-2.5-flash-lite` | Same — can output strict JSON via response schema |
| Batch STT (recordings) | `gemini-2.5-flash-lite` | Native audio in; super cheap (~$0.0006/min) |
| Live STT (Pipecat fallback) | `gemini-2.5-flash-native-audio` | Realtime audio in; pricier than Deepgram |

## Pricing (verified April 2026 from https://ai.google.dev/gemini-api/docs/pricing)

### `gemini-2.5-flash-lite`

| Token type | Free | Paid |
|---|:---:|---:|
| Text input | Free | $0.10/M |
| Audio input | Free | $0.30/M |
| Video input | Free | $0.30/M |
| Output | Free | $0.40/M |
| Cached input | — | $0.025/M |

In ₹ (paid): text in = ₹8.50/M · audio in = ₹25.50/M · output = ₹34/M.

### `gemini-2.5-flash-native-audio` (Live API)

| Token type | Paid |
|---|---:|
| Text input | $0.50/M |
| Audio/video input | $3.00/M |
| Text output | $2.00/M |
| Audio output | $12.00/M |

> **Important:** Live API is 30× more expensive on audio. Only use for STT if Deepgram is unavailable.

## Deprecation timeline

| Model | Status | Migration |
|---|---|---|
| `gemini-1.5-pro` | Deprecated | Already gone |
| `gemini-1.5-flash` | Deprecated | Already gone |
| `gemini-2.0-flash` | **Sunsetting June 1, 2026** | Migrate to `gemini-2.5-flash-lite` |
| `gemini-2.5-flash-lite` | Active (default) | — |
| `gemini-2.5-flash` | Active | More capable; ~3× more expensive |
| `gemini-2.5-pro` | Active | Best quality; not needed for our use case |

## SDK choice

We use **`google-genai`** (modern SDK), not the deprecated `google-generativeai`.

```python
from google import genai
client = genai.Client(api_key=settings.google_api_key)
```

If you find an old `google.generativeai` import anywhere, replace it.

## Code locations

| What | File |
|---|---|
| Live LLM in pipeline | `backend/src/agent/pipeline.py` (Pipecat's `GoogleLLMService`) |
| Post-call qualifier | `backend/src/agent/qualifier.py::qualify_call` |
| Audio-aware qualifier | `backend/src/agent/qualifier.py::qualify_call_from_audio` |
| Batch STT helper | `backend/src/agent/gemini_stt.py::transcribe_bytes / transcribe_file` |
| Live STT class (Pipecat fallback) | `backend/src/agent/gemini_stt.py::GeminiLiveSTT` |
| `/transcribe` endpoint | `backend/src/api/transcribe.py` |

## Qualifier prompt + JSON schema

The qualifier sends Gemini the full transcript and asks for structured JSON:

```python
response_schema = {
    "type": "object",
    "properties": {
        "is_lead":         {"type": "boolean"},
        "interest_level":  {"type": "string", "enum": ["high", "medium", "low", "none"]},
        "next_action":     {"type": "string", "enum": ["schedule_interview", "callback", "send_info", "no_action"]},
        "callback_time":   {"type": "string"},
        "objections":      {"type": "array", "items": {"type": "string"}},
        "summary":         {"type": "string"},
        "experience_years": {"type": "number"},
        "expected_ctc":    {"type": "string"},
        "notice_period":   {"type": "string"},
        "current_location": {"type": "string"},
        "shift_preference": {"type": "string"},
    },
    "required": ["is_lead", "interest_level", "next_action", "summary"],
}
```

Strict JSON via Gemini's `response_mime_type="application/json"`.

## Gotchas

| Gotcha | Note |
|---|---|
| Old SDK still works but is unmaintained | Use `google-genai`, not `google-generativeai` |
| Audio input billed by the **second** of media, not chars/tokens | $0.0006-0.003/min depending on model |
| Live API audio output is expensive | Don't use Gemini for both STT and TTS in same call unless cost-justified |
| Function calling with strict schemas requires `response_mime_type` | We set this in qualifier |
| API key works globally | No per-region setup |
| Free tier rate-limited (~60 RPM) | Move to paid for production |

## Cost at our volume

LLM (Gemini 2.5 Flash Lite, conversation only):
- ~3,000 input tokens/call (system + transcript so far) × 1,500 calls = 4.5 M/mo → $0.45 → ₹38
- ~700 output tokens/call × 1,500 calls = 1.05 M/mo → $0.42 → ₹36
- **~₹74/mo total LLM** (essentially free; we underestimated savings here earlier)

Qualifier:
- Once per call. ~2k in + ~300 out → ~$0.0004/call → ₹0.034/call × 1,500 = **₹51/mo**.

Live audio STT fallback (if Deepgram missing):
- Audio input: 4,500 min × $3/M tokens × ~10k tokens/min = ~$135/mo ≈ **₹11,475/mo**
- Way more than Deepgram (₹2,945/mo) — that's why Deepgram is preferred.
