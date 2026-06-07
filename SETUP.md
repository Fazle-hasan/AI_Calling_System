# Step-by-step Setup Guide

> **Active implementation correction, June 4, 2026:** real outbound calls use
> Twilio Media Streams + Pipecat + Gemini Live. The Vapi setup sections below
> are retained as migration history and still need a full rewrite.

This walks you through getting the AI calling agent running end-to-end: accounts, keys, database, local run, and wiring Vapi to your webhook.

---

## 1. Create accounts & grab keys

| Service | Plan | What to copy |
|---|---|---|
| [Supabase](https://supabase.com) | Free | Project URL, **service_role** key, **anon** key, Postgres connection string |
| [Vapi](https://dashboard.vapi.ai) | Pay-as-you-go | Private API key; buy or import a phone number → copy its `phoneNumberId`; create an Assistant → copy its `id` |
| [Google AI Studio](https://aistudio.google.com/app/apikey) | Free | API key (for post-call qualifier + browser chat + /transcribe) |

Optional (only for the dashboard's voice preview endpoint — not used for live calls):

| Service | Plan | What to copy |
|---|---|---|
| [Deepgram](https://console.deepgram.com) | Free $200 credit | API key |
| [Smallest.ai](https://waves.smallest.ai) | Pay-as-you-go | API key + voice id |

---

## 2. Set up the database

1. In your Supabase project → **SQL editor** → **New query**.
2. Paste the full contents of `supabase/migrations/001_init.sql` and run it.
3. If you are upgrading an existing database that still has the `plivo_call_uuid` column, also run `supabase/migrations/002_plivo_to_vapi.sql`. It is idempotent and safe on a fresh DB.
4. Verify: **Table editor** now shows `candidates`, `calls`, `transcripts`, `lead_qualifications`, `call_batches`, `call_batch_items`.

---

## 3. Configure the Vapi assistant

In the Vapi dashboard, create the assistant the agent will use:

1. **Assistants → New Assistant**.
2. Set the system prompt — drop in the recruiter prompt from `backend/src/agent/prompts.py` and reference job copy via variables like `{{candidate_name}}`, `{{company_name}}`, `{{job_title}}`, `{{job_salary_range}}`, `{{recruiter_name}}`. These are sent from our backend on every call via `assistantOverrides.variableValues`.
3. Pick a model (e.g. GPT-4o-mini or Gemini), a transcriber (Deepgram Nova-3 recommended for Indian English), and a voice.
4. Set **Maximum Duration** to match `MAX_CALL_DURATION_SECONDS` in `.env` (default 7 minutes).
5. **Advanced → Server URL**:
   - URL: `https://<PUBLIC_BACKEND_URL>/vapi/webhook`
   - Headers: `X-Webhook-Secret: <same value as VAPI_WEBHOOK_SECRET in .env>`
6. Copy the assistant's `id` for `VAPI_ASSISTANT_ID`.

Phone number setup:

1. **Phone Numbers → Buy** (or import a Twilio/Telnyx number).
2. Under the number's settings, set **Assistant** → the assistant you just created. This handles inbound. Outbound calls pass an `assistantId` per call, so inbound assignment doesn't affect them.
3. Copy the `phoneNumberId` for `VAPI_PHONE_NUMBER_ID`.

---

## 4. Fill in `.env`

```bash
cp .env.example .env
```

Must-fill:

- `PUBLIC_BACKEND_URL` — start with `http://localhost:8000`; update after step 6.
- `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_ANON_KEY`, `DATABASE_URL`
- `VAPI_API_KEY`, `VAPI_ASSISTANT_ID`, `VAPI_PHONE_NUMBER_ID`, `VAPI_WEBHOOK_SECRET`
- `GOOGLE_API_KEY`
- `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY` (same as Supabase pair)

Customize the job copy (`COMPANY_NAME`, `JOB_TITLE`, etc.) — these are sent to Vapi as `variableValues` and substituted into the assistant's system prompt.

---

## 5. Run the stack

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

Or use the helper scripts at the project root:

```bash
./start_services.sh    # backend (.venv) + frontend
./stop_services.sh
./restart_services.sh
```

Open http://localhost:3000 — you should see the dashboard.

---

## 6. Upload candidates

1. In the UI go to **Upload CSV**.
2. Drop the example file `backend/data/candidates.example.csv` (edit phone numbers to your own first for a test).
3. Verify candidates show up under **Candidates**.

---

## 7. Expose the backend to Vapi

Vapi needs a **public HTTPS** URL to send webhooks (call status, transcripts, end-of-call report).

### Dev — ngrok

```bash
ngrok http 8000
```

Copy the `https://xxxx.ngrok-free.app` URL and:

1. Update `PUBLIC_BACKEND_URL` in `.env` to that URL.
2. In the Vapi assistant's **Advanced → Server URL**, set the URL to `https://xxxx.ngrok-free.app/vapi/webhook`.
3. Restart the backend (`docker compose up -d --force-recreate backend` or `./restart_services.sh`).

### Prod — deploy to a VPS

Deploy `docker-compose up -d` on any VPS. Put it behind Caddy / nginx + Let's Encrypt. Set `PUBLIC_BACKEND_URL=https://your-domain.com` and point the Vapi server URL there.

---

## 8. Make your first call

1. In the UI go to **Talk to a candidate** → **Phone Call** tab.
2. Enter your own number, click **Call**.
3. Your phone rings. Pick up — the Vapi assistant greets you and starts qualifying.
4. After the call, open the call detail — you'll see the transcript that streamed in via webhooks, and the lead qualification populate ~5 seconds after hangup.

---

## 9. A/B testing multiple voices

To test different voices, create multiple Vapi assistants (one per voice configuration). Then in `.env`:

```
VAPI_ASSISTANT_OVERRIDES={"smallest":"asst_aaa","deepgram":"asst_bbb"}
```

The dashboard's voice toggle will route each call to the corresponding assistant. The `voice_provider` column on `calls` keeps working as the A/B label.

---

## 10. Daily operations

- Upload fresh CSVs anytime from **Upload CSV** (duplicates are updated in place by phone number).
- Candidates marked `do_not_call` are auto-skipped by the call trigger.
- Set the hard call duration cap both in `.env` (`MAX_CALL_DURATION_SECONDS`) and on the Vapi assistant for defense-in-depth.
- Re-qualify any call by opening it and clicking **Re-qualify** (useful if you edit the qualifier prompt).

---

## Troubleshooting

- **No audio from agent** — confirm `PUBLIC_BACKEND_URL` and the Vapi assistant's server URL are both HTTPS, and the assistant has a voice configured. Vapi will silently fail TTS if the voice provider key on its side is invalid.
- **"invalid phone number" on upload** — phones must be parseable by libphonenumber; easiest is E.164 (`+91…`).
- **Transcripts empty** — check the Vapi call log in their dashboard; if there are transcripts there but not in our DB, the webhook isn't reaching us. Verify ngrok, `PUBLIC_BACKEND_URL`, and the assistant's Server URL.
- **403 on /vapi/webhook** — the `X-Webhook-Secret` header on the Vapi side doesn't match `VAPI_WEBHOOK_SECRET` in `.env`.
- **Qualifier never runs** — it's triggered from the `end-of-call-report` webhook. If that doesn't reach us, qualification won't happen. Visit `/calls/{id}` and click **Re-qualify** to run manually.
- **502 telephony provider error on /calls/trigger** — `VAPI_API_KEY`, `VAPI_ASSISTANT_ID`, or `VAPI_PHONE_NUMBER_ID` is missing or wrong. Check backend logs for the upstream error message.
