"""Vapi REST client — outbound call placement + call control.

Vapi owns the entire voice pipeline (STT + LLM + TTS) inside the assistant
configuration created in the Vapi dashboard. We just trigger calls and
receive webhooks.
"""

from __future__ import annotations

from typing import Any

import httpx
from loguru import logger

from ..config import get_settings


def _headers() -> dict[str, str]:
    s = get_settings()
    if not s.vapi_api_key:
        raise RuntimeError("VAPI_API_KEY is not set")
    return {
        "Authorization": f"Bearer {s.vapi_api_key}",
        "Content-Type": "application/json",
    }


def _resolve_assistant_id(voice_provider: str | None) -> str:
    s = get_settings()
    if voice_provider and (override := s.vapi_assistant_overrides.get(voice_provider)):
        return override
    if not s.vapi_assistant_id:
        raise RuntimeError("VAPI_ASSISTANT_ID is not set")
    return s.vapi_assistant_id


def place_call(
    *,
    to_number: str,
    voice_provider: str | None = None,
    variable_values: dict[str, str] | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Initiate an outbound call via Vapi.

    Returns Vapi's call object — the most useful field is `id`, which we store
    as `vapi_call_id` and use to correlate webhooks back to our row.
    """
    s = get_settings()
    if not s.vapi_phone_number_id:
        raise RuntimeError("VAPI_PHONE_NUMBER_ID is not set")

    body: dict[str, Any] = {
        "assistantId": _resolve_assistant_id(voice_provider),
        "phoneNumberId": s.vapi_phone_number_id,
        "customer": {"number": to_number},
    }
    if variable_values:
        body["assistantOverrides"] = {"variableValues": variable_values}
    if metadata:
        body["metadata"] = metadata

    resp = httpx.post(
        f"{s.vapi_api_base.rstrip('/')}/call",
        headers=_headers(),
        json=body,
        timeout=20.0,
    )
    if resp.status_code >= 400:
        logger.error(f"[vapi] place_call failed {resp.status_code}: {resp.text}")
        resp.raise_for_status()
    return resp.json()


def hangup(vapi_call_id: str) -> None:
    """Best-effort hangup. Vapi exposes call control via PATCH /call/:id."""
    s = get_settings()
    try:
        httpx.patch(
            f"{s.vapi_api_base.rstrip('/')}/call/{vapi_call_id}",
            headers=_headers(),
            json={"status": "ended"},
            timeout=10.0,
        )
    except Exception:  # noqa: BLE001
        logger.exception(f"[vapi] hangup failed for {vapi_call_id}")
