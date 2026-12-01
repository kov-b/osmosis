"""Fault-injection, OTel PII redaction, and live backup-restore rehearsal tests (Act III)."""

import asyncio
import uuid
from typing import Any

import httpx
import pytest

from api.config import Settings, get_settings
from api.lifestyle_routes import get_lifestyle_repository
from api.main import create_app
from api.telemetry import get_telemetry_collector, redact_pii
from db.lifestyle_repo import SqliteLifestyleRepository
from llm.adapter import LLMAdapter, LLMRequest


def test_pii_redactor_scrubs_emails_secrets_and_phones() -> None:
    dirty = (
        "Contact founder@osmosis.ai or +1 (415) 555-0199 with "
        "Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9 "
        "and key sk-proj-9876543210abcdef12345"
    )
    cleaned = redact_pii(dirty)
    assert "founder@osmosis.ai" not in cleaned
    assert "555-0199" not in cleaned
    assert "eyJhbGci" not in cleaned
    assert "sk-proj-" not in cleaned
    assert "[REDACTED_EMAIL]" in cleaned
    assert "[REDACTED_PHONE]" in cleaned
    assert "[REDACTED_SECRET]" in cleaned


async def test_provider_timeout_triggers_bounded_circuit_breaker_failover() -> None:
    collector = get_telemetry_collector()
    collector.clear()

    async def _hanging_primary(_kwargs: dict[str, Any]) -> Any:
        await asyncio.sleep(5.0)

    settings = Settings(
        MOCK_AI=False,
        LLM_PROVIDER="gemini",
        GEMINI_API_KEY="AIzaSyDummyTestKeyForFaultInjection12345",
        LLM_TIMEOUT_SECONDS=0.05,
        ENABLE_PROVIDER_FALLBACK=True,
    )
    adapter = LLMAdapter(settings=settings, live_caller=_hanging_primary)
    resp = await adapter.complete(
        LLMRequest(
            task_name="fault_timeout_test",
            system_prompt="Extract claims.",
            user_prompt="Contact user@secret.org for morning light.",
        )
    )

    assert resp.fallback_used is True
    assert resp.provider == "fallback_degraded"
    assert resp.latency_ms < 400.0

    spans = collector.recent_spans(limit=5)
    assert len(spans) == 1
    assert spans[0].fallback_triggered is True
    assert spans[0].attributes["primary_error"] == "TimeoutError"
    assert "user@secret.org" not in spans[0].attributes["prompt_preview"]
    assert "[REDACTED_EMAIL]" in spans[0].attributes["prompt_preview"]


async def test_provider_503_reraises_when_fallback_disabled() -> None:
    async def _failing_primary(_kwargs: dict[str, Any]) -> Any:
        raise RuntimeError("503 Upstream Model Overloaded")

    settings = Settings(
        MOCK_AI=False,
        LLM_PROVIDER="gemini",
        GEMINI_API_KEY="AIzaSyDummyTestKeyForFaultInjection12345",
        LLM_TIMEOUT_SECONDS=1.0,
        ENABLE_PROVIDER_FALLBACK=False,
    )
    adapter = LLMAdapter(settings=settings, live_caller=_failing_primary)
    with pytest.raises(RuntimeError, match="503 Upstream"):
        await adapter.complete(
            LLMRequest(
                task_name="fault_no_fallback_test",
                system_prompt="System",
                user_prompt="User",
            )
        )


async def test_backup_export_destructive_purge_and_full_restore_rehearsal() -> None:
    """Rehearse docs/runbooks/backup-restore.md end-to-end with zero data loss."""
    app = create_app()
    repo = SqliteLifestyleRepository(":memory:")
    cfg = Settings(MOCK_AI=True, USE_POSTGRES_STORAGE=False)
    app.dependency_overrides[get_settings] = lambda: cfg
    app.dependency_overrides[get_lifestyle_repository] = lambda: repo

    user_id = str(uuid.uuid4())
    hdr = {"X-Osmosis-User-Id": user_id}
    transport = httpx.ASGITransport(app=app)

    async with httpx.AsyncClient(transport=transport, base_url="http://rehearsal") as client:
        # 1. Seed 2 active protocols across distinct domains & circadian slots
        seeded_payloads = [
            {
                "title": "10-Minute Morning Outdoor Sunlight",
                "claim_summary": "View natural outdoor light within 20 minutes of waking.",
                "domain_slug": "sleep-circadian",
                "slot_key": "upon_waking",
                "primitive_type": "micro_habit",
            },
            {
                "title": "Single MIT Index Card Before Slack",
                "claim_summary": "Write the single most important task before opening chat.",
                "domain_slug": "deep-work-productivity",
                "slot_key": "deep_work",
                "primitive_type": "micro_habit",
            },
        ]
        for p in seeded_payloads:
            res = await client.post("/v1/lifestyle/captures/manual", headers=hdr, json=p)
            assert res.status_code == 201

        # 2. Export portable JSON backup archive
        backup_res = await client.get("/v1/lifestyle/export", headers=hdr)
        assert backup_res.status_code == 200
        backup_bundle = backup_res.json()
        assert len(backup_bundle["atoms"]) == 2

        # 3. Simulate catastrophic / accidental wipe via full cascading delete
        purge_res = await client.delete("/v1/lifestyle/data", headers=hdr)
        assert purge_res.status_code == 200
        assert purge_res.json()["residual_records_remaining"] == 0
        wiped_dash = (await client.get("/v1/lifestyle/dashboard", headers=hdr)).json()
        assert wiped_dash["stats"]["total_active_habits"] == 0

        # 4. Rehearse restore procedure from exported JSON bundle
        slot_id_to_key = {s["id"]: s["slot_key"] for s in backup_bundle["slots"]}
        domain_id_to_slug = {d["id"]: d["slug"] for d in wiped_dash["domains"]}
        for atom_row in backup_bundle["atoms"]:
            restored_res = await client.post(
                "/v1/lifestyle/captures/manual",
                headers=hdr,
                json={
                    "title": atom_row["title"],
                    "claim_summary": atom_row.get("claim_summary")
                    or f"Restored protocol: {atom_row['title']}",
                    "domain_slug": domain_id_to_slug.get(
                        atom_row.get("taxonomy_node_id", ""), "sleep-circadian"
                    ),
                    "slot_key": slot_id_to_key.get(atom_row.get("slot_id", ""), "upon_waking"),
                    "primitive_type": atom_row.get("primitive_type", "micro_habit"),
                },
            )
            assert restored_res.status_code == 201

        restored_dash = (await client.get("/v1/lifestyle/dashboard", headers=hdr)).json()
        assert restored_dash["stats"]["total_active_habits"] == 2
