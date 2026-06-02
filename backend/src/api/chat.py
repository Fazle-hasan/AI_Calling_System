"""Browser-based chat with the recruiter agent.

No telephony needed — same persona/prompt as the phone agent, but turn-by-turn
text instead of voice. Conversation history is held in-process (dict). Sufficient
for dev/demo; for production move to Redis or DB.
"""

from __future__ import annotations

import time
import uuid
from collections import OrderedDict
from typing import Literal

from fastapi import APIRouter, File, HTTPException, UploadFile
from google import genai
from google.genai import types
from loguru import logger
from pydantic import BaseModel, Field

from ..agent.prompts import build_system_prompt, outbound_opening
from ..config import get_settings

router = APIRouter(prefix="/chat", tags=["chat"])


# ── In-memory conversation store ───────────────────────────────────────
# Keyed by conversation_id. Each entry: {system_prompt, name, messages, last_used}
# messages is a list of {role: "user"|"model", text: str}.
_MAX_CONVOS = 200
_CONVOS: "OrderedDict[str, dict]" = OrderedDict()


def _touch(conv_id: str) -> None:
    if conv_id in _CONVOS:
        _CONVOS.move_to_end(conv_id)
        _CONVOS[conv_id]["last_used"] = time.time()
    while len(_CONVOS) > _MAX_CONVOS:
        _CONVOS.popitem(last=False)


def _client() -> genai.Client:
    s = get_settings()
    if not s.google_api_key:
        raise HTTPException(503, "GOOGLE_API_KEY not configured")
    return genai.Client(api_key=s.google_api_key)


class ChatStartIn(BaseModel):
    name: str | None = Field(default=None, max_length=200)


class ChatStartOut(BaseModel):
    conversation_id: str
    opening: str


@router.post("/start", response_model=ChatStartOut)
def start(payload: ChatStartIn):
    conv_id = uuid.uuid4().hex
    name = (payload.name or "").strip() or None
    system_prompt = build_system_prompt(candidate_name=name, direction="outbound")
    opening = outbound_opening(name)

    _CONVOS[conv_id] = {
        "system_prompt": system_prompt,
        "name": name,
        # Seed the conversation with the agent's deterministic opening so the
        # model continues naturally from there on the next user turn.
        "messages": [{"role": "model", "text": opening}],
        "last_used": time.time(),
    }
    _touch(conv_id)
    logger.info(f"[chat] started conv {conv_id[:8]} for {name or 'anonymous'}")
    return ChatStartOut(conversation_id=conv_id, opening=opening)


class ChatMessageIn(BaseModel):
    conversation_id: str
    user_message: str = Field(min_length=1, max_length=4000)


class ChatTurn(BaseModel):
    role: Literal["user", "model"]
    text: str


class ChatMessageOut(BaseModel):
    conversation_id: str
    reply: str
    history: list[ChatTurn]


@router.post("/message", response_model=ChatMessageOut)
def message(payload: ChatMessageIn):
    conv = _CONVOS.get(payload.conversation_id)
    if not conv:
        raise HTTPException(404, "conversation not found or expired — start a new one")

    user_text = payload.user_message.strip()
    conv["messages"].append({"role": "user", "text": user_text})

    s = get_settings()
    contents = [
        {"role": m["role"], "parts": [{"text": m["text"]}]} for m in conv["messages"]
    ]

    try:
        client = _client()
        resp = client.models.generate_content(
            model=s.gemini_model,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=conv["system_prompt"],
                temperature=0.7,
                max_output_tokens=300,
            ),
        )
        reply = (resp.text or "").strip()
    except Exception as exc:
        logger.exception("[chat] gemini call failed")
        # Roll back the user turn so the next retry doesn't double-record it.
        conv["messages"].pop()
        raise HTTPException(502, f"LLM error: {exc}")

    if not reply:
        conv["messages"].pop()
        raise HTTPException(502, "empty reply from LLM")

    conv["messages"].append({"role": "model", "text": reply})
    _touch(payload.conversation_id)

    history = [ChatTurn(role=m["role"], text=m["text"]) for m in conv["messages"]]
    return ChatMessageOut(
        conversation_id=payload.conversation_id, reply=reply, history=history
    )


@router.delete("/{conversation_id}")
def end(conversation_id: str):
    existed = _CONVOS.pop(conversation_id, None) is not None
    return {"ended": existed}


# Browser MediaRecorder outputs depend on platform.
# Chrome/Edge → webm/opus, Firefox → ogg/opus, Safari → mp4 or wav.
_TRANSCRIBE_MIME_FALLBACK = {
    ".webm": "audio/webm",
    ".ogg": "audio/ogg",
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".mp4": "audio/mp4",
    ".aac": "audio/aac",
    ".flac": "audio/flac",
}


@router.post("/transcribe")
async def transcribe(file: UploadFile = File(...)):
    """Transcribe a short audio clip (≤30s) from the browser mic. No DB writes."""
    s = get_settings()
    if not s.google_api_key:
        raise HTTPException(503, "GOOGLE_API_KEY not configured")

    audio = await file.read()
    if not audio:
        raise HTTPException(400, "empty audio")
    if len(audio) > 12_000_000:  # ~12MB safety cap
        raise HTTPException(413, "audio too large (>12MB)")

    mime = (file.content_type or "").split(";")[0].strip() or ""
    if not mime or mime == "application/octet-stream":
        ext = ""
        if file.filename and "." in file.filename:
            ext = "." + file.filename.rsplit(".", 1)[-1].lower()
        mime = _TRANSCRIBE_MIME_FALLBACK.get(ext, "audio/webm")

    from ..agent.gemini_stt import transcribe_bytes

    try:
        text = transcribe_bytes(audio, mime_type=mime)
    except Exception as exc:
        logger.exception("[chat/transcribe] gemini error")
        raise HTTPException(502, f"transcription error: {exc}")

    text = (text or "").strip()
    if not text:
        raise HTTPException(422, "no speech detected")

    logger.info(f"[chat/transcribe] mime={mime} bytes={len(audio)} → {text[:80]}…")
    return {"text": text, "bytes": len(audio), "mime_type": mime}
