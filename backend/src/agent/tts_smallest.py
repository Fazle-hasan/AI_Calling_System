"""Custom Pipecat TTS service for Smallest.ai Lightning v3.1 Pro REST API.

Uses the new REST endpoint (https://api.smallest.ai/waves/v1/tts) which
returns a WAV file. We parse the WAV header to extract raw PCM so Pipecat
can resample and forward it to the Twilio transport.
"""

from __future__ import annotations

import asyncio
import io
import wave
from typing import AsyncGenerator

import httpx
from loguru import logger
from pipecat.frames.frames import (
    ErrorFrame,
    Frame,
    TTSAudioRawFrame,
    TTSStartedFrame,
    TTSStoppedFrame,
)
from pipecat.services.tts_service import TTSService, TTSSettings

from .tts_cache import TTSCacheKey, get_tts_cache


# New Smallest.ai REST TTS endpoint (replaces the deprecated WebSocket path)
SMALLEST_TTS_URL = "https://api.smallest.ai/waves/v1/tts"

# Default model — matches what the user confirmed works
SMALLEST_DEFAULT_MODEL = "lightning_v3.1_pro"


def _wav_to_pcm(wav_bytes: bytes) -> tuple[bytes, int]:
    """Parse a WAV response and return (raw_pcm_bytes, sample_rate).

    Raises ValueError if the data is not valid WAV.
    """
    with wave.open(io.BytesIO(wav_bytes)) as wf:
        sample_rate = wf.getframerate()
        pcm = wf.readframes(wf.getnframes())
    return pcm, sample_rate


class SmallestTTSService(TTSService):
    """Smallest.ai Lightning v3.1 Pro TTS — REST API, WAV response."""

    def __init__(
        self,
        *,
        api_key: str,
        voice_id: str = "meher",
        model: str = SMALLEST_DEFAULT_MODEL,
        sample_rate: int = 24000,
        **kwargs,
    ) -> None:
        settings = TTSSettings(voice=voice_id, model=model, language="en")
        super().__init__(
            sample_rate=sample_rate, 
            settings=settings,
            **kwargs
        )
        self._api_key = api_key
        self._voice_id = voice_id
        self._model = model
        self._client = httpx.AsyncClient(timeout=30.0)

    def can_generate_metrics(self) -> bool:
        return True

    async def run_tts(self, *args, **kwargs) -> AsyncGenerator[Frame, None]:
        text = args[0] if len(args) > 0 else kwargs.get("text", "")
        if not text or not text.strip():
            return

        cache = get_tts_cache()
        cache_key = TTSCacheKey(
            provider="smallest",
            voice_id=self._voice_id,
            sample_rate=self.sample_rate,
            language="en",
            speed=1.0,
            text=text.strip(),
        )

        cached = await asyncio.to_thread(cache.get, cache_key)
        if cached is not None:
            logger.debug(f"[smallest-tts] cache hit ({len(cached)} bytes): {text[:80]}…")
            yield TTSStartedFrame()
            async for chunk in self._chunked(cached, self.sample_rate):
                yield chunk
            yield TTSStoppedFrame()
            return

        logger.debug(f"[smallest-tts] synthesizing via REST: {text[:80]}…")
        yield TTSStartedFrame()

        payload = {
            "text": text.strip(),
            "voice_id": self._voice_id,
            "model": self._model,
            "sample_rate": self.sample_rate,
            "output_format": "wav",
        }
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "Accept": "audio/wav",
        }

        try:
            await self.start_ttfb_metrics()
            resp = await self._client.post(SMALLEST_TTS_URL, json=payload, headers=headers)
            resp.raise_for_status()
            await self.stop_ttfb_metrics()

            # Response is a WAV file — extract raw PCM + actual sample rate
            pcm, actual_rate = await asyncio.to_thread(_wav_to_pcm, resp.content)
            logger.debug(
                f"[smallest-tts] got {len(pcm)} PCM bytes @ {actual_rate}Hz "
                f"for voice={self._voice_id}"
            )
        except Exception as exc:
            logger.exception(f"[smallest-tts] REST call failed: {exc}")
            yield ErrorFrame(f"smallest.ai TTS error: {exc}")
            yield TTSStoppedFrame()
            return

        async for chunk in self._chunked(pcm, actual_rate):
            yield chunk

        # Write to cache after streaming to avoid adding latency to TTFB
        asyncio.create_task(cache.set_async(cache_key, pcm))

        yield TTSStoppedFrame()

    async def _chunked(
        self, audio: bytes, sample_rate: int
    ) -> AsyncGenerator[TTSAudioRawFrame, None]:
        """Yield 20ms PCM chunks so Pipecat can stream audio smoothly."""
        chunk_ms = 20
        bytes_per_ms = (sample_rate * 2) // 1000  # 16-bit mono = 2 bytes/sample
        chunk_size = bytes_per_ms * chunk_ms
        for i in range(0, len(audio), chunk_size):
            yield TTSAudioRawFrame(
                audio=audio[i : i + chunk_size],
                sample_rate=sample_rate,
                num_channels=1,
            )
            await asyncio.sleep(0)  # yield control to event loop between chunks

    async def cleanup(self) -> None:
        await self._client.aclose()
        await super().cleanup()
