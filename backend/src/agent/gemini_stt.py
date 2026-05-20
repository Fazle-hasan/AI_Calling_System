"""Gemini-based speech-to-text.

Two flavours:
  1. `transcribe_file` / `transcribe_bytes` — batch transcription of an audio file
     using gemini-2.5-flash-lite. Cheap and accurate; perfect for post-call
     processing of Plivo recordings.
  2. `GeminiLiveSTT` — a thin wrapper around the Gemini Live API for real-time
     streaming STT during a live call. Use this if you want a single-provider
     setup (no Deepgram needed) — wire it into the pipeline as the STT stage.

Pricing (Apr 2026, gemini-2.5-flash-lite):
  ~$0.10/M input tokens, ~$0.40/M output tokens.
  Audio: ~32 tokens per second of audio.
  -> 1 minute of audio ≈ 1,920 input tokens ≈ $0.0002 (₹0.017)
  Roughly 35× cheaper than Deepgram Nova-3 at modest volume.
"""

from __future__ import annotations

import asyncio
import base64
from pathlib import Path
from typing import AsyncIterator

from google import genai
from google.genai import types
from loguru import logger

from ..config import get_settings


SUPPORTED_MIME = {
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".aiff": "audio/aiff",
    ".aac": "audio/aac",
    ".ogg": "audio/ogg",
    ".flac": "audio/flac",
}


TRANSCRIBE_PROMPT = (
    "Transcribe the audio verbatim. Use Indian English spelling and punctuation. "
    "Return ONLY the transcript, nothing else. "
    "Mark each speaker turn on a new line prefixed with 'Speaker 1:' / 'Speaker 2:' "
    "if there are multiple speakers."
)


def _client() -> genai.Client:
    s = get_settings()
    if not s.google_api_key:
        raise RuntimeError("GOOGLE_API_KEY not set")
    return genai.Client(api_key=s.google_api_key)


def transcribe_bytes(audio: bytes, mime_type: str = "audio/wav") -> str:
    """Transcribe an in-memory audio blob and return plain text."""
    s = get_settings()
    client = _client()
    resp = client.models.generate_content(
        model=s.gemini_model,
        contents=[
            types.Part.from_bytes(data=audio, mime_type=mime_type),
            TRANSCRIBE_PROMPT,
        ],
        config=types.GenerateContentConfig(temperature=0.0),
    )
    return (resp.text or "").strip()


def transcribe_file(path: str | Path) -> str:
    """Transcribe an audio file from disk."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(p)
    mime = SUPPORTED_MIME.get(p.suffix.lower(), "audio/wav")
    return transcribe_bytes(p.read_bytes(), mime_type=mime)


# ──────────────────────────────────────────────────────────────────────────
# Real-time STT via Gemini Live API
# ──────────────────────────────────────────────────────────────────────────
class GeminiLiveSTT:
    """Streaming STT using Gemini 2.5 Live API.

    Use this as a Deepgram replacement when you want Gemini to handle both STT
    and the LLM step in one bidirectional connection (lower latency, cheaper).

    Usage (inside Pipecat or any async loop):

        stt = GeminiLiveSTT()
        await stt.connect()
        async for chunk_pcm16 in incoming_audio_8khz():  # bytes
            await stt.send_audio(chunk_pcm16)
        async for text in stt.transcripts():
            print(text)
        await stt.close()

    Audio in: 16-bit signed little-endian PCM at 16 kHz mono.
    """

    def __init__(self, *, model: str | None = None) -> None:
        s = get_settings()
        self._model = model or s.gemini_model
        self._client = _client()
        self._session: types.AsyncSession | None = None  # type: ignore[name-defined]
        self._queue: asyncio.Queue[str] = asyncio.Queue()
        self._reader_task: asyncio.Task | None = None

    async def connect(self) -> None:
        config = types.LiveConnectConfig(
            response_modalities=["TEXT"],
            system_instruction="You are a transcription engine. Output exactly what the user says, verbatim. No commentary.",
        )
        self._session = await self._client.aio.live.connect(
            model=self._model, config=config
        ).__aenter__()
        self._reader_task = asyncio.create_task(self._reader())
        logger.info(f"[gemini-stt] connected model={self._model}")

    async def _reader(self) -> None:
        assert self._session is not None
        try:
            async for response in self._session.receive():
                if response.text:
                    await self._queue.put(response.text)
        except Exception:
            logger.exception("[gemini-stt] reader error")

    async def send_audio(self, pcm16_16k: bytes) -> None:
        assert self._session is not None
        b64 = base64.b64encode(pcm16_16k).decode()
        await self._session.send_realtime_input(
            audio=types.Blob(data=b64, mime_type="audio/pcm;rate=16000")
        )

    async def transcripts(self) -> AsyncIterator[str]:
        while True:
            text = await self._queue.get()
            yield text

    async def close(self) -> None:
        if self._reader_task:
            self._reader_task.cancel()
        if self._session is not None:
            try:
                await self._session.__aexit__(None, None, None)
            except Exception:
                pass
            self._session = None
        logger.info("[gemini-stt] closed")
