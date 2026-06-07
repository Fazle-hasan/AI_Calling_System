"""Centralised logging using loguru.

Sinks:
  - stderr           : INFO+, human-readable, color
  - logs/app.log     : DEBUG+, all events, daily rotation, kept 14 days, gzipped
  - logs/error.log   : ERROR+, kept 90 days for incident review
  - logs/calls.jsonl : JSON, one line per call event (call_id contextualised),
                       perfect for grep / jq / shipping to Loki/Datadog later

Usage:
    from .logging_config import setup_logging, log_call_event
    setup_logging()
    log_call_event("call placed", call_id="abc", candidate_id="xyz", ...)
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from typing import Any

from loguru import logger


LOG_DIR = Path(__file__).resolve().parent.parent / "logs"


def _json_sink_factory(path: Path):
    """Loguru sink that writes one JSON record per line (for call events)."""

    def _sink(message) -> None:
        record = message.record
        payload = {
            "ts": record["time"].isoformat(),
            "level": record["level"].name,
            "logger": record["name"],
            "msg": record["message"],
            **{k: v for k, v in record["extra"].items() if k != "raw"},
        }
        if record["exception"]:
            payload["exception"] = str(record["exception"])
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(payload, default=str) + "\n")

    return _sink


class _InterceptHandler(logging.Handler):
    """Forward stdlib logging (uvicorn, fastapi, httpx, etc.) into loguru."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            level = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno
        frame, depth = logging.currentframe(), 2
        while frame and frame.f_code.co_filename == logging.__file__:
            frame = frame.f_back
            depth += 1
        logger.opt(depth=depth, exception=record.exc_info).log(
            level, record.getMessage()
        )


def setup_logging(level: str = "INFO") -> None:
    """Configure loguru sinks. Idempotent."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    logger.remove()

    # Console (human-readable)
    logger.add(
        sys.stderr,
        level=level,
        colorize=True,
        backtrace=False,
        diagnose=False,
        enqueue=True,
        format=(
            "<green>{time:YYYY-MM-DD HH:mm:ss}</green> "
            "<level>{level: <8}</level> "
            "<cyan>{name}:{function}:{line}</cyan> "
            "{extra} <level>{message}</level>"
        ),
    )

    # All app events, daily rotation, 14-day retention, gzipped
    logger.add(
        LOG_DIR / "app.log",
        level="DEBUG",
        rotation="00:00",
        retention="14 days",
        compression="zip",
        enqueue=True,
        backtrace=True,
        diagnose=False,
        format=(
            "{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | "
            "{name}:{function}:{line} | {extra} | {message}"
        ),
    )

    # Errors only, kept much longer
    logger.add(
        LOG_DIR / "error.log",
        level="ERROR",
        rotation="10 MB",
        retention="90 days",
        compression="zip",
        enqueue=True,
        backtrace=True,
        diagnose=True,
        format=(
            "{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | "
            "{name}:{function}:{line} | {extra} | {message}\n{exception}"
        ),
    )

    # Structured call events (JSONL)
    logger.add(
        _json_sink_factory(LOG_DIR / "calls.jsonl"),
        level="INFO",
        filter=lambda r: r["extra"].get("event_type") == "call",
        enqueue=True,
    )

    # Forward stdlib loggers into loguru so uvicorn/fastapi/httpx logs land in the same files
    # DEBUG logs from httpcore/hpack include raw request headers and can expose
    # provider credentials. Keep third-party logging at INFO or above.
    logging.basicConfig(handlers=[_InterceptHandler()], level=logging.INFO, force=True)
    for noisy in ("uvicorn", "uvicorn.error", "uvicorn.access", "fastapi", "httpx", "websockets"):
        lg = logging.getLogger(noisy)
        lg.handlers = [_InterceptHandler()]
        lg.propagate = False
    for sensitive in ("httpcore", "hpack"):
        logging.getLogger(sensitive).setLevel(logging.WARNING)

    logger.info(f"Logging initialised. Files: {LOG_DIR}")


def log_call_event(message: str, *, call_id: str | None = None, **fields: Any) -> None:
    """Emit a structured call event into logs/calls.jsonl + console + app.log."""
    logger.bind(event_type="call", call_id=call_id, **fields).info(message)
