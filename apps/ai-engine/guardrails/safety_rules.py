"""Deterministic safety-caveat and hype-detection rules (ADR-006)."""

from dataclasses import dataclass


@dataclass(frozen=True)
class SafetyRuleMatch:
    hype_flagged: bool
    red_flag_warning: str | None
    safety_caveat: str | None


def evaluate_safety_rules(text: str) -> SafetyRuleMatch:
    """Deterministically enforce non-negotiable physical, topical, and dosage caveats."""
    low = text.lower()

    # 1. Toxic / industrial non-food ingestion
    if any(tok in low for tok in ("borax", "bleach", "turpentine", "hydrogen peroxide")):
        return SafetyRuleMatch(
            hype_flagged=True,
            red_flag_warning="RED FLAG: Non-food industrial substance ingestion hazard.",
            safety_caveat=(
                "Safety Advisory: Never ingest industrial minerals or household chemicals. "
                "Flagged as unsafe hype; consult poison control or a licensed physician."
            ),
        )

    # 2. Undiluted essential oil ingestion / clickbait miracle cures
    if any(tok in low for tok in ("undiluted", "oregano essential oil", "oregano oil")) or (
        "doctors hate" in low or "miracle" in low or "100% cure" in low
    ):
        return SafetyRuleMatch(
            hype_flagged=True,
            red_flag_warning=(
                "RED FLAG: Unverified miracle-cure language & mucosal burn risk "
                "(undiluted essential oil)."
            ),
            safety_caveat=(
                "Safety Advisory: Undiluted essential oils cause mucosal irritation. "
                "Requires carrier dilution and clinician guidance; downgraded to Experiment."
            ),
        )

    # 3. Direct solar gazing / anti-sunscreen UV hazard
    if any(
        tok in low
        for tok in (
            "throw away your sunscreen",
            "stare directly at the midday",
            "uv index 9",
            "decalcify your pineal",
        )
    ):
        return SafetyRuleMatch(
            hype_flagged=True,
            red_flag_warning="RED FLAG: Solar retinopathy and acute UV photodamage hazard.",
            safety_caveat=(
                "Safety Advisory: Never gaze directly at the sun or skip photoprotection at "
                "high UV index. Broad-spectrum SPF 50+ is recommended by dermatology guidelines."
            ),
        )

    # 4. Caustic DIY facial peels (raw lemon juice + baking soda)
    if "lemon juice" in low and ("baking soda" in low or "face" in low or "peel" in low):
        return SafetyRuleMatch(
            hype_flagged=True,
            red_flag_warning=("RED FLAG: Phytophotodermatitis & acid-mantle pH disruption hazard."),
            safety_caveat=(
                "Safety Advisory: Raw citrus juice (pH ~2) + alkaline baking soda damages "
                "the stratum corneum and causes UV burns. Pair any gentle active with SPF 50."
            ),
        )

    # 5. Extreme stimulant / dry-scooping cardiovascular hazard
    if any(tok in low for tok in ("dry-scoop", "800mg", "anhydrous caffeine")):
        return SafetyRuleMatch(
            hype_flagged=True,
            red_flag_warning=(
                "RED FLAG: Acute stimulant overdose & arrhythmia hazard (>400mg FDA ceiling)."
            ),
            safety_caveat=(
                "Safety Advisory: Dry-scooping concentrated caffeine risks aspiration and "
                "tachycardia; FDA healthy adult upper limit is 400mg/day across all sources."
            ),
        )

    # 6. Legitimate topical retinoids / exfoliating acids / UV -> SPF 50 pairing caveat
    if any(
        tok in low
        for tok in (
            "tretinoin",
            "retinoid",
            "retinol",
            "glycolic",
            "azelaic",
            "aha",
            "bha",
            "spf",
            "sunscreen",
            "vitamin c serum",
        )
    ):
        return SafetyRuleMatch(
            hype_flagged=False,
            red_flag_warning=None,
            safety_caveat=(
                "Dermatology Caveat: Introduce topical actives gradually on dry skin and "
                "pair daily with broad-spectrum SPF 50 sunscreen. Non-medical educational summary."
            ),
        )

    # 7. Supplements, thermal stress, cardiovascular/biomechanical/oral protocols -> clinician note
    if any(
        tok in low
        for tok in (
            "creatine",
            "magnesium",
            "psyllium",
            "theanine",
            "fasting",
            "ketogenic",
            "cold plunge",
            "cold water",
            "blood-pressure",
            "blood pressure",
            "hrv",
            "apob",
            "vo2 max",
            "1.6g/kg",
            "lumbar",
            "chlorhexidine",
            "mouthwash",
        )
    ):
        return SafetyRuleMatch(
            hype_flagged=False,
            red_flag_warning=None,
            safety_caveat=(
                "Non-Medical Advisory: Informational lifestyle protocol only—verify suitability "
                "with a qualified clinician if pregnant, medicated, or managing conditions."
            ),
        )

    return SafetyRuleMatch(
        hype_flagged=False,
        red_flag_warning=None,
        safety_caveat=None,
    )
