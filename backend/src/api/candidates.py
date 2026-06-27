"""Candidate CRUD + CSV upload."""

from __future__ import annotations

import io
from typing import Any

import pandas as pd
import phonenumbers
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from loguru import logger
from pydantic import BaseModel, Field

from .. import db
from ..security import require_api_key

router = APIRouter(prefix="/candidates", tags=["candidates"])


REQUIRED_COLS = {"name", "phone"}
OPTIONAL_COLS = {"email", "experience_years", "current_role", "notes", "source"}


def _normalize_phone(raw: str, default_region: str = "IN") -> str | None:
    try:
        num = phonenumbers.parse(str(raw).strip(), default_region)
        if not phonenumbers.is_valid_number(num):
            return None
        return phonenumbers.format_number(num, phonenumbers.PhoneNumberFormat.E164)
    except Exception:
        return None


class CandidateIn(BaseModel):
    name: str
    phone: str
    email: str | None = None
    experience_years: float | None = None
    current_role: str | None = None
    notes: str | None = None
    source: str | None = None


class CandidatePatch(BaseModel):
    name: str | None = None
    email: str | None = None
    experience_years: float | None = None
    current_role: str | None = None
    notes: str | None = None
    tags: list[str] | None = None
    status: str | None = Field(
        None,
        pattern="^(new|queued|calling|called|do_not_call|invalid|error|no_answer)$",
    )


@router.get("")
def list_candidates(
    status: str | None = None,
    search: str | None = None,
    limit: int = Query(100, le=500),
    offset: int = 0,
):
    return {"items": db.list_candidates(status=status, search=search, limit=limit, offset=offset)}


@router.get("/{candidate_id}")
def get_candidate(candidate_id: str):
    c = db.get_candidate(candidate_id)
    if not c:
        raise HTTPException(404, "candidate not found")
    calls = db.list_calls(candidate_id=candidate_id, limit=20)
    return {"candidate": c, "calls": calls}


@router.post("", dependencies=[Depends(require_api_key)])
def create_candidate(payload: CandidateIn):
    phone = _normalize_phone(payload.phone)
    if not phone:
        raise HTTPException(422, "invalid phone number")
    row = payload.model_dump()
    row["phone"] = phone
    rows = db.upsert_candidates([row])
    return rows[0] if rows else None


@router.patch("/{candidate_id}", dependencies=[Depends(require_api_key)])
def patch_candidate(candidate_id: str, payload: CandidatePatch):
    patch = {k: v for k, v in payload.model_dump().items() if v is not None}
    updated = db.update_candidate(candidate_id, patch)
    if not updated:
        raise HTTPException(404, "candidate not found")
    return updated


@router.post("/upload", dependencies=[Depends(require_api_key)])
async def upload_csv(file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith((".csv", ".xlsx", ".xls")):
        raise HTTPException(400, "expected .csv or .xlsx")
    content = await file.read()
    try:
        if file.filename.lower().endswith(".csv"):
            df = pd.read_csv(io.BytesIO(content), dtype=str)
        else:
            df = pd.read_excel(io.BytesIO(content), dtype=str)
    except Exception as exc:
        raise HTTPException(400, f"cannot parse file: {exc}")

    df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]
    missing = REQUIRED_COLS - set(df.columns)
    if missing:
        raise HTTPException(422, f"missing required columns: {', '.join(sorted(missing))}")

    rows: list[dict[str, Any]] = []
    invalid: list[dict[str, Any]] = []

    for _, raw in df.iterrows():
        name_val = raw.get("name")
        name = "" if pd.isna(name_val) else str(name_val).strip()
        phone_val = raw.get("phone")
        phone = _normalize_phone("" if pd.isna(phone_val) else str(phone_val))
        if not name or name.lower() == "nan" or not phone:
            row_dict = {k: (None if pd.isna(v) else v) for k, v in raw.to_dict().items()}
            invalid.append({"row": row_dict, "reason": "missing name or invalid phone"})
            continue
        row: dict[str, Any] = {"name": name, "phone": phone, "status": "new"}
        for col in OPTIONAL_COLS:
            val = raw.get(col)
            if pd.isna(val) or val is None:
                continue
            v = str(val).strip() if not isinstance(val, (int, float)) else val
            if v == "" or v == "nan":
                continue
            if col == "experience_years":
                try:
                    row[col] = float(v)
                except Exception:
                    continue
            else:
                row[col] = v
        rows.append(row)

    if not rows:
        raise HTTPException(422, "no valid rows found")

    # Calculate duplicates vs new BEFORE upsert
    uploaded_phones = list({r["phone"] for r in rows})
    existing_phones = {r["phone"] for r in db.get_candidates_by_phones(uploaded_phones)}
    
    inserted_rows = db.upsert_candidates(rows)
    
    new_count = 0
    duplicate_count = 0
    upserted_ids = []
    
    for row in inserted_rows:
        if row["phone"] in existing_phones:
            duplicate_count += 1
        else:
            new_count += 1
        upserted_ids.append(row["id"])
    
    logger.info(f"[csv upload] new: {new_count}, duplicates: {duplicate_count}, rejected: {len(invalid)}")
    return {
        "inserted": new_count,
        "duplicates": duplicate_count,
        "rejected": len(invalid),
        "invalid_rows": invalid[:50],
        "upserted_ids": upserted_ids,
    }
