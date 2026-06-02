"""Gemini-based batch speech-to-text.

Used by the /transcribe endpoint and the browser-chat /chat/transcribe endpoint.
Live-call STT is handled inside Vapi (configured per-assistant in the Vapi
dashboard) — this module is for offline / one-shot transcription only.

Pricing (Apr 2026, gemini-2.5-flash-lite):
  ~$0.10/M input tokens, ~$0.40/M output tokens.
  Audio: ~32 tokens per second of audio.
  -> 1 minute of audio ≈ 1,920 input tokens ≈ $0.0002 (₹0.017)
"""

from __future__ import annotations

from pathlib import Path

from google import genai
from google.genai import types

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
