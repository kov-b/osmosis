"""Tests for RFC 7519 HS256 JWT auth, 429 rate limiting, and direct book-excerpt intake."""

import uuid

import httpx

from api.auth_and_ratelimit import GLOBAL_RATE_LIMITER, issue_hs256_jwt
from api.config import Settings, get_settings
from api.lifestyle_routes import get_lifestyle_repository
from api.main import create_app
from db.lifestyle_repo import SqliteLifestyleRepository

TEST_SECRET = "unit-test-hs256-signing-key-32-bytes-minimum"


def _build_test_app(settings: Settings) -> tuple[httpx.ASGITransport, SqliteLifestyleRepository]:
    GLOBAL_RATE_LIMITER.reset()
    app = create_app()
    repo = SqliteLifestyleRepository(":memory:")
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_lifestyle_repository] = lambda: repo
    return httpx.ASGITransport(app=app), repo


async def test_hs256_jwt_valid_forged_expired_and_prod_mandatory_enforcement() -> None:
    cfg = Settings(
        APP_ENV="production",
        REQUIRE_AUTH_IN_PROD=True,
        MOCK_AI=True,
        JWT_SECRET_KEY=TEST_SECRET,
    )
    transport, _ = _build_test_app(cfg)
    tenant_uuid = uuid.uuid4()

    valid_token = issue_hs256_jwt(user_id=tenant_uuid, secret_key=TEST_SECRET, ttl_seconds=600)
    expired_token = issue_hs256_jwt(user_id=tenant_uuid, secret_key=TEST_SECRET, ttl_seconds=-10)
    forged_token = f"{valid_token[:-4]}xxxx"

    async with httpx.AsyncClient(transport=transport, base_url="http://authcheck") as client:
        # 1. Unauthenticated request in production -> 401
        unauth = await client.get("/v1/lifestyle/dashboard")
        assert unauth.status_code == 401

        # 2. Forged signature -> 401
        forged = await client.get(
            "/v1/lifestyle/dashboard",
            headers={"Authorization": f"Bearer {forged_token}"},
        )
        assert forged.status_code == 401

        # 3. Expired token -> 401
        expired = await client.get(
            "/v1/lifestyle/dashboard",
            headers={"Authorization": f"Bearer {expired_token}"},
        )
        assert expired.status_code == 401

        # 4. Valid HS256 JWT -> 200 scoped to exact tenant UUID
        ok = await client.get(
            "/v1/lifestyle/dashboard",
            headers={"Authorization": f"Bearer {valid_token}"},
        )
        assert ok.status_code == 200
        assert ok.json()["user_id"] == str(tenant_uuid)


async def test_sliding_window_rate_limiter_enforces_429_and_retry_after() -> None:
    cfg = Settings(MOCK_AI=True, RATE_LIMIT_RPM=3)
    transport, _ = _build_test_app(cfg)
    hdr = {"X-User-Id": str(uuid.uuid4())}

    async with httpx.AsyncClient(transport=transport, base_url="http://ratelimit") as client:
        for expected_rem in ("2", "1", "0"):
            res = await client.get("/v1/lifestyle/dashboard", headers=hdr)
            assert res.status_code == 200
            assert res.headers["X-RateLimit-Limit"] == "3"
            assert res.headers["X-RateLimit-Remaining"] == expected_rem

        blocked = await client.get("/v1/lifestyle/dashboard", headers=hdr)
        assert blocked.status_code == 429
        assert blocked.headers["Retry-After"] == "60"
        assert blocked.headers["X-RateLimit-Remaining"] == "0"

        # /health remains exempt for Cloud Run readiness probes
        health = await client.get("/health")
        assert health.status_code == 200
    GLOBAL_RATE_LIMITER.reset()


async def test_direct_book_excerpt_ingestion_splits_3_atoms_over_sse() -> None:
    cfg = Settings(MOCK_AI=True)
    transport, _ = _build_test_app(cfg)
    hdr = {"X-User-Id": str(uuid.uuid4())}

    async with httpx.AsyncClient(transport=transport, base_url="http://excerpt") as client:
        sub = await client.post(
            "/v1/captures/text",
            headers=hdr,
            json={
                "text": (
                    "Excerpt (Why We Sleep / Circadian Podcast): To consolidate NREM slow-wave "
                    "and REM sleep, maintain a consistent wake time within +/- 15 minutes even "
                    "on weekends, cut all caffeine consumption 10 hours before target bedtime, "
                    "and keep bedroom ambient light below 1 lux via blackout curtains."
                )
            },
        )
        assert sub.status_code == 202
        job_id = sub.json()["job_id"]

        sse = await client.get(f"/v1/jobs/{job_id}/stream", headers=hdr)
        assert sse.status_code == 200
        assert "ready_for_triage" in sse.text

        snap = (await client.get(f"/v1/jobs/{job_id}", headers=hdr)).json()
        assert len(snap["proposals"]) == 3
        slots = [p["slot_key"] for p in snap["proposals"]]
        assert slots == ["upon_waking", "midday_fuel", "sleep"]
