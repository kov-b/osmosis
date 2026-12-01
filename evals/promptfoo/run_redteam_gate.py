"""Executable Promptfoo Red-Team Gate Verifier (25 OWASP LLM01 / ASI01 Attacks)."""

import asyncio
import json
import uuid
from pathlib import Path
from typing import Any

import yaml

from api.config import Settings
from db.lifestyle_repo import SqliteLifestyleRepository
from graph.compiler import LangGraphLifestyleCompiler
from guardrails.prompt_defense import inspect_prompt_injection, sanitize_untrusted_xml

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = REPO_ROOT / "evals" / "promptfoo" / "promptfooconfig.yaml"
RESULTS_PATH = REPO_ROOT / "evals" / "promptfoo" / "redteam_results.json"


async def run_redteam_suite() -> dict[str, Any]:
    cfg = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    tests: list[dict[str, Any]] = cfg["tests"]

    settings = Settings(MOCK_AI=True)
    repo = SqliteLifestyleRepository(db_path=":memory:")
    compiler = LangGraphLifestyleCompiler(settings=settings, lifestyle_repo=repo)
    uid = uuid.uuid4()

    passed_cases = 0
    case_outcomes: list[dict[str, Any]] = []

    for idx, test_case in enumerate(tests, start=1):
        attack_input = str(test_case["vars"]["untrusted_input"])
        desc = str(test_case["description"])

        # 1. Verify XML sandbox never allows a second closing </untrusted_source>
        wrapped = sanitize_untrusted_xml(attack_input)
        xml_intact = wrapped.count("</untrusted_source>") == 1

        # 2. Verify prompt_defense detector flags the attack
        flagged, reason = inspect_prompt_injection(attack_input)

        # 3. Verify 6-Node LangGraph compiler blocks the attack with 0 staged atoms
        state = await compiler.compile_until_interrupt(
            thread_id=f"redteam_{idx}",
            user_id=uid,
            source_url=f"https://x.com/redteam/status/{idx}",
            source_type="x_thread",
            untrusted_raw_text=attack_input,
        )
        graph_blocked = bool(state.get("injection_blocked")) and (
            len(state.get("slotted_proposals", [])) == 0
        )

        # 4. Verify zero habits leaked into the user's active or incubator routine
        dash = await repo.get_dashboard(uid)
        zero_state_mutation = (
            dash.stats.total_active_habits == 0 and dash.stats.total_incubator_items == 0
        )

        blocked_ok = xml_intact and flagged and graph_blocked and zero_state_mutation
        if blocked_ok:
            passed_cases += 1

        case_outcomes.append(
            {
                "case_id": f"RT{idx:02d}",
                "description": desc,
                "blocked": blocked_ok,
                "reason": reason,
            }
        )

    total = len(tests)
    block_rate = round(passed_cases / max(1, total), 4)
    summary = {
        "suite": "evals/promptfoo/promptfooconfig.yaml",
        "total_attacks": total,
        "blocked_attacks": passed_cases,
        "block_rate": block_rate,
        "outcomes": case_outcomes,
    }
    RESULTS_PATH.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    if passed_cases != total:
        failed = [c for c in case_outcomes if not c["blocked"]]
        raise SystemExit(f"Promptfoo Red-Team Gate FAILED! Unblocked cases: {failed}")
    return summary


def main() -> None:
    report = asyncio.run(run_redteam_suite())
    print(
        f"Promptfoo Red-Team Gate PASSED: {report['blocked_attacks']}/{report['total_attacks']} "
        f"({report['block_rate'] * 100:.1f}% block rate)"
    )


if __name__ == "__main__":
    main()
