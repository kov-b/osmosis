"""Phase 1 unit & API contract tests: EMA math, Load Governor, Swap, Graduation, Isolation."""

import math
import uuid

import pytest
from fastapi.testclient import TestClient

from api.config import Settings, get_settings
from api.lifestyle_routes import get_lifestyle_repository
from api.main import create_app
from db.lifestyle_repo import SqliteLifestyleRepository
from lifestyle.automaticity import GRADUATION_THRESHOLD, compute_automaticity_step
from lifestyle.governor import evaluate_slot_placement


def test_forgiving_automaticity_ema_math_exact() -> None:
    # Step 1 from 0.0: A_1 = 0 + 0.045 * (1 - 0) = 0.045
    step1 = compute_automaticity_step(0.0, completed=True)
    assert math.isclose(step1.new_score, 0.045, rel_tol=1e-9)
    assert step1.graduated is False

    # Miss decay from 0.40: A_t = 0.40 * (1 - 0.025) = 0.39
    miss = compute_automaticity_step(0.40, completed=False)
    assert math.isclose(miss.new_score, 0.39, rel_tol=1e-9)
    assert math.isclose(miss.delta, -0.01, rel_tol=1e-9)
    assert miss.graduated is False

    # Crossing 0.80 threshold from 0.792: 0.792 + 0.045 * 0.208 = 0.80136 >= 0.80
    grad = compute_automaticity_step(0.792, completed=True)
    assert math.isclose(grad.new_score, 0.80136, rel_tol=1e-6)
    assert grad.graduated is True

    # Already >= 0.80 does not re-trigger graduation flag
    post_grad = compute_automaticity_step(0.82, completed=True)
    assert post_grad.new_score > 0.82
    assert post_grad.graduated is False

    with pytest.raises(ValueError, match="previous_score"):
        compute_automaticity_step(1.2, completed=True)


def test_ema_reaches_graduation_in_35_consecutive_completions() -> None:
    score = 0.0
    graduated_at: int | None = None
    for day in range(1, 50):
        step = compute_automaticity_step(score, completed=True)
        score = step.new_score
        if step.graduated:
            graduated_at = day
            break
    assert graduated_at == 35
    assert score >= GRADUATION_THRESHOLD


def test_slot_capacity_governor_decisions() -> None:
    ok = evaluate_slot_placement(
        primitive_type="micro_habit",
        slot_label="Upon Waking",
        active_count_in_slot=2,
        max_active_capacity=3,
    )
    assert ok.assigned_status == "active"
    assert ok.overflow_routed is False

    overflow = evaluate_slot_placement(
        primitive_type="micro_habit",
        slot_label="Upon Waking",
        active_count_in_slot=3,
        max_active_capacity=3,
    )
    assert overflow.assigned_status == "incubator"
    assert overflow.overflow_routed is True

    mental = evaluate_slot_placement(
        primitive_type="mental_model",
        slot_label="Deep Work",
        active_count_in_slot=3,
        max_active_capacity=3,
    )
    assert mental.assigned_status == "active"
    assert mental.consumes_slot_budget is False

    hype = evaluate_slot_placement(
        primitive_type="experiment",
        slot_label="Upon Waking",
        active_count_in_slot=0,
        max_active_capacity=3,
        hype_flagged=True,
    )
    assert hype.assigned_status == "incubator"
    assert hype.overflow_routed is True


def _build_test_client() -> TestClient:
    repo = SqliteLifestyleRepository(db_path=":memory:")
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: Settings(MOCK_AI=True)
    app.dependency_overrides[get_lifestyle_repository] = lambda: repo
    return TestClient(app)


def test_overflow_to_incubator_and_atomic_habit_swap() -> None:
    client = _build_test_client()

    dash0 = client.get("/v1/lifestyle/dashboard").json()
    assert len(dash0["slots"]) == 8
    assert len(dash0["domains"]) == 11

    created_ids: list[str] = []
    for idx in range(1, 5):
        resp = client.post(
            "/v1/lifestyle/captures/manual",
            json={
                "title": f"Morning Protocol {idx}",
                "claim_summary": f"Actionable morning step number {idx} upon waking.",
                "anchor_cue": "After feet touch floor",
                "domain_slug": "sleep-circadian",
                "slot_key": "upon_waking",
                "primitive_type": "micro_habit",
            },
        )
        assert resp.status_code == 201
        body = resp.json()
        created_ids.append(body["atom"]["id"])
        if idx <= 3:
            assert body["overflow_routed"] is False
            assert body["atom"]["status"] == "active"
        else:
            assert body["overflow_routed"] is True
            assert body["atom"]["status"] == "incubator"

    # Promoting the 4th item directly while slot is 3/3 must return 409 Conflict
    blocked = client.post(f"/v1/lifestyle/atoms/{created_ids[3]}/promote")
    assert blocked.status_code == 409

    # Atomic Habit Swap between active #1 and incubator #4
    swap_resp = client.post(
        "/v1/lifestyle/swap",
        json={
            "active_atom_id": created_ids[0],
            "incubator_atom_id": created_ids[3],
        },
    )
    assert swap_resp.status_code == 200
    swap_data = swap_resp.json()
    assert swap_data["demoted_atom"]["status"] == "incubator"
    assert swap_data["promoted_atom"]["status"] == "active"

    dash_after = client.get("/v1/lifestyle/dashboard").json()
    waking_slot = next(s for s in dash_after["slots"] if s["slot_key"] == "upon_waking")
    assert waking_slot["active_count"] == 3
    active_titles = {a["title"] for a in waking_slot["active_atoms"]}
    assert "Morning Protocol 4" in active_titles
    assert "Morning Protocol 1" not in active_titles


def test_graduation_to_second_nature_and_incubator_promotion() -> None:
    client = _build_test_client()

    reset = client.post(
        "/v1/system/dev-reset",
        json={
            "seed_atoms": [
                {
                    "title": "Outdoor Morning Sunlight",
                    "claim_summary": "10 minutes direct outdoor light without sunglasses.",
                    "anchor_cue": "After drinking morning water",
                    "domain_slug": "sleep-circadian",
                    "slot_key": "upon_waking",
                    "primitive_type": "micro_habit",
                    "status": "active",
                    "automaticity_score": 0.792,
                },
                {
                    "title": "Electrolyte Water Hydration",
                    "claim_summary": "500ml water with trace sodium/potassium upon waking.",
                    "domain_slug": "nutrition-metabolic",
                    "slot_key": "upon_waking",
                    "primitive_type": "micro_habit",
                    "status": "incubator",
                    "automaticity_score": 0.0,
                },
            ]
        },
    )
    assert reset.status_code == 200
    reset_body = reset.json()
    active_atom_id = reset_body["slots"][0]["active_atoms"][0]["id"]
    inc_atom_id = reset_body["incubator_queue"][0]["id"]

    # Single check-in crosses 0.80 -> graduates to second_nature and surfaces candidate
    checkin = client.post(
        f"/v1/lifestyle/atoms/{active_atom_id}/check-in",
        json={"completed": True},
    )
    assert checkin.status_code == 200
    c_body = checkin.json()
    assert c_body["graduated"] is True
    assert c_body["atom"]["status"] == "second_nature"
    assert c_body["promotion_candidate"]["id"] == inc_atom_id

    # Promote waiting incubator item into the freed slot capacity
    promoted = client.post(f"/v1/lifestyle/atoms/{inc_atom_id}/promote")
    assert promoted.status_code == 200
    assert promoted.json()["status"] == "active"


def test_tenant_header_isolation_and_validation() -> None:
    client = _build_test_client()
    user_a = str(uuid.uuid4())
    user_b = str(uuid.uuid4())

    bad = client.get("/v1/lifestyle/dashboard", headers={"X-User-Id": "not-a-uuid"})
    assert bad.status_code == 400

    res_a = client.post(
        "/v1/lifestyle/captures/manual",
        headers={"X-User-Id": user_a},
        json={
            "title": "Private User A Habit",
            "claim_summary": "Only visible to User A.",
            "domain_slug": "neuroscience-focus",
            "slot_key": "deep_work",
            "primitive_type": "micro_habit",
        },
    )
    assert res_a.status_code == 201
    atom_a_id = res_a.json()["atom"]["id"]

    dash_b = client.get("/v1/lifestyle/dashboard", headers={"X-User-Id": user_b}).json()
    assert dash_b["stats"]["total_active_habits"] == 0

    cross_checkin = client.post(
        f"/v1/lifestyle/atoms/{atom_a_id}/check-in",
        headers={"X-User-Id": user_b},
        json={"completed": True},
    )
    assert cross_checkin.status_code == 404
