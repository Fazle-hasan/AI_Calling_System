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
| 3 | **Plivo** | https://console.plivo.com | Auth ID, Auth Token; **buy India DID** under Numbers → Phone Numbers |
| 4 | **Deepgram** | https://console.deepgram.com | API key (comes with $200 free credit) |
| 5 | **Smallest.ai** | https://waves.smallest.ai | API key + voice ID (e.g. `emily`, `arjun`) |

## 2. Clone & configure

```bash
cd /Users/fazle.husain/Downloads/Projects/ai_calling_agent
cp .env.example .env
# Edit .env, fill in keys (see .env.example for explanations of each tier)
```

Tiers:
- **Tier 1** (Gemini only) → `/transcribe`, qualifier on uploads
- **Tier 2** (+ Supabase) → CSV uploads + persistence
- **Tier 3** (+ Plivo + STT + TTS) → real calls

## 3. Set up the database

In your Supabase project's SQL editor, paste & run:

```sql
-- File: supabase/migrations/001_init.sql
-- Creates: candidates, calls, transcripts, lead_qualifications, call_batches, call_batch_items, v_daily_call_stats
```

Verify in Table Editor that all 6 tables + 1 view exist.

## 4. Backend setup

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

This installs everything **except** pipecat (split deliberately due to protobuf conflict — see decisions log).

## 5. Voice pipeline venv (required only for live calls)

In a **separate** venv:

```bash
cd backend
python3 -m venv .venv-voice
source .venv-voice/bin/activate
pip install -r requirements-voice.txt
```

> Why two venvs? `pipecat-ai` requires `protobuf>=6` but `google-genai` requires `<6`. Splitting also matches our production deployment shape (REST API and voice workers are separate processes).

## 6. Frontend setup

```bash
cd frontend
npm install
```

## 7. Run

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

Open http://localhost:3000.

### Docker mode

```bash
docker compose up --build
```

## 8. Expose backend to Plivo (for live calls)

Plivo needs a public HTTPS URL to send webhooks and open WebSockets. Pick one:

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

## 9. Configure Plivo

Plivo console → **Voice → Applications → Create new**:

| Field | Value |
|---|---|
| Name | `AI Calling Agent` |
| Answer URL | `https://<PUBLIC_BACKEND_URL>/plivo/inbound` |
| Answer Method | `POST` |
| Hangup URL | `https://<PUBLIC_BACKEND_URL>/plivo/hangup?call_id=unknown` |
| Hangup Method | `POST` |

Then **Numbers → your DID → Edit** → assign this Application.

> Outbound calls set their own per-call URLs, so no extra setup.

## 10. Smoke test

```bash
# Backend health
curl http://localhost:8000/health
# {"status":"ok"}

# Test Gemini STT (needs GOOGLE_API_KEY)
curl -X POST http://localhost:8000/transcribe -F "file=@somesample.wav"

# Test full flow: upload CSV → call your own number
# 1. Open http://localhost:3000/upload
# 2. Drop a 1-row CSV with your phone in E.164 format (+91...)
# 3. Go to /candidates → pick voice → click "Call"
```

## 11. Deploy to production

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
    reverse_proxy /ws/*  localhost:8000
    reverse_proxy localhost:3000
}
```

Set `PUBLIC_BACKEND_URL=https://your-domain.com` in `.env`.

## Troubleshooting

| Problem | Likely cause | Fix |
|---|---|---|
| Backend won't start, "missing field" error | `.env` not loading | Ensure file is at project root or `backend/.env`; loader checks 3 paths |
| `503 Supabase is not configured` | Tier 2 keys missing | Set `SUPABASE_URL` + `SUPABASE_SERVICE_ROLE_KEY` |
| Calls connect but no audio | `PUBLIC_BACKEND_URL` not HTTPS | Plivo refuses ws://; must be wss:// |
| Plivo can't reach our webhooks | ngrok URL wrong / expired | Refresh ngrok and update `.env`; restart backend |
| Pipecat import error in voice worker | Wrong venv | Activate `.venv-voice`, not `.venv` |
| Transcripts empty | Deepgram key invalid or out of credit | Check Deepgram dashboard balance |
| TTS sounds wrong / robotic | Wrong voice ID | Try `emily` first; check Smallest.ai dashboard for valid IDs |
| Audio choppy on calls | VPS too small | Move to ≥2 vCPU; voice worker is CPU-bound |
| Import error: `google.generativeai` | Old SDK still imported somewhere | Run `pip uninstall google-generativeai`; we use `google-genai` now |
