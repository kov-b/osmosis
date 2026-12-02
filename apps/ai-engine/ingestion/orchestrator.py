"""Stateful Phase 2-3 Multimodal Ingestion & 6-Node LangGraph Orchestrator."""

import asyncio
import hashlib
import json
import time
import uuid
from collections import OrderedDict
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from api.config import Settings
from db.lifestyle_repo import LifestyleRepository
from graph.compiler import LangGraphLifestyleCompiler
from guardrails.nli_judge import MemoryAction
from ingestion.ig_extractor import extract_video_multimodal
from ingestion.url_router import (
    ExtractedMediaBundle,
    SourcePlatform,
    Tier1ExtractionBlockedError,
    UrlExtractionCache,
    canonicalize_url,
)
from ingestion.x_extractor import extract_x_thread
from lifestyle.schemas import AtomOut, ManualCaptureRequest, ManualCaptureResponse, PrimitiveType
from llm.adapter import LLMAdapter
from retrieval.neo4j_sync import Neo4jRelationshipStore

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
ConflictResolution = Literal["replace_existing", "run_experiment", "keep_existing"]

TERMINAL_OR_PAUSED_STAGES: frozenset[JobStage] = frozenset(
    {"needs_user_assist", "ready_for_triage", "approved", "rejected"}
)


class StageEventOut(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    stage: JobStage
    message: str
    timestamp: datetime
    elapsed_ms: float


class CitationOut(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    source: str
    identifier: str
    title: str
    url: str


class StagedAtomProposalOut(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    draft_id: str = "draft_1"
    title: str
    claim_summary: str
    anchor_cue: str
    domain_slug: str
    slot_key: str
    primitive_type: PrimitiveType
    validation_lens: Literal["empirical", "technical", "traditional"]
    red_flag_warning: str | None = None
    safety_caveat: str | None = None
    evidence_badge: str = "Empirical Protocol"
    citations: list[CitationOut] = Field(default_factory=list)
    hype_flagged: bool
    extracted_preview: str
    memory_action: MemoryAction = "new_atom"
    matched_atom_id: str | None = None
    matched_atom_title: str | None = None
    matched_atom_summary: str | None = None
    similarity: float = 0.0
    nli_reason: str | None = None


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
    injection_blocked: bool = False
    assist_reason: str | None = None
    proposal: StagedAtomProposalOut | None = None
    proposals: list[StagedAtomProposalOut] = Field(default_factory=list)
    stage_history: list[StageEventOut]
    created_at: datetime


class UrlCaptureCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    url: str = Field(min_length=8, max_length=2048)


class TextCaptureCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    text: str = Field(min_length=10, max_length=8000)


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
    conflict_resolution: ConflictResolution = "replace_existing"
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
    committed_atoms: list[AtomOut] = Field(default_factory=list)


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
        self.injection_blocked = False
        self.assist_reason: str | None = None
        self.proposals: list[StagedAtomProposalOut] = []
        self.stage_history: list[StageEventOut] = []
        self.created_at = datetime.now(UTC)
        self.started_perf = time.perf_counter()
        self.subscribers: list[asyncio.Queue[StageEventOut]] = []

    @property
    def primary_proposal(self) -> StagedAtomProposalOut | None:
        return self.proposals[0] if self.proposals else None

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
            injection_blocked=self.injection_blocked,
            assist_reason=self.assist_reason,
            proposal=self.primary_proposal,
            proposals=list(self.proposals),
            stage_history=list(self.stage_history),
            created_at=self.created_at,
        )


class IngestionOrchestrator:
    """Coordinates Tier 0-2 extraction, 6-Node LangGraph DAG, SSE, and HITL triage."""

    def __init__(
        self,
        settings: Settings,
        lifestyle_repo: LifestyleRepository,
        graph_store: Neo4jRelationshipStore | None = None,
    ) -> None:
        self._settings = settings
        self._lifestyle_repo = lifestyle_repo
        self._graph_store = graph_store or Neo4jRelationshipStore(settings)
        self._compiler = LangGraphLifestyleCompiler(
            settings=settings,
            lifestyle_repo=lifestyle_repo,
        )
        self._cache = UrlExtractionCache(
            redis_url=settings.redis_url if settings.use_redis_queue else None
        )
        self._max_jobs = 5000
        self._jobs: OrderedDict[uuid.UUID, _MutableJobState] = OrderedDict()
        self._tasks: set[asyncio.Task[None]] = set()

    def _register_job(self, job: _MutableJobState) -> None:
        if job.job_id not in self._jobs and len(self._jobs) >= self._max_jobs:
            self._jobs.popitem(last=False)
        self._jobs[job.job_id] = job

    @property
    def graph_store(self) -> Neo4jRelationshipStore:
        return self._graph_store

    def _get_owned_job(self, user_id: uuid.UUID, job_id: uuid.UUID) -> _MutableJobState:
        job = self._jobs.get(job_id)
        if job is None:
            raise LookupError(f"Ingestion job {job_id} not found.")
        if job.user_id != user_id:
            raise PermissionError("Cross-user ingestion job access forbidden.")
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
        self._register_job(job)

        if run_inline:
            await self._execute_pipeline_guarded(job, cached_bundle=cached_bundle)
        elif self._settings.use_redis_queue:
            from ingestion.worker import enqueue_arq_ingestion_job

            await enqueue_arq_ingestion_job(
                self._settings.redis_url,
                job_id,
                user_id=user_id,
                canonical_url=canonical.canonical_url,
            )
        else:
            task = asyncio.create_task(
                self._execute_pipeline_guarded(job, cached_bundle=cached_bundle)
            )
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

    async def submit_raw_text(
        self,
        user_id: uuid.UUID,
        raw_text: str,
    ) -> UrlCaptureAcceptedResponse:
        text_hash = hashlib.sha256(raw_text.strip().encode("utf-8")).hexdigest()
        job_id = uuid.uuid4()
        job = _MutableJobState(
            job_id=job_id,
            user_id=user_id,
            canonical_url=f"manual://excerpt/{text_hash[:12]}",
            url_hash=text_hash,
            source_type="manual_text",
            cache_hit=False,
        )
        self._register_job(job)
        bundle = ExtractedMediaBundle(
            canonical_url=job.canonical_url,
            url_hash=text_hash,
            source_type="manual_text",
            transcript_text="",
            ocr_text="",
            caption_text=raw_text.strip(),
            extraction_tier=1,
        )
        task = asyncio.create_task(self._execute_text_bundle_guarded(job, bundle))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return UrlCaptureAcceptedResponse(
            job_id=job.job_id,
            canonical_url=job.canonical_url,
            url_hash=job.url_hash,
            source_type=job.source_type,
            stage=job.stage,
            cache_hit=False,
        )

    async def _execute_text_bundle_guarded(
        self,
        job: _MutableJobState,
        bundle: ExtractedMediaBundle,
    ) -> None:
        try:
            job.emit_stage("extracting", "Atomizing multi-point excerpt...")
            await asyncio.sleep(0.01)
            await self._run_langgraph_compiler(job, bundle)
        except Exception as exc:
            job.emit_stage("rejected", f"Compilation failed safely ({exc.__class__.__name__}).")

    async def _execute_pipeline_guarded(
        self,
        job: _MutableJobState,
        *,
        cached_bundle: ExtractedMediaBundle | None,
    ) -> None:
        try:
            await self._execute_pipeline(job, cached_bundle=cached_bundle)
        except Exception as exc:
            job.emit_stage("rejected", f"Pipeline failed safely ({exc.__class__.__name__}).")

    async def process_job_by_id(
        self,
        job_id: uuid.UUID,
        *,
        user_id: uuid.UUID | None = None,
        canonical_url: str = "",
    ) -> None:
        job = self._jobs.get(job_id)
        if job is None:
            if user_id is None or not canonical_url:
                return
            canonical = canonicalize_url(canonical_url)
            job = _MutableJobState(
                job_id=job_id,
                user_id=user_id,
                canonical_url=canonical.canonical_url,
                url_hash=canonical.url_hash,
                source_type=canonical.source_type,
                cache_hit=False,
            )
            self._register_job(job)
        cached = await self._cache.get(job.url_hash)
        await self._execute_pipeline_guarded(job, cached_bundle=cached)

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

        await self._run_langgraph_compiler(job, bundle)

    async def _run_langgraph_compiler(
        self,
        job: _MutableJobState,
        bundle: ExtractedMediaBundle,
    ) -> None:
        job.emit_stage(
            "validating",
            "Running 6-Node LangGraph Compiler (Hybrid RRF + NLI Judge + Grounded Validator)...",
        )
        await asyncio.sleep(0.01)

        compiled_state = await self._compiler.compile_until_interrupt(
            thread_id=str(job.job_id),
            user_id=job.user_id,
            source_url=job.canonical_url,
            source_type=job.source_type,
            untrusted_raw_text=bundle.combined_untrusted_text(),
        )

        job.emit_stage(
            "slotting",
            "Mapping chronobiology zeitgeber slots and cognitive load budgets...",
        )
        await asyncio.sleep(0.01)

        if compiled_state.get("injection_blocked"):
            job.injection_blocked = True
            job.proposals = []
            job.emit_stage(
                "rejected",
                "Blocked adversarial prompt-injection attempt inside <untrusted_source>.",
            )
            return

        raw_proposals = compiled_state.get("slotted_proposals", [])
        job.proposals = [StagedAtomProposalOut.model_validate(p) for p in raw_proposals]
        job.emit_stage(
            "ready_for_triage",
            f"Paused at LangGraph Node 6 interrupt() — {len(job.proposals)} proposal(s) ready.",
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
        await self._run_langgraph_compiler(job, assisted_bundle)
        return job.snapshot()

    async def triage_job(
        self,
        user_id: uuid.UUID,
        job_id: uuid.UUID,
        decision: TriageDecisionRequest,
        lifestyle_repo: LifestyleRepository,
    ) -> TriageDecisionResponse:
        job = self._get_owned_job(user_id, job_id)
        if job.stage != "ready_for_triage" or not job.proposals:
            raise RuntimeError(f"Job {job_id} is not awaiting triage (current stage: {job.stage}).")

        # Resume checkpointed LangGraph Node 6 interrupt()
        await self._compiler.resume_from_interrupt(
            thread_id=str(job.job_id),
            decision_payload=decision.model_dump(),
        )

        if decision.action == "reject":
            job.emit_stage("rejected", "Proposal rejected by user; routine unchanged.")
            return TriageDecisionResponse(job=job.snapshot(), committed=None, committed_atoms=[])

        first_capture_resp: ManualCaptureResponse | None = None
        committed_atoms: list[AtomOut] = []
        status_messages: list[str] = []

        for idx, prop in enumerate(job.proposals):
            use_overrides = idx == 0 and len(job.proposals) == 1
            eff_title = (decision.title if use_overrides and decision.title else None) or prop.title
            eff_summary = (
                decision.claim_summary if use_overrides and decision.claim_summary else None
            ) or prop.claim_summary
            eff_anchor = (
                decision.anchor_cue
                if use_overrides and decision.anchor_cue is not None
                else prop.anchor_cue
            )
            eff_domain = (
                decision.domain_slug if use_overrides and decision.domain_slug else None
            ) or prop.domain_slug
            eff_slot = (
                decision.slot_key if use_overrides and decision.slot_key else None
            ) or prop.slot_key
            eff_prim = (
                decision.primitive_type if use_overrides and decision.primitive_type else None
            ) or prop.primitive_type

            if prop.memory_action == "merge_duplicate" and prop.matched_atom_id:
                reinforced = await lifestyle_repo.reinforce_atom_evidence(
                    user_id,
                    uuid.UUID(prop.matched_atom_id),
                )
                committed_atoms.append(reinforced)
                status_messages.append(
                    f"Merged duplicate into '{reinforced.title}' "
                    f"(evidence_count={reinforced.evidence_count})."
                )
                if first_capture_resp is None:
                    first_capture_resp = ManualCaptureResponse(
                        capture_id=job.job_id,
                        atom=reinforced,
                        overflow_routed=False,
                        placement_reason=status_messages[-1],
                    )
                continue

            if prop.memory_action == "conflict_card" and prop.matched_atom_id:
                if decision.conflict_resolution == "keep_existing":
                    status_messages.append(
                        f"Kept existing '{prop.matched_atom_title}' — incoming conflict skipped."
                    )
                    continue
                if decision.conflict_resolution == "replace_existing":
                    await lifestyle_repo.archive_atom(user_id, uuid.UUID(prop.matched_atom_id))
                elif decision.conflict_resolution == "run_experiment":
                    eff_prim = "experiment"

            created = await lifestyle_repo.create_manual_capture(
                user_id,
                ManualCaptureRequest(
                    title=eff_title,
                    claim_summary=eff_summary,
                    anchor_cue=eff_anchor,
                    domain_slug=eff_domain,
                    slot_key=eff_slot,
                    primitive_type=eff_prim,
                    safety_caveat=prop.safety_caveat,
                    hype_flagged=prop.hype_flagged,
                ),
            )
            if first_capture_resp is None:
                first_capture_resp = created
            committed_atoms.append(created.atom)
            status_messages.append(created.placement_reason)

            if prop.memory_action == "conflict_card" and prop.matched_atom_id:
                self._graph_store.record_contradiction_edge(
                    user_id,
                    incoming_atom_id=str(created.atom.id),
                    incoming_title=created.atom.title,
                    conflicting_atom_id=prop.matched_atom_id,
                    conflicting_title=prop.matched_atom_title or "Prior Protocol",
                    reason=prop.nli_reason or "Conflicting circadian/metabolic directive",
                )

        final_msg = " | ".join(status_messages) if status_messages else "Triage completed."
        job.emit_stage("approved", final_msg)
        return TriageDecisionResponse(
            job=job.snapshot(),
            committed=first_capture_resp,
            committed_atoms=committed_atoms,
        )

    async def stream_sse(self, user_id: uuid.UUID, job_id: uuid.UUID) -> AsyncIterator[str]:
        """Yield Server-Sent Events replaying stage history + live transitions."""
        job = self._get_owned_job(user_id, job_id)
        queue: asyncio.Queue[StageEventOut] = asyncio.Queue()
        job.subscribers.append(queue)
        try:
            for existing in list(job.stage_history):
                frame = {
                    "job_id": str(job.job_id),
                    "stage": existing.stage,
                    "message": existing.message,
                    "elapsed_ms": existing.elapsed_ms,
                    "injection_blocked": job.injection_blocked,
                    "assist_reason": job.assist_reason,
                    "proposal": (
                        job.primary_proposal.model_dump() if job.primary_proposal else None
                    ),
                    "proposals": [p.model_dump() for p in job.proposals],
                }
                yield f"event: stage\ndata: {json.dumps(frame)}\n\n"
                if existing.stage in TERMINAL_OR_PAUSED_STAGES:
                    return

            keepalives = 0
            while keepalives < 6:
                try:
                    next_evt = await asyncio.wait_for(queue.get(), timeout=25.0)
                except TimeoutError:
                    keepalives += 1
                    yield ": keepalive\n\n"
                    continue
                frame = {
                    "job_id": str(job.job_id),
                    "stage": next_evt.stage,
                    "message": next_evt.message,
                    "elapsed_ms": next_evt.elapsed_ms,
                    "injection_blocked": job.injection_blocked,
                    "assist_reason": job.assist_reason,
                    "proposal": (
                        job.primary_proposal.model_dump() if job.primary_proposal else None
                    ),
                    "proposals": [p.model_dump() for p in job.proposals],
                }
                yield f"event: stage\ndata: {json.dumps(frame)}\n\n"
                if next_evt.stage in TERMINAL_OR_PAUSED_STAGES:
                    return
        finally:
            if queue in job.subscribers:
                job.subscribers.remove(queue)

    def purge_user_jobs(self, user_id: uuid.UUID) -> int:
        to_remove = [jid for jid, st in self._jobs.items() if st.user_id == user_id]
        for jid in to_remove:
            self._jobs.pop(jid, None)
            self._compiler.delete_thread_sync(str(jid))
        return len(to_remove)

    def count_user_jobs(self, user_id: uuid.UUID) -> int:
        return sum(1 for st in self._jobs.values() if st.user_id == user_id)

    def reset_for_tests(self) -> None:
        self._jobs.clear()
        self._cache.clear()
        self._graph_store.reset_for_tests()
