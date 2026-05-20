"""Build and run a Pipecat pipeline for one live Plivo call.

Imports are deferred so the server can boot even if the (rapidly-evolving)
pipecat-ai package isn't installed or has API drift. The pipeline is only
exercised when an actual Plivo media-stream WebSocket connects.

Call flow:
    Plivo WS -> PlivoTransport.input -> VAD -> Deepgram STT ->
        Gemini LLM (with tools) -> TTS (Smallest.ai | Deepgram Aura) ->
        PlivoTransport.output -> Plivo WS
"""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import WebSocket
from loguru import logger


async def run_call_pipeline(
    websocket: WebSocket,
    *,
    call_id: str,
    candidate: dict[str, Any] | None,
    direction: str,
    voice_provider: str,
) -> None:
    """Run the live voice pipeline for a single call.

    Imports pipecat lazily; if the install/version isn't compatible we log a
    detailed error and close the socket cleanly instead of crashing the app.
    """
    try:
        from pipecat.frames.frames import (  # type: ignore
            EndFrame,
            LLMMessagesFrame,
            TextFrame,
            TranscriptionFrame,
        )
        from pipecat.pipeline.pipeline import Pipeline  # type: ignore
        from pipecat.pipeline.runner import PipelineRunner  # type: ignore
        from pipecat.pipeline.task import PipelineParams, PipelineTask  # type: ignore
        from pipecat.processors.aggregators.openai_llm_context import (  # type: ignore
            OpenAILLMContext,
        )
        from pipecat.processors.frame_processor import (  # type: ignore
            FrameDirection,
            FrameProcessor,
        )
        from pipecat.services.deepgram.stt import DeepgramSTTService  # type: ignore
        from pipecat.services.deepgram.tts import DeepgramTTSService  # type: ignore
        from pipecat.services.google.llm import GoogleLLMService  # type: ignore
        from pipecat.transcriptions.language import Language  # type: ignore
    except Exception as exc:  # noqa: BLE001
        logger.exception(
            "Pipecat is not installed or has incompatible version. "
            "Voice pipeline is unavailable. Pin a working version in requirements.txt."
        )
        try:
            await websocket.close(code=1011)
        except Exception:
            pass
        return

    from .. import db
    from ..config import get_settings
    from .plivo_transport import PlivoTransport
    from .prompts import build_system_prompt, inbound_opening, outbound_opening
    from .tts_smallest import SmallestTTSService

    s = get_settings()
    name = (candidate or {}).get("name")
    prior_notes = (candidate or {}).get("notes")
    system_prompt = build_system_prompt(name, direction=direction, prior_notes=prior_notes)
    opening = (
        outbound_opening(name) if direction == "outbound" else inbound_opening()
    )

    class TranscriptPersister(FrameProcessor):
        """Save user (candidate) and assistant (agent) turns to Supabase."""

        def __init__(self, _call_id: str) -> None:
            super().__init__()
            self._call_id = _call_id
            self._agent_buf: list[str] = []

        async def process_frame(self, frame, dir_: FrameDirection) -> None:
            await super().process_frame(frame, dir_)
            if isinstance(frame, TranscriptionFrame) and frame.text:
                await asyncio.to_thread(
                    db.append_transcript, self._call_id, "candidate", frame.text
                )
            elif (
                isinstance(frame, TextFrame)
                and frame.text
                and dir_ == FrameDirection.DOWNSTREAM
            ):
                self._agent_buf.append(frame.text)
            elif isinstance(frame, EndFrame):
                if self._agent_buf:
                    await asyncio.to_thread(
                        db.append_transcript,
                        self._call_id,
                        "agent",
                        " ".join(self._agent_buf),
                    )
                    self._agent_buf.clear()
            await self.push_frame(frame, dir_)

    def _build_tts(provider: str, *, sample_rate: int):
        if provider == "smallest" and s.smallest_api_key:
            return SmallestTTSService(
                api_key=s.smallest_api_key,
                voice_id=s.smallest_voice_id,
                sample_rate=sample_rate,
            )
        if provider == "smallest":
            logger.warning("SMALLEST_API_KEY missing - falling back to Deepgram Aura")
        return DeepgramTTSService(
            api_key=s.deepgram_api_key,
            voice="aura-2-amalthea-en",
            sample_rate=sample_rate,
        )

    transport = PlivoTransport(websocket, vad=True)

    if s.deepgram_api_key:
        logger.info(f"[call {call_id}] STT: Deepgram Nova-3")
        stt = DeepgramSTTService(
            api_key=s.deepgram_api_key,
            language=Language.EN_IN,
            model="nova-3",
            sample_rate=8000,
            interim_results=True,
            smart_format=True,
            endpointing=300,
        )
    else:
        # Single-provider fallback: try pipecat's Gemini multimodal live STT.
        # If unavailable in this pipecat version, the pipeline aborts with a
        # clear error; user should set DEEPGRAM_API_KEY for guaranteed support.
        try:
            from pipecat.services.gemini_multimodal_live.stt import (  # type: ignore
                GeminiMultimodalLiveSTTService,
            )

            logger.info(f"[call {call_id}] STT: Gemini Live (fallback)")
            stt = GeminiMultimodalLiveSTTService(
                api_key=s.google_api_key,
                model=s.gemini_model,
            )
        except Exception:
            logger.error(
                "Neither Deepgram nor pipecat-Gemini Live STT is available. "
                "Set DEEPGRAM_API_KEY in .env."
            )
            try:
                await websocket.close(code=1011)
            except Exception:
                pass
            return

    llm = GoogleLLMService(
        api_key=s.google_api_key,
        model=s.gemini_model,
        params=GoogleLLMService.InputParams(
            temperature=0.7,
            max_tokens=256,
        ),
    )

    tts = _build_tts(voice_provider, sample_rate=16000)

    context = OpenAILLMContext(
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "assistant", "content": opening},
        ]
    )
    context_aggregator = llm.create_context_aggregator(context)
    persister = TranscriptPersister(call_id)

    pipeline = Pipeline(
        [
            transport.input(),
            stt,
            context_aggregator.user(),
            llm,
            tts,
            persister,
            transport.output(),
            context_aggregator.assistant(),
        ]
    )

    task = PipelineTask(
        pipeline,
        params=PipelineParams(
            allow_interruptions=True,
            enable_metrics=True,
            audio_in_sample_rate=8000,
            audio_out_sample_rate=16000,
        ),
    )

    async def _kickoff(_event):
        await task.queue_frames([LLMMessagesFrame(context.messages)])

    transport._input.set_stream_started_callback(_kickoff)

    async def _duration_guard():
        try:
            await asyncio.sleep(s.max_call_duration_seconds)
            logger.info(f"[call {call_id}] max duration reached - ending")
            await task.cancel()
        except asyncio.CancelledError:
            pass

    guard = asyncio.create_task(_duration_guard())

    try:
        runner = PipelineRunner()
        await runner.run(task)
    finally:
        guard.cancel()
        logger.info(f"[call {call_id}] pipeline ended")
