"""RFC 7519 HS256 JWT Bearer authentication & sliding-window API rate limiter."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import threading
import time
import uuid
from collections import deque
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from api.config import Settings, get_settings
from db.seeds import DEMO_SYSTEM_USER_ID


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    padded = segment + ("=" * (-len(segment) % 4))
    return base64.urlsafe_b64decode(padded.encode("ascii"))


def issue_hs256_jwt(
    *,
    user_id: uuid.UUID,
    secret_key: str,
    ttl_seconds: int = 3600,
    now_epoch: int | None = None,
) -> str:
    """Mint a signed HS256 JWT carrying `sub` (tenant UUID), `iat`, and `exp`."""
    if not secret_key.strip():
        raise ValueError("secret_key must be non-empty to sign JWT.")
    iat = int(time.time()) if now_epoch is None else now_epoch
    header_b64 = _b64url_encode(
        json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8")
    )
    payload_b64 = _b64url_encode(
        json.dumps(
            {"sub": str(user_id), "iat": iat, "exp": iat + ttl_seconds},
            separators=(",", ":"),
        ).encode("utf-8")
    )
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    sig = hmac.new(secret_key.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header_b64}.{payload_b64}.{_b64url_encode(sig)}"


def verify_hs256_jwt(token: str, *, secret_key: str, now_epoch: int | None = None) -> uuid.UUID:
    """Verify HS256 signature (`hmac.compare_digest`), `exp`, and UUID `sub`."""
    parts = token.strip().split(".")
    if len(parts) != 3 or not secret_key.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed Bearer JWT or unconfigured signing key.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    header_b64, payload_b64, sig_b64 = parts
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected_sig = hmac.new(secret_key.encode("utf-8"), signing_input, hashlib.sha256).digest()

    try:
        provided_sig = _b64url_decode(sig_b64)
        header_obj: dict[str, Any] = json.loads(_b64url_decode(header_b64).decode("utf-8"))
        payload_obj: dict[str, Any] = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid base64url or JSON structure in Bearer JWT.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    if header_obj.get("alg") != "HS256" or not hmac.compare_digest(provided_sig, expected_sig):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="JWT signature verification failed.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    now_ts = int(time.time()) if now_epoch is None else now_epoch
    exp = payload_obj.get("exp")
    if not isinstance(exp, int | float) or exp < now_ts:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Bearer JWT has expired.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    sub = payload_obj.get("sub")
    try:
        return uuid.UUID(str(sub))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="JWT 'sub' claim must be a canonical tenant UUID.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def resolve_authenticated_user(
    *,
    authorization: str | None,
    x_user_id: str | None,
    x_osmosis_user_id: str | None,
    settings: Settings,
) -> uuid.UUID:
    """Authenticate Bearer JWT if provided (or required in prod), else dev/demo tenant header."""
    if (
        settings.app_env == "production"
        and settings.require_auth_in_prod
        and settings.jwt_secret_key.strip()
        in {"", "osmosis-dev-only-jwt-signing-key", "change-me-in-local-env-only"}
    ):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Production JWT_SECRET_KEY must not use a development placeholder.",
        )

    if authorization and authorization.strip():
        auth_val = authorization.strip()
        if not auth_val.lower().startswith("bearer "):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authorization header must use Bearer scheme.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        raw_jwt = auth_val[7:].strip()
        return verify_hs256_jwt(raw_jwt, secret_key=settings.jwt_secret_key)

    if settings.app_env == "production" and settings.require_auth_in_prod:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Bearer JWT authentication is required in production.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    candidate = x_user_id if (x_user_id and x_user_id.strip()) else x_osmosis_user_id
    if candidate is None or not candidate.strip():
        return DEMO_SYSTEM_USER_ID
    try:
        return uuid.UUID(candidate.strip())
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid X-User-Id header; expected canonical UUID.",
        ) from exc


class SlidingWindowRateLimiter:
    """Thread-safe 60-second sliding-window rate limiter keyed by tenant/client identity."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = {}

    def check_and_record(self, bucket_key: str, limit_rpm: int) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - 60.0
        with self._lock:
            q = self._hits.setdefault(bucket_key, deque())
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit_rpm:
                return False, 0
            q.append(now)
            return True, max(0, limit_rpm - len(q))

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


GLOBAL_RATE_LIMITER = SlidingWindowRateLimiter()


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Enforces per-tenant/IP sliding-window RPM ceiling on `/v1/*` routes."""

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        if not request.url.path.startswith("/v1/"):
            return await call_next(request)

        settings_provider = request.app.dependency_overrides.get(get_settings, get_settings)
        cfg: Settings = settings_provider()

        bucket = (
            request.headers.get("Authorization")
            or request.headers.get("X-User-Id")
            or request.headers.get("X-Osmosis-User-Id")
            or (request.client.host if request.client else "local")
        )
        allowed, remaining = GLOBAL_RATE_LIMITER.check_and_record(bucket, cfg.rate_limit_rpm)
        if not allowed:
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={"detail": f"Rate limit exceeded ({cfg.rate_limit_rpm} requests/min)."},
                headers={
                    "Retry-After": "60",
                    "X-RateLimit-Limit": str(cfg.rate_limit_rpm),
                    "X-RateLimit-Remaining": "0",
                },
            )

        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(cfg.rate_limit_rpm)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        return response
