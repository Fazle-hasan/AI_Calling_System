"""Plivo REST client + XML helpers."""

from __future__ import annotations

from functools import lru_cache

import plivo
from plivo.xml import ResponseElement, StreamElement

from ..config import get_settings


@lru_cache
def client() -> plivo.RestClient:
    s = get_settings()
    return plivo.RestClient(s.plivo_auth_id, s.plivo_auth_token)


def build_stream_xml(
    *,
    ws_url: str,
    extra_params: dict[str, str] | None = None,
) -> str:
    """Build Plivo XML that instructs the call leg to open an AudioStream."""
    params = extra_params or {}
    query = "&".join(f"{k}={v}" for k, v in params.items())
    full_url = f"{ws_url}?{query}" if query else ws_url

    resp = ResponseElement()
    resp.add(
        StreamElement(
            content=full_url,
            bidirectional=True,
            audioTrack="inbound",
            contentType="audio/x-mulaw;rate=8000",
            keepCallAlive=True,
            streamTimeout=600,
        )
    )
    return resp.to_string()


def place_call(
    *,
    to_number: str,
    from_number: str,
    answer_url: str,
    hangup_url: str,
) -> dict:
    """Initiate an outbound call. Returns Plivo's response dict."""
    resp = client().calls.create(
        from_=from_number,
        to_=to_number,
        answer_url=answer_url,
        answer_method="POST",
        hangup_url=hangup_url,
        hangup_method="POST",
        machine_detection="hangup",
        machine_detection_time=4000,
    )
    return {
        "request_uuid": getattr(resp, "request_uuid", None),
        "message": getattr(resp, "message", None),
        "api_id": getattr(resp, "api_id", None),
    }


def hangup(call_uuid: str) -> None:
    try:
        client().calls.delete(call_uuid=call_uuid)
    except Exception:  # noqa: BLE001
        pass
