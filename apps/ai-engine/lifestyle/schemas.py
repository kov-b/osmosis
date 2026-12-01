"""Strict Pydantic v2 request/response contracts for Phase 1 Lifestyle APIs."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

PrimitiveType = Literal["micro_habit", "contextual_rule", "experiment", "mental_model"]
ValidationLens = Literal["empirical", "technical", "traditional"]
AtomStatus = Literal[
    "pending_triage",
    "active",
    "incubator",
    "second_nature",
    "archived",
    "rejected",
]


class AtomOut(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: uuid.UUID
    title: str
    claim_summary: str
    anchor_cue: str | None
    primitive_type: PrimitiveType
    status: AtomStatus
    domain_slug: str
    domain_name: str
    validation_lens: ValidationLens
    slot_key: str | None
    slot_label: str | None
    safety_caveat: str | None
    hype_flagged: bool
    evidence_count: int
    automaticity_score: float
    created_at: datetime


class SlotOut(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: uuid.UUID
    slot_key: str
    label: str
    zeitgeber_cue: str
    default_window: str
    max_active_capacity: int
    active_count: int
    sort_order: int
    active_atoms: list[AtomOut]
    second_nature_atoms: list[AtomOut]


class DomainSummaryOut(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: uuid.UUID
    slug: str
    name: str
    validation_lens: ValidationLens
    description: str
    sort_order: int
    active_count: int
    incubator_count: int
    second_nature_count: int
    mental_model_count: int
    atoms: list[AtomOut]


class DashboardStatsOut(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    total_active_habits: int
    total_incubator_items: int
    total_second_nature: int
    total_mental_models: int
    mean_active_automaticity: float


class DashboardResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    user_id: uuid.UUID
    slots: list[SlotOut]
    incubator_queue: list[AtomOut]
    domains: list[DomainSummaryOut]
    stats: DashboardStatsOut


class ManualCaptureRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    title: str = Field(min_length=3, max_length=200)
    claim_summary: str = Field(min_length=5, max_length=2000)
    anchor_cue: str | None = Field(default=None, max_length=240)
    domain_slug: str = Field(min_length=2, max_length=64)
    slot_key: str = Field(min_length=2, max_length=48)
    primitive_type: PrimitiveType = "micro_habit"
    safety_caveat: str | None = Field(default=None, max_length=1000)
    hype_flagged: bool = False


class ManualCaptureResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    capture_id: uuid.UUID
    atom: AtomOut
    overflow_routed: bool
    placement_reason: str


class CheckInRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    completed: bool


class CheckInResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    atom: AtomOut
    previous_automaticity: float
    new_automaticity: float
    delta: float
    graduated: bool
    promotion_candidate: AtomOut | None = None


class SwapRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    active_atom_id: uuid.UUID
    incubator_atom_id: uuid.UUID


class SwapResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    demoted_atom: AtomOut
    promoted_atom: AtomOut


class SlotCapacityUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    max_active_capacity: int = Field(ge=3, le=4)


class DevResetSeedAtom(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    title: str = Field(min_length=3, max_length=200)
    claim_summary: str = Field(min_length=5, max_length=2000)
    anchor_cue: str | None = None
    domain_slug: str = "sleep-circadian"
    slot_key: str = "upon_waking"
    primitive_type: PrimitiveType = "micro_habit"
    status: Literal["active", "incubator", "second_nature"] = "active"
    automaticity_score: float = Field(default=0.0, ge=0.0, le=1.0)


class DevResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    seed_atoms: list[DevResetSeedAtom] = Field(default_factory=list)
