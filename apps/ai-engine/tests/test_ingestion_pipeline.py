"""Phase 2 tests: URL canonicalization, SSRF firewall, SSE stages, Tier-2 assist & HITL."""

import json
import uuid

import httpx
import pytest

from api.config import Settings, get_settings
from api.ingestion_routes import get_ingestion_orchestrator
from api.lifestyle_routes import get_lifestyle_repository
from api.main import create_app
from db.lifestyle_repo import SqliteLifestyleRepository
from ingestion.orchestrator import IngestionOrchestrator
from ingestion.url_router import UnsafeUrlError, canonicalize_url


def test_url_canonicalizer_strips_tracking_and_unifies_variants() -> None:
    ig_dirty = (
        "https://www.instagram.com/reels/C9xyz789/"
        "?igsh=MzRlODBiNWFlZA==&utm_source=ig_web_copy_link&fbclid=123#section"
    )
    ig_clean = "https://instagram.com/reel/C9xyz789"

    c1 = canonicalize_url(ig_dirty)
    c2 = canonicalize_url(ig_clean)
    assert c1.canonical_url == "https://instagram.com/reel/C9xyz789"
    assert c1.url_hash == c2.url_hash
    assert c1.source_type == "instagram_reel"

    x_dirty = "http://mobile.twitter.com/karpathy/status/185001?s=20&t=abc&utm_medium=social"
    cx = canonicalize_url(x_dirty)
    assert cx.canonical_url == "https://x.com/karpathy/status/185001"
    assert cx.source_type == "x_thread"

    yt_short = "https://youtu.be/dQw4w9WgXcQ?si=sharetoken99&feature=shared"
    cyt = canonicalize_url(yt_short)
    assert cyt.canonical_url == "https://youtube.com/watch?v=dQw4w9WgXcQ"
    assert cyt.source_type == "youtube"


@pytest.mark.parametrize(
    "malicious_url",
    [
        "http://127.0.0.1:8000/health",
        "http://localhost:3000/internal",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.15/admin",
        "http://192.168.1.20/router",
        "file:///etc/passwd",
        "ftp://instagram.com/reel/abc",
        "https://admin:secret@x.com/user/status/1",
    ],
)
def test_ssrf_and_scheme_firewall_blocks_unsafe_urls(malicious_url: str) -> None:
    with pytest.raises(UnsafeUrlError):
        canonicalize_url(malicious_url)


def _build_async_test_app() -> tuple[httpx.ASGITransport, IngestionOrchestrator]:
    settings = Settings(MOCK_AI=True, USE_REDIS_QUEUE=False)
    repo = SqliteLifestyleRepository(db_path=":memory:")
    orchestrator = IngestionOrchestrator(settings=settings, lifestyle_repo=repo)
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_lifestyle_repository] = lambda: repo
    app.dependency_overrides[get_ingestion_orchestrator] = lambda: orchestrator
    return httpx.ASGITransport(app=app), orchestrator


def _parse_sse_stages(raw_sse: str) -> list[dict[str, object]]:
    events: list[dict[str, object]] = []
    for block in raw_sse.strip().split("\n\n"):
        for line in block.splitlines():
            if line.startswith("data: "):
                events.append(json.loads(line[len("data: ") :]))
    return events


async def test_x_ig_youtube_sse_streams_hitl_triage_and_30d_cache() -> None:
    transport, _ = _build_async_test_app()
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        sample_urls = [
            "https://x.com/hubermanlab/status/991122?s=20",
            "https://www.instagram.com/reel/SunLight10/?igsh=track_one",
            "https://youtu.be/GlucoseWalk10?si=share1",
        ]
        for url in sample_urls:
            accepted = await client.post("/v1/captures/url", json={"url": url})
            assert accepted.status_code == 202
            job_id = accepted.json()["job_id"]
            assert accepted.json()["cache_hit"] is False

            sse_resp = await client.get(f"/v1/jobs/{job_id}/stream")
            assert sse_resp.status_code == 200
            frames = _parse_sse_stages(sse_resp.text)
            stage_names = [f["stage"] for f in frames]
            assert stage_names == [
                "extracting",
                "validating",
                "slotting",
                "ready_for_triage",
            ]

        # Routine MUST still have 0 active habits before human triage approval (ADR-003)
        dash_before = (await client.get("/v1/lifestyle/dashboard")).json()
        assert dash_before["stats"]["total_active_habits"] == 0

        # Re-submitting IG Reel with a different ?igsh= token MUST hit Tier-0 cache
        cached_sub = await client.post(
            "/v1/captures/url",
            json={"url": "https://instagram.com/reels/SunLight10?igsh=different_token"},
        )
        assert cached_sub.status_code == 202
        cached_body = cached_sub.json()
        assert cached_body["cache_hit"] is True
        cached_job_id = cached_body["job_id"]

        await client.get(f"/v1/jobs/{cached_job_id}/stream")
        triage_ok = await client.post(
            f"/v1/jobs/{cached_job_id}/triage",
            json={"action": "approve"},
        )
        assert triage_ok.status_code == 200
        assert triage_ok.json()["committed"]["atom"]["status"] == "active"

        dash_after = (await client.get("/v1/lifestyle/dashboard")).json()
        assert dash_after["stats"]["total_active_habits"] == 1


async def test_private_url_tier2_user_assist_and_hype_incubator_guard() -> None:
    transport, _ = _build_async_test_app()
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        # 1. Private link gracefully falls back to needs_user_assist (zero 500 crash)
        sub = await client.post(
            "/v1/captures/url",
            json={"url": "https://www.instagram.com/reel/private_creator_reel/"},
        )
        assert sub.status_code == 202
        job_id = sub.json()["job_id"]

        sse = await client.get(f"/v1/jobs/{job_id}/stream")
        assert sse.status_code == 200
        stages = [f["stage"] for f in _parse_sse_stages(sse.text)]
        assert stages == ["extracting", "needs_user_assist"]

        # 2. User drops a clickbait hype caption into Tier-2 User Assist
        assisted = await client.post(
            f"/v1/jobs/{job_id}/assist",
            json={
                "assist_mode": "caption_paste",
                "assisted_text": (
                    "DOCTORS HATE THIS MIRACLE! Swallow 10 drops of undiluted oregano oil "
                    "upon waking for 100% cure!"
                ),
            },
        )
        assert assisted.status_code == 200
        assisted_body = assisted.json()
        assert assisted_body["stage"] == "ready_for_triage"
        assert assisted_body["proposal"]["hype_flagged"] is True
        assert assisted_body["proposal"]["safety_caveat"] is not None

        # 3. Approving a hype-flagged item routes safely to Incubator, never active!
        triaged = await client.post(
            f"/v1/jobs/{job_id}/triage",
            json={"action": "approve"},
        )
        assert triaged.status_code == 200
        assert triaged.json()["committed"]["atom"]["status"] == "incubator"
        assert triaged.json()["committed"]["overflow_routed"] is True


async def test_cross_tenant_job_isolation() -> None:
    transport, _ = _build_async_test_app()
    user_a = str(uuid.uuid4())
    user_b = str(uuid.uuid4())

    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        sub = await client.post(
            "/v1/captures/url",
            headers={"X-User-Id": user_a},
            json={"url": "https://x.com/researcher/status/555111"},
        )
        job_id = sub.json()["job_id"]

        forbidden_read = await client.get(
            f"/v1/jobs/{job_id}",
            headers={"X-User-Id": user_b},
        )
        assert forbidden_read.status_code == 404

        forbidden_stream = await client.get(
            f"/v1/jobs/{job_id}/stream",
            headers={"X-User-Id": user_b},
        )
        assert forbidden_stream.status_code == 404
