# Setup — From Zero to First Call

## Prerequisites

| Tool | Min version | Verified on dev box |
|---|---|---|
| Python | 3.11 | 3.11.1 |
| Node.js | 20 | 25.2.1 |
| npm | 10 | 11.6.2 |
| Docker | 25 (optional) | 29.0.1 |
| docker compose | v2 (optional) | v2.40.3 |

## 1. Sign up for accounts (in this order)

| # | Provider | URL | Get |
|---|---|---|---|
| 1 | **Google AI Studio** (Gemini) | https://aistudio.google.com/app/apikey | API key (free) |
| 2 | **Supabase** | https://supabase.com | Project URL, service-role key, anon key, DB password |
| 3 | **Vapi** | https://dashboard.vapi.ai | API key, an Assistant id, a phoneNumberId |

Optional, only if you want the dashboard voice-preview endpoint to work:

| # | Provider | URL | Get |
|---|---|---|---|
| – | Deepgram | https://console.deepgram.com | API key |
| – | Smallest.ai | https://waves.smallest.ai | API key + voice id |

## 2. Clone & configure

```bash
cd /Users/fazle.husain/Downloads/Projects/ai_calling_agent
cp .env.example .env
# Edit .env, fill in keys (see .env.example for explanations of each tier)
```

Tiers:
- **Tier 1** (Gemini only) → `/transcribe`, qualifier on uploads, browser chat
- **Tier 2** (+ Supabase) → CSV uploads + persistence
- **Tier 3** (+ Vapi) → real calls

## 3. Set up the database

In your Supabase project's SQL editor:

1. Paste & run `supabase/migrations/001_init.sql` (creates all tables).
2. Paste & run `supabase/migrations/002_plivo_to_vapi.sql` (renames `plivo_call_uuid` → `vapi_call_id`; idempotent — safe on a fresh DB).

Verify in Table Editor that all 6 tables + 1 view exist and the `calls` table has a `vapi_call_id` column.

## 4. Backend setup

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

That's the only venv you need. (The old `.venv-voice` for pipecat is gone — Vapi handles the live pipeline.)

## 5. Frontend setup

```bash
cd frontend
npm install
```

## 6. Run

### Local mode (recommended for dev)

```bash
# Terminal 1: backend
cd backend
source .venv/bin/activate
uvicorn src.main:app --reload --host 0.0.0.0 --port 8000

# Terminal 2: frontend
cd frontend
npm run dev
```

Or use the launcher scripts:

```bash
./start_services.sh    # PIDs → .run/, logs → logs/
./stop_services.sh
./restart_services.sh
```

Open http://localhost:3000.

### Docker mode

```bash
docker compose up --build
```

## 7. Expose backend so Vapi can reach our webhook

Vapi needs a public HTTPS URL to POST events to `/vapi/webhook` (status updates, transcripts, end-of-call report).

### Option A — ngrok

```bash
ngrok http 8000
# copy the https://xxxx.ngrok-free.app URL
```

### Option B — Cloudflare Tunnel

```bash
cloudflared tunnel --url http://localhost:8000
```

Update `.env`:
```
PUBLIC_BACKEND_URL=https://xxxx.ngrok-free.app
```

Restart the backend.

## 8. Configure the Vapi assistant

In the Vapi dashboard:

1. **Assistants → New Assistant**.
2. **Model:** pick (GPT-4o-mini / Gemini / etc.).
3. **Transcriber:** Deepgram Nova-3 recommended for Indian English.
4. **Voice:** pick a provider/voice you like. To A/B test, create multiple assistants and map them via `VAPI_ASSISTANT_OVERRIDES`.
5. **First Message + System Prompt:** drop in the recruiter copy from `backend/src/agent/prompts.py`. Reference variables via `{{candidate_name}}`, `{{company_name}}`, `{{job_title}}`, `{{job_salary_range}}`, `{{recruiter_name}}`, etc. — we send these as `variableValues` on every call.
6. **Maximum Duration:** match `MAX_CALL_DURATION_SECONDS` in `.env` (default 420s).
7. **Advanced → Server URL:**
   - URL: `https://<PUBLIC_BACKEND_URL>/vapi/webhook`
   - Headers: add `X-Webhook-Secret: <same value as VAPI_WEBHOOK_SECRET in .env>`
8. Copy the assistant `id` into `VAPI_ASSISTANT_ID`.

Phone number:

1. **Phone Numbers → Buy** or **Import** (BYO Twilio/Telnyx number).
2. Assign your assistant as the default for inbound.
3. Copy the `phoneNumberId` into `VAPI_PHONE_NUMBER_ID`.

## 9. Smoke test

```bash
# Backend health
curl http://localhost:8000/health
# {"status":"ok"}

# Test Gemini batch transcribe (needs GOOGLE_API_KEY)
curl -X POST http://localhost:8000/transcribe -F "file=@somesample.wav"

# Test full flow:
# 1. Open http://localhost:3000
# 2. Talk to a candidate → Phone Call → enter your own number → Call
# 3. Your phone rings; Vapi assistant greets you.
# 4. After hangup, /calls/<id> shows transcript + qualification.
```

## 10. Deploy to production

### Recommended VPS

- **Hetzner CX22** (Germany / Singapore) — ~₹600/mo, fine for MVP volume.
- **DigitalOcean BLR1** (Bangalore) — slightly more, lowest latency to India.

### Quick deploy

```bash
# On VPS
git clone <repo>
cd ai_calling_agent
cp .env.example .env  # edit with prod keys
docker compose up -d --build
```

Reverse proxy with **Caddy** for auto-HTTPS:

```caddy
your-domain.com {
    reverse_proxy /api/* localhost:8000
    reverse_proxy localhost:3000
}
```

Set `PUBLIC_BACKEND_URL=https://your-domain.com` in `.env` and update the Vapi assistant's Server URL.

## Troubleshooting

| Problem | Likely cause | Fix |
|---|---|---|
| Backend won't start, "missing field" error | `.env` not loading | Ensure file is at project root or `backend/.env`; loader checks 3 paths |
| `503 Supabase is not configured` | Tier 2 keys missing | Set `SUPABASE_URL` + `SUPABASE_SERVICE_ROLE_KEY` |
| `502 telephony provider error` on call | Vapi keys missing or wrong | Check `VAPI_API_KEY`, `VAPI_ASSISTANT_ID`, `VAPI_PHONE_NUMBER_ID` |
| `403` on /vapi/webhook | Header mismatch | `X-Webhook-Secret` on Vapi side must match `VAPI_WEBHOOK_SECRET` |
| Vapi can't reach our webhook | ngrok URL wrong / expired | Refresh ngrok, update `.env`, update Vapi assistant Server URL |
| Transcripts empty | Webhook unreachable, or assistant not configured for transcript events | Check Vapi call log; verify Server URL config |
| Qualifier never runs | `end-of-call-report` webhook didn't reach us | Re-trigger manually via the "Re-qualify" button on the call detail page |
| Voice sounds wrong | Vapi assistant voice config | Change in Vapi dashboard, or create a new assistant + map via `VAPI_ASSISTANT_OVERRIDES` |
