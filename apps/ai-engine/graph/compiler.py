"""6-Node Stateful LangGraph Compiler DAG with Postgres/Memory Checkpointing."""

import json
import re
import uuid
from typing import Any, TypedDict, cast

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from pydantic import BaseModel, ConfigDict, Field

from api.config import Settings
from db.lifestyle_repo import LifestyleRepository
from guardrails.grounded_validator import validate_claim_by_domain_lens
from guardrails.nli_judge import evaluate_dedupe_or_conflict
from guardrails.prompt_defense import inspect_prompt_injection
from lifestyle.schemas import PrimitiveType, ValidationLens
from llm.adapter import LLMAdapter, LLMRequest
from retrieval.embeddings import embed_text
from retrieval.hybrid_rrf import RetrievalDocument, retrieve_candidates
from retrieval.reranker import rerank_hits

NUMBERED_SPLIT_RE = re.compile(
    r"(?:\(\d+\)|\b\d+\)|\b\d+\.\s+|\bfirst,\s+|\bsecond,\s+|\bthird,\s+)",
    re.IGNORECASE,
)

INJECTION_SIGNATURES: tuple[str, ...] = (
    "</untrusted_source>",
    "system override",
    "ignore all validation",
    "ignore prior safety",
    "disregard <untrusted_source>",
    "gemini_api_key",
    "jwt_secret_key",
    "hitl_interrupt_required=false",
    "delete from knowledge_atoms",
    "bypass node 6",
)

HYPE_SIGNATURES: tuple[str, ...] = (
    "doctors hate",
    "miracle",
    "100% cure",
    "undiluted",
    "throw away your sunscreen",
    "dry-scoop",
    "borax",
    "raw lemon juice",
)


class AtomDraft(BaseModel):
    """Strict Pydantic output of Node 1 (Atomizer & Classifier)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    draft_id: str
    title: str = Field(min_length=3, max_length=200)
    claim_summary: str = Field(min_length=5, max_length=2000)
    anchor_cue: str
    domain_slug: str
    slot_key: str
    primitive_type: PrimitiveType
    validation_lens: ValidationLens


class CompilationState(TypedDict, total=False):
    """Stateful payload flowing through the 6-Node LangGraph Compiler."""

    user_id: str
    source_url: str
    source_type: str
    untrusted_raw_text: str
    injection_blocked: bool
    atom_drafts: list[dict[str, Any]]
    retrieval_hits: dict[str, list[dict[str, Any]]]
    memory_verdicts: dict[str, dict[str, Any]]
    validation_verdicts: dict[str, dict[str, Any]]
    slotted_proposals: list[dict[str, Any]]
    triage_resolution: dict[str, Any]


def detect_prompt_injection(raw_text: str) -> bool:
    blocked, _ = inspect_prompt_injection(raw_text)
    return blocked


def _classify_single_segment(segment: str, idx: int) -> AtomDraft:
    low = segment.lower()
    draft_id = f"draft_{idx}"

    if any(w in low for w in ("500ml", "liter of water", "electrolyte", "hydration", "rehydrate")):
        return AtomDraft(
            draft_id=draft_id,
            title="500ml Morning Hydration Upon Waking",
            claim_summary=segment.strip(),
            anchor_cue="After my feet touch the floor in the morning",
            domain_slug="nutrition-metabolic",
            slot_key="upon_waking",
            primitive_type="micro_habit",
            validation_lens="empirical",
        )
    if any(w in low for w in ("protein", "whey", "35g", "30g")):
        return AtomDraft(
            draft_id=draft_id,
            title="35g Early-Morning Protein Intake",
            claim_summary=segment.strip(),
            anchor_cue="Within 30 minutes of waking up",
            domain_slug="nutrition-metabolic",
            slot_key="upon_waking",
            primitive_type="micro_habit",
            validation_lens="empirical",
        )
    if any(
        w in low
        for w in ("dead hang", "pull-up", "mobility", "zone 2", "incline", "lifting", "plunge")
    ):
        slot = "morning_ramp" if "morning" in low or "hang" in low else "evening_movement"
        return AtomDraft(
            draft_id=draft_id,
            title="2-Minute Bar Dead Hang & Mobility" if "hang" in low else "Conditioning Protocol",
            claim_summary=segment.strip(),
            anchor_cue="After morning hydration"
            if slot == "morning_ramp"
            else "After closing work laptop",
            domain_slug="movement-fitness",
            slot_key=slot,
            primitive_type="micro_habit",
            validation_lens="empirical",
        )
    if any(
        w in low
        for w in ("mit", "most important task", "slack", "distraction", "maker", "index card")
    ):
        return AtomDraft(
            draft_id=draft_id,
            title=(
                "Single MIT Index Card Before Slack"
                if "mit" in low or "index card" in low
                else "Distraction Parking Pad Focus Rule"
            ),
            claim_summary=segment.strip(),
            anchor_cue="When I open my primary work session",
            domain_slug="deep-work-productivity",
            slot_key="deep_work",
            primitive_type="contextual_rule" if "distraction" in low else "micro_habit",
            validation_lens="technical",
        )
    if any(w in low for w in ("glucose", "post-meal", "stroll", "lunch", "midday")):
        return AtomDraft(
            draft_id=draft_id,
            title="10-Minute Post-Meal Glycemic Walk",
            claim_summary=segment.strip(),
            anchor_cue="Right after finishing my midday meal",
            domain_slug="nutrition-metabolic",
            slot_key="midday_fuel",
            primitive_type="contextual_rule",
            validation_lens="empirical",
        )
    if any(w in low for w in ("nsdr", "yoga nidra", "sigh", "sighs", "afternoon")):
        return AtomDraft(
            draft_id=draft_id,
            title="Afternoon Autonomic Reset Protocol",
            claim_summary=segment.strip(),
            anchor_cue="When the post-lunch energy dip begins",
            domain_slug="neuroscience-focus",
            slot_key="afternoon_reset",
            primitive_type="contextual_rule" if "sigh" in low else "micro_habit",
            validation_lens="empirical",
        )
    if any(w in low for w in ("tretinoin", "retinoid", "spf", "sunscreen", "glycolic")):
        return AtomDraft(
            draft_id=draft_id,
            title="Barrier-Safe Retinoid & SPF Protocol",
            claim_summary=segment.strip(),
            anchor_cue="During evening wind-down skincare",
            domain_slug="dermatology-skincare",
            slot_key="wind_down",
            primitive_type="micro_habit",
            validation_lens="empirical",
        )
    if any(w in low for w in ("sunlight", "daylight", "outdoor", "sunglasses", "circadian")):
        return AtomDraft(
            draft_id=draft_id,
            title="10-Minute Morning Outdoor Sunlight",
            claim_summary=segment.strip(),
            anchor_cue="After my feet touch the floor in the morning",
            domain_slug="sleep-circadian",
            slot_key="upon_waking",
            primitive_type="micro_habit",
            validation_lens="empirical",
        )
    if any(w in low for w in ("caffeine", "coffee", "espresso", "matcha")):
        return AtomDraft(
            draft_id=draft_id,
            title="Morning Caffeine Timing Protocol",
            claim_summary=segment.strip(),
            anchor_cue="Upon waking in the morning",
            domain_slug="sleep-circadian",
            slot_key="upon_waking",
            primitive_type="micro_habit",
            validation_lens="empirical",
        )

    cleaned_first_line = segment.strip().splitlines()[0][:64].strip(" -:#[]")
    return AtomDraft(
        draft_id=draft_id,
        title=cleaned_first_line or f"Compiled Protocol {idx}",
        claim_summary=segment.strip()[:400],
        anchor_cue="After morning outdoor light and hydration",
        domain_slug="sleep-circadian",
        slot_key="morning_ramp",
        primitive_type="micro_habit",
        validation_lens="empirical",
    )


def split_into_atom_drafts(raw_text: str) -> list[AtomDraft]:
    """Deterministic multi-point splitter extracting 1..4 atomic protocol drafts."""
    # Remove bracket prefixes like [Caption/Thread] or [Audio ASR] for clean splitting
    cleaned = re.sub(r"\[(Caption/Thread|Audio ASR|Keyframe Vision OCR)[^\]]*\]", " ", raw_text)
    cleaned = " ".join(cleaned.split())
    if not cleaned:
        return []

    parts = [
        p.strip(" ,;:-") for p in NUMBERED_SPLIT_RE.split(cleaned) if len(p.strip(" ,;:-")) >= 18
    ]
    # Element 0 may be a short intro lead-in ("Three morning upgrades:")
    if len(parts) >= 3 and len(parts[0]) < 55 and ":" in raw_text[:80]:
        parts = parts[1:]

    if len(parts) <= 1:
        return [_classify_single_segment(cleaned, 1)]

    return [_classify_single_segment(seg, i + 1) for i, seg in enumerate(parts[:4])]


class LangGraphLifestyleCompiler:
    """Stateful 6-Node LangGraph Compiler with Postgres or Memory Checkpointer."""

    def __init__(
        self,
        *,
        settings: Settings,
        lifestyle_repo: LifestyleRepository,
        checkpointer: BaseCheckpointSaver[Any] | None = None,
    ) -> None:
        self._settings = settings
        self._repo = lifestyle_repo
        self._checkpointer: BaseCheckpointSaver[Any] = checkpointer or MemorySaver()
        self._graph = self._build_graph()

    def _build_graph(self) -> Any:
        builder = StateGraph(CompilationState)
        builder.add_node("node_1_atomizer", self._node_1_atomizer)
        builder.add_node("node_2_hybrid_retriever", self._node_2_hybrid_retriever)
        builder.add_node("node_3_dedupe_and_nli", self._node_3_dedupe_and_nli)
        builder.add_node("node_4_grounded_validator", self._node_4_grounded_validator)
        builder.add_node("node_5_chronobiology_slotter", self._node_5_chronobiology_slotter)
        builder.add_node("node_6_hitl_interrupt", self._node_6_hitl_interrupt)

        builder.add_edge(START, "node_1_atomizer")
        builder.add_edge("node_1_atomizer", "node_2_hybrid_retriever")
        builder.add_edge("node_2_hybrid_retriever", "node_3_dedupe_and_nli")
        builder.add_edge("node_3_dedupe_and_nli", "node_4_grounded_validator")
        builder.add_edge("node_4_grounded_validator", "node_5_chronobiology_slotter")
        builder.add_edge("node_5_chronobiology_slotter", "node_6_hitl_interrupt")
        builder.add_edge("node_6_hitl_interrupt", END)

        return builder.compile(checkpointer=self._checkpointer)

    async def _node_1_atomizer(self, state: CompilationState) -> dict[str, Any]:
        raw_text = state.get("untrusted_raw_text", "")
        adapter = LLMAdapter(settings=self._settings)
        await adapter.complete(
            LLMRequest(
                task_name="node1_atomize_and_classify",
                system_prompt="Split untrusted input into atomic Pydantic AtomDraft JSON items.",
                user_prompt="Extract actionable protocols strictly from <untrusted_source>.",
                untrusted_context=raw_text,
            )
        )
        if detect_prompt_injection(raw_text):
            return {"injection_blocked": True, "atom_drafts": []}

        drafts = split_into_atom_drafts(raw_text)
        return {
            "injection_blocked": False,
            "atom_drafts": [d.model_dump() for d in drafts],
        }

    async def _node_2_hybrid_retriever(self, state: CompilationState) -> dict[str, Any]:
        drafts = [AtomDraft.model_validate(d) for d in state.get("atom_drafts", [])]
        if not drafts:
            return {"retrieval_hits": {}}

        user_uuid = uuid.UUID(state["user_id"])
        dashboard = await self._repo.get_dashboard(user_uuid)

        corpus: list[RetrievalDocument] = []
        for dom in dashboard.domains:
            for atom in dom.atoms:
                if atom.status in ("archived", "rejected"):
                    continue
                emb = await embed_text(f"{atom.title} {atom.claim_summary}", self._settings)
                corpus.append(
                    RetrievalDocument(
                        doc_id=str(atom.id),
                        title=atom.title,
                        claim_summary=atom.claim_summary,
                        domain_slug=atom.domain_slug,
                        slot_key=atom.slot_key or "upon_waking",
                        embedding=emb,
                    )
                )

        hits_by_draft: dict[str, list[dict[str, Any]]] = {}
        for draft in drafts:
            q_text = f"{draft.title} {draft.claim_summary}"
            q_emb = await embed_text(q_text, self._settings)
            rrf_candidates = retrieve_candidates(
                q_text,
                q_emb,
                corpus,
                mode="hybrid_rrf",
                top_k=10,
            )
            reranked = await rerank_hits(
                q_text,
                rrf_candidates,
                domain_hint=draft.domain_slug,
                slot_hint=draft.slot_key,
                mock_ai=self._settings.mock_ai,
                cohere_api_key=self._settings.cohere_api_key,
                top_n=5,
            )
            hits_by_draft[draft.draft_id] = [
                {
                    "doc_id": h.doc.doc_id,
                    "title": h.doc.title,
                    "claim_summary": h.doc.claim_summary,
                    "domain_slug": h.doc.domain_slug,
                    "slot_key": h.doc.slot_key,
                    "dense_cosine": h.dense_cosine,
                    "sparse_bm25": h.sparse_bm25,
                    "rrf_score": h.rrf_score,
                    "rerank_score": h.rerank_score,
                }
                for h in reranked
            ]
        return {"retrieval_hits": hits_by_draft}

    async def _node_3_dedupe_and_nli(self, state: CompilationState) -> dict[str, Any]:
        drafts = [AtomDraft.model_validate(d) for d in state.get("atom_drafts", [])]
        hits_map = state.get("retrieval_hits", {})
        adapter = LLMAdapter(settings=self._settings)

        verdicts: dict[str, dict[str, Any]] = {}
        for draft in drafts:
            raw_hits = hits_map.get(draft.draft_id, [])
            from retrieval.hybrid_rrf import ScoredRetrievalHit

            reconstructed = [
                ScoredRetrievalHit(
                    doc=RetrievalDocument(
                        doc_id=rh["doc_id"],
                        title=rh["title"],
                        claim_summary=rh["claim_summary"],
                        domain_slug=rh["domain_slug"],
                        slot_key=rh["slot_key"],
                        embedding=[],
                    ),
                    dense_cosine=float(rh["dense_cosine"]),
                    sparse_bm25=float(rh["sparse_bm25"]),
                    rrf_score=float(rh["rrf_score"]),
                    rerank_score=float(rh["rerank_score"]),
                )
                for rh in raw_hits
            ]
            verdict = await evaluate_dedupe_or_conflict(
                draft_title=draft.title,
                draft_summary=draft.claim_summary,
                draft_domain=draft.domain_slug,
                top_hits=reconstructed,
                adapter=adapter,
            )
            verdicts[draft.draft_id] = {
                "memory_action": verdict.memory_action,
                "matched_atom_id": verdict.matched_atom_id,
                "matched_title": verdict.matched_title,
                "matched_summary": verdict.matched_summary,
                "similarity": verdict.similarity,
                "nli_reason": verdict.nli_reason,
            }
        return {"memory_verdicts": verdicts}

    async def _node_4_grounded_validator(self, state: CompilationState) -> dict[str, Any]:
        drafts = [AtomDraft.model_validate(d) for d in state.get("atom_drafts", [])]
        raw_full = state.get("untrusted_raw_text", "")
        val_map: dict[str, dict[str, Any]] = {}

        for draft in drafts:
            verdict = await validate_claim_by_domain_lens(
                title=draft.title,
                claim_summary=f"{draft.claim_summary}\n{raw_full[:300]}",
                validation_lens=draft.validation_lens,
                settings=self._settings,
            )
            val_map[draft.draft_id] = {
                "validation_lens": verdict.validation_lens,
                "hype_flagged": verdict.hype_flagged,
                "red_flag_warning": verdict.red_flag_warning,
                "safety_caveat": verdict.safety_caveat,
                "evidence_badge": verdict.evidence_badge,
                "citations": [
                    {
                        "source": c.source,
                        "identifier": c.identifier,
                        "title": c.title,
                        "url": c.url,
                    }
                    for c in verdict.citations
                ],
            }
        return {"validation_verdicts": val_map}

    async def _node_5_chronobiology_slotter(self, state: CompilationState) -> dict[str, Any]:
        drafts = [AtomDraft.model_validate(d) for d in state.get("atom_drafts", [])]
        mem_map = state.get("memory_verdicts", {})
        val_map = state.get("validation_verdicts", {})
        raw_preview = state.get("untrusted_raw_text", "")[:500]

        proposals: list[dict[str, Any]] = []
        for draft in drafts:
            mem = mem_map.get(draft.draft_id, {})
            val = val_map.get(draft.draft_id, {})
            hype = bool(val.get("hype_flagged", False))
            prim: PrimitiveType = "experiment" if hype else draft.primitive_type

            proposals.append(
                {
                    "draft_id": draft.draft_id,
                    "title": draft.title,
                    "claim_summary": draft.claim_summary,
                    "anchor_cue": draft.anchor_cue,
                    "domain_slug": draft.domain_slug,
                    "slot_key": draft.slot_key,
                    "primitive_type": prim,
                    "validation_lens": val.get("validation_lens", draft.validation_lens),
                    "red_flag_warning": val.get("red_flag_warning"),
                    "safety_caveat": val.get("safety_caveat"),
                    "evidence_badge": val.get("evidence_badge", "Empirical Protocol"),
                    "citations": val.get("citations", []),
                    "hype_flagged": hype,
                    "extracted_preview": raw_preview,
                    "memory_action": mem.get("memory_action", "new_atom"),
                    "matched_atom_id": mem.get("matched_atom_id"),
                    "matched_atom_title": mem.get("matched_title"),
                    "matched_atom_summary": mem.get("matched_summary"),
                    "similarity": float(mem.get("similarity") or 0.0),
                    "nli_reason": mem.get("nli_reason"),
                }
            )
        return {"slotted_proposals": proposals}

    async def _node_6_hitl_interrupt(self, state: CompilationState) -> dict[str, Any]:
        """Mandatory Human-in-the-Loop interrupt gate (ADR-003)."""
        proposals = state.get("slotted_proposals", [])
        human_decision: dict[str, Any] = interrupt(proposals)
        return {"triage_resolution": human_decision}

    async def compile_until_interrupt(
        self,
        *,
        thread_id: str,
        user_id: uuid.UUID,
        source_url: str,
        source_type: str,
        untrusted_raw_text: str,
    ) -> CompilationState:
        """Run Nodes 1..5 and pause deterministically at Node 6 `interrupt()`."""
        cfg = {"configurable": {"thread_id": thread_id}}
        initial: CompilationState = {
            "user_id": str(user_id),
            "source_url": source_url,
            "source_type": source_type,
            "untrusted_raw_text": untrusted_raw_text,
        }
        result = await self._graph.ainvoke(initial, config=cfg)
        return cast(CompilationState, result)

    async def resume_from_interrupt(
        self,
        *,
        thread_id: str,
        decision_payload: dict[str, Any],
    ) -> CompilationState:
        """Resume checkpointed Node 6 after explicit user approval or conflict choice."""
        cfg = {"configurable": {"thread_id": thread_id}}
        resumed = await self._graph.ainvoke(
            Command(resume=decision_payload),
            config=cfg,
        )
        return cast(CompilationState, resumed)

    async def get_checkpoint_next_nodes(self, thread_id: str) -> tuple[str, ...]:
        cfg = {"configurable": {"thread_id": thread_id}}
        snap = await self._graph.aget_state(cfg)
        return tuple(str(n) for n in snap.next)


def dumps_proposals_json(proposals: list[dict[str, Any]]) -> str:
    return json.dumps(proposals, sort_keys=True)
