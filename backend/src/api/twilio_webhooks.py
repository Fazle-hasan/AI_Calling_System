"""Twilio webhooks — TwiML generation and status updates."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Request
from loguru import logger

from .. import db
from ..config import get_settings
from ..logging_config import log_call_event

router = APIRouter(tags=["twilio"])

@router.post("/twilio/outbound")
async def twilio_outbound(
    request: Request,
    call_id: str | None = None,
    voice: str | None = None,
):
    """
    Twilio hits this endpoint when an outbound call connects.
    We return TwiML instructing Twilio to open a WebSocket media stream.
    """
    s = get_settings()
    form_data = await request.form()
    twilio_call_sid = str(form_data.get("CallSid", ""))

    if call_id:
        # We know which internal call this is
        db.update_call(
            call_id,
            {
                "status": "in_progress",
                "answered_at": datetime.utcnow().isoformat(),
            }
        )

    # The WebSocket URL must be wss:// (or ws:// for localhost testing)
    scheme = "wss" if "https" in s.public_backend_url else "ws"
    host = s.public_backend_url.replace("https://", "").replace("http://", "").rstrip("/")
    ws_url = f"{scheme}://{host}/twilio/media/stream/{call_id}"

    # Generate TwiML
    twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Connect>
        <Stream url="{ws_url}" />
    </Connect>
</Response>"""

    from fastapi.responses import Response
    return Response(content=twiml, media_type="application/xml")


@router.post("/twilio/status")
async def twilio_status(
    request: Request,
    background: BackgroundTasks,
    call_id: str | None = None,
):
    """
    Twilio hits this endpoint for call status updates (ringing, answered, completed, failed).
    """
    form_data = await request.form()
    twilio_call_sid = str(form_data.get("CallSid", ""))
    call_status = str(form_data.get("CallStatus", "")).lower()
    call_duration = form_data.get("CallDuration")
    recording_url = form_data.get("RecordingUrl")
    
    # Map Twilio status to our internal status
    status_map = {
        "queued": "initiated",
        "ringing": "ringing",
        "in-progress": "in_progress",
        "completed": "completed",
        "busy": "busy",
        "failed": "failed",
        "no-answer": "no_answer",
        "canceled": "failed"
    }
    
    db_status = status_map.get(call_status, call_status)

    row = db.get_call(call_id) if call_id else db.get_call_by_provider_id(twilio_call_sid)
    if not row:
        logger.warning(f"[twilio-webhook] status update for unknown CallSid: {twilio_call_sid}")
        return {"received": True}

    call_id = row["id"]
    candidate_id = row.get("candidate_id")
    patch: dict[str, Any] = {"status": db_status}

    terminal_statuses = {"completed", "failed", "busy", "no_answer"}
    if db_status in terminal_statuses:
        patch["ended_at"] = datetime.utcnow().isoformat()
        if call_duration:
            try:
                patch["duration_seconds"] = int(call_duration)
            except ValueError:
                pass
        if recording_url:
            patch["recording_url"] = recording_url

    db.update_call(call_id, patch)

    if candidate_id and db_status in terminal_statuses:
        try:
            if db_status == "completed":
                new_cand_status = "called"
            elif db_status in ("no_answer", "busy"):
                new_cand_status = "no_answer"
            else:
                new_cand_status = "error"
            db.update_candidate(candidate_id, {"status": new_cand_status})
        except Exception:
            logger.exception(
                f"[twilio-webhook] failed to reset candidate {candidate_id} status to '{new_cand_status}'"
            )

    log_call_event(
        "twilio call status update",
        call_id=call_id,
        twilio_call_sid=twilio_call_sid,
        twilio_status=call_status,
        status=db_status,
    )

    # If completed, we should ideally trigger the qualifier, 
    # but that relies on transcripts which are generated in the websocket stream.
    if db_status == "completed":
        from ..agent.qualifier import qualify_call
        background.add_task(qualify_call, call_id)

    return {"received": True}


@router.post("/twilio/recording")
async def twilio_recording(request: Request, call_id: str | None = None):
    """Store Twilio's final recording URL after processing finishes."""
    form_data = await request.form()
    twilio_call_sid = str(form_data.get("CallSid", ""))
    recording_url = str(form_data.get("RecordingUrl", ""))
    recording_duration = str(form_data.get("RecordingDuration", ""))

    row = db.get_call(call_id) if call_id else db.get_call_by_provider_id(twilio_call_sid)
    if not row:
        logger.warning(f"[twilio-webhook] recording for unknown CallSid: {twilio_call_sid}")
        return {"received": True}

    patch: dict[str, Any] = {}
    if recording_url:
        if not recording_url.endswith(".mp3"):
            recording_url += ".mp3"
        patch["recording_url"] = recording_url
    if recording_duration and not row.get("duration_seconds"):
        try:
            patch["duration_seconds"] = int(recording_duration)
        except ValueError:
            pass
    if patch:
        db.update_call(row["id"], patch)

    log_call_event(
        "twilio recording ready",
        call_id=row["id"],
        twilio_call_sid=twilio_call_sid,
        recording_url=recording_url,
    )
    return {"received": True}
