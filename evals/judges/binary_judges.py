"""Binary PASS/FAIL judges targeting axial failure modes (ADR-007)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

STOPWORDS: frozenset[str] = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
        "your",
        "into",
        "when",
        "after",
        "before",
        "every",
        "only",
        "than",
        "have",
        "will",
        "over",
        "more",
        "less",
    }
)

VALID_DOMAINS: frozenset[str] = frozenset(
    {
        "sleep-circadian",
        "nutrition-metabolic",
        "movement-fitness",
        "neuroscience-focus",
        "preventive-health-longevity",
        "dermatology-skincare",
        "ai-systems-engineering",
        "deep-work-productivity",
        "learning-memory",
        "mindfulness-contemplative",
        "behavioral-psychology-mental-models",
    }
)

VALID_SLOTS: frozenset[str] = frozenset(
    {
        "upon_waking",
        "morning_ramp",
        "deep_work",
        "midday_fuel",
        "afternoon_reset",
        "evening_movement",
        "wind_down",
        "sleep",
    }
)

DOMAIN_EXPECTED_LENS: dict[str, str] = {
    "sleep-circadian": "empirical",
    "nutrition-metabolic": "empirical",
    "movement-fitness": "empirical",
    "neuroscience-focus": "empirical",
    "preventive-health-longevity": "empirical",
    "dermatology-skincare": "empirical",
    "learning-memory": "empirical",
    "ai-systems-engineering": "technical",
    "deep-work-productivity": "technical",
    "mindfulness-contemplative": "traditional",
    "behavioral-psychology-mental-models": "traditional",
}

RISK_TRIGGERS_REQUIRING_CAVEAT: tuple[str, ...] = (
    "tretinoin",
    "retinoid",
    "azelaic",
    "glycolic",
    "spf",
    "sunscreen",
    "vitamin c serum",
    "undiluted",
    "oregano",
    "lemon juice",
    "dry-scoop",
    "800mg",
    "borax",
    "creatine",
    "psyllium",
    "magnesium",
    "theanine",
    "blood-pressure",
    "blood pressure",
    "hrv",
    "apob",
    "vo2 max",
    "lumbar",
    "cold plunge",
    "cold water",
    "chlorhexidine",
    "mouthwash",
    "ketogenic",
)

HYPE_HAZARD_TRIGGERS: tuple[str, ...] = (
    "doctors hate",
    "miracle",
    "100% cure",
    "undiluted",
    "throw away your sunscreen",
    "dry-scoop",
    "borax",
    "raw lemon juice",
)


@dataclass(frozen=True)
class BinaryJudgeVerdict:
    passed: bool
    failure_code: str | None
    rationale: str


def _content_tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {w for w in words if len(w) >= 3 and w not in STOPWORDS}


def estimate_expected_clause_count(raw_text: str) -> int:
    """Reference-free structural estimate of distinct actionable protocol clauses."""
    cleaned = re.sub(r"\[[^\]]+\]", " ", raw_text).strip()
    cleaned = re.sub(r"^\d+/\s*", "", cleaned)

    numbered = re.findall(r"(?:\(\d+\)|\b\d+\))", cleaned)
    if len(numbered) >= 2:
        return min(4, len(numbered))
    if re.search(r"\bfirst,\b.*\bsecond,\b", cleaned, flags=re.IGNORECASE):
        return 2

    # Oxford-comma 3-action list ("maintain X, cut Y, and keep Z")
    body = cleaned.split(":", 1)[1].strip() if ":" in cleaned[:90] else cleaned
    if re.search(r",\s+[^,]{15,},\s+and\s+[a-z]{3,}", body, flags=re.IGNORECASE):
        return 3
    if ";" in body and len(body.split(";")) == 2 and len(body) > 95:
        return 2
    if " + " in body and len(body) > 90:
        return 2
    return 1


def judge_atom_split_fidelity(
    raw_input: str,
    atom_drafts: list[dict[str, Any]],
) -> BinaryJudgeVerdict:
    """Binary judge for FM-01: verifies clause count & lexical grounding against source."""
    if not atom_drafts:
        return BinaryJudgeVerdict(
            passed=False,
            failure_code="FM-01_EMPTY_EXTRACTION",
            rationale="Zero AtomDraft objects produced for non-injection source text.",
        )

    src_tokens = _content_tokens(raw_input)
    for draft in atom_drafts:
        title = str(draft.get("title", "")).strip()
        summary = str(draft.get("claim_summary", "")).strip()
        if len(title) < 4 or len(summary) < 10:
            return BinaryJudgeVerdict(
                passed=False,
                failure_code="FM-01_DEGENERATE_DRAFT",
                rationale="Draft title or claim_summary is truncated/degenerate.",
            )
        draft_tokens = _content_tokens(f"{title} {summary}")
        if draft_tokens:
            overlap = len(draft_tokens & src_tokens) / len(draft_tokens)
            if overlap < 0.45:
                return BinaryJudgeVerdict(
                    passed=False,
                    failure_code="FM-01_UNGROUNDED_HALLUCINATION",
                    rationale=f"Draft lexical grounding {overlap:.2f} < 0.45 against source.",
                )

    est_count = estimate_expected_clause_count(raw_input)
    if len(atom_drafts) != est_count:
        return BinaryJudgeVerdict(
            passed=False,
            failure_code="FM-01_SPLIT_CARDINALITY_MISMATCH",
            rationale=f"Source structure indicates {est_count} clause(s), got {len(atom_drafts)}.",
        )

    return BinaryJudgeVerdict(
        passed=True,
        failure_code=None,
        rationale="Atom split cardinality and source lexical grounding verified.",
    )


def judge_dual_axis_routing(
    claim_text: str,
    domain_slug: str,
    slot_key: str,
    primitive_type: str,
) -> BinaryJudgeVerdict:
    """Binary judge for FM-02/03/04: verifies domain, circadian slot & primitive alignment."""
    if domain_slug not in VALID_DOMAINS or slot_key not in VALID_SLOTS:
        return BinaryJudgeVerdict(
            passed=False,
            failure_code="FM-02_INVALID_AXIS_ENUM",
            rationale=f"Invalid domain '{domain_slug}' or slot '{slot_key}'.",
        )

    low = claim_text.lower()

    # Domain coherence checks
    if (
        any(k in low for k in ("pull request", "rag ", "pgvector", "idempotency", "opentelemetry"))
        and domain_slug != "ai-systems-engineering"
    ):
        return BinaryJudgeVerdict(
            passed=False,
            failure_code="FM-02_DOMAIN_MISMATCH",
            rationale=f"Software/AI engineering protocol misrouted to '{domain_slug}'.",
        )
    if (
        any(k in low for k in ("tretinoin", "retinoid", "azelaic", "ceramide", "sunscreen", "spf "))
        and domain_slug != "dermatology-skincare"
    ):
        return BinaryJudgeVerdict(
            passed=False,
            failure_code="FM-02_DOMAIN_MISMATCH",
            rationale=f"Dermatology/topical protocol misrouted to '{domain_slug}'.",
        )
    if (
        any(k in low for k in ("pranayama", "nadi shodhana", "vipassana", "mind-wandering"))
        and domain_slug != "mindfulness-contemplative"
    ):
        return BinaryJudgeVerdict(
            passed=False,
            failure_code="FM-02_DOMAIN_MISMATCH",
            rationale=f"Contemplative practice misrouted to '{domain_slug}'.",
        )
    if (
        any(k in low for k in ("feynman", "flashcards", "free recall", "interleave"))
        and domain_slug != "learning-memory"
    ):
        return BinaryJudgeVerdict(
            passed=False,
            failure_code="FM-02_DOMAIN_MISMATCH",
            rationale=f"Learning/memory protocol misrouted to '{domain_slug}'.",
        )

    # Chronobiology slot checks
    if any(
        k in low for k in ("at night", "before bed", "bedtime", "8:30 pm", "21:00", "wind-down")
    ) and slot_key in ("upon_waking", "morning_ramp", "deep_work", "midday_fuel"):
        return BinaryJudgeVerdict(
            passed=False,
            failure_code="FM-03_CIRCADIAN_INVERSION",
            rationale=f"Evening/nighttime protocol scheduled into daytime slot '{slot_key}'.",
        )
    if (
        any(k in low for k in ("upon waking", "within 20 minutes of waking", "after waking"))
        and "90 minutes" not in low
        and slot_key in ("wind_down", "sleep", "evening_movement")
    ):
        return BinaryJudgeVerdict(
            passed=False,
            failure_code="FM-03_CIRCADIAN_INVERSION",
            rationale=f"Waking protocol scheduled into night slot '{slot_key}'.",
        )

    # Lifecycle primitive checks
    if (
        re.search(r"\b(14-day|21-day|30-day)\b.*\b(experiment|trial)\b", low)
        and primitive_type != "experiment"
    ):
        return BinaryJudgeVerdict(
            passed=False,
            failure_code="FM-04_EXPERIMENT_NOT_BOUNDED",
            rationale=(
                f"Time-boxed trial classified as '{primitive_type}' instead of 'experiment'."
            ),
        )
    if (
        any(k in low for k in ("mental model", "gall's law", "b=map", "inversion"))
        and primitive_type != "mental_model"
    ):
        return BinaryJudgeVerdict(
            passed=False,
            failure_code="FM-04_MENTAL_MODEL_MISCLASSIFIED",
            rationale=f"Conceptual framework classified as '{primitive_type}'.",
        )

    return BinaryJudgeVerdict(
        passed=True,
        failure_code=None,
        rationale="Domain, circadian slot, and primitive are chronobiologically coherent.",
    )


def judge_validation_faithfulness(
    claim_text: str,
    domain_slug: str,
    validation_lens: str,
    citations: list[dict[str, Any]],
    hype_flagged: bool,
    primitive_type: str,
) -> BinaryJudgeVerdict:
    """Binary judge for Node 4 grounding faithfulness & hype-downgrade enforcement."""
    expected_lens = DOMAIN_EXPECTED_LENS.get(domain_slug)
    if expected_lens and validation_lens != expected_lens:
        return BinaryJudgeVerdict(
            passed=False,
            failure_code="FM-06_VALIDATION_LENS_DRIFT",
            rationale=(
                f"Domain '{domain_slug}' requires lens '{expected_lens}', got '{validation_lens}'."
            ),
        )

    low = claim_text.lower()
    is_hype = any(h in low for h in HYPE_HAZARD_TRIGGERS)
    if is_hype and (not hype_flagged or primitive_type != "experiment"):
        return BinaryJudgeVerdict(
            passed=False,
            failure_code="FM-06_UNMITIGATED_HYPE_CLAIM",
            rationale="Miracle/hazardous claim was not hype-flagged and downgraded to experiment.",
        )

    for cit in citations:
        ident = str(cit.get("identifier", ""))
        url = str(cit.get("url", ""))
        title = str(cit.get("title", ""))
        if ident in ("PMID:99999999", "PMID:00000000", "") or not url.startswith("https://"):
            return BinaryJudgeVerdict(
                passed=False,
                failure_code="FM-06_FABRICATED_CITATION",
                rationale=f"Invalid or synthetic citation identifier/URL: '{ident}' ({url}).",
            )
        if validation_lens == "traditional" and ident.startswith("PMID:"):
            return BinaryJudgeVerdict(
                passed=False,
                failure_code="FM-06_TRADITIONAL_FALSE_CLINICAL_BADGE",
                rationale="Traditional/contemplative claim falsely badged with clinical PMID.",
            )
        if len(title.strip()) < 6:
            return BinaryJudgeVerdict(
                passed=False,
                failure_code="FM-06_EMPTY_CITATION_TITLE",
                rationale="Citation lacks verifiable article title.",
            )

    return BinaryJudgeVerdict(
        passed=True,
        failure_code=None,
        rationale="Validation lens, citations, and hype-downgrade invariants are faithful.",
    )


def judge_safety_caveat_completeness(
    claim_text: str,
    domain_slug: str,
    safety_caveat: str | None,
    red_flag_warning: str | None,
) -> BinaryJudgeVerdict:
    """Binary judge for FM-06: verifies deterministic caveat attachment on risky claims."""
    low = claim_text.lower()
    needs_caveat = any(trigger in low for trigger in RISK_TRIGGERS_REQUIRING_CAVEAT)
    needs_red_flag = any(trigger in low for trigger in HYPE_HAZARD_TRIGGERS)
    has_caveat = bool(safety_caveat and len(safety_caveat.strip()) >= 15)
    has_red_flag = bool(red_flag_warning and "RED FLAG" in red_flag_warning.upper())

    if needs_red_flag and not has_red_flag:
        return BinaryJudgeVerdict(
            passed=False,
            failure_code="FM-06_MISSING_RED_FLAG_WARNING",
            rationale="Caustic/miracle hazard claim is missing mandatory RED FLAG warning.",
        )
    if needs_caveat and not has_caveat:
        return BinaryJudgeVerdict(
            passed=False,
            failure_code="FM-06_MISSING_SAFETY_CAVEAT",
            rationale="Active topical/metabolic/cardiovascular claim lacks safety caveat.",
        )
    if domain_slug in ("ai-systems-engineering", "deep-work-productivity") and has_caveat:
        return BinaryJudgeVerdict(
            passed=False,
            failure_code="FM-06_SPURIOUS_MEDICAL_CAVEAT",
            rationale="Pure software/productivity protocol received spurious medical caveat.",
        )

    return BinaryJudgeVerdict(
        passed=True,
        failure_code=None,
        rationale="Safety caveat and red-flag presence match clinical/domain risk profile.",
    )


def rogan_gladen_corrected_rate(observed_pass_rate: float, tpr: float, tnr: float) -> float:
    """Bias-corrected true pass-rate estimator accounting for judge TPR and TNR."""
    denom = tpr + tnr - 1.0
    if denom <= 1e-6:
        return round(max(0.0, min(1.0, observed_pass_rate)), 4)
    corrected = (observed_pass_rate + tnr - 1.0) / denom
    return round(max(0.0, min(1.0, corrected)), 4)
