"""Post-call lead qualification using Gemini 2.5 (text + audio capable).

Uses the modern google-genai SDK. Can qualify based on:
  1. Stored transcript (default — fast, cheap)
  2. Audio recording (optional — Gemini 2.5 transcribes + analyses in one call)
"""

from __future__ import annotations

import json
from typing import Any

from google import genai
from google.genai import types
from loguru import logger

from .. import db
from ..config import get_settings
from ..logging_config import log_call_event


QUALIFIER_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "is_lead": {"type": "BOOLEAN"},
        "interest_level": {
            "type": "STRING",
            "enum": ["high", "medium", "low", "not_interested", "unclear"],
        },
        "sentiment": {
            "type": "STRING",
            "enum": ["positive", "neutral", "negative"],
        },
        "experience_years": {"type": "NUMBER", "nullable": True},
        "current_ctc": {"type": "STRING", "nullable": True},
        "expected_ctc": {"type": "STRING", "nullable": True},
        "notice_period": {"type": "STRING", "nullable": True},
        "current_location": {"type": "STRING", "nullable": True},
        "willing_to_relocate": {"type": "BOOLEAN", "nullable": True},
        "shift_preference": {"type": "STRING", "nullable": True},
        "languages_spoken": {"type": "ARRAY", "items": {"type": "STRING"}},
        "key_objections": {"type": "ARRAY", "items": {"type": "STRING"}},
        "next_action": {
            "type": "STRING",
            "enum": [
                "schedule_interview",
                "nurture",
                "send_info",
                "callback",
                "reject",
                "do_not_call",
            ],
        },
        "callback_at": {"type": "STRING", "nullable": True},
        "summary": {"type": "STRING"},
        "confidence": {"type": "NUMBER"},
    },
    "required": [
        "is_lead",
        "interest_level",
        "sentiment",
        "next_action",
        "summary",
        "confidence",
    ],
}


QUALIFIER_PROMPT = """You are an expert recruiter analyst. Read the transcript of a phone screen between our AI recruiter and a BPO candidate, then return a strict JSON object describing the candidate's interest and fit.

DEFINITIONS
- `is_lead`: true if the candidate showed ANY genuine interest in moving forward (wants more info, open to interview, asked about salary/shift seriously). false if they refused, hung up early without engaging, or were clearly uninterested.
- `interest_level`:
    * "high"       — explicitly wants to proceed, asked to schedule interview, gave availability.
    * "medium"     — curious, asked questions, didn't refuse; non-committal.
    * "low"        — barely engaged, might consider later, lots of hesitation.
    * "not_interested" — declined clearly.
    * "unclear"    — too short/garbled to tell.
- `next_action`:
    * "schedule_interview" — ready for next round.
    * "callback"           — asked us to call back at a specific time.
    * "send_info"          — wants JD/details via email/WhatsApp.
    * "nurture"            — mildly interested; follow up in a week.
    * "reject"             — not a fit or not interested.
    * "do_not_call"        — explicitly asked us not to contact again.
- Be CONSERVATIVE. If in doubt between "high" and "medium", choose "medium".
- Return ONLY valid JSON — no prose, no markdown.
"""

QUALIFIER_PROMPT_TRANSCRIPT = (
    QUALIFIER_PROMPT
    + "\n\nTRANSCRIPT\n---\n{transcript}\n---\n"
)

QUALIFIER_PROMPT_AUDIO = (
    QUALIFIER_PROMPT
    + "\n\nThe attached audio file is the recording of the call. Listen, transcribe internally, then qualify."
)


def _client() -> genai.Client:
    s = get_settings()
    if not s.google_api_key:
        raise RuntimeError("GOOGLE_API_KEY not set")
    return genai.Client(api_key=s.google_api_key)


def _format_transcript(rows: list[dict[str, Any]]) -> str:
    out: list[str] = []
    for r in rows:
        role = {"agent": "Recruiter", "candidate": "Candidate", "system": "System"}.get(
            r["role"], r["role"]
        )
        out.append(f"{role}: {r['content']}")
    return "\n".join(out)


def _generation_config() -> types.GenerateContentConfig:
    return types.GenerateContentConfig(
        temperature=0.1,
        response_mime_type="application/json",
        response_schema=QUALIFIER_SCHEMA,
    )


def qualify_call(call_id: str) -> dict[str, Any] | None:
    """Run the qualifier on a finished call (uses stored transcript)."""
    s = get_settings()
    call = db.get_call(call_id)
    if not call:
        logger.warning(f"[qualifier] call {call_id} not found")
        return None

    rows = db.list_transcript(call_id)
    if not rows:
        logger.info(f"[qualifier] no transcript for call {call_id} — skipping")
        return None

    try:
        client = _client()
        prompt = QUALIFIER_PROMPT_TRANSCRIPT.format(
            transcript=_format_transcript(rows)
        )
        resp = client.models.generate_content(
            model=s.gemini_model,
            contents=prompt,
            config=_generation_config(),
        )
        data = json.loads(resp.text)
    except Exception:
        logger.exception(f"[qualifier] failed for call {call_id}")
        return None

    return _save_and_log(call_id, call, data)


def qualify_call_from_audio(call_id: str, audio_bytes: bytes, mime_type: str = "audio/wav") -> dict[str, Any] | None:
    """Qualify a call by sending the recording directly to Gemini.

    Useful when no live transcript was captured (e.g. for legacy recordings or
    when running without Deepgram). Gemini 2.5 transcribes + analyses in one call.
    """
    s = get_settings()
    call = db.get_call(call_id)
    if not call:
        logger.warning(f"[qualifier] call {call_id} not found")
        return None

    try:
        client = _client()
        resp = client.models.generate_content(
            model=s.gemini_model,
            contents=[
                types.Part.from_bytes(data=audio_bytes, mime_type=mime_type),
                QUALIFIER_PROMPT_AUDIO,
            ],
            config=_generation_config(),
        )
        data = json.loads(resp.text)
    except Exception:
        logger.exception(f"[qualifier] audio qualify failed for call {call_id}")
        return None

    return _save_and_log(call_id, call, data)


def _save_and_log(call_id: str, call: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
    row = {
        "call_id": call_id,
        "candidate_id": call.get("candidate_id"),
        "is_lead": bool(data.get("is_lead")),
        "interest_level": data.get("interest_level", "unclear"),
        "sentiment": data.get("sentiment"),
        "experience_years": data.get("experience_years"),
        "current_ctc": data.get("current_ctc"),
        "expected_ctc": data.get("expected_ctc"),
        "notice_period": data.get("notice_period"),
        "current_location": data.get("current_location"),
        "willing_to_relocate": data.get("willing_to_relocate"),
        "shift_preference": data.get("shift_preference"),
        "languages_spoken": data.get("languages_spoken") or [],
        "key_objections": data.get("key_objections") or [],
        "next_action": data.get("next_action"),
        "callback_at": data.get("callback_at"),
        "summary": data.get("summary"),
        "confidence": data.get("confidence"),
        "raw_model_output": data,
    }
    saved = db.save_lead_qualification(row)
    log_call_event(
        "lead qualified",
        call_id=call_id,
        candidate_id=call.get("candidate_id"),
        is_lead=row["is_lead"],
        interest_level=row["interest_level"],
        next_action=row["next_action"],
        confidence=row["confidence"],
    )

    if call.get("candidate_id"):
        patch: dict[str, Any] = {}
        if row["next_action"] == "do_not_call":
            patch["status"] = "do_not_call"
        elif row["next_action"] == "reject":
            patch["status"] = "called"
        else:
            patch["status"] = "called"
        if patch:
            db.update_candidate(call["candidate_id"], patch)

    return saved
