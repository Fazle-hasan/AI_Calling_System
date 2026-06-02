"""TTS preview endpoints — browser playground for testing voices.

Calls provider REST APIs directly (Smallest.ai Lightning, Deepgram Aura) and
returns WAV audio that an <audio> element can play. The cache used by the
phone-call pipeline is deliberately bypassed so each preview is a fresh fetch.
"""

from __future__ import annotations

import struct
from typing import Literal

import httpx
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from loguru import logger
from pydantic import BaseModel, Field

from ..config import get_settings


router = APIRouter(prefix="/tts", tags=["tts"])


SMALLEST_TTS_URL = "https://waves-api.smallest.ai/api/v1/lightning/get_speech"
DEEPGRAM_AURA_URL = "https://api.deepgram.com/v1/speak"


# Curated lists — users can also type a custom voice ID in the UI.
SMALLEST_VOICES = [
    {"id": "emily", "label": "Emily (Indian English, female)"},
    {"id": "radhika", "label": "Radhika (Indian English, female)"},
    {"id": "diya", "label": "Diya (Indian English, female)"},
    {"id": "isha", "label": "Isha (Indian English, female)"},
    {"id": "arjun", "label": "Arjun (Indian English, male)"},
    {"id": "raj", "label": "Raj (Indian English, male)"},
]

# Aura-2 voices (newer Deepgram release). aura-1 IDs (e.g. aura-asteria-en) also work.
DEEPGRAM_VOICES = [
    {"id": "aura-2-thalia-en", "label": "Thalia (US English, female)"},
    {"id": "aura-2-andromeda-en", "label": "Andromeda (US English, female)"},
    {"id": "aura-2-helena-en", "label": "Helena (US English, female)"},
    {"id": "aura-2-apollo-en", "label": "Apollo (US English, male)"},
    {"id": "aura-2-orion-en", "label": "Orion (US English, male)"},
    {"id": "aura-asteria-en", "label": "Asteria (Aura-1, female)"},
    {"id": "aura-luna-en", "label": "Luna (Aura-1, female)"},
    {"id": "aura-orion-en", "label": "Orion (Aura-1, male)"},
]


@router.get("/voices")
def list_voices():
    s = get_settings()
    return {
        "providers": [
            {
                "id": "smallest",
                "label": "Smallest.ai Lightning",
                "configured": bool(s.smallest_api_key),
                "voices": SMALLEST_VOICES,
                "default_voice": s.smallest_voice_id,
                "supports_speed": True,
                "languages": ["en", "hi"],
            },
            {
                "id": "deepgram",
                "label": "Deepgram Aura",
                "configured": bool(s.deepgram_api_key),
                "voices": DEEPGRAM_VOICES,
                "default_voice": "aura-2-thalia-en",
                "supports_speed": False,
                "languages": ["en"],
            },
        ]
    }


class TTSPreviewIn(BaseModel):
    provider: Literal["smallest", "deepgram"]
    voice_id: str = Field(min_length=1, max_length=80)
    text: str = Field(min_length=1, max_length=2000)
    speed: float = Field(default=1.0, ge=0.5, le=2.0)
    language: str = Field(default="en", max_length=8)
    sample_rate: int = Field(default=24000, ge=8000, le=48000)


def _wrap_pcm_as_wav(pcm: bytes, sample_rate: int, channels: int = 1, bits: int = 16) -> bytes:
    """Wrap raw little-endian PCM bytes in a minimal RIFF/WAV header."""
    byte_rate = sample_rate * channels * bits // 8
    block_align = channels * bits // 8
    data_len = len(pcm)
    riff_size = 36 + data_len
    header = b"RIFF" + struct.pack("<I", riff_size) + b"WAVE"
    fmt = (
        b"fmt "
        + struct.pack("<IHHIIHH", 16, 1, channels, sample_rate, byte_rate, block_align, bits)
    )
    data = b"data" + struct.pack("<I", data_len) + pcm
    return header + fmt + data


async def _smallest_tts(payload: TTSPreviewIn) -> bytes:
    s = get_settings()
    if not s.smallest_api_key:
        raise HTTPException(503, "SMALLEST_API_KEY not configured")

    body = {
        "voice_id": payload.voice_id,
        "text": payload.text,
        "language": payload.language,
        "sample_rate": payload.sample_rate,
        "speed": payload.speed,
        "add_wav_header": True,
    }
    headers = {
        "Authorization": f"Bearer {s.smallest_api_key}",
        "Content-Type": "application/json",
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(SMALLEST_TTS_URL, json=body, headers=headers)
    if resp.status_code >= 400:
        logger.warning(f"[tts/smallest] {resp.status_code} {resp.text[:200]}")
        raise HTTPException(resp.status_code, f"Smallest.ai: {resp.text[:200]}")
    return resp.content


async def _deepgram_tts(payload: TTSPreviewIn) -> bytes:
    s = get_settings()
    if not s.deepgram_api_key:
        raise HTTPException(503, "DEEPGRAM_API_KEY not configured")

    params = {
        "model": payload.voice_id,
        "encoding": "linear16",
        "sample_rate": str(payload.sample_rate),
        "container": "none",
    }
    headers = {
        "Authorization": f"Token {s.deepgram_api_key}",
        "Content-Type": "application/json",
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(
            DEEPGRAM_AURA_URL, params=params, json={"text": payload.text}, headers=headers
        )
    if resp.status_code >= 400:
        logger.warning(f"[tts/deepgram] {resp.status_code} {resp.text[:200]}")
        raise HTTPException(resp.status_code, f"Deepgram: {resp.text[:200]}")
    # Deepgram returned raw PCM16 — wrap as WAV so the browser can play it.
    return _wrap_pcm_as_wav(resp.content, sample_rate=payload.sample_rate)


@router.post("/preview")
async def preview(payload: TTSPreviewIn):
    if payload.provider == "smallest":
        audio = await _smallest_tts(payload)
    else:
        audio = await _deepgram_tts(payload)

    logger.info(
        f"[tts/preview] {payload.provider}/{payload.voice_id} "
        f"({len(audio)} bytes, {len(payload.text)} chars)"
    )
    return Response(
        content=audio,
        media_type="audio/wav",
        headers={"Cache-Control": "no-store", "Content-Disposition": "inline"},
    )
