"""Plivo AudioStream <-> Pipecat bridge.

Plivo's `<Stream>` XML element opens a bidirectional WebSocket and sends base64
`media` events with 8kHz μ-law audio. This transport converts those frames to
Pipecat InputAudioRawFrame and serializes Pipecat OutputAudioRawFrame back to
μ-law and pushes them down the same socket.

Protocol reference: https://www.plivo.com/docs/voice/use-cases/realtime-audiostreams/
"""

from __future__ import annotations

import asyncio
import audioop
import base64
import json
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect
from loguru import logger
from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.audio.vad.vad_analyzer import VADParams
from pipecat.frames.frames import (
    CancelFrame,
    EndFrame,
    Frame,
    InputAudioRawFrame,
    OutputAudioRawFrame,
    StartFrame,
    TransportMessageFrame,
)
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
from pipecat.transports.base_input import BaseInputTransport
from pipecat.transports.base_output import BaseOutputTransport
from pipecat.transports.base_transport import BaseTransport, TransportParams


PLIVO_SAMPLE_RATE = 8000  # Plivo streams mono 8kHz μ-law


class PlivoSerializer:
    """Serialize Pipecat audio frames to Plivo media events and vice-versa."""

    @staticmethod
    def pcm_to_ulaw(pcm: bytes, src_rate: int) -> bytes:
        if src_rate != PLIVO_SAMPLE_RATE:
            pcm, _ = audioop.ratecv(pcm, 2, 1, src_rate, PLIVO_SAMPLE_RATE, None)
        return audioop.lin2ulaw(pcm, 2)

    @staticmethod
    def ulaw_to_pcm(ulaw: bytes) -> bytes:
        return audioop.ulaw2lin(ulaw, 2)


class PlivoInputTransport(BaseInputTransport):
    def __init__(self, websocket: WebSocket, params: TransportParams) -> None:
        super().__init__(params)
        self._ws = websocket
        self._stream_id: str | None = None
        self._recv_task: asyncio.Task | None = None
        self._on_stream_started: list = []

    def set_stream_started_callback(self, cb) -> None:
        self._on_stream_started.append(cb)

    async def start(self, frame: StartFrame):
        await super().start(frame)
        self._recv_task = self.get_event_loop().create_task(self._recv_loop())

    async def stop(self, frame: EndFrame):
        await super().stop(frame)
        if self._recv_task:
            self._recv_task.cancel()

    async def cancel(self, frame: CancelFrame):
        await super().cancel(frame)
        if self._recv_task:
            self._recv_task.cancel()

    async def _recv_loop(self) -> None:
        try:
            while True:
                msg = await self._ws.receive_text()
                data: dict[str, Any] = json.loads(msg)
                event = data.get("event")
                if event == "start":
                    self._stream_id = data.get("start", {}).get("streamId") or data.get("streamId")
                    logger.info(f"[plivo] stream started id={self._stream_id}")
                    for cb in self._on_stream_started:
                        await cb(data)
                elif event == "media":
                    payload = data.get("media", {}).get("payload") or data.get("payload")
                    if not payload:
                        continue
                    ulaw = base64.b64decode(payload)
                    pcm = PlivoSerializer.ulaw_to_pcm(ulaw)
                    await self.push_audio_frame(
                        InputAudioRawFrame(
                            audio=pcm,
                            sample_rate=PLIVO_SAMPLE_RATE,
                            num_channels=1,
                        )
                    )
                elif event == "stop":
                    logger.info("[plivo] stream stop event")
                    await self.push_frame(EndFrame())
                    break
        except WebSocketDisconnect:
            logger.info("[plivo] websocket disconnected")
            await self.push_frame(EndFrame())
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("[plivo] input loop error")
            await self.push_frame(EndFrame())


class PlivoOutputTransport(BaseOutputTransport):
    def __init__(self, websocket: WebSocket, params: TransportParams) -> None:
        super().__init__(params)
        self._ws = websocket
        self._stream_id: str | None = None

    def set_stream_id(self, stream_id: str | None) -> None:
        self._stream_id = stream_id

    async def write_raw_audio_frames(self, frames: bytes) -> None:
        if not frames:
            return
        src_rate = self._params.audio_out_sample_rate or 16000
        ulaw = PlivoSerializer.pcm_to_ulaw(frames, src_rate)
        payload = base64.b64encode(ulaw).decode("ascii")
        msg = {
            "event": "playAudio",
            "media": {
                "contentType": "audio/x-mulaw",
                "sampleRate": PLIVO_SAMPLE_RATE,
                "payload": payload,
            },
        }
        if self._stream_id:
            msg["streamId"] = self._stream_id
        try:
            await self._ws.send_text(json.dumps(msg))
        except Exception:
            logger.exception("[plivo] failed to send audio")

    async def send_message(self, frame: TransportMessageFrame):
        """Allow sending raw control messages (e.g. clearAudio to barge-in)."""
        try:
            await self._ws.send_text(json.dumps(frame.message))
        except Exception:
            logger.exception("[plivo] failed to send message")

    async def stop_audio(self) -> None:
        """Flush Plivo's audio buffer — used on user interruption (barge-in)."""
        msg = {"event": "clearAudio"}
        if self._stream_id:
            msg["streamId"] = self._stream_id
        try:
            await self._ws.send_text(json.dumps(msg))
        except Exception:
            pass


class PlivoTransport(BaseTransport):
    """Pipecat transport over Plivo AudioStream WebSocket."""

    def __init__(
        self,
        websocket: WebSocket,
        *,
        vad: bool = True,
    ) -> None:
        params = TransportParams(
            audio_in_enabled=True,
            audio_out_enabled=True,
            audio_in_sample_rate=PLIVO_SAMPLE_RATE,
            audio_out_sample_rate=16000,  # TTS native rate; we downsample on write
            add_wav_header=False,
            vad_enabled=vad,
            vad_audio_passthrough=True,
            vad_analyzer=SileroVADAnalyzer(
                params=VADParams(stop_secs=0.5)
            ) if vad else None,
        )
        super().__init__()
        self._input = PlivoInputTransport(websocket, params)
        self._output = PlivoOutputTransport(websocket, params)

        # Wire stream-id from input to output so we can send back on same stream.
        async def _on_start(event: dict[str, Any]) -> None:
            self._output.set_stream_id(self._input._stream_id)

        self._input.set_stream_started_callback(_on_start)

    def input(self) -> FrameProcessor:
        return self._input

    def output(self) -> FrameProcessor:
        return self._output

    async def stop_audio(self) -> None:
        await self._output.stop_audio()
