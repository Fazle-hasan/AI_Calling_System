# Troubleshooting

Quick lookup for "X is broken" situations encountered or anticipated.

## Backend won't start

| Symptom | Likely cause | Fix |
|---|---|---|
| `ImportError: cannot import name 'X' from 'pipecat'` | Pipecat API changed in newer version | Pin `pipecat-ai==0.0.108` in `requirements-voice.txt` |
| `pydantic_settings.exceptions.ValidationError` | Required field missing | Should never happen; all fields default to `""`. If it does, check `config.py` |
| Server boots but immediately exits | uvicorn workers + reload conflict | Use either `--reload` OR `--workers N`, not both |
| `ModuleNotFoundError: google.genai` | Old SDK still pinned | Run `pip uninstall google-generativeai && pip install google-genai` |
| `.env` not loading | Wrong cwd | Confirm `_candidate_env_files()` finds your `.env`; print the path on startup |

## Calls don't connect

| Symptom | Cause | Fix |
|---|---|---|
| Plivo call hangs up immediately | Webhook URL returns 5xx | Check backend logs; ensure `/plivo/answer` returns valid XML |
| "Number not in service" message | Plivo DID not assigned to Application | Plivo console → Numbers → DID → Application |
| Webhook never reached | Local backend not exposed | Run ngrok / cloudflared; update `PUBLIC_BACKEND_URL` |
| `403 Forbidden` from Plivo on REST call | Wrong Auth ID or Token | Re-check `.env` against Plivo console |
| Outbound goes to voicemail and bills | AMD not enabled | Add `machine_detection="hangup"` to `place_call` |

## No audio on the call

| Symptom | Cause | Fix |
|---|---|---|
| Silence on candidate side | TTS not configured | Set `SMALLEST_API_KEY` or `DEEPGRAM_API_KEY` |
| Silence on agent side | STT not configured | Set `DEEPGRAM_API_KEY` |
| Robotic / wrong language voice | Wrong `SMALLEST_VOICE_ID` | Try `emily` or `arjun` |
| Choppy audio | VPS undersized | Move to ≥ 2 vCPU; voice work is CPU-bound |
| WS connection refused | Plivo got `ws://`, needs `wss://` | Set `PUBLIC_BACKEND_URL` to `https://...` |
| Audio is there but garbled | Sample-rate mismatch | Plivo expects μ-law 8 kHz; check `plivo_transport.py` resampling |

## STT issues

| Symptom | Cause | Fix |
|---|---|---|
| Empty transcripts | Deepgram credit exhausted | Check Deepgram console balance |
| Only first phrase transcribed | WS connection dying | Check Pipecat logs for reconnect events |
| Wrong words for Indian accents | Wrong Deepgram model | Use `nova-3-general`; for accent-heavy, try `nova-3-conversationalai` (when available) |
| Transcripts very late | Network latency to Deepgram | If sustained, switch to `enhanced` tier or move VPS closer to AWS us-east |

## TTS issues

| Symptom | Cause | Fix |
|---|---|---|
| Smallest.ai 401 | API key wrong | Re-copy from waves dashboard |
| Smallest.ai 429 | Rate limited | Reduce concurrency or upgrade plan |
| Sentences cut off mid-word | Streaming chunking too aggressive | Adjust chunking logic in `tts_smallest.py` |
| Latency >300 ms before voice | TTS provider latency | Try `aura-2` fallback to compare |

## Lead qualifier returning garbage

| Symptom | Cause | Fix |
|---|---|---|
| Always returns `interest_level: medium` | Transcript empty | Check transcripts table; STT might not be writing |
| JSON parse error | Gemini returned non-JSON | Confirm `response_mime_type="application/json"` and `response_schema` are set |
| "I cannot help with that" | Safety filter | Reduce Hindi/regional language; ensure prompt doesn't trip safety |
| Fields missing | Schema field optional | Field is filled only if mentioned in transcript; check transcript content |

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
| Monthly bill > ₹15k | Calls running long | Check `MAX_CALL_DURATION_SECONDS`; tune system prompt for shorter responses |
| Hitting Gemini free-tier limits | RPM limit (60) | Upgrade GCP project to paid; ~$10-20 covers our volume |
| Plivo bill higher than expected | International calls accidentally placed | Add country whitelist in candidate validation |
| TTS chars > expected | Agent over-talking | Tune system prompt to be terser; cap response tokens |
| STT minutes > expected | Long silences with VAD off | Enable Silero VAD properly in Pipecat; cap call duration |

## How to read the logs

```bash
# Tail everything
tail -f backend/logs/app.log

# Errors only
tail -f backend/logs/error.log

# Per-call structured events
cat backend/logs/calls.jsonl | jq 'select(.call_id=="abc-123")'

# Or use the UI:
# http://localhost:3000/logs
```

Each log line carries a `request_id` — search across files with that ID to follow a request through the system.
