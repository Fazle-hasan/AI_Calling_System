"""FastAPI application entry point."""

from __future__ import annotations

import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from slowapi.util import get_remote_address
from starlette.responses import JSONResponse

from .api import calls as calls_api
from .api import candidates as candidates_api
from .api import chat as chat_api
from .api import leads as leads_api
from .api import logs as logs_api
from .api import transcribe as transcribe_api
from .api import tts as tts_api
from .api import twilio_webhooks as twilio_webhooks_api
from .api import twilio_stream as twilio_stream_api
from .config import get_settings, validate_keys
from .logging_config import setup_logging

setup_logging()

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from . import db
from .api.calls import trigger_call, TriggerCallIn
from fastapi import HTTPException

scheduler = AsyncIOScheduler()

def process_call_queue():
    try:
        active_calls = db.get_active_calls_count()
        if active_calls > 0:
            return
            
        candidates = db.list_candidates(status="queued", limit=1)
        if not candidates:
            return
            
        cid = candidates[0]["id"]
        logger.info(f"[queue-worker] triggering call for queued candidate {cid}")
        try:
            trigger_call(TriggerCallIn(candidate_id=cid))
        except HTTPException as e:
            logger.error(f"[queue-worker] HTTP exception triggering call for {cid}: {e.detail}")
            db.update_candidate(cid, {"status": "error"})
    except Exception as e:
        logger.exception("[queue-worker] Unexpected error")

def cleanup_zombies():
    try:
        count = db.clean_zombie_candidates()
        if count > 0:
            logger.info(f"Cleaned up {count} zombie candidates stuck in 'calling' state.")
    except Exception:
        pass

@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    logger.info(f"Starting AI calling agent - public URL: {s.public_backend_url}")
    validate_keys()
    
    scheduler.add_job(process_call_queue, 'interval', seconds=10)
    scheduler.add_job(cleanup_zombies, 'interval', minutes=1)
    scheduler.start()
    logger.info("Started background call queue scheduler")
    
    yield
    
    scheduler.shutdown()
    logger.info("Shutting down")


limiter = Limiter(key_func=get_remote_address, default_limits=["120/minute"])

app = FastAPI(
    title="AI Calling Agent",
    version="1.0.0",
    lifespan=lifespan,
)
app.state.limiter = limiter


async def _rate_limit_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    return JSONResponse(
        status_code=429,
        content={"detail": f"rate limit exceeded: {exc.detail}"},
    )


app.add_exception_handler(RateLimitExceeded, _rate_limit_handler)
app.add_middleware(SlowAPIMiddleware)

settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins if settings.cors_origins else ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Log every HTTP request with duration, status, and a request id."""
    request_id = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
    bound = logger.bind(request_id=request_id, path=request.url.path, method=request.method)
    start = time.perf_counter()
    bound.debug(f"-> {request.method} {request.url.path}")
    try:
        response = await call_next(request)
    except Exception:
        elapsed_ms = (time.perf_counter() - start) * 1000
        bound.exception(f"<- {request.method} {request.url.path} 500 ({elapsed_ms:.1f}ms)")
        raise
    elapsed_ms = (time.perf_counter() - start) * 1000
    response.headers["x-request-id"] = request_id
    level = "warning" if response.status_code >= 400 else "info"
    bound.bind(status=response.status_code).log(
        level.upper(),
        f"<- {request.method} {request.url.path} {response.status_code} ({elapsed_ms:.1f}ms)",
    )
    return response


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/cache/stats")
def cache_stats():
    """Cheap read-only insight into the in-process exact-key caches."""
    from .cache import all_stats

    return {"caches": all_stats()}


app.include_router(candidates_api.router)
app.include_router(calls_api.router)
app.include_router(chat_api.router)
app.include_router(twilio_webhooks_api.router)
app.include_router(twilio_stream_api.router)
app.include_router(leads_api.router)
app.include_router(logs_api.router)
app.include_router(transcribe_api.router)
app.include_router(tts_api.router)
