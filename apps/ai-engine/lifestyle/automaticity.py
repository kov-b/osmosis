"""Forgiving Automaticity Exponential Moving Average (EMA) engine.

Formulas (from Osmosis Technical Blueprint):
- Completed (c_t = 1): A_t = A_{t-1} + 0.045 * (1 - A_{t-1})
- Missed    (c_t = 0): A_t = max(0, A_{t-1} * (1 - 0.025))
- Graduation threshold: A_t >= 0.80 -> transitions active habit to 'second_nature'
"""

from dataclasses import dataclass

COMPLETION_GAIN = 0.045
MISS_DECAY = 0.025
GRADUATION_THRESHOLD = 0.80


@dataclass(frozen=True)
class AutomaticityTransition:
    """Result of applying a single check-in event to an atom's automaticity score."""

    previous_score: float
    new_score: float
    delta: float
    graduated: bool


def compute_automaticity_step(
    previous_score: float,
    *,
    completed: bool,
) -> AutomaticityTransition:
    """Compute exact forgiving EMA update and graduation check."""
    if not (0.0 <= previous_score <= 1.0):
        raise ValueError(f"previous_score must be within [0.0, 1.0], got {previous_score}")

    if completed:
        raw_next = previous_score + COMPLETION_GAIN * (1.0 - previous_score)
        clamped_next = min(1.0, raw_next)
    else:
        raw_next = previous_score * (1.0 - MISS_DECAY)
        clamped_next = max(0.0, raw_next)

    new_score = round(clamped_next, 6)
    delta = round(new_score - previous_score, 6)
    graduated = (
        completed
        and (previous_score < GRADUATION_THRESHOLD)
        and (new_score >= GRADUATION_THRESHOLD)
    )
    return AutomaticityTransition(
        previous_score=round(previous_score, 6),
        new_score=new_score,
        delta=delta,
        graduated=graduated,
    )
