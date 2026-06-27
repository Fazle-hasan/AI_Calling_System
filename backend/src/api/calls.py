"""Call trigger, status, and transcript endpoints (Twilio pipeline)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from loguru import logger
from pydantic import BaseModel, Field

from .. import db
from ..agent.qualifier import qualify_call
from ..config import get_settings
from ..logging_config import log_call_event
from ..security import require_api_key

router = APIRouter(tags=["calls"])


# ── API: list + get ──────────────────────────────────────────────
@router.get("/calls")
def list_calls(
    candidate_id: str | None = None,
    status: str | None = None,
    limit: int = Query(50, le=200),
    offset: int = 0,
):
    return {"items": db.list_calls(candidate_id=candidate_id, status=status, limit=limit, offset=offset)}


@router.get("/calls/{call_id}")
def get_call(call_id: str):
    c = db.get_call(call_id)
    if not c:
        raise HTTPException(404, "call not found")
    return {
        "call": c,
        "transcript": db.list_transcript(call_id),
        "lead": db.get_lead_for_call(call_id),
    }


@router.post("/calls/{call_id}/requalify", dependencies=[Depends(require_api_key)])
def requalify(call_id: str):
    result = qualify_call(call_id)
    if not result:
        raise HTTPException(422, "could not qualify (no transcript or Gemini error)")
    return result


# ── API: trigger a call ──────────────────────────────────────────
class TriggerCallIn(BaseModel):
    candidate_id: str
    voice_provider: Literal["smallest", "deepgram"] | None = None


@router.post("/calls/trigger", dependencies=[Depends(require_api_key)])
def trigger_call(payload: TriggerCallIn):
    s = get_settings()
    candidate = db.get_candidate(payload.candidate_id)
    if not candidate:
        raise HTTPException(404, "candidate not found")
    if candidate.get("status") == "do_not_call":
        raise HTTPException(409, "candidate marked do_not_call")
    # Prevent placing a second call while one is already live.
    # The 'calling' status is set by trigger_call() and reset to 'called' by
    # the Twilio status webhook on completion.  If the webhook hasn't fired yet
    # the candidate is genuinely mid-call; reject gracefully.
    if candidate.get("status") == "calling":
        raise HTTPException(
            409,
            "a call is already in progress for this candidate; wait for it to complete",
        )

    voice = payload.voice_provider or s.default_voice_provider

    try:
        # Create the call row and place the Twilio call inside the same
        # try/except so any failure (DB constraint or Twilio API error)
        # rolls back cleanly without leaving an orphan 'initiated' row.
        call_row = db.create_call(
            {
                "candidate_id": candidate["id"],
                "direction": "outbound",
                "to_number": candidate["phone"],
                "voice_provider": voice,
                "status": "initiated",
            }
        )
        call_id: str = call_row["id"]

        from ..telephony import twilio_client
        resp = twilio_client.place_call(
            to_number=candidate["phone"],
            voice_provider=voice,
            metadata={"call_id": call_id, "candidate_id": candidate["id"]},
        )
    except HTTPException:
        raise  # re-raise our own validation errors unchanged
    except Exception as exc:
        logger.exception("twilio place_call failed")
        # Best-effort: mark the call row as failed if it was already created.
        try:
            db.update_call(call_id, {"status": "failed", "error": str(exc)})
        except Exception:
            pass
        raise HTTPException(502, f"telephony provider error: {exc}")

    twilio_call_sid = resp.get("id")
    # Store the Twilio CallSid in the vapi_call_id column (DB column name is legacy)
    db.update_call(call_id, {"vapi_call_id": twilio_call_sid, "status": "ringing"})

    db.update_candidate(
        candidate["id"],
        {
            "status": "calling",
            "last_called_at": datetime.utcnow().isoformat(),
            "call_attempts": (candidate.get("call_attempts") or 0) + 1,
        },
    )

    log_call_event(
        "outbound call placed",
        call_id=call_id,
        candidate_id=candidate["id"],
        to=candidate["phone"],
        voice=voice,
        twilio_call_sid=twilio_call_sid,
    )
    return {"call_id": call_id, "provider_call_id": twilio_call_sid}


# ── API: quick call (name + phone, no prior candidate row) ───────
class QuickCallIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    phone: str = Field(min_length=4, max_length=32)
    voice_provider: Literal["smallest", "deepgram"] | None = None


@router.post("/calls/quick", dependencies=[Depends(require_api_key)])
def quick_call(payload: QuickCallIn):
    from .candidates import _normalize_phone  # avoid circular import at module load

    phone = _normalize_phone(payload.phone)
    if not phone:
        raise HTTPException(422, "invalid phone number")

    existing = db.get_candidate_by_phone(phone)
    if existing:
        candidate = existing
        if (payload.name or "").strip() and candidate.get("name") != payload.name.strip():
            db.update_candidate(candidate["id"], {"name": payload.name.strip()})
            candidate["name"] = payload.name.strip()
    else:
        rows = db.upsert_candidates(
            [{"name": payload.name.strip(), "phone": phone, "status": "new", "source": "quick_call"}]
        )
        if not rows:
            raise HTTPException(500, "could not create candidate")
        candidate = rows[0]

    result = trigger_call(TriggerCallIn(candidate_id=candidate["id"], voice_provider=payload.voice_provider))
    return {"candidate_id": candidate["id"], **result}


class BatchTriggerIn(BaseModel):
    candidate_ids: list[str] = Field(min_length=1)
    voice_provider: Literal["smallest", "deepgram"] | None = None


@router.post("/calls/batch", dependencies=[Depends(require_api_key)])
def batch_trigger(payload: BatchTriggerIn, background: BackgroundTasks):
    s = get_settings()
    voice = payload.voice_provider or s.default_voice_provider
    results: list[dict[str, Any]] = []
    for cid in payload.candidate_ids:
        try:
            r = trigger_call(TriggerCallIn(candidate_id=cid, voice_provider=voice))
            results.append({"candidate_id": cid, **r})
        except HTTPException as e:
            results.append({"candidate_id": cid, "error": e.detail})
    return {"results": results}


import httpx
from fastapi.responses import StreamingResponse

@router.get("/calls/{call_id}/recording")
async def get_recording(call_id: str, download: int = 0):
    """Proxy the Twilio recording URL to bypass Twilio's HTTP auth requirement."""
    c = db.get_call(call_id)
    if not c or not c.get("recording_url"):
        raise HTTPException(404, "recording not found")
        
    s = get_settings()
    url = c["recording_url"]
    
    async def stream_audio():
        async with httpx.AsyncClient() as client:
            # Twilio media URLs require HTTP Basic Auth with Account SID and Auth Token
            auth = (s.twilio_account_sid, s.twilio_auth_token)
            async with client.stream("GET", url, auth=auth) as response:
                if response.status_code != 200:
                    logger.error(f"[recording-proxy] Twilio returned {response.status_code} for {url}")
                    return
                async for chunk in response.aiter_bytes():
                    yield chunk

    headers = {}
    if download == 1:
        headers["Content-Disposition"] = f'attachment; filename="recording-{call_id}.mp3"'

    return StreamingResponse(
        stream_audio(), 
        media_type="audio/mpeg",
        headers=headers
    )

class BatchQueueIn(BaseModel):
    candidate_ids: list[str] = Field(min_length=1)

@router.post("/calls/queue", dependencies=[Depends(require_api_key)])
def queue_calls(payload: BatchQueueIn):
    """Mark a batch of candidates as queued to be processed by the background worker."""
    if not payload.candidate_ids:
        return {"queued_count": 0}
        
    # We can use a direct Supabase update to set status='queued' 
    # where id in candidate_ids and status != 'calling' and status != 'do_not_call'
    # Actually, Supabase Python client might not support multiple `in_` easily with `neq` without complex syntax.
    # Let's chunk the ids and do bulk updates.
    queued = 0
    chunk_size = 200
    for i in range(0, len(payload.candidate_ids), chunk_size):
        chunk = payload.candidate_ids[i:i + chunk_size]
        res = (
            db.supabase()
            .table("candidates")
            .update({"status": "queued"})
            .in_("id", chunk)
            .neq("status", "calling")
            .neq("status", "do_not_call")
            .execute()
        )
        queued += len(res.data or [])
        
    # Invalidate cache for these candidates
    for cid in payload.candidate_ids:
        db.candidate_cache.invalidate(cid)
        
    return {"queued_count": queued}
