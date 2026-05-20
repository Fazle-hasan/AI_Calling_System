"""Call trigger + status + transcripts + Plivo webhooks."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Form, HTTPException, Query, Request, Response
from loguru import logger
from pydantic import BaseModel, Field

from .. import db
from ..agent.qualifier import qualify_call
from ..config import get_settings
from ..logging_config import log_call_event
from ..security import require_api_key, verify_plivo_signature
from ..telephony import plivo_client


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

    voice = payload.voice_provider or s.default_voice_provider

    call_row = db.create_call(
        {
            "candidate_id": candidate["id"],
            "direction": "outbound",
            "from_number": s.plivo_from_number,
            "to_number": candidate["phone"],
            "voice_provider": voice,
            "status": "initiated",
        }
    )
    call_id = call_row["id"]

    answer_url = f"{s.public_backend_url}/plivo/answer?call_id={call_id}"
    hangup_url = f"{s.public_backend_url}/plivo/hangup?call_id={call_id}"

    try:
        resp = plivo_client.place_call(
            to_number=candidate["phone"],
            from_number=s.plivo_from_number,
            answer_url=answer_url,
            hangup_url=hangup_url,
        )
    except Exception as exc:
        logger.exception("plivo place_call failed")
        db.update_call(call_id, {"status": "failed", "error": str(exc)})
        raise HTTPException(502, f"telephony provider error: {exc}")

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
        plivo_request_uuid=resp.get("request_uuid"),
    )
    return {"call_id": call_id, "plivo_request_uuid": resp.get("request_uuid")}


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


# ── Plivo Webhooks ───────────────────────────────────────────────
@router.api_route(
    "/plivo/answer",
    methods=["GET", "POST"],
    dependencies=[Depends(verify_plivo_signature)],
)
async def plivo_answer(
    request: Request,
    call_id: str = Query(...),
):
    """Plivo asks us what to do when the call is answered → return Stream XML."""
    s = get_settings()
    form = {}
    if request.method == "POST":
        try:
            form = dict(await request.form())
        except Exception:
            pass
    plivo_uuid = form.get("CallUUID") or request.query_params.get("CallUUID")

    call = db.get_call(call_id)
    if not call:
        logger.warning(f"[answer] unknown call_id {call_id}")
        return Response(
            content="<Response><Hangup/></Response>",
            media_type="application/xml",
        )

    patch: dict[str, Any] = {"status": "in_progress", "answered_at": datetime.utcnow().isoformat()}
    if plivo_uuid and not call.get("plivo_call_uuid"):
        patch["plivo_call_uuid"] = plivo_uuid
    db.update_call(call_id, patch)

    ws_url = f"{s.ws_base_url}/ws/plivo/{call_id}"
    xml = plivo_client.build_stream_xml(ws_url=ws_url)
    log_call_event(
        "call answered - streaming",
        call_id=call_id,
        plivo_call_uuid=plivo_uuid,
        ws_url=ws_url,
    )
    return Response(content=xml, media_type="application/xml")


@router.api_route(
    "/plivo/hangup",
    methods=["GET", "POST"],
    dependencies=[Depends(verify_plivo_signature)],
)
async def plivo_hangup(
    request: Request,
    background: BackgroundTasks,
    call_id: str = Query(...),
):
    form = {}
    if request.method == "POST":
        try:
            form = dict(await request.form())
        except Exception:
            pass
    patch: dict[str, Any] = {
        "status": "completed",
        "ended_at": datetime.utcnow().isoformat(),
    }
    if dur := form.get("Duration"):
        try:
            patch["duration_seconds"] = int(float(dur))
        except Exception:
            pass
    if cause := form.get("HangupCause"):
        patch["hangup_cause"] = cause
    if rec := form.get("RecordUrl"):
        patch["recording_url"] = rec

    if form.get("CallStatus") == "no-answer":
        patch["status"] = "no_answer"
    elif form.get("CallStatus") == "busy":
        patch["status"] = "busy"
    elif form.get("CallStatus") == "failed":
        patch["status"] = "failed"

    db.update_call(call_id, patch)
    log_call_event(
        "call ended",
        call_id=call_id,
        status=patch["status"],
        duration_seconds=patch.get("duration_seconds"),
        hangup_cause=patch.get("hangup_cause"),
    )

    # Run qualifier in the background (needs transcript rows).
    background.add_task(qualify_call, call_id)
    return Response(status_code=200)


# ── Inbound entry point ──────────────────────────────────────────
@router.api_route(
    "/plivo/inbound",
    methods=["GET", "POST"],
    dependencies=[Depends(verify_plivo_signature)],
)
async def plivo_inbound(request: Request):
    """Plivo sends this when someone calls our DID."""
    s = get_settings()
    form = {}
    if request.method == "POST":
        try:
            form = dict(await request.form())
        except Exception:
            pass
    from_number = form.get("From") or request.query_params.get("From", "")
    to_number = form.get("To") or request.query_params.get("To", s.plivo_from_number)
    plivo_uuid = form.get("CallUUID")

    candidate = db.get_candidate_by_phone(from_number) if from_number else None

    call_row = db.create_call(
        {
            "candidate_id": candidate["id"] if candidate else None,
            "plivo_call_uuid": plivo_uuid,
            "direction": "inbound",
            "from_number": from_number,
            "to_number": to_number,
            "voice_provider": s.default_voice_provider,
            "status": "in_progress",
            "answered_at": datetime.utcnow().isoformat(),
        }
    )
    call_id = call_row["id"]

    ws_url = f"{s.ws_base_url}/ws/plivo/{call_id}"
    xml = plivo_client.build_stream_xml(ws_url=ws_url)
    log_call_event(
        "inbound call received",
        call_id=call_id,
        from_number=from_number,
        candidate_id=candidate["id"] if candidate else None,
        candidate_known=bool(candidate),
    )
    return Response(content=xml, media_type="application/xml")
