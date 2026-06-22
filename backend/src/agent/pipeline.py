"""Pipecat AI pipeline orchestration for Twilio Media Streams.

Architecture: Twilio → Deepgram STT → Gemini Flash Lite LLM → REST TTS → Twilio

Uses Pipecat 1.3.0 built-in services for STT and LLM.
TTS is a plain FrameProcessor that calls Smallest.ai REST API directly
(the Pipecat built-in WebSocket service is deprecated / returns HTTP 410).
"""

from __future__ import annotations

import asyncio
import io
import wave

import httpx
from fastapi import WebSocket
from loguru import logger

from .. import db
from ..config import get_settings
from ..logging_config import log_call_event
from .tts_smallest import SmallestTTSService
from .prompts import build_system_prompt, inbound_opening, outbound_opening

# Smallest.ai REST TTS endpoint (replaces deprecated WebSocket)
SMALLEST_TTS_URL = "https://api.smallest.ai/waves/v1/tts"


async def run_voice_pipeline(
    websocket: WebSocket,
    call_id: str,
    candidate_name: str,
    stream_sid: str,
    twilio_call_sid: str,
    direction: str = "outbound",
) -> None:
    """Initialize and run the Pipecat voice pipeline for a single call."""
    s = get_settings()

    # Validate required keys
    if not s.google_api_key:
        logger.error("[pipecat] GOOGLE_API_KEY is missing")
        return
    if not s.deepgram_api_key:
        logger.error("[pipecat] DEEPGRAM_API_KEY is missing")
        return
    if not s.smallest_api_key:
        logger.error("[pipecat] SMALLEST_API_KEY is missing")
        return

    try:
        from pipecat.frames.frames import (
            EndFrame,
            Frame,
            LLMContextFrame,
            LLMFullResponseEndFrame,
            LLMFullResponseStartFrame,
            LLMTextFrame,
            TranscriptionFrame,
            TTSAudioRawFrame,
            TTSStartedFrame,
            TTSStoppedFrame,
        )
        from pipecat.pipeline.pipeline import Pipeline
        from pipecat.pipeline.runner import PipelineRunner
        from pipecat.pipeline.task import PipelineParams, PipelineTask
        from pipecat.processors.aggregators.llm_context import LLMContext
        from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
        from pipecat.serializers.twilio import TwilioFrameSerializer
        from pipecat.services.deepgram.stt import DeepgramSTTService
        from pipecat.services.google.llm import GoogleLLMService
        from pipecat.services.groq.llm import GroqLLMService
        from pipecat.transports.websocket.fastapi import (
            FastAPIWebsocketParams,
            FastAPIWebsocketTransport,
        )
    except ImportError:
        logger.exception("[pipecat] live voice dependencies are unavailable")
        return

    # ── Conversation context ────────────────────────────────────────
    system_prompt = build_system_prompt(candidate_name, direction)
    first_msg = (
        outbound_opening(candidate_name)
        if direction == "outbound"
        else inbound_opening()
    )

    context = LLMContext(
        messages=[
            {
                "role": "system",
                "content": system_prompt,
            },
            {
                "role": "assistant",
                "content": first_msg,
            }
        ]
    )

    # ── Custom processors ───────────────────────────────────────────

    class TranscriptionToBridge(FrameProcessor):
        """TranscriptionFrame → LLMContextFrame + save to DB."""

        async def process_frame(self, frame: Frame, direction: FrameDirection) -> None:
            await super().process_frame(frame, direction)
            if isinstance(frame, TranscriptionFrame) and frame.text.strip():
                logger.debug(f"[pipecat] transcript: {frame.text[:80]}")
                try:
                    await asyncio.to_thread(
                        db.append_transcript, call_id, "candidate", frame.text,
                    )
                except Exception:
                    logger.exception("[pipecat] failed to save candidate transcript")
                context.add_message({"role": "user", "content": frame.text})
                await self.push_frame(LLMContextFrame(context=context), direction)
            else:
                await self.push_frame(frame, direction)

    class LLMResponseCollector(FrameProcessor):
        """Collect full LLM response, save to DB + context."""

        def __init__(self) -> None:
            super().__init__()
            self._buffer = ""
            self._collecting = False

        async def process_frame(self, frame: Frame, direction: FrameDirection) -> None:
            await super().process_frame(frame, direction)
            
            end_call = False
            
            if isinstance(frame, LLMFullResponseStartFrame):
                self._buffer = ""
                self._collecting = True
            elif isinstance(frame, LLMTextFrame) and self._collecting:
                self._buffer += frame.text
            elif isinstance(frame, LLMFullResponseEndFrame) and self._collecting:
                self._collecting = False
                if self._buffer.strip():
                    logger.debug(f"[pipecat] agent said: {self._buffer[:80]}…")
                    context.add_message({"role": "assistant", "content": self._buffer})
                    try:
                        await asyncio.to_thread(
                            db.append_transcript, call_id, "agent", self._buffer,
                        )
                    except Exception:
                        logger.exception("[pipecat] failed to save agent transcript")
                    
                    if "goodbye" in self._buffer.lower():
                        end_call = True

            # Always push the current frame downstream FIRST
            await self.push_frame(frame, direction)
            
            # If we decided to end the call on this turn, queue EndFrame() AFTER 
            # the LLMFullResponseEndFrame has gone through.
            if end_call:
                from pipecat.frames.frames import EndFrame
                logger.info("[pipecat] 'goodbye' detected in agent response, ending call.")
                await self.push_frame(EndFrame(), direction)

    # ── Services ────────────────────────────────────────────────────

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

    stt = DeepgramSTTService(
        api_key=s.deepgram_api_key,
        settings=DeepgramSTTService.Settings(
            model="nova-3",
            language="en",
            punctuate=True,
            interim_results=False,
            smart_format=True,
            endpointing=300,
        ),
    )

    if s.llm_provider == "groq":
        # Note: Groq doesn't natively accept a system_instruction kwarg in settings, 
        # but Pipecat handles system prompts via the LLMContext.
        llm = GroqLLMService(
            api_key=s.groq_api_key,
            model=s.groq_model,
        )
    else:
        llm = GoogleLLMService(
            api_key=s.google_api_key,
            settings=GoogleLLMService.Settings(
                model=s.gemini_model,
                system_instruction=system_prompt,
                temperature=0.7,
                max_tokens=1024,
            ),
        )

    tts = SmallestTTSService(
        api_key=s.smallest_api_key,
        voice_id=s.smallest_voice_id,
        model=s.smallest_model,
    )

    # ── Pipeline ────────────────────────────────────────────────────

    pipeline = Pipeline(
        [
            transport.input(),        # Twilio audio in
            stt,                      # Deepgram STT → TranscriptionFrame
            TranscriptionToBridge(),  # TranscriptionFrame → LLMContextFrame
            llm,                      # Gemini: LLMContextFrame → LLMTextFrames
            LLMResponseCollector(),   # save agent text to DB + context
            tts,                      # REST TTS: text → AudioRawFrame chunks
            transport.output(),       # audio out to Twilio
        ]
    )

    task = PipelineTask(
        pipeline,
        params=PipelineParams(
            # Twilio Media Streams send 8-kHz μ-law audio; tell the pipeline so
            # TwilioFrameSerializer.setup() uses 8000 as _sample_rate instead of
            # the 16000 default.  Smallest.ai TTS produces 24-kHz PCM which the
            # serializer resamples back to 8 kHz μ-law for Twilio.
            audio_in_sample_rate=8000,
            audio_out_sample_rate=24000,
            enable_metrics=True,
            send_initial_empty_metrics=False,
        ),
    )
    runner = PipelineRunner()

    # Pipecat 1.3.0 passes the websocket/client object as the second arg,
    # not the transport itself.  Use a neutral name to avoid confusion.
    @transport.event_handler("on_client_connected")
    async def on_client_connected(transport, client):
        logger.info(f"[pipecat] Twilio client connected for {call_id}")
        try:
            await asyncio.to_thread(db.append_transcript, call_id, "agent", first_msg)
        except Exception:
            logger.exception("[pipecat] failed to save first message transcript")
            
        from pipecat.frames.frames import TTSSpeakFrame
        await task.queue_frames([
            TTSSpeakFrame(text=first_msg),
            LLMContextFrame(context=context)
        ])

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
