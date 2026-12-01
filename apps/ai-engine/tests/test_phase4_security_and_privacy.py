"""Phase 4 Gate 4 tests: Hype downgrade, PubMed grounding, 403 isolation, Graph & Cascade Delete."""

import uuid

import httpx

from api.config import Settings, get_settings
from api.ingestion_routes import get_ingestion_orchestrator
from api.lifestyle_routes import get_lifestyle_repository
from api.main import create_app
from api.privacy_routes import get_r2_artifact_store
from db.lifestyle_repo import SqliteLifestyleRepository
from db.privacy_lifecycle import R2ArtifactStore
from ingestion.orchestrator import IngestionOrchestrator


def _build_phase4_app() -> httpx.ASGITransport:
    settings = Settings(MOCK_AI=True, USE_REDIS_QUEUE=False)
    repo = SqliteLifestyleRepository(db_path=":memory:")
    orchestrator = IngestionOrchestrator(settings=settings, lifestyle_repo=repo)
    r2_store = R2ArtifactStore()
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_lifestyle_repository] = lambda: repo
    app.dependency_overrides[get_ingestion_orchestrator] = lambda: orchestrator
    app.dependency_overrides[get_r2_artifact_store] = lambda: r2_store
    return httpx.ASGITransport(app=app)


async def test_clickbait_hype_reel_triggers_red_flag_caveat_and_experiment_downgrade() -> None:
    transport = _build_phase4_app()
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        sub = await client.post(
            "/v1/captures/url",
            json={"url": "https://www.instagram.com/reel/ClickbaitHypeOregano/"},
        )
        assert sub.status_code == 202
        job_id = sub.json()["job_id"]

        await client.get(f"/v1/jobs/{job_id}/stream")
        snap = (await client.get(f"/v1/jobs/{job_id}")).json()
        prop = snap["proposals"][0]

        assert prop["hype_flagged"] is True
        assert prop["red_flag_warning"] is not None
        assert "RED FLAG" in prop["red_flag_warning"]
        assert prop["safety_caveat"] is not None
        assert prop["primitive_type"] == "experiment"

        triaged = await client.post(
            f"/v1/jobs/{job_id}/triage",
            json={"action": "approve"},
        )
        assert triaged.status_code == 200
        committed_atom = triaged.json()["committed"]["atom"]
        assert committed_atom["primitive_type"] == "experiment"
        assert committed_atom["status"] == "incubator"


async def test_empirical_sunlight_reel_attaches_pubmed_grounding_citation() -> None:
    transport = _build_phase4_app()
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        sub = await client.post(
            "/v1/captures/url",
            json={"url": "https://www.instagram.com/reel/MorningSunPMID/"},
        )
        job_id = sub.json()["job_id"]
        await client.get(f"/v1/jobs/{job_id}/stream")
        snap = (await client.get(f"/v1/jobs/{job_id}")).json()
        prop = snap["proposals"][0]

        assert prop["hype_flagged"] is False
        assert "PMID:32919936" in prop["evidence_badge"]
        assert len(prop["citations"]) >= 1
        assert prop["citations"][0]["identifier"] == "PMID:32919936"


async def test_cross_user_access_returns_403_and_cascading_delete_leaves_zero_residual() -> None:
    transport = _build_phase4_app()
    user_a = str(uuid.uuid4())
    user_b = str(uuid.uuid4())

    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        # 1. User A seeds a fasting habit and resolves a conflict to populate DB + Graph + Jobs
        await client.post(
            "/v1/lifestyle/captures/manual",
            headers={"X-User-Id": user_a},
            json={
                "title": "16:8 Time-Restricted Fasting Until Noon",
                "claim_summary": (
                    "Consume zero calories from 20:00 until 12:00 PM upon waking daily."
                ),
                "domain_slug": "nutrition-metabolic",
                "slot_key": "upon_waking",
                "primitive_type": "micro_habit",
            },
        )
        sub_conflict = await client.post(
            "/v1/captures/url",
            headers={"X-User-Id": user_a},
            json={"url": "https://www.instagram.com/reel/WakingProtein35g/"},
        )
        job_a_id = sub_conflict.json()["job_id"]
        await client.get(f"/v1/jobs/{job_a_id}/stream", headers={"X-User-Id": user_a})
        await client.post(
            f"/v1/jobs/{job_a_id}/triage",
            headers={"X-User-Id": user_a},
            json={"action": "approve", "conflict_resolution": "replace_existing"},
        )

        # Verify Neo4j graph projection includes CONTRADICTS and ANCHORED_TO edges
        graph_a = await client.get(
            f"/v1/users/{user_a}/graph",
            headers={"X-User-Id": user_a},
        )
        assert graph_a.status_code == 200
        g_body = graph_a.json()
        assert g_body["contradiction_edge_count"] == 1
        assert g_body["anchor_edge_count"] >= 1

        # 2. User A exports data (populating R2 export artifact as well)
        export_a = await client.get(
            f"/v1/users/{user_a}/export",
            headers={"X-User-Id": user_a},
        )
        assert export_a.status_code == 200
        exp_body = export_a.json()
        assert len(exp_body["atoms"]) == 2
        assert len(exp_body["captures"]) == 2

        # 3. Cross-user access by User B MUST return 403 Forbidden across all endpoints
        assert (
            await client.get(f"/v1/users/{user_a}/export", headers={"X-User-Id": user_b})
        ).status_code == 403
        assert (
            await client.get(f"/v1/users/{user_a}/graph", headers={"X-User-Id": user_b})
        ).status_code == 403
        assert (
            await client.delete(f"/v1/users/{user_a}/data", headers={"X-User-Id": user_b})
        ).status_code == 403

        # 4. User A executes One-Click Cascading Delete -> proves ZERO residual data
        del_resp = await client.delete(
            f"/v1/users/{user_a}/data",
            headers={"X-User-Id": user_a},
        )
        assert del_resp.status_code == 200
        receipt = del_resp.json()
        assert receipt["deleted_atoms"] == 2
        assert receipt["deleted_captures"] == 2
        assert receipt["deleted_r2_objects"] == 1
        assert receipt["deleted_jobs"] == 1
        assert receipt["deleted_graph_entities"] >= 1
        assert receipt["residual_records_remaining"] == 0

        # Re-exporting after deletion shows zero captures, zero atoms, zero events, zero graph edges
        post_export = (
            await client.get(f"/v1/users/{user_a}/export", headers={"X-User-Id": user_a})
        ).json()
        assert post_export["atoms"] == []
        assert post_export["captures"] == []
        assert post_export["action_events"] == []
        assert post_export["graph"]["edges"] == []
