"""Twilio REST client — outbound call placement."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlencode

from loguru import logger
from twilio.rest import Client

from ..config import get_settings


def place_call(
    *,
    to_number: str,
    voice_provider: str | None = None,
    variable_values: dict[str, str] | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Initiate an outbound call via Twilio.

    Returns the Twilio Call SID as ``id`` for compatibility with our database
    schema which expects a vapi_call_id (we will just store the Twilio SID there).
    """
    s = get_settings()
    if not s.twilio_account_sid or not s.twilio_auth_token or not s.twilio_phone_number:
        raise RuntimeError("Twilio credentials are not fully configured in .env")

    client = Client(s.twilio_account_sid, s.twilio_auth_token)

    public_base = s.public_backend_url.rstrip("/")
    webhook_url = f"{public_base}/twilio/outbound"
    status_callback_url = f"{public_base}/twilio/status"
    recording_callback_url = f"{public_base}/twilio/recording"
    
    # We pass the call_id and other metadata as query params to the webhook
    # so we know which call just connected.
    params = {}
    if metadata and "call_id" in metadata:
        params["call_id"] = metadata["call_id"]
    if voice_provider:
        params["voice"] = voice_provider
        
    if params:
        query = urlencode(params)
        webhook_url = f"{webhook_url}?{query}"
        status_callback_url = f"{status_callback_url}?{query}"
        recording_callback_url = f"{recording_callback_url}?{query}"

    try:
        call = client.calls.create(
            to=to_number,
            from_=s.twilio_phone_number,
            url=webhook_url,
            method="POST",
            record=True,
            recording_status_callback=recording_callback_url,
            recording_status_callback_method="POST",
            recording_status_callback_event=["completed"],
            status_callback=status_callback_url,
            status_callback_method="POST",
            status_callback_event=["initiated", "ringing", "answered", "completed"],
            time_limit=s.max_call_duration_seconds,
        )
        logger.info(f"[twilio] placed call to {to_number}, sid: {call.sid}")
        # Return format matching what calls.py expects from Vapi
        return {"id": call.sid}
    except Exception as exc:
        logger.exception(f"[twilio] failed to place call to {to_number}")
        raise

def hangup(call_sid: str) -> None:
    """Hang up an in-progress Twilio call."""
    s = get_settings()
    try:
        client = Client(s.twilio_account_sid, s.twilio_auth_token)
        client.calls(call_sid).update(status="completed")
    except Exception:
        logger.exception(f"[twilio] hangup failed for {call_sid}")
