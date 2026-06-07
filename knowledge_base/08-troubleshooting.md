# Troubleshooting

> **Active live-call path, June 4, 2026:** Twilio Media Streams + Pipecat +
> Gemini Live. If a phone rings and then errors, first verify that
> `PUBLIC_BACKEND_URL` is reachable and `/twilio/outbound` appears in backend
> logs. On Windows, `start_windows.ps1` now starts the configured ngrok tunnel.
> Live audio requires `GEMINI_LIVE_MODEL=gemini-2.5-flash-native-audio-preview-12-2025`.

Quick lookup for "X is broken" situations encountered or anticipated.

## Backend won't start

| Symptom | Likely cause | Fix |
|---|---|---|
| `pydantic_settings.exceptions.ValidationError` | Required field missing | Should never happen; all fields default to `""`. If it does, check `config.py` |
| Server boots but immediately exits | uvicorn workers + reload conflict | Use either `--reload` OR `--workers N`, not both |
| `ModuleNotFoundError: google.genai` | Old SDK still pinned | `pip uninstall google-generativeai && pip install google-genai` |
| `.env` not loading | Wrong cwd | Confirm `_candidate_env_files()` finds your `.env`; print the path on startup |
| `ImportError: pipecat` / `plivo` | Stale code referencing the removed pipeline | These modules were deleted in Decision 14; remove or migrate the import |

## Outbound calls fail

| Symptom | Cause | Fix |
|---|---|---|
| `502 telephony provider error` from `/calls/trigger` | Vapi keys missing/wrong | Check `VAPI_API_KEY`, `VAPI_ASSISTANT_ID`, `VAPI_PHONE_NUMBER_ID` in `.env`; backend log will show Vapi's response body |
| `401` from Vapi | Using the public key by accident | Use the **private** API key from Vapi → Org Settings |
| `404 phoneNumberId not found` | UUID mismatch / wrong org | Re-copy from Vapi → Phone Numbers → click number → page URL |
| `404 assistantId not found` | Same | Re-copy from Vapi → Assistants → click assistant |
| Call places but candidate's phone never rings | Vapi credit exhausted or telephony region restricted | Check Vapi billing + the assistant's allowed regions |

## Webhooks not arriving

| Symptom | Cause | Fix |
|---|---|---|
| Status / transcript / end-of-call never logged | Vapi can't reach us | Verify `PUBLIC_BACKEND_URL` is HTTPS and matches the Server URL on the Vapi assistant |
| `403 invalid Vapi webhook signature` in our logs | Header mismatch | Vapi assistant's Server URL headers must include `X-Webhook-Secret: <same as VAPI_WEBHOOK_SECRET>` |
| Vapi dashboard shows webhook timeouts | Backend slow or down | Tail `logs/backend.log`; webhooks must respond within Vapi's timeout (~10s default) |
| `column calls.vapi_call_id does not exist` | Migration 002 not applied | Run `supabase/migrations/002_plivo_to_vapi.sql` in the Supabase SQL editor (idempotent) |
| `column calls.plivo_call_uuid does not exist` | Migration 002 already applied; stale code | Pull latest; the codebase uses `vapi_call_id` now |

## Audio / voice quality issues (handled in Vapi)

Live STT, LLM, TTS, VAD, and barge-in all live inside the Vapi assistant config. Tune them in the Vapi dashboard:

| Symptom | Where to look in Vapi |
|---|---|
| Silence / no agent voice | Assistant → Voice — is a provider key configured on the Vapi side? |
| Empty / wrong transcripts | Assistant → Transcriber — Deepgram Nova-3 English-India recommended for Indian accents |
| Agent talks over the candidate | Assistant → Advanced → Interruption Threshold / Backchanneling |
| Long silence before reply | Assistant → Model — try a faster model (e.g. GPT-4o-mini, Gemini Flash) |

Our `/tts/voices` and `/tts/preview` endpoints hit Smallest/Deepgram directly for **dashboard previews only** — they don't drive live calls.

## Lead qualifier returning garbage

| Symptom | Cause | Fix |
|---|---|---|
| Always returns `interest_level: medium` | Transcript empty | Check `transcripts` table; if empty, the Vapi `transcript` webhook isn't reaching us |
| JSON parse error | Gemini returned non-JSON | Confirm `response_mime_type="application/json"` and `response_schema` are set (they are in `qualifier.py`) |
| "I cannot help with that" | Safety filter tripped | Reduce mixed-language content; ensure prompt doesn't trip safety |
| Fields missing | Optional field | Field is filled only if mentioned in transcript; check transcript content |

## Frontend issues

| Symptom | Cause | Fix |
|---|---|---|
| KPI cards all zero | Supabase not configured | Set `SUPABASE_URL` + service_role key |
| `axios: Network Error` | CORS | Backend's CORS allows `http://localhost:3000` already; check `NEXT_PUBLIC_API_URL` |
| Build fails on Vercel | Bad env var | Set `NEXT_PUBLIC_API_URL` in Vercel dashboard |
| Logs page empty | No logs yet | Make a call; logs only appear after first activity |
| Live transcript on call detail not updating | Polling interval too long | Default is 2 sec; reduce in React Query setup |

## Performance / cost issues

| Symptom | Cause | Fix |
|---|---|---|
| Monthly Vapi bill higher than expected | Long calls | Set Maximum Duration on the Vapi assistant + keep `MAX_CALL_DURATION_SECONDS` matched; tune system prompt for shorter responses |
| Hitting Gemini free-tier limits on qualifier | RPM limit (60) | Upgrade GCP project to paid; ~$10–20 covers our volume |
| Vapi bills for unreachable / busy numbers | Vapi still pays the carrier for the attempt | Filter `do_not_call` and known-bad numbers before triggering |

## How to read the logs

```bash
# Launcher-managed stdout/stderr (uvicorn + npm)
tail -f logs/backend.log
tail -f logs/frontend.log

# Backend app logs (loguru sinks)
tail -f backend/logs/app.log
tail -f backend/logs/error.log

# Per-call structured events
cat backend/logs/calls.jsonl | jq 'select(.call_id=="abc-123")'

# Or use the UI:
# http://localhost:3000/logs
```

Each log line carries a `request_id` — search across files with that ID to follow a request through the system.
