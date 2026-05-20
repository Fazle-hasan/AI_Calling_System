"""Read recent logs over HTTP (handy for debugging without shell access)."""

from __future__ import annotations

import json
from collections import deque
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query

from ..logging_config import LOG_DIR

router = APIRouter(prefix="/logs", tags=["logs"])


_FILES = {
    "app": LOG_DIR / "app.log",
    "error": LOG_DIR / "error.log",
    "calls": LOG_DIR / "calls.jsonl",
}


def _tail(path: Path, n: int) -> list[str]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", errors="replace") as f:
        return list(deque(f, maxlen=n))


@router.get("")
def list_log_files():
    return {
        "files": [
            {
                "name": name,
                "path": str(p),
                "exists": p.exists(),
                "size_bytes": p.stat().st_size if p.exists() else 0,
            }
            for name, p in _FILES.items()
        ],
    }


@router.get("/{name}")
def tail_log(
    name: str,
    lines: int = Query(200, ge=1, le=5000),
    grep: str | None = None,
):
    if name not in _FILES:
        raise HTTPException(404, f"unknown log: {name}. options: {list(_FILES)}")
    path = _FILES[name]
    rows = _tail(path, max(lines * 4 if grep else lines, lines))

    if grep:
        rows = [r for r in rows if grep.lower() in r.lower()][-lines:]
    else:
        rows = rows[-lines:]

    if name == "calls":
        parsed: list[dict] = []
        for r in rows:
            r = r.strip()
            if not r:
                continue
            try:
                parsed.append(json.loads(r))
            except Exception:
                parsed.append({"raw": r})
        return {"name": name, "count": len(parsed), "items": parsed}

    return {"name": name, "count": len(rows), "lines": [r.rstrip("\n") for r in rows]}


@router.get("/by-call/{call_id}")
def logs_by_call(call_id: str, lines: int = Query(500, ge=1, le=5000)):
    """All structured call events + matching app.log lines for one call_id."""
    out: list[dict] = []

    if _FILES["calls"].exists():
        for raw in _tail(_FILES["calls"], 5000):
            raw = raw.strip()
            if not raw or call_id not in raw:
                continue
            try:
                evt = json.loads(raw)
                if evt.get("call_id") == call_id:
                    out.append({"source": "calls", **evt})
            except Exception:
                continue

    matches: list[str] = []
    if _FILES["app"].exists():
        for raw in _tail(_FILES["app"], 5000):
            if call_id in raw:
                matches.append(raw.rstrip("\n"))

    return {
        "call_id": call_id,
        "structured_events": out[-lines:],
        "app_log_lines": matches[-lines:],
    }
