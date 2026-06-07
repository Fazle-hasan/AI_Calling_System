"""Pipecat AI pipeline orchestration for Twilio Media Streams.

Architecture: Twilio → Deepgram STT → Gemini Flash Lite LLM → Smallest.ai TTS → Twilio
This replaces the bundled Gemini Live approach with a modular, cost-optimized stack.
"""

from __future__ import annotations

import asyncio

from fastapi import WebSocket
from loguru import logger

from .. import db
from ..config import get_settings
from .llm_gemini_text import GeminiFlashLiteService
from .prompts import build_system_prompt, inbound_opening, outbound_opening
from .stt_deepgram import DeepgramSTTServiceWebSocket
from .tts_smallest import SmallestTTSService

try:
    from pipecat.services.llm_service import LLMSettings
except ImportError:
    LLMSettings = None  # type: ignore


async def run_voice_pipeline(
    websocket: WebSocket,
    call_id: str,
    candidate_name: str,
    stream_sid: str,
    twilio_call_sid: str,
    direction: str = "outbound",
) -> None:
    """Initialize and run the Pipecat voice pipeline for a single call.

    Pipeline: Twilio → Deepgram STT → Transcript Collector → Gemini Flash LLM
              → Transcript Collector → Smallest.ai TTS → Twilio
    """
    s = get_settings()

    # Validate required keys for the modular stack
    if not s.google_api_key:
        logger.error("[pipecat] GOOGLE_API_KEY is missing (required for Gemini LLM)")
        return
    if not s.deepgram_api_key:
        logger.error("[pipecat] DEEPGRAM_API_KEY is missing (required for STT)")
        return
    if not s.smallest_api_key:
        logger.error("[pipecat] SMALLEST_API_KEY is missing (required for TTS)")
        return

    try:
        from pipecat.frames.frames import (
            EndFrame,
            Frame,
            LLMMessagesAppendFrame,
            TTSTextFrame,
            TranscriptionFrame,
        )
        from pipecat.pipeline.pipeline import Pipeline
        from pipecat.pipeline.runner import PipelineRunner
        from pipecat.pipeline.task import PipelineParams, PipelineTask
        from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
        from pipecat.serializers.twilio import TwilioFrameSerializer
        from pipecat.transports.websocket.fastapi import (
            FastAPIWebsocketParams,
            FastAPIWebsocketTransport,
        )
    except ImportError:
        logger.exception("[pipecat] live voice dependencies are unavailable")
        return

    class TranscriptCollector(FrameProcessor):
        """Persist transcription frames without blocking pipeline."""

        def __init__(self, role: str, frame_type: type[Frame]) -> None:
            super().__init__()
            self._role = role
            self._frame_type = frame_type

        async def process_frame(self, frame: Frame, direction: FrameDirection) -> None:
            await super().process_frame(frame, direction)
            if isinstance(frame, self._frame_type) and hasattr(frame, "text") and frame.text.strip():
                try:
                    await asyncio.to_thread(
                        db.append_transcript,
                        call_id,
                        self._role,
                        frame.text,
                    )
                except Exception:
                    logger.exception(
                        f"[pipecat] failed to save {self._role} transcript for {call_id}"
                    )
            await self.push_frame(frame, direction)

    class TranscriptionToLLMRouter(FrameProcessor):
        """Route TranscriptionFrame through to let it pass to downstream processors."""

        async def process_frame(self, frame: Frame, direction: FrameDirection) -> None:
            await super().process_frame(frame, direction)
            # Just pass through - the LLM service will handle TranscriptionFrame
            await self.push_frame(frame, direction)

    # Twilio transport
    serializer = TwilioFrameSerializer(
        stream_sid=stream_sid,
        call_sid=twilio_call_sid,
        account_sid=s.twilio_account_sid,
        auth_token=s.twilio_auth_token,
    )
    transport = FastAPIWebsocketTransport(
        websocket=websocket,
        params=FastAPIWebsocketParams(
            audio_in_enabled=True,
            audio_out_enabled=True,
            add_wav_header=False,
            serializer=serializer,
            session_timeout=s.max_call_duration_seconds,
        ),
    )

    # Initialize services
    stt = DeepgramSTTServiceWebSocket(
        api_key=s.deepgram_api_key,
        model="nova-3",
        language="en",
    )

    llm = GeminiFlashLiteService(
        api_key=s.google_api_key,
        settings=LLMSettings(
            model=s.gemini_model,
            system_instruction=build_system_prompt(candidate_name, direction),
            temperature=0.7,
        ) if LLMSettings else None,
    )

    tts = SmallestTTSService(
        api_key=s.smallest_api_key,
        voice_id=s.smallest_voice_id,
        language="en",
        speed=1.0,
    )

    # Build pipeline
    pipeline = Pipeline(
        [
            transport.input(),
            stt,
            TranscriptCollector("candidate", TranscriptionFrame),
            TranscriptionToLLMRouter(),
            llm,
            TranscriptCollector("agent", TTSTextFrame),
            tts,
            transport.output(),
        ]
    )

    task = PipelineTask(
        pipeline,
        params=PipelineParams(
            enable_metrics=True,
            send_initial_empty_metrics=False,
        ),
    )
    runner = PipelineRunner()

    @transport.event_handler("on_client_connected")
    async def on_client_connected(transport, client):
        logger.info(f"[pipecat] Twilio client connected for {call_id}")
        first_msg = (
            outbound_opening(candidate_name)
            if direction == "outbound"
            else inbound_opening()
        )
        # Queue the opening message for the LLM to process
        await task.queue_frames(
            [
                LLMMessagesAppendFrame(
                    messages=[
                        {
                            "role": "user",
                            "content": (
                                "Start the phone call now. Say this opening naturally, "
                                f"then wait for the candidate: {first_msg}"
                            ),
                        }
                    ],
                    run_llm=True,
                )
            ]
        )

    @transport.event_handler("on_client_disconnected")
    async def on_client_disconnected(transport, client):
        logger.info(f"[pipecat] Twilio client disconnected for {call_id}")
        await task.queue_frames([EndFrame()])

    @transport.event_handler("on_session_timeout")
    async def on_session_timeout(transport, client):
        logger.warning(f"[pipecat] maximum duration reached for {call_id}")
        await task.queue_frames([EndFrame()])

    logger.info(f"[pipecat] Starting pipeline for call {call_id}")
    await runner.run(task)
