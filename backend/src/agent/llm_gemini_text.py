"""Gemini 2.5 Flash Lite text-based LLM service for Pipecat."""

from __future__ import annotations

import asyncio
from typing import AsyncGenerator

from loguru import logger
from pipecat.frames.frames import (
    ErrorFrame,
    Frame,
    TTSTextFrame,
)
from pipecat.services.llm_service import LLMService, LLMSettings


class GeminiFlashLiteService(LLMService):
    """Gemini 2.5 Flash Lite text-based LLM for recruiter responses.

    Consumes LLMMessagesAppendFrame and yields TTSTextFrame containing
    the LLM's response, ready for synthesis by TTS service.
    """

    def __init__(
        self,
        *,
        api_key: str,
        settings: LLMSettings | None = None,
        **kwargs,
    ) -> None:
        super().__init__(settings=settings or LLMSettings(), **kwargs)
        self._api_key = api_key
        self._messages = []

    async def run_llm(self, messages: list[dict] | None = None) -> AsyncGenerator[Frame, None]:
        """Process messages through Gemini Flash Lite, yield response as TTSTextFrame."""
        if not self._api_key:
            yield ErrorFrame("Gemini API key not configured")
            return

        msg_list = messages if messages else self._messages
        if not msg_list:
            logger.warning("[llm-gemini] no messages to process")
            return

        try:
            import google.genai as genai
        except ImportError:
            logger.exception("[llm-gemini] google-genai SDK not installed")
            yield ErrorFrame("Gemini SDK not available")
            return

        try:
            from google.genai.types import GenerateContentConfig

            client = genai.Client(api_key=self._api_key)

            # Build message history, filter for valid roles
            formatted_msgs = [m for m in msg_list if isinstance(m, dict) and m.get("role") in ["user", "model"]]

            if not formatted_msgs:
                logger.warning("[llm-gemini] no valid messages to send")
                return

            # Extract last user message
            last_user = next(
                (m.get("content", "") for m in reversed(formatted_msgs) if m.get("role") == "user"),
                None,
            )

            if not last_user:
                logger.warning("[llm-gemini] no user message found")
                return

            logger.debug(f"[llm-gemini] querying {self.settings.model} ({len(formatted_msgs)} messages)")

            chat = client.chats.create(
                model=self.settings.model,
                config=GenerateContentConfig(
                    systemInstruction=self.settings.system_instruction,
                    temperature=self.settings.temperature,
                ),
            )

            # Stream response via send_message_stream (synchronous iterator)
            # Bridge sync iterator → async via a queue
            _SENTINEL = object()
            chunk_queue: asyncio.Queue = asyncio.Queue()

            running_loop = asyncio.get_running_loop()

            def _stream_worker():
                try:
                    for chunk in chat.send_message_stream(last_user):
                        if chunk and chunk.text:
                            asyncio.run_coroutine_threadsafe(
                                chunk_queue.put(chunk.text), running_loop
                            )
                except Exception as e:
                    logger.exception(f"[llm-gemini] stream worker error: {e}")
                finally:
                    asyncio.run_coroutine_threadsafe(
                        chunk_queue.put(_SENTINEL), running_loop
                    )

            running_loop.run_in_executor(None, _stream_worker)

            accumulated = ""
            buffer = ""

            try:
                while True:
                    item = await chunk_queue.get()
                    if item is _SENTINEL:
                        break

                    text = item
                    accumulated += text
                    buffer += text

                    # Yield on sentence boundaries
                    while buffer:
                        found = False
                        for punct in [".", "!", "?", "\n"]:
                            idx = buffer.find(punct)
                            if idx != -1:
                                sentence = buffer[: idx + 1].strip()
                                if sentence:
                                    logger.debug(f"[llm-gemini] → {sentence[:50]}…")
                                    yield TTSTextFrame(text=sentence)
                                buffer = buffer[idx + 1 :].strip()
                                found = True
                                break
                        if not found:
                            break

                # Flush remaining
                if buffer.strip():
                    logger.debug(f"[llm-gemini] → (final) {buffer[:50]}…")
                    yield TTSTextFrame(text=buffer.strip())

                logger.info(f"[llm-gemini] completed ({len(accumulated)} chars)")
                self._messages = formatted_msgs + [
                    {"role": "user", "content": last_user},
                    {"role": "model", "content": accumulated},
                ]

            except Exception:
                logger.exception("[llm-gemini] streaming error")
                yield ErrorFrame("Gemini streaming failed")

        except Exception as exc:
            logger.exception(f"[llm-gemini] error: {exc}")
            yield ErrorFrame(f"Gemini error: {exc}")

    async def cleanup(self) -> None:
        """Clean up resources."""
        self._messages = []
        await super().cleanup()
