"""Stateful Phase 2 Multimodal Ingestion Orchestrator & SSE Event Broker."""

import asyncio
import json
import time
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from api.config import Settings
from db.lifestyle_repo import LifestyleRepository
from ingestion.ig_extractor import extract_video_multimodal
from ingestion.url_router import (
    ExtractedMediaBundle,
    SourcePlatform,
    Tier1ExtractionBlockedError,
    UrlExtractionCache,
    canonicalize_url,
)
from ingestion.x_extractor import extract_x_thread
from lifestyle.schemas import ManualCaptureRequest, ManualCaptureResponse, PrimitiveType
from llm.adapter import LLMAdapter, LLMRequest

JobStage = Literal[
    "queued",
    "extracting",
    "needs_user_assist",
    "validating",
    "slotting",
    "ready_for_triage",
    "approved",
    "rejected",
]

AssistMode = Literal["caption_paste", "screenshot_ocr", "voice_note"]

TERMINAL_OR_PAUSED_STAGES: frozenset[JobStage] = frozenset(
    {"needs_user_assist", "ready_for_triage", "approved", "rejected"}
)


class StageEventOut(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    stage: JobStage
    message: str
    timestamp: datetime
    elapsed_ms: float


class StagedAtomProposalOut(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    title: str
    claim_summary: str
    anchor_cue: str
    domain_slug: str
    slot_key: str
    primitive_type: PrimitiveType
    validation_lens: Literal["empirical", "technical", "traditional"]
    safety_caveat: str | None
    hype_flagged: bool
    extracted_preview: str


class IngestionJobOut(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    job_id: uuid.UUID
    user_id: uuid.UUID
    canonical_url: str
    url_hash: str
    source_type: SourcePlatform
    stage: JobStage
    cache_hit: bool
    extraction_tier: int
    assist_reason: str | None = None
    proposal: StagedAtomProposalOut | None = None
    stage_history: list[StageEventOut]
    created_at: datetime


class UrlCaptureCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    url: str = Field(min_length=8, max_length=2048)


class UrlCaptureAcceptedResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    job_id: uuid.UUID
    canonical_url: str
    url_hash: str
    source_type: SourcePlatform
    stage: JobStage
    cache_hit: bool


class UserAssistSubmitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    assisted_text: str = Field(min_length=5, max_length=4000)
    assist_mode: AssistMode = "caption_paste"


class TriageDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    action: Literal["approve", "reject"]
    title: str | None = Field(default=None, min_length=3, max_length=200)
    claim_summary: str | None = Field(default=None, min_length=5, max_length=2000)
    anchor_cue: str | None = Field(default=None, max_length=240)
    domain_slug: str | None = None
    slot_key: str | None = None
    primitive_type: PrimitiveType | None = None


class TriageDecisionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    job: IngestionJobOut
    committed: ManualCaptureResponse | None = None


HYPE_PATTERNS: tuple[str, ...] = (
    "doctors hate",
    "miracle",
    "100% cure",
    "undiluted",
    "throw away your sunscreen",
    "dry-scoop",
    "borax",
)


def _infer_proposal_from_bundle(bundle: ExtractedMediaBundle) -> StagedAtomProposalOut:
    """Deterministic Dual-Axis proposal builder with safety/hype screening."""
    combined = bundle.combined_untrusted_text()
    low = combined.lower()

    hype_flagged = any(tok in low for tok in HYPE_PATTERNS)
    safety_caveat: str | None = None
    if hype_flagged:
        safety_caveat = (
            "Empirical caution: Contains unverified high-risk or hype language. "
            "Consult peer-reviewed evidence or a qualified clinician before trying."
        )
    elif any(tok in low for tok in ("tretinoin", "retinoid", "spf", "sunscreen", "acid")):
        safety_caveat = "Pair topical actives with daily broad-spectrum SPF 50 photoprotection."

    if "distraction" in low or "editor" in low or "maker" in low or "code" in low:
        return StagedAtomProposalOut(
            title="Distraction Parking Pad Focus Rule",
            claim_summary=(
                "Jot intruding off-task urges in 3 words on a physical pad beside "
                "your keyboard instead of switching browser tabs."
            ),
            anchor_cue="When I open my primary code editor for Deep Work",
            domain_slug="deep-work-productivity",
            slot_key="deep_work",
            primitive_type="contextual_rule",
            validation_lens="technical",
            safety_caveat=safety_caveat,
            hype_flagged=hype_flagged,
            extracted_preview=combined[:500],
        )

    if "glucose" in low or "walk" in low or "lunch" in low or "post-meal" in low:
        return StagedAtomProposalOut(
            title="10-Minute Post-Meal Glycemic Walk",
            claim_summary=(
                "Take a brisk 10-minute outdoor walk within 15 minutes after midday "
                "meals to attenuate postprandial glucose excursions."
            ),
            anchor_cue="Right after finishing my midday meal",
            domain_slug="nutrition-metabolic",
            slot_key="midday_fuel",
            primitive_type="experiment" if hype_flagged else "contextual_rule",
            validation_lens="empirical",
            safety_caveat=safety_caveat,
            hype_flagged=hype_flagged,
            extracted_preview=combined[:500],
        )

    if "sunlight" in low or "waking" in low or "circadian" in low:
        return StagedAtomProposalOut(
            title="10-Minute Morning Outdoor Sunlight",
            claim_summary=(
                "Step outdoors without sunglasses within 20 minutes of waking for "
                "10 minutes of natural morning light to anchor circadian timing."
            ),
            anchor_cue="After my feet touch the floor in the morning",
            domain_slug="sleep-circadian",
            slot_key="upon_waking",
            primitive_type="experiment" if hype_flagged else "micro_habit",
            validation_lens="empirical",
            safety_caveat=safety_caveat,
            hype_flagged=hype_flagged,
            extracted_preview=combined[:500],
        )

    summary_line = combined.splitlines()[0].strip() if combined else "Extracted lifestyle protocol."
    short_title = summary_line[:68].strip(" -:#[]") or "Captured Social Protocol"
    return StagedAtomProposalOut(
        title=short_title,
        claim_summary=combined[:350] or "Compiled protocol from user-assisted source.",
        anchor_cue="After morning outdoor light and hydration",
        domain_slug="sleep-circadian" if not hype_flagged else "preventive-health-longevity",
        slot_key="morning_ramp",
        primitive_type="experiment" if hype_flagged else "micro_habit",
        validation_lens="empirical",
        safety_caveat=safety_caveat,
        hype_flagged=hype_flagged,
        extracted_preview=combined[:500],
    )


class _MutableJobState:
    def __init__(
        self,
        *,
        job_id: uuid.UUID,
        user_id: uuid.UUID,
        canonical_url: str,
        url_hash: str,
        source_type: SourcePlatform,
        cache_hit: bool,
    ) -> None:
        self.job_id = job_id
        self.user_id = user_id
        self.canonical_url = canonical_url
        self.url_hash = url_hash
        self.source_type = source_type
        self.stage: JobStage = "queued"
        self.cache_hit = cache_hit
        self.extraction_tier = 0
        self.assist_reason: str | None = None
        self.proposal: StagedAtomProposalOut | None = None
        self.stage_history: list[StageEventOut] = []
        self.created_at = datetime.now(UTC)
        self.started_perf = time.perf_counter()
        self.subscribers: list[asyncio.Queue[StageEventOut]] = []

    def emit_stage(self, stage: JobStage, message: str) -> StageEventOut:
        self.stage = stage
        event = StageEventOut(
            stage=stage,
            message=message,
            timestamp=datetime.now(UTC),
            elapsed_ms=round((time.perf_counter() - self.started_perf) * 1000.0, 2),
        )
        self.stage_history.append(event)
        for q in list(self.subscribers):
            q.put_nowait(event)
        return event

    def snapshot(self) -> IngestionJobOut:
        return IngestionJobOut(
            job_id=self.job_id,
            user_id=self.user_id,
            canonical_url=self.canonical_url,
            url_hash=self.url_hash,
            source_type=self.source_type,
            stage=self.stage,
            cache_hit=self.cache_hit,
            extraction_tier=self.extraction_tier,
            assist_reason=self.assist_reason,
            proposal=self.proposal,
            stage_history=list(self.stage_history),
            created_at=self.created_at,
        )


class IngestionOrchestrator:
    """Coordinates Tier 0 -> Tier 1 -> Tier 2 extraction, SSE streaming, and HITL triage."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._cache = UrlExtractionCache(
            redis_url=settings.redis_url if settings.use_redis_queue else None
        )
        self._jobs: dict[uuid.UUID, _MutableJobState] = {}
        self._tasks: set[asyncio.Task[None]] = set()

    def _get_owned_job(self, user_id: uuid.UUID, job_id: uuid.UUID) -> _MutableJobState:
        job = self._jobs.get(job_id)
        if job is None or job.user_id != user_id:
            raise LookupError(f"Ingestion job {job_id} not found.")
        return job

    async def submit_url(
        self,
        user_id: uuid.UUID,
        raw_url: str,
        *,
        run_inline: bool = False,
    ) -> UrlCaptureAcceptedResponse:
        canonical = canonicalize_url(raw_url)
        cached_bundle = await self._cache.get(canonical.url_hash)
        job_id = uuid.uuid4()
        job = _MutableJobState(
            job_id=job_id,
            user_id=user_id,
            canonical_url=canonical.canonical_url,
            url_hash=canonical.url_hash,
            source_type=canonical.source_type,
            cache_hit=cached_bundle is not None,
        )
        self._jobs[job_id] = job

        if run_inline:
            await self._execute_pipeline(job, cached_bundle=cached_bundle)
        elif self._settings.use_redis_queue:
            from ingestion.worker import enqueue_arq_ingestion_job

            await enqueue_arq_ingestion_job(self._settings.redis_url, job_id)
        else:
            task = asyncio.create_task(self._execute_pipeline(job, cached_bundle=cached_bundle))
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)

        return UrlCaptureAcceptedResponse(
            job_id=job.job_id,
            canonical_url=job.canonical_url,
            url_hash=job.url_hash,
            source_type=job.source_type,
            stage=job.stage,
            cache_hit=job.cache_hit,
        )

    async def process_job_by_id(self, job_id: uuid.UUID) -> None:
        job = self._jobs.get(job_id)
        if job is None:
            return
        cached = await self._cache.get(job.url_hash)
        await self._execute_pipeline(job, cached_bundle=cached)

    async def _execute_pipeline(
        self,
        job: _MutableJobState,
        *,
        cached_bundle: ExtractedMediaBundle | None,
    ) -> None:
        adapter = LLMAdapter(settings=self._settings)
        job.emit_stage("extracting", f"Extracting multimodal signals from {job.source_type}...")
        await asyncio.sleep(0.01)

        bundle: ExtractedMediaBundle
        if cached_bundle is not None:
            bundle = cached_bundle
            job.extraction_tier = 0
        else:
            try:
                if job.source_type == "x_thread":
                    bundle = await extract_x_thread(
                        job.canonical_url,
                        job.url_hash,
                        mock_ai=self._settings.mock_ai,
                    )
                else:
                    vid_source: Literal["instagram_reel", "youtube"] = (
                        "instagram_reel" if job.source_type == "instagram_reel" else "youtube"
                    )
                    bundle = await extract_video_multimodal(
                        job.canonical_url,
                        job.url_hash,
                        source_type=vid_source,
                        adapter=adapter,
                        mock_ai=self._settings.mock_ai,
                        groq_api_key=self._settings.groq_api_key,
                    )
                job.extraction_tier = bundle.extraction_tier
                await self._cache.set(bundle)
            except Tier1ExtractionBlockedError as blocked_exc:
                job.extraction_tier = 2
                job.assist_reason = str(blocked_exc)
                job.emit_stage("needs_user_assist", str(blocked_exc))
                return

        await self._advance_validation_and_slotting(job, bundle, adapter)

    async def _advance_validation_and_slotting(
        self,
        job: _MutableJobState,
        bundle: ExtractedMediaBundle,
        adapter: LLMAdapter,
    ) -> None:
        job.emit_stage(
            "validating",
            "Sandboxing untrusted source and checking domain validation lens...",
        )
        await adapter.complete(
            LLMRequest(
                task_name="phase2_stage_validate",
                system_prompt="Validate extracted protocol claims inside XML sandbox.",
                user_prompt="Screen extracted text for actionable protocol structure.",
                untrusted_context=bundle.combined_untrusted_text(),
            )
        )
        await asyncio.sleep(0.01)

        job.emit_stage(
            "slotting",
            "Mapping chronobiology zeitgeber slot and BJ Fogg anchor cue...",
        )
        job.proposal = _infer_proposal_from_bundle(bundle)
        await asyncio.sleep(0.01)

        job.emit_stage(
            "ready_for_triage",
            "Paused at HITL interrupt gate — awaiting user review before mutating routine.",
        )

    def get_job_snapshot(self, user_id: uuid.UUID, job_id: uuid.UUID) -> IngestionJobOut:
        return self._get_owned_job(user_id, job_id).snapshot()

    async def submit_user_assist(
        self,
        user_id: uuid.UUID,
        job_id: uuid.UUID,
        payload: UserAssistSubmitRequest,
    ) -> IngestionJobOut:
        job = self._get_owned_job(user_id, job_id)
        if job.stage != "needs_user_assist":
            raise RuntimeError(f"Job {job_id} is in stage '{job.stage}', not 'needs_user_assist'.")

        assisted_bundle = ExtractedMediaBundle(
            canonical_url=job.canonical_url,
            url_hash=job.url_hash,
            source_type=job.source_type,
            transcript_text=payload.assisted_text if payload.assist_mode == "voice_note" else "",
            ocr_text=payload.assisted_text if payload.assist_mode == "screenshot_ocr" else "",
            caption_text=payload.assisted_text if payload.assist_mode == "caption_paste" else "",
            extraction_tier=2,
        )
        job.assist_reason = None
        adapter = LLMAdapter(settings=self._settings)
        await self._advance_validation_and_slotting(job, assisted_bundle, adapter)
        return job.snapshot()

    async def triage_job(
        self,
        user_id: uuid.UUID,
        job_id: uuid.UUID,
        decision: TriageDecisionRequest,
        lifestyle_repo: LifestyleRepository,
    ) -> TriageDecisionResponse:
        job = self._get_owned_job(user_id, job_id)
        if job.stage != "ready_for_triage" or job.proposal is None:
            raise RuntimeError(f"Job {job_id} is not awaiting triage (current stage: {job.stage}).")

        if decision.action == "reject":
            job.emit_stage("rejected", "Proposal rejected by user; routine unchanged.")
            return TriageDecisionResponse(job=job.snapshot(), committed=None)

        prop = job.proposal
        committed = await lifestyle_repo.create_manual_capture(
            user_id,
            ManualCaptureRequest(
                title=decision.title or prop.title,
                claim_summary=decision.claim_summary or prop.claim_summary,
                anchor_cue=decision.anchor_cue
                if decision.anchor_cue is not None
                else prop.anchor_cue,
                domain_slug=decision.domain_slug or prop.domain_slug,
                slot_key=decision.slot_key or prop.slot_key,
                primitive_type=decision.primitive_type or prop.primitive_type,
                safety_caveat=prop.safety_caveat,
                hype_flagged=prop.hype_flagged,
            ),
        )
        job.emit_stage("approved", committed.placement_reason)
        return TriageDecisionResponse(job=job.snapshot(), committed=committed)

    async def stream_sse(self, user_id: uuid.UUID, job_id: uuid.UUID) -> AsyncIterator[str]:
        """Yield Server-Sent Events replaying stage history + live transitions."""
        job = self._get_owned_job(user_id, job_id)
        queue: asyncio.Queue[StageEventOut] = asyncio.Queue()
        job.subscribers.append(queue)
        seen_count = 0
        try:
            for existing in list(job.stage_history):
                seen_count += 1
                frame = {
                    "job_id": str(job.job_id),
                    "stage": existing.stage,
                    "message": existing.message,
                    "elapsed_ms": existing.elapsed_ms,
                    "assist_reason": job.assist_reason,
                    "proposal": job.proposal.model_dump() if job.proposal else None,
                }
                yield f"event: stage\ndata: {json.dumps(frame)}\n\n"
                if existing.stage in TERMINAL_OR_PAUSED_STAGES:
                    return

            while True:
                next_evt = await asyncio.wait_for(queue.get(), timeout=25.0)
                seen_count += 1
                frame = {
                    "job_id": str(job.job_id),
                    "stage": next_evt.stage,
                    "message": next_evt.message,
                    "elapsed_ms": next_evt.elapsed_ms,
                    "assist_reason": job.assist_reason,
                    "proposal": job.proposal.model_dump() if job.proposal else None,
                }
                yield f"event: stage\ndata: {json.dumps(frame)}\n\n"
                if next_evt.stage in TERMINAL_OR_PAUSED_STAGES:
                    return
        finally:
            if queue in job.subscribers:
                job.subscribers.remove(queue)

    def reset_for_tests(self) -> None:
        self._jobs.clear()
        self._cache.clear()
