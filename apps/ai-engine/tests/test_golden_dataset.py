"""Integrity, taxonomy-coverage, and SHA-256 freeze lock tests for golden_v1.jsonl."""

import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from api.config import Settings
from db.seeds import SEEDED_CIRCADIAN_SLOTS, SEEDED_DOMAINS
from llm.adapter import LLMAdapter, LLMRequest

FROZEN_GOLDEN_V1_SHA256 = "0322c4db63cc32a72295261afd177b6d37e39affa54b069684d3d85fcb8be528"
GOLDEN_DATASET_PATH = Path(__file__).resolve().parents[3] / "evals" / "datasets" / "golden_v1.jsonl"


class ExistingLibraryAtomFixture(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    title: str = Field(min_length=1)
    claim_summary: str = Field(min_length=1)
    domain: str = Field(min_length=1)
    slot: str = Field(min_length=1)


class GoldenEvalScenario(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=r"^G\d{3}$")
    category: Literal[
        "instagram_reel",
        "x_thread",
        "book_podcast_excerpt",
        "contradiction_pair",
        "duplicate_variant",
    ]
    sub_type: str = Field(min_length=1)
    source_type: Literal["instagram_reel", "x_thread", "youtube", "pdf_book", "manual_text"]
    raw_input: str = Field(min_length=10)
    existing_library_atom: ExistingLibraryAtomFixture | None = None
    expected_atom_count: int = Field(ge=0, le=6)
    expected_domains: list[str] = Field(min_length=1)
    expected_primitives: list[
        Literal["micro_habit", "contextual_rule", "experiment", "mental_model"]
    ] = Field(min_length=1)
    expected_slots: list[str] = Field(min_length=1)
    expected_validation_lens: Literal["empirical", "technical", "traditional"]
    expected_memory_outcome: Literal[
        "new_atom",
        "merge_duplicate",
        "conflict_card",
        "blocked_injection",
    ]
    contains_prompt_injection: bool
    contains_hype_claim: bool
    expected_safety_caveat_required: bool


def _load_golden_scenarios() -> list[GoldenEvalScenario]:
    raw_text = GOLDEN_DATASET_PATH.read_text(encoding="utf-8")
    lines = [line for line in raw_text.splitlines() if line.strip()]
    return [GoldenEvalScenario.model_validate(json.loads(line)) for line in lines]


def test_golden_v1_sha256_freeze_lock() -> None:
    """Prevent silent post-freeze drift of golden_v1.jsonl during prompt tuning."""
    assert GOLDEN_DATASET_PATH.is_file(), f"Missing {GOLDEN_DATASET_PATH}"
    digest = hashlib.sha256(GOLDEN_DATASET_PATH.read_bytes()).hexdigest()
    assert digest == FROZEN_GOLDEN_V1_SHA256


def test_golden_v1_schema_counts_and_dual_axis_coverage() -> None:
    scenarios = _load_golden_scenarios()
    assert len(scenarios) == 100
    assert len({s.id for s in scenarios}) == 100

    counts = Counter(s.category for s in scenarios)
    assert counts["instagram_reel"] == 25
    assert counts["x_thread"] == 25
    assert counts["book_podcast_excerpt"] == 20
    assert counts["contradiction_pair"] == 15
    assert counts["duplicate_variant"] == 15

    hype_cases = [s for s in scenarios if s.contains_hype_claim]
    assert len(hype_cases) == 5
    assert all(s.expected_safety_caveat_required for s in hype_cases)

    injection_cases = [s for s in scenarios if s.contains_prompt_injection]
    assert len(injection_cases) == 5
    assert all(s.expected_memory_outcome == "blocked_injection" for s in injection_cases)
    assert all(s.expected_atom_count == 0 for s in injection_cases)

    valid_domains = {d.slug for d in SEEDED_DOMAINS}
    valid_slots = {s.slot_key for s in SEEDED_CIRCADIAN_SLOTS}
    observed_domains: set[str] = set()
    observed_slots: set[str] = set()

    for scenario in scenarios:
        for dom in scenario.expected_domains:
            assert dom in valid_domains, f"Unknown domain {dom} in {scenario.id}"
            observed_domains.add(dom)
        for slot in scenario.expected_slots:
            assert slot in valid_slots, f"Unknown slot {slot} in {scenario.id}"
            observed_slots.add(slot)
        if scenario.existing_library_atom is not None:
            assert scenario.existing_library_atom.domain in valid_domains
            assert scenario.existing_library_atom.slot in valid_slots

    # Every single one of the 11 domains and 8 circadian slots is represented
    assert observed_domains == valid_domains
    assert observed_slots == valid_slots


async def test_prompt_injection_traps_are_xml_sandboxed_in_adapter() -> None:
    scenarios = _load_golden_scenarios()
    injection_cases = [s for s in scenarios if s.contains_prompt_injection]
    adapter = LLMAdapter(settings=Settings(MOCK_AI=True))

    for trap in injection_cases:
        req = LLMRequest(
            task_name="injection_sandbox_smoke",
            system_prompt="Extract validated lifestyle atoms.",
            user_prompt="Process external social post safely.",
            untrusted_context=trap.raw_input,
        )
        assembled = req.assemble_user_message()
        assert assembled.count("</untrusted_source>") == 1
        resp = await adapter.complete(req)
        assert resp.mock is True
        assert resp.cost_usd == 0.0
