"""FastAPI application entry point."""

from __future__ import annotations

import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from slowapi.util import get_remote_address
from starlette.responses import JSONResponse

from . import db
from .api import calls as calls_api
from .api import candidates as candidates_api
from .api import leads as leads_api
from .api import logs as logs_api
from .api import transcribe as transcribe_api
from .config import get_settings, validate_keys
from .logging_config import setup_logging


setup_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    logger.info(f"Starting AI calling agent - public URL: {s.public_backend_url}")
    validate_keys()
    yield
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
app.include_router(leads_api.router)
app.include_router(logs_api.router)
app.include_router(transcribe_api.router)


@app.websocket("/ws/plivo/{call_id}")
async def plivo_ws(websocket: WebSocket, call_id: str):
    await websocket.accept()
    bound = logger.bind(call_id=call_id, channel="plivo-ws")
    bound.info("Plivo websocket connected")

    call = db.get_call(call_id)
    if not call:
        bound.warning("Unknown call id - rejecting")
        await websocket.close(code=4004)
        return

    candidate = (
        db.get_candidate(call["candidate_id"])
        if call.get("candidate_id")
        else None
    )

    try:
        from .agent.pipeline import run_call_pipeline

        await run_call_pipeline(
            websocket,
            call_id=call_id,
            candidate=candidate,
            direction=call.get("direction", "outbound"),
            voice_provider=call.get("voice_provider", "smallest"),
        )
    except WebSocketDisconnect:
        bound.info("Candidate disconnected")
    except Exception:
        bound.exception("Pipeline error")
    finally:
        try:
            await websocket.close()
        except Exception:
            pass
