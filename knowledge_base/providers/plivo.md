# Plivo

> **🛑 DEPRECATED (June 2026).** Plivo was removed from the live stack in [Decision 14](../07-decisions.md#decision-14--replace-plivo--pipecat-with-vapi-full-platform-swap). Live calls now run on Vapi — see [`providers/vapi.md`](./vapi.md) instead. This file is kept as historical reference; the content below describes the pre-migration setup and is no longer wired in code.

## Why (historical)

Cheapest reliable telephony for India + native AudioStream WebSocket protocol that pairs perfectly with Pipecat.

## Account

- Console: https://console.plivo.com
- Region: pick India (BLR1) at signup for lowest carrier latency.
- Buy a number under **Numbers → Phone Numbers**. India local mobile DID rents for **₹250/month**.

## Credentials

| Var | Where in console |
|---|---|
| `PLIVO_AUTH_ID` | Account → Auth & Keys |
| `PLIVO_AUTH_TOKEN` | Account → Auth & Keys |
| `PLIVO_FROM_NUMBER` | Numbers → Phone Numbers (use E.164: `+9180...`) |

## Pricing (verified April 2026 from https://www.plivo.com/voice/pricing/in/)

| Item | Price |
|---|---:|
| Outbound to IN local mobile | ₹0.74/min |
| Inbound to DID | ₹0.34/min |
| DID rental (local mobile) | ₹250/month |
| Audio streaming | included |
| Recording | included |
| Answering Machine Detection (AMD) | included |
| Outbound to landline | ₹0.50-0.74/min depending on circle |

## Application setup

In Plivo console → **Voice → Applications → Create**:

| Field | Value |
|---|---|
| Name | `AI Calling Agent` |
| Answer URL | `https://YOUR_PUBLIC_URL/plivo/inbound` (POST) |
| Hangup URL | `https://YOUR_PUBLIC_URL/plivo/hangup` (POST) |

Then **Numbers → your DID → Edit → Application** = the one you just created.

## Webhook contract (what we expect)

| Endpoint | Method | Purpose |
|---|---|---|
| `/plivo/answer` | POST | Returns Plivo XML with `<Stream>` tag pointing at our WS endpoint |
| `/plivo/inbound` | POST | Same as answer for inbound flows; looks up caller-ID for context |
| `/plivo/hangup` | POST | Plivo notifies us; we kick off post-call qualification |
| `/ws/plivo/{call_id}` | WS | Plivo opens this; bi-directional μ-law base64 audio |

## Plivo XML we generate (`telephony/plivo_client.py`)

```python
def build_stream_xml(websocket_url: str) -> str:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
  <Stream
    streamTimeout="600"
    keepCallAlive="true"
    bidirectional="true"
    contentType="audio/x-mulaw;rate=8000">
    {websocket_url}
  </Stream>
</Response>"""
```

## Outbound call (REST)

```python
client.calls.create(
    from_=settings.plivo_from_number,
    to_=candidate_phone,
    answer_url=f"{public_url}/plivo/answer?call_id={call_id}",
    answer_method="POST",
    hangup_url=f"{public_url}/plivo/hangup?call_id={call_id}",
    machine_detection="hangup",  # bail on voicemail
    machine_detection_time=5000,
    time_limit=settings.max_call_duration_seconds,
)
```

## Audio stream protocol (μ-law 8 kHz)

WebSocket frames Plivo sends:
```json
{"event": "start",   "stream_sid": "...", "call_id": "..."}
{"event": "media",   "stream_sid": "...", "media": {"payload": "<base64 μ-law>", "timestamp": "...", "track": "inbound"}}
{"event": "stop",    "stream_sid": "..."}
```

WebSocket frames we send back:
```json
{"event": "media", "stream_sid": "...", "media": {"payload": "<base64 μ-law>"}}
```

Implementation in `backend/src/agent/plivo_transport.py`.

## Gotchas

| Gotcha | Note |
|---|---|
| `answer_url` must return XML with `Content-Type: text/xml` | We do this in `api/calls.py` |
| Plivo will retry webhook calls 3× with 5-sec backoff if we 5xx | Make handlers idempotent |
| Bidirectional streams need HTTPS+WSS in production | Don't even try ws:// |
| Audio is μ-law 8kHz | Convert to PCM 16kHz before STT |
| Indian carrier blocking on cold DIDs | Warm new DIDs slowly (50→200→500/day over a week) |
| AMD adds 4-7s detection latency | Worth it; saves 10-20% calls hitting voicemail |
| Cost rounding | Plivo bills in 6-second increments after first 30 |

## Failover plan

When scaling beyond ~10k calls/day, add **Telnyx** as failover:
1. Add `TELNYX_API_KEY`, `TELNYX_PHONE_NUMBER` env vars.
2. Wrap Plivo `place_call` in try/except → fallback to Telnyx.
3. Webhook contract is similar enough to share most code.
