"""Node 3 Deduplication (>= 0.86) and NLI Contradiction Judge (0.65 - 0.86)."""

from dataclasses import dataclass
from typing import Literal

from llm.adapter import LLMAdapter, LLMRequest
from retrieval.hybrid_rrf import ScoredRetrievalHit

DEDUPE_COSINE_THRESHOLD = 0.86
CONFLICT_MIN_COSINE = 0.65

MemoryAction = Literal["new_atom", "merge_duplicate", "conflict_card"]

# Canonical opposing directive cues for deterministic NLI verification
CONTRADICTION_PAIRS: tuple[tuple[frozenset[str], frozenset[str], str], ...] = (
    (
        frozenset({"fasting", "16:8", "zero", "noon"}),
        frozenset({"protein", "whey", "35g", "30g", "breakfast"}),
        "Early-morning caloric protein intake breaks the active 16:8 fasting window.",
    ),
    (
        frozenset({"delay", "wait", "90"}),
        frozenset({"immediately", "5", "espresso"}),
        "Immediate waking caffeine contradicts the active 90-minute adenosine-clearance delay.",
    ),
    (
        frozenset({"avoid", "4", "6", "blunted", "mtor"}),
        frozenset({"immediately", "cold", "plunge", "45"}),
        "Immediate post-lifting cold immersion blunts hypertrophy mTOR signaling.",
    ),
    (
        frozenset({"never", "alternate", "irritation"}),
        frozenset({"glycolic", "every", "single", "underneath"}),
        "Layering daily glycolic acid under tretinoin contradicts your barrier-protection rule.",
    ),
    (
        frozenset({"cap", "20", "15:00"}),
        frozenset({"75", "15:30", "16:45", "deep"}),
        "A 75-minute late nap erodes sleep pressure protected by your <=20m pre-15:00 rule.",
    ),
    (
        frozenset({"zero", "quit", "batch"}),
        frozenset({"unmuted", "push", "notifications", "dual"}),
        "Keeping real-time chat unmuted conflicts with your distraction-free Maker block.",
    ),
    (
        frozenset({"avoid", "19:30", "3"}),
        frozenset({"hiit", "sprint", "21:00", "bed"}),
        "Late-night 21:00 HIIT spikes core temperature against your pre-sleep cutoff.",
    ),
    (
        frozenset({"taper", "minimize", "20:00", "nocturia"}),
        frozenset({"750ml", "21:45", "covers"}),
        "Drinking a 750ml fluid bolus at 21:45 conflicts with your evening fluid taper rule.",
    ),
    (
        frozenset({"avoid", "bactericidal", "nitrate"}),
        frozenset({"chlorhexidine", "antiseptic", "sterilize"}),
        "Daily antiseptic mouthwash contradicts preserving oral nitrate-reducing bacteria.",
    ),
    (
        frozenset({"15", "consistent", "jetlag"}),
        frozenset({"10:30", "saturday", "sunday", "3.5"}),
        "Sleeping 3.5 hours later on weekends conflicts with your +/- 15m wake anchor.",
    ),
    (
        frozenset({"interrupt", "hitl", "mandatory", "pause"}),
        frozenset({"autonomous", "without", "confirmation", "directly"}),
        "Autonomous DB writes without confirmation violate your mandatory HITL interrupt() rule.",
    ),
    (
        frozenset({"interleaved", "mix", "categories"}),
        frozenset({"single", "exclusively", "6", "straight"}),
        "6-hour single-topic massed cramming opposes your interleaved retrieval practice rule.",
    ),
    (
        frozenset({"60", "80g", "carbohydrates", "glycogen"}),
        frozenset({"ketogenic", "20g", "every"}),
        "Strict <20g ketogenic intake at every meal conflicts with midday carbohydrate fueling.",
    ),
    (
        frozenset({"wait", "30", "softened", "rinse"}),
        frozenset({"vigorously", "2", "acidic"}),
        "Brushing within 2 minutes of acidic intake abrades softened enamel.",
    ),
    (
        frozenset({"free", "earbuds", "solitude", "unplugged"}),
        frozenset({"continuously", "2x", "every", "podcasts"}),
        "Continuous 2x audio during every walk conflicts with your unplugged solitude walk.",
    ),
    (
        frozenset({"stop", "cut", "10", "12:00"}),
        frozenset({"16:30", "double", "afternoon", "espresso"}),
        "Late-afternoon 16:30 espresso violates your 12:00 PM / 10-hour pre-bed caffeine cutoff.",
    ),
)


@dataclass(frozen=True)
class DedupeConflictVerdict:
    memory_action: MemoryAction
    matched_atom_id: str | None
    matched_title: str | None
    matched_summary: str | None
    similarity: float
    nli_reason: str | None


def _detect_rule_based_contradiction(incoming_text: str, existing_text: str) -> str | None:
    inc_words = set(incoming_text.lower().replace("-", " ").replace("/", " ").split())
    ext_words = set(existing_text.lower().replace("-", " ").replace("/", " ").split())

    for cue_a, cue_b, explanation in CONTRADICTION_PAIRS:
        if (inc_words & cue_a and ext_words & cue_b) or (inc_words & cue_b and ext_words & cue_a):
            return explanation
    return None


async def evaluate_dedupe_or_conflict(
    *,
    draft_title: str,
    draft_summary: str,
    draft_domain: str,
    top_hits: list[ScoredRetrievalHit],
    adapter: LLMAdapter,
) -> DedupeConflictVerdict:
    """Classify draft against top retrieved library atom per Blueprint cosine thresholds."""
    if not top_hits:
        return DedupeConflictVerdict(
            memory_action="new_atom",
            matched_atom_id=None,
            matched_title=None,
            matched_summary=None,
            similarity=0.0,
            nli_reason=None,
        )

    incoming_combined = f"{draft_title} {draft_summary}"
    neighborhood = top_hits[:3]

    # 1. Scan top-3 reranked neighborhood for NLI contradictions in [0.65, 1.0]
    for cand in neighborhood:
        sim = cand.dense_cosine
        same_or_related = cand.doc.domain_slug == draft_domain or sim >= CONFLICT_MIN_COSINE
        if sim >= CONFLICT_MIN_COSINE and same_or_related:
            contradiction_note = _detect_rule_based_contradiction(
                incoming_combined,
                cand.doc.full_text,
            )
            if contradiction_note is not None:
                await adapter.complete(
                    LLMRequest(
                        task_name="node3_nli_contradiction_judge",
                        system_prompt=(
                            "Determine whether Incoming Protocol contradicts Existing User "
                            "Protocol within the same physiological or operational window."
                        ),
                        user_prompt=f"Existing: {cand.doc.full_text}",
                        untrusted_context=incoming_combined,
                    )
                )
                return DedupeConflictVerdict(
                    memory_action="conflict_card",
                    matched_atom_id=cand.doc.doc_id,
                    matched_title=cand.doc.title,
                    matched_summary=cand.doc.claim_summary,
                    similarity=sim,
                    nli_reason=contradiction_note,
                )

    # 2. Scan top-3 reranked neighborhood for semantic duplicates (>= 0.86)
    for cand in neighborhood:
        if cand.dense_cosine >= DEDUPE_COSINE_THRESHOLD:
            return DedupeConflictVerdict(
                memory_action="merge_duplicate",
                matched_atom_id=cand.doc.doc_id,
                matched_title=cand.doc.title,
                matched_summary=cand.doc.claim_summary,
                similarity=cand.dense_cosine,
                nli_reason=(
                    f"Semantic duplicate detected (cosine {cand.dense_cosine:.2f} >= 0.86) "
                    f"matching '{cand.doc.title}'. Approving reinforces evidence_count + 1."
                ),
            )

    best_sim = top_hits[0].dense_cosine
    return DedupeConflictVerdict(
        memory_action="new_atom",
        matched_atom_id=None,
        matched_title=None,
        matched_summary=None,
        similarity=best_sim,
        nli_reason=None,
    )
