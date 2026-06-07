# Twilio

Active outbound telephony provider as of Decision 15.

## Live-call flow

1. `backend/src/telephony/twilio_client.py` creates the outbound call.
2. Twilio requests `POST /twilio/outbound` and receives TwiML containing a
   bidirectional Media Stream URL.
3. Twilio connects to `WS /twilio/media/stream/{call_id}`.
4. Pipecat converts Twilio mu-law audio and connects it to Gemini Live native audio.
5. Twilio posts status updates to `/twilio/status` and recording completion to
   `/twilio/recording`.

## Credentials

- `TWILIO_ACCOUNT_SID`
- `TWILIO_AUTH_TOKEN`
- `TWILIO_PHONE_NUMBER`
- `PUBLIC_BACKEND_URL`: must be publicly reachable over HTTPS/WSS.

## Gemini settings

- `GEMINI_LIVE_MODEL`: Live-capable native-audio model used for phone calls.
- `GEMINI_LIVE_VOICE`: Gemini Live output voice.
- `GEMINI_MODEL`: separate batch/chat/qualifier model; do not use it for Live calls.

## Smallest.ai

Smallest.ai is currently used only by `/tts/preview`. Using it for live calls
would require replacing the native-audio Gemini pipeline with separate streaming
STT, text LLM, and TTS services.

## Common failure

If the candidate's phone rings and then Twilio plays an application error or
disconnects, check that the ngrok/public tunnel is running and that
`POST /twilio/outbound` appears in backend logs.
