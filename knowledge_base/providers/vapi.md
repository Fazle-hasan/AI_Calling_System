# Vapi

End-to-end voice-agent platform. Telephony + STT + LLM + TTS + VAD + barge-in + recording + transcripts, configured via dashboard + REST API. We adopted Vapi in [Decision 14](../07-decisions.md#decision-14--replace-plivo--pipecat-with-vapi-full-platform-swap) and removed our self-orchestrated Plivo + Pipecat stack.

## Account

- Dashboard: https://dashboard.vapi.ai
- Region: hosted by Vapi (US-based control plane); telephony region is whatever provider you BYO or buy through them.

## Setup checklist

1. Sign up, copy the **Private API Key** → `VAPI_API_KEY` (server-side; never use the Public key here).
2. **Phone Numbers → Buy / Import** → copy the `phoneNumberId` (UUID, **not** the E.164 number) → `VAPI_PHONE_NUMBER_ID`.
3. **Assistants → New**:
   - **Model:** any (GPT-4o-mini cheap & fast; Gemini also supported).
   - **Transcriber:** Deepgram Nova-3, language = English (India) — best for Indian accents.
   - **Voice:** any provider Vapi supports (ElevenLabs / Cartesia / PlayHT / Smallest / Deepgram Aura).
   - **First Message:** the opening line; reference `{{candidate_name}}`, `{{recruiter_name}}`, `{{company_name}}` etc.
   - **System Prompt:** use `backend/src/agent/prompts.py` as the source.
   - **Maximum Duration:** match `MAX_CALL_DURATION_SECONDS` in `.env` (default 420s).
4. **Assistant → Advanced → Server URL:**
   - URL: `https://<PUBLIC_BACKEND_URL>/vapi/webhook`
   - Headers: `X-Webhook-Secret: <same value as VAPI_WEBHOOK_SECRET in .env>`
5. Copy the assistant `id` → `VAPI_ASSISTANT_ID`.
6. Optional: create multiple assistants (one per voice config) and map them in `.env`:
   ```
   VAPI_ASSISTANT_OVERRIDES={"smallest":"asst_a","deepgram":"asst_b"}
   ```
   Our backend picks the right `assistantId` per call based on the `voice_provider` label.

## How we use it

- **Outbound:** `POST https://api.vapi.ai/call` with body `{ assistantId, phoneNumberId, customer: { number }, assistantOverrides: { variableValues: {...} }, metadata: { call_id, candidate_id } }`. Implemented in `backend/src/telephony/vapi_client.py::place_call`. We pass `metadata.call_id` so every webhook can be correlated back to our DB row without an extra Supabase lookup.
- **Inbound:** Vapi sends an `assistant-request` event to our webhook. We create a `calls` row, look up the caller by phone, and respond with `{ assistantId, assistantOverrides: { variableValues } }`. Implemented in `api/calls.py::_handle_inbound_assistant_request`.
- **Webhooks:** all events arrive at `POST /vapi/webhook` wrapped as `{ message: { type, call, ... } }`. We handle:
  - `status-update` → updates the call row's `status` and `answered_at`
  - `transcript` (filtered to `transcriptType="final"`) → appends to the `transcripts` table
  - `end-of-call-report` → marks call complete, stores `recording_url`, `hangup_cause`, `cost_inr`, then dispatches the Gemini qualifier in the background
  - Unknown event types → acknowledged with 200 `{received: true}` so Vapi doesn't retry
- **Auth on webhooks:** Vapi has no built-in HMAC. We add a shared-secret header via the assistant's `server.headers` config (`X-Webhook-Secret: <random string>`) and constant-time-compare it server-side in `security.py::verify_vapi_webhook`.

## API reference

- Create call: `POST https://api.vapi.ai/call` — https://docs.vapi.ai/api-reference/calls/create
- Update / hang up call: `PATCH https://api.vapi.ai/call/:id`
- Webhook event catalogue: https://docs.vapi.ai/server-url/events

## Cost notes

Vapi charges a per-minute platform fee (~$0.05/min as of June 2026) **on top of** passthrough STT/LLM/TTS/telephony provider costs. See [`../04-costs.md`](../04-costs.md) for the indicative breakdown. The old self-orchestrated ₹15K/month target no longer applies.

## Common pitfalls

| Pitfall | Fix |
|---|---|
| Using the Public key for `VAPI_API_KEY` | Use the **Private** key from Org Settings |
| Putting the phone number itself (e.g. `+12405259040`) into `VAPI_PHONE_NUMBER_ID` | Use the UUID from Phone Numbers → \<your number\> page URL |
| Vapi reports 403/timeout on webhooks | Server URL on the assistant doesn't match `PUBLIC_BACKEND_URL`, or the assistant doesn't have the `X-Webhook-Secret` header set, or our backend is taking >10s to respond |
| Empty transcripts in our DB | Vapi sends transcripts only after the call connects; check the assistant has a transcriber configured |
| `cost_inr` looks off | Our handler converts Vapi's USD `call.cost` at a hard-coded ₹84/USD — refresh the rate if it matters |
