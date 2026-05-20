"""Custom Pipecat TTS service for Smallest.ai Lightning.

Smallest.ai exposes a simple REST TTS endpoint. We stream the synthesized
audio back into the pipeline as 16-bit PCM at 16kHz so Pipecat can resample
it to whatever the telephony transport needs.
"""

from __future__ import annotations

import asyncio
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
from pipecat.services.tts_service import TTSService

from .tts_cache import TTSCacheKey, get_tts_cache


SMALLEST_TTS_URL = "https://waves-api.smallest.ai/api/v1/lightning/get_speech"


class SmallestTTSService(TTSService):
    """Smallest.ai Lightning TTS (non-streaming REST)."""

    def __init__(
        self,
        *,
        api_key: str,
        voice_id: str = "emily",
        sample_rate: int = 16000,
        language: str = "en",
        speed: float = 1.0,
        **kwargs,
    ) -> None:
        super().__init__(sample_rate=sample_rate, **kwargs)
        self._api_key = api_key
        self._voice_id = voice_id
        self._language = language
        self._speed = speed
        self._client = httpx.AsyncClient(timeout=30.0)

    def can_generate_metrics(self) -> bool:
        return True

    async def run_tts(self, text: str) -> AsyncGenerator[Frame, None]:
        if not text or not text.strip():
            return

        cache = get_tts_cache()
        cache_key = TTSCacheKey(
            provider="smallest",
            voice_id=self._voice_id,
            sample_rate=self.sample_rate,
            language=self._language,
            speed=self._speed,
            text=text.strip(),
        )

        cached = await asyncio.to_thread(cache.get, cache_key)
        if cached is not None:
            logger.debug(f"[smallest-tts] cache hit ({len(cached)} bytes): {text[:80]}…")
            yield TTSStartedFrame()
            async for chunk in self._chunked(cached):
                yield chunk
            yield TTSStoppedFrame()
            return

        logger.debug(f"[smallest-tts] synthesizing: {text[:80]}…")
        yield TTSStartedFrame()

        payload = {
            "voice_id": self._voice_id,
            "text": text,
            "language": self._language,
            "sample_rate": self.sample_rate,
            "speed": self._speed,
            "add_wav_header": False,
        }
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

        try:
            await self.start_ttfb_metrics()
            resp = await self._client.post(SMALLEST_TTS_URL, json=payload, headers=headers)
            resp.raise_for_status()
            audio = resp.content  # raw PCM16 mono at `sample_rate`
            await self.stop_ttfb_metrics()
        except Exception as exc:
            logger.exception("smallest.ai TTS failed")
            yield ErrorFrame(f"smallest.ai TTS error: {exc}")
            yield TTSStoppedFrame()
            return

        async for chunk in self._chunked(audio):
            yield chunk

        # Persist after streaming so we don't add cache-write latency to TTFB.
        asyncio.create_task(cache.set_async(cache_key, audio))

        yield TTSStoppedFrame()

    async def _chunked(self, audio: bytes) -> AsyncGenerator[TTSAudioRawFrame, None]:
        chunk_ms = 20
        bytes_per_ms = (self.sample_rate * 2) // 1000
        chunk_size = bytes_per_ms * chunk_ms
        for i in range(0, len(audio), chunk_size):
            yield TTSAudioRawFrame(
                audio=audio[i : i + chunk_size],
                sample_rate=self.sample_rate,
                num_channels=1,
            )
            await asyncio.sleep(0)

    async def cleanup(self) -> None:
        await self._client.aclose()
        await super().cleanup()
