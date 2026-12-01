# Spec 04: Phase 3 — 6-Node LangGraph Compiler, Hybrid RRF Search, Dedupe & NLI Conflict Engine

> **Phase:** Act II — Phase 3 (Weeks 6–7)  
> **Branch:** `feat/phase-3-langgraph-hybrid-compiler`  
> **Status:** Active  
> **Gate Target:** Gate 3 (6-Node LangGraph DAG with Postgres/Memory checkpointer, multi-atom splitting, Hybrid RRF `pgvector` + `tsvector` + Cross-Encoder Reranker, `>= 0.86` duplicate `evidence_count` reinforcement, `0.65–0.86` NLI Contradiction Judge → Conflict Card UI, Retrieval Ablation Study on `golden_v1.jsonl` + `ADR-005`)

---

## 1. Architectural Contracts

### 1.1 Hybrid Retrieval & Reranking (`apps/ai-engine/retrieval/`)
1. **Dense + Sparse Indexing:**
   - Dense channel: `768`-dim normalized vector cosine similarity (`pgvector` HNSW `<=>` in PostgreSQL; exact normalized dot-product over tenant atoms in `dev-lite`).
   - Sparse channel: BM25 / `tsvector` lexical overlap score over tokenized `title + claim_summary`.
2. **Reciprocal Rank Fusion (`hybrid_rrf.py`):**
   - Exact Blueprint parameters: $k = 60$, $w_{\text{dense}} = 0.65$, $w_{\text{sparse}} = 0.35$:
     $$\text{RRF}(d) = \frac{0.65}{60 + \text{rank}_{\text{dense}}(d)} + \frac{0.35}{60 + \text{rank}_{\text{sparse}}(d)}$$
3. **Cross-Encoder Reranker (`reranker.py`):**
   - Re-scores top-$K$ (`K = 10`) RRF candidates via Cohere Rerank (`rerank-v3.5` when `MOCK_AI=false` and `COHERE_API_KEY` set) or deterministic pairwise interaction cross-encoder scoring (exact dosage/acronym match, domain/slot alignment, and phrase interaction).

### 1.2 Deduplication & NLI Contradiction Judge (`apps/ai-engine/guardrails/nli_judge.py`)
For each `AtomDraft` against the top retrieved existing user atom $m^*$:
- **Semantic Duplicate (`cosine >= 0.86`):**
  - Verdict: `memory_action = "merge_duplicate"`, referencing `matched_atom_id = m^*.id`.
  - Upon HITL approval, increments `m^*.evidence_count += 1` without inserting a duplicate habit card.
- **Same-Domain Candidate Zone (`0.65 <= cosine < 0.86` in matching/circadian-overlapping domain):**
  - Invokes **NLI Contradiction Judge** (`Gemini 4 Carbon` structured JSON via `LLMAdapter` in live mode; deterministic protocol-polarity judge + `LLMAdapter` fixture in `MOCK_AI=true`).
  - If contradictory (e.g., *16:8 Fasting Until Noon* vs. *35g Protein Within 30m of Waking*; *90m Caffeine Delay* vs. *Immediate Waking Espresso*; *Avoid Post-Lifting Cold Plunge* vs. *Immediate Post-Lifting Ice Bath*):
    - Verdict: `memory_action = "conflict_card"`, attaching `conflicting_atom_id`, `conflicting_atom_title`, `conflicting_atom_summary`, and `nli_reason`.
- **Distinct Protocol (`cosine < 0.65` or NLI compatible):**
  - Verdict: `memory_action = "new_atom"`.

### 1.3 6-Node Stateful LangGraph Compiler (`apps/ai-engine/graph/`)
Implemented with `langgraph.graph.StateGraph(CompilationState)` and checkpointed via `AsyncPostgresSaver` (`langgraph-checkpoint-postgres` when `USE_POSTGRES_STORAGE=true`) or `MemorySaver` (`dev-lite` / CI):
- **Node 1 (`node_atomize_and_classify`):** Splits multi-point transcripts/threads/excerpts into `1..N` strict Pydantic `AtomDraft` objects (`extra="forbid"`).
- **Node 2 (`node_hybrid_retrieve_and_rerank`):** Runs Hybrid RRF + Cross-Encoder Reranker per `AtomDraft` against the tenant's active/incubating/graduated library.
- **Node 3 (`node_dedupe_and_nli_judge`):** Classifies each `AtomDraft` as `new_atom`, `merge_duplicate` (`>= 0.86`), or `conflict_card` (`0.65–0.86` + NLI contradiction).
- **Node 4 (`node_domain_grounded_validator`):** Applies domain `validation_lens` (`empirical | technical | traditional`), hype screening, and safety caveats.
- **Node 5 (`node_chronobiology_slotter`):** Assigns circadian slot, BJ Fogg anchor cue, and previews slot capacity / Incubator routing.
- **Node 6 (`node_hitl_interrupt_gate`):** Calls LangGraph `interrupt(slotted_proposals)`! Graph execution halts at checkpoint until resumed via `Command(resume=triage_decisions)` when the user submits `/v1/jobs/{job_id}/triage`.

### 1.4 Multi-Atom, Merge & Conflict Resolution API / UI
- `IngestionJobOut` exposes `proposals: list[StagedAtomProposalOut]` (while preserving `proposal` alias for backwards compatibility with single-atom consumers).
- `POST /v1/jobs/{job_id}/triage` supports:
  - Approving multi-atom batches into their respective circadian slots (respecting the Slot Capacity Governor as each item commits!).
  - Merging duplicates (`evidence_count += 1` via `LifestyleRepository.reinforce_atom_evidence`).
  - Resolving **Conflict Cards** via `conflict_resolution: "replace_existing" | "run_experiment" | "keep_existing"`.

---

## 2. Automated Gate 3 Verifiers (Definition of Done)
1. **LangGraph + Checkpointer + Hybrid Search Unit/Integration Suite (`tests/test_langgraph_compiler.py`):**
   - Verifies 6-node DAG pauses at `Node 6` `interrupt()` and resumes cleanly via `Command(resume=...)` on **both `MemorySaver` and live PostgreSQL 16 `AsyncPostgresSaver`**.
   - Verifies multi-point Reel (`3` distinct tips) splits into `3` `AtomDraft` proposals.
   - Verifies duplicate hydration tip (`cosine >= 0.86`) increments `evidence_count` (`1 -> 2`) without duplicating the habit card.
   - Verifies `16:8 Fasting` vs. `35g Waking Protein` (`0.65 <= cosine < 0.86`) triggers `conflict_card` and tests `replace_existing`, `keep_existing`, and `run_experiment` resolutions.
2. **Retrieval Ablation Study (`evals/run_retrieval_ablation.py`):**
   - Evaluates `Pure Dense`, `Pure Sparse`, `Hybrid RRF`, and `Hybrid RRF + Reranker` on the frozen `golden_v1.jsonl` paired benchmark, writing `evals/retrieval_ablation_results.json`, `docs/metrics-ledger.md`, and `ADR-005`.
3. **Playwright E2E + WCAG 2.1 AA Suite (`apps/web/tests/e2e/phase3-compiler.spec.ts`):**
   - Multi-tip Reel splits into `3` staged cards in UI and compiles cleanly.
   - Duplicate hydration tip displays `Merge Reinforcement (Evidence +1)` and updates Today's Flow badge to `×2 Evidence`.
   - Fasting vs. Waking Protein renders **NLI Conflict Card** in UI, resolves via `Replace Existing Protocol`, and passes `@axe-core/playwright` WCAG 2.1 AA scan!
