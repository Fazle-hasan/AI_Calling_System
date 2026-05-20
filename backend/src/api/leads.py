"""Leads + dashboard analytics."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from loguru import logger

from .. import db
from ..cache import analytics_cache
from ..config import get_settings

router = APIRouter(tags=["leads"])


def _supabase_ready() -> bool:
    s = get_settings()
    return bool(s.supabase_url and s.supabase_service_role_key)


@router.get("/leads")
def list_leads(
    interest_level: str | None = None,
    limit: int = Query(100, le=500),
    offset: int = 0,
):
    if not _supabase_ready():
        return {"items": [], "supabase_configured": False}
    try:
        return {"items": db.list_leads(interest_level=interest_level, limit=limit, offset=offset)}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("list_leads failed")
        raise HTTPException(503, f"Database error: {exc}")


@router.get("/analytics/daily")
def daily():
    if not _supabase_ready():
        return {"items": [], "supabase_configured": False}
    cached = analytics_cache.get("daily")
    if cached is not None:
        return cached
    try:
        result = {"items": db.daily_stats()}
        analytics_cache.set("daily", result)
        return result
    except Exception as exc:
        logger.exception("daily stats failed")
        return {"items": [], "error": str(exc)}


@router.get("/analytics/summary")
def summary():
    """High-level KPIs for the dashboard header."""
    empty = {
        "candidates_total": 0,
        "candidates_new": 0,
        "candidates_called": 0,
        "calls_total": 0,
        "calls_completed": 0,
        "leads_total": 0,
        "leads_high": 0,
        "leads_medium": 0,
    }
    if not _supabase_ready():
        return {**empty, "supabase_configured": False}

    cached = analytics_cache.get("summary")
    if cached is not None:
        return cached

    try:
        sb = db.supabase()

        def _count(table: str, filters: dict[str, str] | None = None) -> int:
            q = sb.table(table).select("id", count="exact")
            for k, v in (filters or {}).items():
                q = q.eq(k, v)
            res = q.limit(1).execute()
            return getattr(res, "count", 0) or 0

        result = {
            "candidates_total": _count("candidates"),
            "candidates_new": _count("candidates", {"status": "new"}),
            "candidates_called": _count("candidates", {"status": "called"}),
            "calls_total": _count("calls"),
            "calls_completed": _count("calls", {"status": "completed"}),
            "leads_total": _count("lead_qualifications", {"is_lead": "true"}),
            "leads_high": _count("lead_qualifications", {"interest_level": "high"}),
            "leads_medium": _count("lead_qualifications", {"interest_level": "medium"}),
            "supabase_configured": True,
        }
        analytics_cache.set("summary", result)
        return result
    except Exception as exc:
        logger.exception("summary failed")
        return {**empty, "error": str(exc)}
