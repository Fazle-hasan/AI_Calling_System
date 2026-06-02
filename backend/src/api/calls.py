"""Call trigger + status + transcripts + Vapi webhooks."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from loguru import logger
from pydantic import BaseModel, Field

from .. import db
from ..agent.qualifier import qualify_call
from ..config import get_settings
from ..logging_config import log_call_event
from ..security import require_api_key, verify_vapi_webhook
from ..telephony import vapi_client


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
            "to_number": candidate["phone"],
            "voice_provider": voice,
            "status": "initiated",
        }
    )
    call_id = call_row["id"]

    try:
        resp = vapi_client.place_call(
            to_number=candidate["phone"],
            voice_provider=voice,
            variable_values={
                "candidate_name": candidate.get("name") or "",
                "call_id": call_id,
                "company_name": s.company_name,
                "job_title": s.job_title,
                "job_location": s.job_location,
                "job_shift": s.job_shift,
                "job_salary_range": s.job_salary_range,
                "recruiter_name": s.recruiter_name,
            },
            metadata={"call_id": call_id, "candidate_id": candidate["id"]},
        )
    except Exception as exc:
        logger.exception("vapi place_call failed")
        db.update_call(call_id, {"status": "failed", "error": str(exc)})
        raise HTTPException(502, f"telephony provider error: {exc}")

    vapi_call_id = resp.get("id")
    db.update_call(call_id, {"vapi_call_id": vapi_call_id, "status": "ringing"})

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
        vapi_call_id=vapi_call_id,
    )
    return {"call_id": call_id, "vapi_call_id": vapi_call_id}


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


# ── Vapi Webhook (single endpoint, dispatches by message.type) ───
# Vapi posts every event (status-update, transcript, end-of-call-report,
# inbound assistant-request, etc.) to one server URL, wrapped as
# {"message": {"type": "...", "call": {...}, ...}}.
@router.post(
    "/vapi/webhook",
    dependencies=[Depends(verify_vapi_webhook)],
)
async def vapi_webhook(request: Request, background: BackgroundTasks):
    payload = await request.json()
    message = payload.get("message") or {}
    event_type = message.get("type")
    call = message.get("call") or {}
    vapi_call_id = call.get("id")

    # Try to resolve our internal call_id from Vapi's metadata first (set by
    # us when placing the call), falling back to a lookup by vapi_call_id.
    metadata = call.get("metadata") or {}
    call_id = metadata.get("call_id")

    handler = {
        "status-update": _handle_status_update,
        "transcript": _handle_transcript,
        "end-of-call-report": _handle_end_of_call,
        "assistant-request": _handle_inbound_assistant_request,
    }.get(event_type)

    if not handler:
        # Acknowledge unhandled events without 4xx — Vapi will retry otherwise.
        logger.debug(f"[vapi-webhook] ignored event type={event_type}")
        return {"received": True}

    return await handler(message, call_id, vapi_call_id, background) or {"received": True}


async def _handle_status_update(
    message: dict[str, Any],
    call_id: str | None,
    vapi_call_id: str | None,
    background: BackgroundTasks,
) -> dict[str, Any]:
    status = (message.get("status") or "").lower()
    mapping = {
        "queued": "initiated",
        "ringing": "ringing",
        "in-progress": "in_progress",
        "forwarding": "in_progress",
        "ended": "completed",
        "completed": "completed",
    }
    db_status = mapping.get(status, status or "in_progress")

    if not call_id and vapi_call_id:
        row = db.get_call_by_vapi_id(vapi_call_id)
        call_id = row["id"] if row else None
    if not call_id:
        logger.warning(f"[vapi-webhook] status-update without call_id (vapi_id={vapi_call_id})")
        return {"received": True}

    patch: dict[str, Any] = {"status": db_status}
    if db_status == "in_progress":
        patch["answered_at"] = datetime.utcnow().isoformat()
    db.update_call(call_id, patch)

    log_call_event(
        "call status update",
        call_id=call_id,
        vapi_call_id=vapi_call_id,
        vapi_status=status,
        status=db_status,
    )
    return {"received": True}


async def _handle_transcript(
    message: dict[str, Any],
    call_id: str | None,
    vapi_call_id: str | None,
    background: BackgroundTasks,
) -> dict[str, Any]:
    # Only persist final transcripts; live partials would flood the table.
    if (message.get("transcriptType") or "").lower() != "final":
        return {"received": True}

    if not call_id and vapi_call_id:
        row = db.get_call_by_vapi_id(vapi_call_id)
        call_id = row["id"] if row else None
    if not call_id:
        return {"received": True}

    role_map = {"assistant": "agent", "user": "candidate"}
    role = role_map.get((message.get("role") or "").lower(), "system")
    content = (message.get("transcript") or "").strip()
    if content:
        db.append_transcript(call_id, role, content)
    return {"received": True}


async def _handle_end_of_call(
    message: dict[str, Any],
    call_id: str | None,
    vapi_call_id: str | None,
    background: BackgroundTasks,
) -> dict[str, Any]:
    call = message.get("call") or {}
    artifact = message.get("artifact") or {}
    if not call_id and vapi_call_id:
        row = db.get_call_by_vapi_id(vapi_call_id)
        call_id = row["id"] if row else None
    if not call_id:
        logger.warning(f"[vapi-webhook] end-of-call without call_id (vapi_id={vapi_call_id})")
        return {"received": True}

    patch: dict[str, Any] = {
        "status": "completed",
        "ended_at": datetime.utcnow().isoformat(),
    }
    if (ended_reason := message.get("endedReason")) is not None:
        patch["hangup_cause"] = str(ended_reason)
        if "no-answer" in str(ended_reason).lower():
            patch["status"] = "no_answer"
        elif "busy" in str(ended_reason).lower():
            patch["status"] = "busy"
        elif "fail" in str(ended_reason).lower() or "error" in str(ended_reason).lower():
            patch["status"] = "failed"
    if (recording_url := artifact.get("recordingUrl") or call.get("recordingUrl")) is not None:
        patch["recording_url"] = recording_url
    # Vapi reports cost in USD on the call object as `cost`.
    if (cost_usd := call.get("cost")) is not None:
        try:
            patch["cost_inr"] = round(float(cost_usd) * 84.0, 4)  # rough INR conversion
        except (TypeError, ValueError):
            pass
    # Compute duration from started/ended timestamps when present.
    started = call.get("startedAt") or call.get("createdAt")
    ended = call.get("endedAt")
    if started and ended:
        try:
            dt_started = datetime.fromisoformat(str(started).replace("Z", "+00:00"))
            dt_ended = datetime.fromisoformat(str(ended).replace("Z", "+00:00"))
            patch["duration_seconds"] = max(0, int((dt_ended - dt_started).total_seconds()))
        except ValueError:
            pass

    db.update_call(call_id, patch)
    log_call_event(
        "call ended",
        call_id=call_id,
        vapi_call_id=vapi_call_id,
        status=patch["status"],
        duration_seconds=patch.get("duration_seconds"),
        hangup_cause=patch.get("hangup_cause"),
    )

    # Vapi already streamed transcript events during the call, so the
    # transcripts table is populated. Now run our post-call qualifier.
    background.add_task(qualify_call, call_id)
    return {"received": True}


async def _handle_inbound_assistant_request(
    message: dict[str, Any],
    call_id: str | None,
    vapi_call_id: str | None,
    background: BackgroundTasks,
) -> dict[str, Any]:
    """Inbound call: Vapi asks us which assistant to use. We create the call row
    and return the configured assistant. If you don't need server-driven
    inbound routing, configure a static assistant on the phone number instead
    and Vapi won't fire this event.
    """
    s = get_settings()
    call = message.get("call") or {}
    customer = call.get("customer") or {}
    from_number = customer.get("number") or message.get("phoneNumber", {}).get("number", "")

    candidate = db.get_candidate_by_phone(from_number) if from_number else None

    call_row = db.create_call(
        {
            "candidate_id": candidate["id"] if candidate else None,
            "vapi_call_id": call.get("id"),
            "direction": "inbound",
            "from_number": from_number,
            "to_number": call.get("phoneNumber", {}).get("number") if isinstance(call.get("phoneNumber"), dict) else None,
            "voice_provider": s.default_voice_provider,
            "status": "in_progress",
            "answered_at": datetime.utcnow().isoformat(),
        }
    )

    log_call_event(
        "inbound call received",
        call_id=call_row["id"],
        from_number=from_number,
        candidate_id=candidate["id"] if candidate else None,
        candidate_known=bool(candidate),
    )

    return {
        "assistantId": s.vapi_assistant_id,
        "assistantOverrides": {
            "variableValues": {
                "candidate_name": (candidate or {}).get("name") or "",
                "call_id": call_row["id"],
                "company_name": s.company_name,
                "job_title": s.job_title,
                "job_location": s.job_location,
                "job_shift": s.job_shift,
                "job_salary_range": s.job_salary_range,
                "recruiter_name": s.recruiter_name,
            }
        },
    }
