"""High-concurrency ASGI burst load & tail-latency benchmark (Act III)."""

from __future__ import annotations

import asyncio
import json
import sys
import time
import uuid
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parents[2]
AI_ENGINE_DIR = REPO_ROOT / "apps" / "ai-engine"
if str(AI_ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(AI_ENGINE_DIR))

from api.config import Settings, get_settings  # noqa: E402
from api.lifestyle_routes import get_lifestyle_repository  # noqa: E402
from api.main import create_app  # noqa: E402
from db.lifestyle_repo import SqliteLifestyleRepository  # noqa: E402

OUT_PATH = REPO_ROOT / "evals" / "deepeval" / "load_benchmark_results.json"


def _pct(vals: list[float], p: float) -> float:
    s = sorted(vals)
    idx = min(len(s) - 1, max(0, round((p / 100.0) * (len(s) - 1))))
    return round(s[idx], 3)


async def run_load_bench() -> dict[str, Any]:
    app = create_app()
    repo = SqliteLifestyleRepository(":memory:")
    cfg = Settings(MOCK_AI=True, USE_POSTGRES_STORAGE=False)
    app.dependency_overrides[get_settings] = lambda: cfg
    app.dependency_overrides[get_lifestyle_repository] = lambda: repo

    transport = httpx.ASGITransport(app=app)
    user_hdr = {"X-Osmosis-User-Id": str(uuid.uuid4())}

    async with httpx.AsyncClient(transport=transport, base_url="http://loadbench") as client:
        # Seed 6 realistic active protocols
        for i in range(6):
            r = await client.post(
                "/v1/lifestyle/captures/manual",
                headers=user_hdr,
                json={
                    "title": f"Seeded Protocol {i + 1}",
                    "claim_summary": "Get 10m outdoor morning sunlight within 20m of waking.",
                    "domain_slug": "sleep-circadian",
                    "slot_key": "upon_waking" if i < 3 else "morning_ramp",
                    "primitive_type": "micro_habit",
                },
            )
            assert r.status_code == 201

        # 1. 500 concurrent/batched Sync Dashboard Reads (concurrency = 25)
        sem = asyncio.Semaphore(25)
        sync_latencies: list[float] = []
        sync_errors = 0

        async def _one_sync_read() -> None:
            nonlocal sync_errors
            async with sem:
                t0 = time.perf_counter()
                resp = await client.get("/v1/lifestyle/dashboard", headers=user_hdr)
                sync_latencies.append((time.perf_counter() - t0) * 1000.0)
                if resp.status_code != 200:
                    sync_errors += 1

        await asyncio.gather(*[_one_sync_read() for _ in range(500)])

        # 2. 50 end-to-end Async Multimodal URL Captures + SSE Stream to ready_for_triage
        async_latencies: list[float] = []
        async_errors = 0
        sample_urls = (
            "https://www.instagram.com/reel/MorningSunPMID/",
            "https://x.com/calnewport/status/188001?s=20",
            "https://youtu.be/MetabolicWalk10?si=abc",
            "https://www.instagram.com/reel/MultiTipMorning3/",
            "https://www.instagram.com/reel/ClickbaitHypeOregano/",
        )

        async def _one_async_pipeline(idx: int) -> None:
            nonlocal async_errors
            iso_hdr = {"X-Osmosis-User-Id": str(uuid.uuid4())}
            url = f"{sample_urls[idx % len(sample_urls)]}&run={idx}"
            async with sem:
                t0 = time.perf_counter()
                sub = await client.post(
                    "/v1/captures/url",
                    headers=iso_hdr,
                    json={"url": url},
                )
                if sub.status_code != 202:
                    async_errors += 1
                    return
                jid = sub.json()["job_id"]
                sse = await client.get(f"/v1/jobs/{jid}/stream", headers=iso_hdr)
                async_latencies.append((time.perf_counter() - t0) * 1000.0)
                if sse.status_code != 200 or "ready_for_triage" not in sse.text:
                    async_errors += 1

        await asyncio.gather(*[_one_async_pipeline(i) for i in range(50)])

    sync_p95 = _pct(sync_latencies, 95.0)
    async_p95 = _pct(async_latencies, 95.0)
    summary = {
        "sync_dashboard_500_burst": {
            "requests": 500,
            "concurrency": 25,
            "errors": sync_errors,
            "p50_ms": _pct(sync_latencies, 50.0),
            "p95_ms": sync_p95,
            "p99_ms": _pct(sync_latencies, 99.0),
            "sla_target_p95_ms": 250.0,
            "passed": sync_errors == 0 and sync_p95 < 250.0,
        },
        "async_pipeline_50_burst": {
            "requests": 50,
            "concurrency": 25,
            "errors": async_errors,
            "p50_ms": _pct(async_latencies, 50.0),
            "p95_ms": async_p95,
            "p99_ms": _pct(async_latencies, 99.0),
            "sla_target_p95_ms": 12000.0,
            "passed": async_errors == 0 and async_p95 <= 12000.0,
        },
    }
    OUT_PATH.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    if not (
        summary["sync_dashboard_500_burst"]["passed"]
        and summary["async_pipeline_50_burst"]["passed"]
    ):
        raise SystemExit(f"Load benchmark SLA failed: {summary}")
    return summary


if __name__ == "__main__":
    res = asyncio.run(run_load_bench())
    print(json.dumps(res, indent=2))
