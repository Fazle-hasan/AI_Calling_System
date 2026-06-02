"""Authentication + webhook verification helpers.

Two distinct mechanisms:

  • `require_api_key`  — FastAPI dependency for our own write endpoints.
    Clients send `Authorization: Bearer <API_SECRET>` (or `X-API-Key: <secret>`).
    Disabled automatically when API_SECRET is empty or the default sentinel
    "change-me" — that keeps local dev frictionless while making it impossible
    to run a production deploy without the operator changing the secret.

  • `verify_vapi_webhook` — guards the Vapi webhook endpoint. Vapi has no
    built-in HMAC signature scheme; the recommended pattern is to configure a
    custom header on the assistant's `server.headers` config (e.g.
    `X-Webhook-Secret: <random-long-string>`) and verify it server-side via
    constant-time compare. Skipped when VAPI_WEBHOOK_SECRET is unset (dev mode).
"""

from __future__ import annotations

from secrets import compare_digest

from fastapi import Header, HTTPException, status
from loguru import logger

from .config import get_settings


_DEV_SENTINELS = {"", "change-me", "change-this-in-prod", "change-this-to-a-random-long-string"}


def _api_auth_enabled() -> bool:
    return get_settings().api_secret not in _DEV_SENTINELS


def _extract_token(authorization: str | None, x_api_key: str | None) -> str | None:
    if x_api_key:
        return x_api_key.strip()
    if not authorization:
        return None
    if authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return authorization.strip()


async def require_api_key(
    authorization: str | None = Header(default=None),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> None:
    """Reject the request if the caller did not present the configured API key.

    Auth is skipped when API_SECRET is the unset / default value — convenient
    for local dev. Production deploys MUST override API_SECRET.
    """
    if not _api_auth_enabled():
        return
    token = _extract_token(authorization, x_api_key)
    secret = get_settings().api_secret
    if not token or not compare_digest(token, secret):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid or missing API key",
            headers={"WWW-Authenticate": "Bearer"},
        )


async def verify_vapi_webhook(
    x_webhook_secret: str | None = Header(default=None, alias="X-Webhook-Secret"),
) -> None:
    """Reject Vapi webhook requests that don't carry the configured shared secret.

    Configure on the Vapi side under Assistant → Advanced → Server URL → Headers:
        X-Webhook-Secret: <same value as VAPI_WEBHOOK_SECRET>

    Skipped when VAPI_WEBHOOK_SECRET is empty (dev mode).
    """
    expected = get_settings().vapi_webhook_secret
    if not expected:
        return
    if not x_webhook_secret or not compare_digest(x_webhook_secret, expected):
        logger.warning("[vapi-verify] missing or invalid X-Webhook-Secret header")
        raise HTTPException(status_code=403, detail="invalid Vapi webhook signature")
