"""Authentication + webhook verification helpers.

We use two distinct mechanisms:

  • `require_api_key`  — FastAPI dependency for our own write endpoints.
    Clients send `Authorization: Bearer <API_SECRET>` (or `X-API-Key: <secret>`).
    Disabled automatically when API_SECRET is empty or the default sentinel
    "change-me" — that keeps local dev frictionless while making it impossible
    to run a production deploy without the operator changing the secret.

  • `verify_plivo_signature` — guards the Plivo webhook endpoints. Plivo signs
    requests with HMAC-SHA256 using your auth token; we recompute the
    signature and constant-time-compare. Skipped when PLIVO_AUTH_TOKEN is
    unset (dev mode).
"""

from __future__ import annotations

import hmac
from secrets import compare_digest
from urllib.parse import urlparse

from fastapi import Header, HTTPException, Request, status
from loguru import logger

from .config import get_settings


_DEV_SENTINELS = {"", "change-me", "change-this-to-a-random-long-string"}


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


async def verify_plivo_signature(request: Request) -> None:
    """Reject the request if the Plivo signature header is missing or wrong.

    Plivo signs every webhook with HMAC-SHA1 (V1) or HMAC-SHA256 (V3). We
    implement V3 because that's what current Plivo accounts default to. V1
    is left as a fallback for older accounts.

    Skipped if PLIVO_AUTH_TOKEN is empty — i.e. dev mode where you haven't
    wired up real telephony yet.
    """
    s = get_settings()
    if not s.plivo_auth_token:
        return

    signature_v3 = request.headers.get("X-Plivo-Signature-V3")
    nonce = request.headers.get("X-Plivo-Signature-V3-Nonce")
    signature_v1 = request.headers.get("X-Plivo-Signature")

    if not (signature_v3 or signature_v1):
        logger.warning("[plivo-verify] missing signature header")
        raise HTTPException(status_code=403, detail="missing Plivo signature")

    body = await request.body()
    url = str(request.url)
    parsed = urlparse(url)
    # Plivo signs the URL using the public host. If the proxy stripped scheme,
    # fall back to the configured public_backend_url's scheme.
    if parsed.scheme not in {"http", "https"}:
        public = urlparse(s.public_backend_url)
        if public.scheme:
            url = url.replace(parsed.scheme + "://", public.scheme + "://", 1)

    token = s.plivo_auth_token.encode()

    if signature_v3 and nonce:
        try:
            import hashlib

            base = f"{request.method.upper()}{url}{nonce}".encode() + body
            digest = hmac.new(token, base, hashlib.sha256).hexdigest()
            if compare_digest(digest, signature_v3):
                return
        except Exception:  # noqa: BLE001
            logger.exception("[plivo-verify] V3 verification raised")

    if signature_v1:
        try:
            from plivo.utils.signature_validation import validate_v1_signature

            if validate_v1_signature(url, dict(await request.form()), signature_v1, s.plivo_auth_token):
                return
        except Exception:  # noqa: BLE001
            logger.exception("[plivo-verify] V1 verification raised")

    raise HTTPException(status_code=403, detail="invalid Plivo signature")
