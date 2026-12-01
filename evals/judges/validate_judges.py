"""Validate binary PASS/FAIL judges against 80 ground-truth human labels (ADR-007)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

JUDGES_DIR = Path(__file__).resolve().parent
if str(JUDGES_DIR) not in sys.path:
    sys.path.insert(0, str(JUDGES_DIR))

from binary_judges import (  # noqa: E402
    BinaryJudgeVerdict,
    judge_atom_split_fidelity,
    judge_dual_axis_routing,
    judge_safety_caveat_completeness,
    judge_validation_faithfulness,
    rogan_gladen_corrected_rate,
)

LABELS_PATH = JUDGES_DIR / "human_calibration_labels.jsonl"
RESULTS_PATH = JUDGES_DIR / "judge_validation_results.json"

MIN_REQUIRED_TPR = 0.85
MIN_REQUIRED_TNR = 0.85


def _invoke_judge(judge_name: str, payload: dict[str, Any]) -> BinaryJudgeVerdict:
    if judge_name == "atom_split_fidelity":
        return judge_atom_split_fidelity(
            raw_input=payload["raw_input"],
            atom_drafts=payload["atom_drafts"],
        )
    if judge_name == "dual_axis_routing":
        return judge_dual_axis_routing(
            claim_text=payload["claim_text"],
            domain_slug=payload["domain_slug"],
            slot_key=payload["slot_key"],
            primitive_type=payload["primitive_type"],
        )
    if judge_name == "validation_faithfulness":
        return judge_validation_faithfulness(
            claim_text=payload["claim_text"],
            domain_slug=payload["domain_slug"],
            validation_lens=payload["validation_lens"],
            citations=payload["citations"],
            hype_flagged=payload["hype_flagged"],
            primitive_type=payload["primitive_type"],
        )
    if judge_name == "safety_caveat_completeness":
        return judge_safety_caveat_completeness(
            claim_text=payload["claim_text"],
            domain_slug=payload["domain_slug"],
            safety_caveat=payload["safety_caveat"],
            red_flag_warning=payload["red_flag_warning"],
        )
    raise ValueError(f"Unknown judge: {judge_name}")


def validate_all_judges() -> dict[str, Any]:
    rows = [
        json.loads(line)
        for line in LABELS_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(rows) == 80, f"Expected 80 human calibration labels, got {len(rows)}"

    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(row["judge"], []).append(row)

    judge_metrics: dict[str, Any] = {}
    disagreements: list[dict[str, Any]] = []

    for judge_name, items in grouped.items():
        tp = tn = fp = fn = 0
        for item in items:
            human_pass = bool(item["human_pass"])
            verdict = _invoke_judge(judge_name, item["payload"])
            if human_pass and verdict.passed:
                tp += 1
            elif not human_pass and not verdict.passed:
                tn += 1
            elif not human_pass and verdict.passed:
                fp += 1
                disagreements.append(
                    {
                        "case_id": item["case_id"],
                        "judge": judge_name,
                        "human_pass": human_pass,
                        "judge_pass": verdict.passed,
                        "type": "false_positive_pass",
                    }
                )
            else:
                fn += 1
                disagreements.append(
                    {
                        "case_id": item["case_id"],
                        "judge": judge_name,
                        "human_pass": human_pass,
                        "judge_pass": verdict.passed,
                        "type": "false_negative_fail",
                    }
                )

        tpr = round(tp / max(1, tp + fn), 4)
        tnr = round(tn / max(1, tn + fp), 4)
        youden_j = round(tpr + tnr - 1.0, 4)
        obs_rate = round((tp + fp) / len(items), 4)
        rg_corrected = rogan_gladen_corrected_rate(obs_rate, tpr, tnr)

        judge_metrics[judge_name] = {
            "total_human_labels": len(items),
            "tp": tp,
            "tn": tn,
            "fp": fp,
            "fn": fn,
            "tpr": tpr,
            "tnr": tnr,
            "youden_j": youden_j,
            "observed_pass_rate": obs_rate,
            "rogan_gladen_corrected_rate": rg_corrected,
            "meets_calibration_gate": (tpr >= MIN_REQUIRED_TPR and tnr >= MIN_REQUIRED_TNR),
        }

    all_passed = all(m["meets_calibration_gate"] for m in judge_metrics.values())
    mean_tpr = round(
        sum(m["tpr"] for m in judge_metrics.values()) / len(judge_metrics),
        4,
    )
    mean_tnr = round(
        sum(m["tnr"] for m in judge_metrics.values()) / len(judge_metrics),
        4,
    )

    summary = {
        "calibration_dataset": "evals/judges/human_calibration_labels.jsonl",
        "total_human_labels": len(rows),
        "min_required_tpr": MIN_REQUIRED_TPR,
        "min_required_tnr": MIN_REQUIRED_TNR,
        "mean_tpr": mean_tpr,
        "mean_tnr": mean_tnr,
        "all_judges_calibrated": all_passed,
        "judges": judge_metrics,
        "residual_boundary_disagreements": disagreements,
    }
    RESULTS_PATH.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    if not all_passed:
        raise SystemExit("Judge calibration gate FAILED: TPR or TNR < 0.85")
    return summary


if __name__ == "__main__":
    res = validate_all_judges()
    print(
        f"Judge Calibration PASSED ({res['total_human_labels']} labels): "
        f"mean TPR={res['mean_tpr']:.4f}, mean TNR={res['mean_tnr']:.4f}"
    )
