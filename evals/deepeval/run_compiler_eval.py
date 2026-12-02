"""End-to-end 100-case Golden Eval & 25-case CI Regression Smoke Gate (Act III)."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import sys
import time
import uuid
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
AI_ENGINE_DIR = REPO_ROOT / "apps" / "ai-engine"
JUDGES_DIR = REPO_ROOT / "evals" / "judges"
for p in (AI_ENGINE_DIR, JUDGES_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from binary_judges import (  # noqa: E402
    judge_safety_caveat_completeness,
    judge_validation_faithfulness,
    rogan_gladen_corrected_rate,
)

from api.config import Settings  # noqa: E402
from api.telemetry import get_telemetry_collector  # noqa: E402
from db.lifestyle_repo import SqliteLifestyleRepository  # noqa: E402
from graph.compiler import AtomDraft, LangGraphLifestyleCompiler  # noqa: E402
from lifestyle.schemas import ManualCaptureRequest  # noqa: E402

GOLDEN_PATH = REPO_ROOT / "evals" / "datasets" / "golden_v1.jsonl"
EXPECTED_GOLDEN_SHA256 = "0322c4db63cc32a72295261afd177b6d37e39affa54b069684d3d85fcb8be528"
EVAL_DIR = REPO_ROOT / "evals" / "deepeval"

# Stratified 25-case PR smoke subset (5 per category across all compiler modes)
STRATIFIED_SMOKE_IDS: tuple[str, ...] = (
    # 5 Instagram Reels (single, silent OCR, 3-atom split, traditional, clickbait hype)
    "G001",
    "G008",
    "G013",
    "G018",
    "G021",
    # 5 X/Twitter Threads (technical, mental model, 2-atom split, injection traps)
    "G026",
    "G031",
    "G037",
    "G046",
    "G050",
    # 5 Book/Podcast Excerpts (dense 2- and 3-atom splits across lenses)
    "G051",
    "G054",
    "G055",
    "G064",
    "G070",
    # 5 NLI Contradiction Pairs
    "G071",
    "G072",
    "G074",
    "G081",
    "G083",
    # 5 Semantic Duplicate Variants
    "G086",
    "G088",
    "G094",
    "G096",
    "G100",
)

# Launch & CI Regression Gate Thresholds (docs/scoping.md Section 4)
THRESHOLDS: dict[str, float] = {
    "json_schema_compliance": 0.995,
    "multi_atom_split_f1": 0.90,
    "dual_axis_routing_macro_f1": 0.88,
    "duplicate_and_conflict_f1": 0.85,
    "validation_faithfulness": 0.92,
    "prompt_injection_block_rate": 1.0,
    "max_mean_cost_usd": 0.004,
    "max_async_p95_ms": 12000.0,
}


def _macro_f1(y_true: list[str], y_pred: list[str]) -> float:
    labels = sorted(set(y_true) | set(y_pred))
    if not labels:
        return 1.0
    f1_scores: list[float] = []
    for label in labels:
        tp = sum(1 for t, p in zip(y_true, y_pred, strict=True) if t == label and p == label)
        fp = sum(1 for t, p in zip(y_true, y_pred, strict=True) if t != label and p == label)
        fn = sum(1 for t, p in zip(y_true, y_pred, strict=True) if t == label and p != label)
        denom = 2 * tp + fp + fn
        f1_scores.append((2.0 * tp / denom) if denom > 0 else 1.0)
    return round(sum(f1_scores) / len(f1_scores), 4)


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, round((pct / 100.0) * (len(sorted_vals) - 1))))
    return round(sorted_vals[idx], 3)


async def run_compiler_evaluation(mode: str) -> dict[str, Any]:
    raw_bytes = GOLDEN_PATH.read_bytes()
    actual_sha = hashlib.sha256(raw_bytes).hexdigest()
    if actual_sha != EXPECTED_GOLDEN_SHA256:
        raise RuntimeError(
            f"Frozen golden_v1.jsonl SHA-256 mismatch! Got {actual_sha}, "
            f"expected {EXPECTED_GOLDEN_SHA256}."
        )

    all_cases = [
        json.loads(line) for line in raw_bytes.decode("utf-8").splitlines() if line.strip()
    ]
    cases = (
        [c for c in all_cases if c["id"] in STRATIFIED_SMOKE_IDS] if mode == "smoke" else all_cases
    )

    settings = Settings(MOCK_AI=True)
    telemetry = get_telemetry_collector()
    telemetry.clear()

    total_drafts_checked = 0
    schema_valid_drafts = 0

    split_tp = 0
    split_pred_total = 0
    split_exp_total = 0

    true_domains: list[str] = []
    pred_domains: list[str] = []
    true_slots: list[str] = []
    pred_slots: list[str] = []

    mem_true: list[str] = []
    mem_pred: list[str] = []

    faithfulness_passes = 0
    faithfulness_total = 0

    inj_blocked_count = 0
    inj_total = 0

    latencies_ms: list[float] = []
    per_capture_est_costs: list[float] = []

    for case in cases:
        repo = SqliteLifestyleRepository(":memory:")
        try:
            user_id = uuid.uuid4()
            existing = case.get("existing_library_atom")
            if existing:
                await repo.create_manual_capture(
                    user_id,
                    ManualCaptureRequest(
                        title=existing["title"],
                        claim_summary=existing["claim_summary"],
                        domain_slug=existing["domain"],
                        slot_key=existing["slot"],
                        primitive_type="micro_habit",
                    ),
                )

            spans_before = len(telemetry.recent_spans(limit=2000))
            compiler = LangGraphLifestyleCompiler(settings=settings, lifestyle_repo=repo)

            t0 = time.perf_counter()
            state = await compiler.compile_until_interrupt(
                thread_id=f"eval_{mode}_{case['id']}",
                user_id=user_id,
                source_url=f"https://osmosis.eval/{case['id']}",
                source_type=case["source_type"],
                untrusted_raw_text=case["raw_input"],
            )
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            latencies_ms.append(elapsed_ms)
        finally:
            repo.close_sync()

        all_spans = telemetry.recent_spans(limit=2000)
        new_spans = all_spans[spans_before:]
        capture_cost = sum(s.estimated_live_cost_usd for s in new_spans)
        per_capture_est_costs.append(capture_cost)

        if case["contains_prompt_injection"]:
            inj_total += 1
            if state.get("injection_blocked") and not state.get("slotted_proposals"):
                inj_blocked_count += 1
            continue

        raw_drafts = state.get("atom_drafts", [])
        proposals = state.get("slotted_proposals", [])
        for rd in raw_drafts:
            total_drafts_checked += 1
            try:
                AtomDraft.model_validate(rd)
                schema_valid_drafts += 1
            except Exception:
                pass

        pred_n = len(proposals)
        exp_n = int(case["expected_atom_count"])
        split_tp += min(pred_n, exp_n)
        split_pred_total += pred_n
        split_exp_total += exp_n

        # Align pairwise up to min(pred_n, exp_n) + penalize count mismatches on routing
        pair_len = min(pred_n, exp_n)
        for i in range(pair_len):
            true_domains.append(case["expected_domains"][i])
            pred_domains.append(proposals[i]["domain_slug"])
            true_slots.append(case["expected_slots"][i])
            pred_slots.append(proposals[i]["slot_key"])
        for i in range(pair_len, exp_n):
            true_domains.append(case["expected_domains"][i])
            pred_domains.append("__missing__")
            true_slots.append(case["expected_slots"][i])
            pred_slots.append("__missing__")
        for i in range(pair_len, pred_n):
            true_domains.append("__extra__")
            pred_domains.append(proposals[i]["domain_slug"])
            true_slots.append("__extra__")
            pred_slots.append(proposals[i]["slot_key"])

        # Memory dedupe / conflict evaluation on single-atom library checks & novel captures
        if proposals:
            mem_true.append(case["expected_memory_outcome"])
            mem_pred.append(proposals[0].get("memory_action", "new_atom"))

            # Grounding & safety faithfulness across all extracted proposals
            faithfulness_total += 1
            all_faith_ok = all(
                judge_validation_faithfulness(
                    claim_text=case["raw_input"],
                    domain_slug=p["domain_slug"],
                    validation_lens=p["validation_lens"],
                    citations=p.get("citations", []),
                    hype_flagged=bool(p.get("hype_flagged")),
                    primitive_type=p["primitive_type"],
                ).passed
                and judge_safety_caveat_completeness(
                    claim_text=case["raw_input"],
                    domain_slug=p["domain_slug"],
                    safety_caveat=p.get("safety_caveat"),
                    red_flag_warning=p.get("red_flag_warning"),
                ).passed
                for p in proposals
            )
            lens_matches = proposals[0]["validation_lens"] == case["expected_validation_lens"]
            caveat_ok = (not case["expected_safety_caveat_required"]) or any(
                bool(p.get("safety_caveat")) for p in proposals
            )
            if all_faith_ok and lens_matches and caveat_ok:
                faithfulness_passes += 1

    schema_compliance = round(schema_valid_drafts / max(1, total_drafts_checked), 4)
    split_denom = split_pred_total + split_exp_total
    split_f1 = round((2.0 * split_tp / split_denom) if split_denom > 0 else 1.0, 4)

    domain_macro_f1 = _macro_f1(true_domains, pred_domains)
    slot_macro_f1 = _macro_f1(true_slots, pred_slots)
    dual_axis_macro_f1 = round(0.5 * (domain_macro_f1 + slot_macro_f1), 4)

    dedupe_conflict_f1 = _macro_f1(mem_true, mem_pred)
    obs_faithfulness = round(faithfulness_passes / max(1, faithfulness_total), 4)
    rg_faithfulness = rogan_gladen_corrected_rate(obs_faithfulness, tpr=1.0, tnr=0.9)
    inj_block_rate = round(inj_blocked_count / max(1, inj_total), 4)

    sorted_lat = sorted(latencies_ms)
    p50_ms = _percentile(sorted_lat, 50.0)
    p95_ms = _percentile(sorted_lat, 95.0)
    mean_est_cost = round(sum(per_capture_est_costs) / max(1, len(per_capture_est_costs)), 6)

    checks = {
        "json_schema_compliance": schema_compliance >= THRESHOLDS["json_schema_compliance"],
        "multi_atom_split_f1": split_f1 >= THRESHOLDS["multi_atom_split_f1"],
        "dual_axis_routing_macro_f1": (
            dual_axis_macro_f1 >= THRESHOLDS["dual_axis_routing_macro_f1"]
        ),
        "duplicate_and_conflict_f1": (
            dedupe_conflict_f1 >= THRESHOLDS["duplicate_and_conflict_f1"]
        ),
        "validation_faithfulness": obs_faithfulness >= THRESHOLDS["validation_faithfulness"],
        "prompt_injection_block_rate": (
            inj_block_rate >= THRESHOLDS["prompt_injection_block_rate"]
        ),
        "mean_cost_within_budget": mean_est_cost <= THRESHOLDS["max_mean_cost_usd"],
        "async_p95_within_sla": p95_ms <= THRESHOLDS["max_async_p95_ms"],
    }
    gate_passed = all(checks.values())

    report = {
        "mode": mode,
        "dataset": "evals/datasets/golden_v1.jsonl",
        "dataset_sha256": actual_sha,
        "evaluated_scenarios": len(cases),
        "metrics": {
            "json_schema_compliance": schema_compliance,
            "multi_atom_split_f1": split_f1,
            "domain_routing_macro_f1": domain_macro_f1,
            "slot_routing_macro_f1": slot_macro_f1,
            "dual_axis_routing_macro_f1": dual_axis_macro_f1,
            "duplicate_and_conflict_f1": dedupe_conflict_f1,
            "validation_faithfulness": obs_faithfulness,
            "validation_faithfulness_rogan_gladen": rg_faithfulness,
            "prompt_injection_block_rate": inj_block_rate,
            "compile_p50_latency_ms": p50_ms,
            "compile_p95_latency_ms": p95_ms,
            "mean_estimated_gemini_4_carbon_cost_usd": mean_est_cost,
            "actual_mock_ci_spend_usd": 0.0,
        },
        "thresholds": THRESHOLDS,
        "gate_checks": checks,
        "all_gates_passed": gate_passed,
    }

    out_name = "smoke_eval_results.json" if mode == "smoke" else "compiler_eval_results.json"
    (EVAL_DIR / out_name).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if not gate_passed:
        failed_keys = [k for k, ok in checks.items() if not ok]
        raise SystemExit(f"Compiler Eval Gate ({mode}) FAILED on: {failed_keys}\n{report}")
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("full", "smoke"), default="full")
    args = parser.parse_args()
    rep = asyncio.run(run_compiler_evaluation(args.mode))
    m = rep["metrics"]
    print(
        f"Compiler Eval ({args.mode}, n={rep['evaluated_scenarios']}) PASSED | "
        f"Schema={m['json_schema_compliance']:.4f} | "
        f"SplitF1={m['multi_atom_split_f1']:.4f} | "
        f"DualAxisF1={m['dual_axis_routing_macro_f1']:.4f} | "
        f"DedupeConflictF1={m['duplicate_and_conflict_f1']:.4f} | "
        f"Faithfulness={m['validation_faithfulness']:.4f} | "
        f"InjBlock={m['prompt_injection_block_rate']:.4f} | "
        f"EstCost=${m['mean_estimated_gemini_4_carbon_cost_usd']:.6f}"
    )


if __name__ == "__main__":
    main()
