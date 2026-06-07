"""WebSocket endpoint for Twilio Media Streams."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from loguru import logger

from .. import db
from ..agent.pipeline import run_voice_pipeline

router = APIRouter(tags=["twilio-stream"])


async def _receive_start_event(websocket: WebSocket) -> dict[str, Any]:
    """Read Twilio's initial events and return the required stream metadata."""
    for _ in range(5):
        raw = await asyncio.wait_for(websocket.receive_text(), timeout=10)
        message = json.loads(raw)
        if message.get("event") != "start":
            continue
        start = message.get("start") or {}
        return {
            "stream_sid": str(message.get("streamSid") or start.get("streamSid") or ""),
            "call_sid": str(start.get("callSid") or ""),
        }
    raise RuntimeError("Twilio did not send a start event")


@router.websocket("/twilio/media/stream/{call_id}")
async def twilio_media_stream(websocket: WebSocket, call_id: str) -> None:
    """Connect Twilio's bidirectional media stream to the live voice pipeline."""
    await websocket.accept()
    logger.info(f"[twilio-stream] WebSocket connected for call {call_id}")

    call = db.get_call(call_id)
    if not call:
        logger.error(f"[twilio-stream] Call {call_id} not found in DB")
        await websocket.close()
        return

    candidate = None
    if call.get("candidate_id"):
        candidate = db.get_candidate(call["candidate_id"])

    candidate_name = (candidate or {}).get("name") or "the candidate"
    direction = call.get("direction", "outbound")

    try:
        start = await _receive_start_event(websocket)
        if not start["stream_sid"] or not start["call_sid"]:
            raise RuntimeError(f"incomplete Twilio start event: {start}")

        await run_voice_pipeline(
            websocket=websocket,
            call_id=call_id,
            candidate_name=candidate_name,
            stream_sid=start["stream_sid"],
            twilio_call_sid=start["call_sid"],
            direction=direction,
        )
    except WebSocketDisconnect:
        logger.info(f"[twilio-stream] WebSocket disconnected for call {call_id}")
    except Exception:
        logger.exception(f"[twilio-stream] pipeline error for call {call_id}")
    finally:
        try:
            await websocket.close()
        except Exception:
            pass
