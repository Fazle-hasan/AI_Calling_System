"""Thin async Supabase client wrapper.

We use the REST-based supabase-py client for simplicity. For hot paths or
complex joins you can switch to asyncpg against DATABASE_URL.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from fastapi import HTTPException
from supabase import Client, create_client

from .cache import call_cache, candidate_cache, candidate_phone_cache
from .config import get_settings


@lru_cache
def supabase() -> Client:
    s = get_settings()
    if not (s.supabase_url and s.supabase_service_role_key):
        raise HTTPException(
            status_code=503,
            detail=(
                "Supabase is not configured. Set SUPABASE_URL and "
                "SUPABASE_SERVICE_ROLE_KEY in .env, then restart the backend."
            ),
        )
    return create_client(s.supabase_url, s.supabase_service_role_key)


# ── Candidate helpers ────────────────────────────────────────────
def _invalidate_candidate(row: dict[str, Any] | None) -> None:
    if not row:
        return
    if cid := row.get("id"):
        candidate_cache.invalidate(cid)
    if phone := row.get("phone"):
        candidate_phone_cache.invalidate(phone)


def upsert_candidates(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not rows:
        return []
    res = (
        supabase()
        .table("candidates")
        .upsert(rows, on_conflict="phone")
        .execute()
    )
    data = res.data or []
    for r in data:
        _invalidate_candidate(r)
    return data


def get_candidate(candidate_id: str) -> dict[str, Any] | None:
    hit = candidate_cache.get(candidate_id)
    if hit is not None:
        return hit
    res = (
        supabase()
        .table("candidates")
        .select("*")
        .eq("id", candidate_id)
        .limit(1)
        .execute()
    )
    row = (res.data or [None])[0]
    if row:
        candidate_cache.set(candidate_id, row)
        if phone := row.get("phone"):
            candidate_phone_cache.set(phone, row)
    return row


def get_candidate_by_phone(phone: str) -> dict[str, Any] | None:
    hit = candidate_phone_cache.get(phone)
    if hit is not None:
        return hit
    res = (
        supabase()
        .table("candidates")
        .select("*")
        .eq("phone", phone)
        .limit(1)
        .execute()
    )
    row = (res.data or [None])[0]
    if row:
        candidate_phone_cache.set(phone, row)
        if cid := row.get("id"):
            candidate_cache.set(cid, row)
    return row
def get_candidates_by_phones(phones: list[str]) -> list[dict[str, Any]]:
    if not phones:
        return []
    # Chunking to avoid URL too long error if thousands of phones are uploaded
    all_rows = []
    chunk_size = 200
    for i in range(0, len(phones), chunk_size):
        chunk = phones[i:i + chunk_size]
        res = supabase().table("candidates").select("*").in_("phone", chunk).execute()
        all_rows.extend(res.data or [])
    return all_rows

def get_active_calls_count() -> int:
    from datetime import datetime, timedelta
    cutoff = datetime.utcnow() - timedelta(minutes=15)
    res = (
        supabase()
        .table("calls")
        .select("id")
        .in_("status", ["initiated", "ringing", "in_progress"])
        .gte("created_at", cutoff.isoformat())
        .execute()
    )
    return len(res.data or [])


def list_candidates(
    status: str | None = None,
    limit: int = 100,
    offset: int = 0,
    search: str | None = None,
) -> list[dict[str, Any]]:
    q = supabase().table("candidates").select("*")
    if status:
        q = q.eq("status", status)
    if search:
        q = q.or_(f"name.ilike.%{search}%,phone.ilike.%{search}%,email.ilike.%{search}%")
    res = q.order("created_at", desc=True).range(offset, offset + limit - 1).execute()
    return res.data or []


def update_candidate(candidate_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
    res = (
        supabase()
        .table("candidates")
        .update(patch)
        .eq("id", candidate_id)
        .execute()
    )
    row = (res.data or [None])[0]
    candidate_cache.invalidate(candidate_id)
    if row and (phone := row.get("phone")):
        candidate_phone_cache.invalidate(phone)
    return row

def clean_zombie_candidates() -> int:
    """Find candidates stuck in 'calling' for >2 minutes and reset them."""
    from datetime import datetime, timedelta
    # Twilio's default ringing timeout is 60s, so any call stuck in 'calling' 
    # for more than 2 minutes is definitively a dropped webhook/zombie.
    cutoff = datetime.utcnow() - timedelta(minutes=2)
    # Supabase REST API doesn't support complex updates easily via Python client.
    # We will just fetch stuck ones and update them individually.
    res = (
        supabase()
        .table("candidates")
        .select("id")
        .eq("status", "calling")
        .lte("last_called_at", cutoff.isoformat())
        .execute()
    )
    stuck = res.data or []
    count = 0
    for c in stuck:
        update_candidate(c["id"], {"status": "error"}) # Mark as error since call died
        count += 1
        
    # Also clean up zombie calls stuck in initiated/ringing for >2 minutes
    res_calls = (
        supabase()
        .table("calls")
        .select("id")
        .in_("status", ["initiated", "ringing"])
        .lte("created_at", cutoff.isoformat())
        .execute()
    )
    for c in (res_calls.data or []):
        update_call(c["id"], {"status": "failed"})
        
    return count

# ── Call helpers ─────────────────────────────────────────────────
def create_call(row: dict[str, Any]) -> dict[str, Any]:
    res = supabase().table("calls").insert(row).execute()
    created = res.data[0]
    if cid := created.get("id"):
        call_cache.set(cid, created)
    return created


def update_call(call_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
    res = supabase().table("calls").update(patch).eq("id", call_id).execute()
    row = (res.data or [None])[0]
    call_cache.invalidate(call_id)
    return row


def get_call(call_id: str) -> dict[str, Any] | None:
    hit = call_cache.get(call_id)
    if hit is not None:
        return hit
    res = supabase().table("calls").select("*").eq("id", call_id).limit(1).execute()
    row = (res.data or [None])[0]
    if row:
        call_cache.set(call_id, row)
    return row


def get_call_by_provider_id(provider_call_id: str) -> dict[str, Any] | None:
    """Look up a call row by the telephony provider's call SID (stored in vapi_call_id column)."""
    res = (
        supabase()
        .table("calls")
        .select("*")
        .eq("vapi_call_id", provider_call_id)
        .limit(1)
        .execute()
    )
    row = (res.data or [None])[0]
    if row and (cid := row.get("id")):
        call_cache.set(cid, row)
    return row


def list_calls(
    candidate_id: str | None = None,
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[dict[str, Any]]:
    q = supabase().table("calls").select("*, candidates(name,phone)")
    if candidate_id:
        q = q.eq("candidate_id", candidate_id)
    if status:
        q = q.eq("status", status)
    res = q.order("created_at", desc=True).range(offset, offset + limit - 1).execute()
    return res.data or []


# ── Transcript helpers ───────────────────────────────────────────
def append_transcript(call_id: str, role: str, content: str) -> None:
    if not content or not content.strip():
        return
    supabase().table("transcripts").insert(
        {"call_id": call_id, "role": role, "content": content.strip()}
    ).execute()


def list_transcript(call_id: str) -> list[dict[str, Any]]:
    res = (
        supabase()
        .table("transcripts")
        .select("*")
        .eq("call_id", call_id)
        .order("timestamp", desc=False)
        .execute()
    )
    return res.data or []


# ── Lead qualification helpers ───────────────────────────────────
def save_lead_qualification(row: dict[str, Any]) -> dict[str, Any]:
    res = (
        supabase()
        .table("lead_qualifications")
        .upsert(row, on_conflict="call_id")
        .execute()
    )
    return res.data[0]


def get_lead_for_call(call_id: str) -> dict[str, Any] | None:
    res = (
        supabase()
        .table("lead_qualifications")
        .select("*")
        .eq("call_id", call_id)
        .limit(1)
        .execute()
    )
    return (res.data or [None])[0]


def list_leads(
    interest_level: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[dict[str, Any]]:
    q = supabase().table("lead_qualifications").select(
        "*, candidates(name,phone,email), calls(created_at,duration_seconds,voice_provider)"
    )
    if interest_level:
        q = q.eq("interest_level", interest_level)
    res = q.order("created_at", desc=True).range(offset, offset + limit - 1).execute()
    return res.data or []


# ── Analytics ────────────────────────────────────────────────────
def daily_stats() -> list[dict[str, Any]]:
    res = supabase().table("v_daily_call_stats").select("*").limit(30).execute()
    return res.data or []
