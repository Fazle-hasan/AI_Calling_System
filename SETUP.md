# Step-by-step Setup Guide

This walks you through getting the AI calling agent running end-to-end: accounts, keys, database, local run, and putting it in front of Plivo.

---

## 1. Create accounts & grab keys

| Service | Plan | What to copy |
|---|---|---|
| [Supabase](https://supabase.com) | Free | Project URL, **service_role** key, **anon** key, Postgres connection string |
| [Plivo](https://plivo.com) | Pay-as-you-go | Auth ID, Auth Token; buy an **India DID** number (~$1/mo) |
| [Deepgram](https://console.deepgram.com) | Free $200 credit | API key |
| [Google AI Studio](https://aistudio.google.com/app/apikey) | Free | API key (for Gemini Flash) |
| [Smallest.ai](https://waves.smallest.ai) | Pay-as-you-go | API key, pick a voice id (e.g. `emily`, `arjun`, `diya`) |

---

## 2. Set up the database

1. In your Supabase project → **SQL editor** → **New query**.
2. Paste the full contents of `supabase/migrations/001_init.sql` and run it.
3. Verify: **Table editor** now shows `candidates`, `calls`, `transcripts`, `lead_qualifications`, `call_batches`, `call_batch_items`.

---

## 3. Fill in `.env`

```bash
cp .env.example .env
```

Open `.env` and set every variable. The ones you **must** fill for anything to work:

- `PUBLIC_BACKEND_URL` — start with `http://localhost:8000`; you'll update after step 6.
- `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_ANON_KEY`, `DATABASE_URL`
- `PLIVO_AUTH_ID`, `PLIVO_AUTH_TOKEN`, `PLIVO_FROM_NUMBER` (your DID, E.164 format)
- `DEEPGRAM_API_KEY`
- `GOOGLE_API_KEY`
- `SMALLEST_API_KEY`, `SMALLEST_VOICE_ID`
- `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY` (same as Supabase pair)

Customize the job copy (`COMPANY_NAME`, `JOB_TITLE`, etc.) — the agent speaks these aloud.

---

## 4. Run the stack

### Option A — Docker (recommended)

```bash
docker compose up --build
```

### Option B — Local

```bash
# Terminal 1 — backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn src.main:app --reload --host 0.0.0.0 --port 8000

# Terminal 2 — frontend
cd frontend
npm install
npm run dev
```

Open http://localhost:3000 — you should see the dashboard.

---

## 5. Upload candidates

1. In the UI go to **Upload CSV**.
2. Drop the example file `backend/data/candidates.example.csv` (edit phone numbers to your own first for a test).
3. Verify candidates show up under **Candidates**.

---

## 6. Expose the backend to Plivo

Plivo needs a **public HTTPS** URL to send webhooks & open WebSockets.

### Dev — ngrok

```bash
ngrok http 8000
```

Copy the `https://xxxx.ngrok-free.app` URL and:

1. Update `PUBLIC_BACKEND_URL` in `.env` to that URL.
2. Restart the backend (`docker compose up -d --force-recreate backend`).

### Prod — deploy to a VPS

Deploy `docker-compose up -d` on any VPS (Hetzner CX22 in Singapore/Germany is fine; DigitalOcean BLR1 gives lowest latency to India). Put it behind Caddy / nginx + Let's Encrypt. Set `PUBLIC_BACKEND_URL=https://your-domain.com`.

---

## 7. Wire up Plivo

In the Plivo console:

1. **Voice → Applications → Create new**
   - Name: `AI Calling Agent`
   - Answer URL: `https://<PUBLIC_BACKEND_URL>/plivo/inbound`
   - Answer Method: `POST`
   - Hangup URL: `https://<PUBLIC_BACKEND_URL>/plivo/hangup?call_id=unknown` (for inbound legs Plivo sends `CallUUID`, our hangup route logs best-effort)
   - Hangup Method: `POST`
2. **Numbers → your DID → Edit** → assign this application. Now inbound calls will hit our agent.

Outbound calls set their own Answer/Hangup URLs per call, so no extra config needed.

---

## 8. Make your first call

1. In the UI go to **Candidates**, pick a row (your own number first!), choose voice provider **Smallest.ai** or **Deepgram Aura**.
2. Click **Call**.
3. Your phone rings. Pick up — the agent greets you and starts qualifying.
4. After the call, open **Calls → <the call>** — you'll see the transcript appear in real-time and the lead qualification populate ~5 seconds after hangup.

---

## 9. Trial both voices (A/B test)

1. Select 25 candidates → Voice = **Smallest.ai** → **Call selected**.
2. Select another 25 → Voice = **Deepgram Aura** → **Call selected**.
3. Next day, open the **Dashboard** → scroll to **Voice A/B** chart to compare `calls` vs `leads` per voice.

---

## 10. Daily operations

- Upload fresh CSVs anytime from **Upload CSV** (duplicates are updated in place by phone number).
- Candidates marked `do_not_call` are auto-skipped by the call trigger.
- Calls older than `MAX_CALL_DURATION_SECONDS` (default 7 min) are auto-hung-up.
- Re-qualify any call by opening it and clicking **Re-qualify** (useful if you edit the qualifier prompt).

---

## Troubleshooting

- **No audio from agent** — make sure `PUBLIC_BACKEND_URL` is `https://` (not http) in prod, and your TLS cert is valid. Plivo will refuse plain WS.
- **"invalid phone number" on upload** — phones must be parseable by libphonenumber; easiest is E.164 (`+91…`).
- **Transcript is empty** — check backend logs for Deepgram errors; also verify `DEEPGRAM_API_KEY` has enough credit.
- **Qualifier never runs** — it's triggered from the `/plivo/hangup` webhook. If Plivo can't reach your hangup URL, qualification won't happen. Visit `/calls/{id}` and click **Re-qualify** to run manually.
- **"smallest.ai TTS error"** — double-check `SMALLEST_API_KEY` and `SMALLEST_VOICE_ID`. The pipeline will auto-fallback to Deepgram Aura if the key is missing.
