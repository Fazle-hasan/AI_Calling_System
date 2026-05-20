"""Audio transcription endpoint using Gemini.

Lets you test Gemini-based STT immediately (just needs GOOGLE_API_KEY).
Upload an audio file, get back a transcript. Also supports running the full
qualifier on the audio.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from loguru import logger

from ..config import get_settings
from ..security import require_api_key


router = APIRouter(prefix="/transcribe", tags=["transcribe"])


_ALLOWED_TYPES = {
    "audio/wav",
    "audio/x-wav",
    "audio/mpeg",
    "audio/mp3",
    "audio/aiff",
    "audio/x-aiff",
    "audio/aac",
    "audio/ogg",
    "audio/flac",
    "audio/x-flac",
}


def _gemini_ready() -> bool:
    return bool(get_settings().google_api_key)


@router.post("", dependencies=[Depends(require_api_key)])
async def transcribe(
    file: UploadFile = File(...),
    qualify: bool = Form(False),
    call_id: str | None = Form(None),
):
    """Transcribe an uploaded audio file with Gemini.

    - `qualify=true` also runs the lead qualifier on the audio (needs `call_id`
      so results can be saved against an existing call row).
    """
    if not _gemini_ready():
        raise HTTPException(503, "GOOGLE_API_KEY not set")

    mime = file.content_type or "audio/wav"
    if mime not in _ALLOWED_TYPES and not (file.filename or "").lower().endswith(
        (".wav", ".mp3", ".aac", ".ogg", ".flac", ".aiff")
    ):
        raise HTTPException(415, f"unsupported audio type: {mime}")

    audio = await file.read()
    if not audio:
        raise HTTPException(400, "empty file")
    logger.info(f"[transcribe] file={file.filename} bytes={len(audio)} mime={mime}")

    from ..agent.gemini_stt import transcribe_bytes

    try:
        transcript = transcribe_bytes(audio, mime_type=mime)
    except Exception as exc:
        logger.exception("transcribe failed")
        raise HTTPException(502, f"Gemini error: {exc}")

    out: dict = {"transcript": transcript, "bytes": len(audio), "mime_type": mime}

    if qualify:
        if not call_id:
            raise HTTPException(400, "qualify=true requires call_id")
        from ..agent.qualifier import qualify_call_from_audio

        result = qualify_call_from_audio(call_id, audio, mime_type=mime)
        out["lead"] = result

    return out
