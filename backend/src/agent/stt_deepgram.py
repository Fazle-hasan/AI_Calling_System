"""Deepgram Nova-3 STT service for Pipecat real-time transcription.

Maintains a single persistent WebSocket to Deepgram and streams audio
frames as they arrive from the Pipecat pipeline.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

import websockets
from loguru import logger
from pipecat.frames.frames import (
    ErrorFrame,
    Frame,
    TranscriptionFrame,
)
from pipecat.processors.frame_processor import FrameDirection
from pipecat.services.stt_service import STTService


class DeepgramSTTServiceWebSocket(STTService):
    """Deepgram Nova-3 real-time speech-to-text via persistent WebSocket.

    Opens one WebSocket connection on first audio frame, streams all
    subsequent frames to it, and yields TranscriptionFrame for each
    interim/final result from Deepgram.
    """

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "nova-3",
        language: str = "en",
        **kwargs,
    ) -> None:
        super().__init__(**kwargs)
        self._api_key = api_key
        self._model = model
        self._language = language
        self._ws: Any = None
        self._receive_task: asyncio.Task | None = None
        self._result_queue: asyncio.Queue[Frame] = asyncio.Queue()
        self._connected = False

    async def _ensure_connected(self) -> None:
        """Open the Deepgram WebSocket if not already connected."""
        if self._connected and self._ws is not None:
            return

        if not self._api_key:
            logger.error("[stt-deepgram] API key not configured")
            return

        ws_url = (
            f"wss://api.deepgram.com/v1/listen?"
            f"model={self._model}&language={self._language}&"
            f"encoding=linear16&sample_rate=16000&"
            f"interim_results=true"
        )

        auth_header = {"Authorization": f"Token {self._api_key}"}

        try:
            self._ws = await websockets.connect(ws_url, additional_headers=auth_header)
            self._connected = True
            logger.info(f"[stt-deepgram] connected to Deepgram {self._model}")

            # Start background task to receive transcriptions
            self._receive_task = asyncio.create_task(self._receive_loop())
        except Exception as exc:
            logger.exception(f"[stt-deepgram] connection failed: {exc}")
            self._connected = False

    async def _receive_loop(self) -> None:
        """Listen for Deepgram transcription results in the background."""
        try:
            async for message in self._ws:
                if not message:
                    continue
                try:
                    event = json.loads(message)
                except json.JSONDecodeError:
                    continue

                if event.get("type") != "Results":
                    continue

                result = event.get("result", {})
                alternatives = result.get("alternatives", [])
                if not alternatives:
                    continue

                transcript = alternatives[0].get("transcript", "").strip()
                if transcript:
                    is_final = result.get("is_final", False)
                    logger.debug(
                        f"[stt-deepgram] {'final' if is_final else 'interim'}: "
                        f"{transcript[:60]}…"
                    )
                    await self._result_queue.put(
                        TranscriptionFrame(text=transcript, user_id="", timestamp="", finalized=is_final)
                    )
        except websockets.ConnectionClosed:
            logger.warning("[stt-deepgram] connection closed")
            self._connected = False
        except Exception:
            logger.exception("[stt-deepgram] receive loop error")
            self._connected = False

    async def process_audio_frame(
        self, frame: Any, direction: FrameDirection
    ) -> None:
        """Send audio frame bytes to Deepgram WebSocket."""
        # Let parent handle mute/reconnect checks
        await super().process_audio_frame(frame, direction)

    async def run_stt(self, audio: bytes) -> Any:
        """Stream audio bytes to Deepgram and yield transcription frames."""
        if not self._api_key:
            yield ErrorFrame("Deepgram API key not configured")
            return

        try:
            await self._ensure_connected()
        except Exception as exc:
            yield ErrorFrame(f"Deepgram connection error: {exc}")
            return

        if not self._connected or self._ws is None:
            yield ErrorFrame("Deepgram not connected")
            return

        try:
            # Send audio bytes to the persistent WebSocket
            await self._ws.send(audio)
        except Exception as exc:
            logger.exception(f"[stt-deepgram] send error: {exc}")
            self._connected = False
            yield ErrorFrame(f"Deepgram send error: {exc}")
            return

        # Drain any pending transcription results
        while not self._result_queue.empty():
            frame = await self._result_queue.get()
            yield frame

    async def cleanup(self) -> None:
        """Close the Deepgram WebSocket on cleanup."""
        if self._ws is not None:
            try:
                await self._ws.send(json.dumps({"type": "CloseStream"}))
                await self._ws.close()
            except Exception:
                pass
            self._ws = None
            self._connected = False

        if self._receive_task is not None:
            self._receive_task.cancel()
            try:
                await self._receive_task
            except asyncio.CancelledError:
                pass
            self._receive_task = None

        await super().cleanup()
