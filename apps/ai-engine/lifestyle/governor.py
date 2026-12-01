"""Cognitive Load Governor enforcing circadian slot capacity budgets."""

from dataclasses import dataclass
from typing import Literal

AssignedStatus = Literal["active", "incubator"]


@dataclass(frozen=True)
class SlotPlacementDecision:
    """Outcome of checking cognitive load budget for a circadian slot."""

    assigned_status: AssignedStatus
    overflow_routed: bool
    consumes_slot_budget: bool
    reason: str


def consumes_active_slot_budget(primitive_type: str, status: str) -> bool:
    """Return True if an atom occupies one active circadian slot unit."""
    return status == "active" and primitive_type != "mental_model"


def evaluate_slot_placement(
    *,
    primitive_type: str,
    slot_label: str,
    active_count_in_slot: int,
    max_active_capacity: int,
    hype_flagged: bool = False,
) -> SlotPlacementDecision:
    """Route new or approved atoms into `active` or `incubator` per cognitive budget."""
    if max_active_capacity < 1:
        raise ValueError("max_active_capacity must be >= 1")

    if hype_flagged:
        return SlotPlacementDecision(
            assigned_status="incubator",
            overflow_routed=True,
            consumes_slot_budget=False,
            reason=(
                "Flagged for empirical hype/safety review; held in Incubator Queue "
                "until reviewed as a bounded experiment."
            ),
        )

    if primitive_type == "mental_model":
        return SlotPlacementDecision(
            assigned_status="active",
            overflow_routed=False,
            consumes_slot_budget=False,
            reason="Mental model stored in Life Taxonomy without consuming circadian slot budget.",
        )

    if active_count_in_slot >= max_active_capacity:
        return SlotPlacementDecision(
            assigned_status="incubator",
            overflow_routed=True,
            consumes_slot_budget=False,
            reason=(
                f"{slot_label} is at full cognitive capacity "
                f"({active_count_in_slot}/{max_active_capacity} active). "
                "Routed automatically to Incubator Queue."
            ),
        )

    return SlotPlacementDecision(
        assigned_status="active",
        overflow_routed=False,
        consumes_slot_budget=True,
        reason=(
            f"Activated in {slot_label} ({active_count_in_slot + 1}/{max_active_capacity} active)."
        ),
    )
