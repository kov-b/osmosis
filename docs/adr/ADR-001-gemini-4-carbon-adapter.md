# ADR-001: Gemini 4 Carbon via Thin Provider Adapter (`MOCK_AI` + LiteLLM + Local Fallback)

- **Status:** Accepted
- **Date:** 2026-11-30
- **Deciders:** Principal Applied AI & Full-Stack Systems Engineer (Osmosis Act I)
- **Phase:** Act I — Pre-Production

---

## 1. Context

Osmosis compiles noisy multimodal inputs (Instagram Reel keyframes + Whisper transcripts, X/Twitter threads, book excerpts, PDFs) into strict Pydantic schemas (`AtomDraft`, NLI conflict judgments, grounded validation verdicts, and circadian slot assignments). Our model integration layer must simultaneously satisfy five constraints:

1. **Multimodal & Structured Reasoning Accuracy:** High adherence to nested JSON schemas (`>= 99.5%` target) and strong vision OCR comprehension across dense text-overlay Reels.
2. **Unit Economics & Latency:** Target mean inference cost `<= $0.004` per capture and end-to-end async compilation P95 `<= 12 s`.
3. **Zero-Cost Deterministic Testing (`MOCK_AI=true`):** Local development (`make dev-lite`), unit tests (`pytest`), and PR CI checks must run offline with `$0.00` token spend and deterministic outputs.
4. **Laptop-First Resource Discipline (`8–16 GB RAM`):** Primary inference cannot mandate running heavy 14B–70B local weights continuously on a developer laptop alongside Next.js and FastAPI.
5. **Vendor Portability & Resilience:** Outages, rate limits, or pricing shifts in a single provider SDK must not require rewriting LangGraph nodes or ingestion workers.

---

## 2. Decision

We adopt **Gemini 4 Carbon** (`gemini/gemini-4-carbon`) as the primary reasoning, structured-extraction, and vision OCR model, accessed exclusively through an internal **thin provider adapter** (`apps/ai-engine/llm/adapter.py`) backed by **LiteLLM** when live inference is enabled.

The adapter enforces three explicit execution modes controlled via environment configuration:

1. **`MOCK_AI=true` (Default for Local Harness & CI):**
   - Bypasses all network calls and vendor SDKs.
   - Returns deterministic, schema-validated fixture payloads keyed by task/prompt signature with `cost_usd = 0.0` and `mock = True`.
2. **`MOCK_AI=false` + `LLM_PROVIDER=gemini` (Primary Production & Eval Mode):**
   - Routes structured text and multimodal vision calls to **Gemini 4 Carbon** (`PRIMARY_MODEL=gemini/gemini-4-carbon`) via LiteLLM with strict timeout (`LLM_TIMEOUT_SECONDS=30`), bounded retries (`LLM_MAX_RETRIES=2`), and token/cost telemetry hooks for Langfuse.
3. **`MOCK_AI=false` + `LLM_PROVIDER=ollama` (Optional Offline Fallback):**
   - Routes lightweight text tasks to a 4-bit quantized local Ollama model (`ollama/qwen2.5:3b-instruct-q4_K_M`) when offline experimentation is explicitly requested on developer hardware.

**Architectural Invariant:** Application modules (`api/`, `ingestion/`, `graph/`, `retrieval/`, `guardrails/`) are forbidden from importing `google-genai`, `openai`, or `litellm` directly; all calls must pass through `apps/ai-engine/llm/adapter.py`.

---

## 3. Alternatives Considered

### Alternative A: Direct Vendor SDK Coupling Inside LangGraph Nodes
- *Pros:* Slightly fewer lines of boilerplate initially; immediate access to vendor-specific beta flags.
- *Cons:* Tightly couples all 6 LangGraph nodes and vision OCR workers to one SDK's request/exception types; complicates `MOCK_AI=true` deterministic testing; makes model ablations or failover invasive.
- *Verdict:* Rejected.

### Alternative B: Local-Only Open-Weights Inference on Laptop (`Ollama 8B–14B` as Primary)
- *Pros:* Zero cloud API cost; complete local data residency.
- *Cons:* Saturates `8–16 GB` unified memory when running alongside Next.js, FastAPI, Whisper ASR, and browser tabs; degrades structured nested JSON compliance and vision OCR accuracy on dense Reel overlays; cannot run serverlessly on Cloud Run CPU scale-to-zero.
- *Verdict:* Rejected as primary; retained as optional quantized fallback (`qwen2.5:3b-instruct-q4_K_M`).

### Alternative C: Heavy Multi-Layer Abstraction Framework (`LangChain ChatModel` Chains Everywhere)
- *Pros:* Built-in ecosystem integrations with LangGraph.
- *Cons:* Obscures raw prompt payloads, XML `<untrusted_source>` sandboxing boundaries, retry semantics, and exact per-call token accounting.
- *Verdict:* Rejected in favor of a thin, explicit ~150-line typed adapter (`apps/ai-engine/llm/adapter.py`) using Pydantic v2 + LiteLLM.

---

## 4. Consequences

### Positive
- Unit tests, Playwright E2E smoke runs, and GitHub Actions CI run in milliseconds with `$0.00` LLM spend via `MOCK_AI=true`.
- Switching models for benchmarking or fallback requires changing a single environment variable (`PRIMARY_MODEL`) rather than touching graph nodes.
- Centralized enforcement point for `<untrusted_source>` prompt-injection checks, latency measurement, and Langfuse token/cost logging.

### Negative / Trade-offs
- LiteLLM introduces an extra dependency in `apps/ai-engine`; mitigated by lazy-importing LiteLLM only when `MOCK_AI=false` so mock/test cold-start stays sub-second and dependency issues never block offline tests.
- Provider-specific multimodal edge features must be normalized into our adapter's `LLMRequest` contract.

---

## 5. Revisit Triggers

We will reopen and revise this ADR if any of the following empirical thresholds are breached during Act II–III evaluations (`docs/metrics-ledger.md`):
1. **Schema Reliability:** Structured output compliance on `golden_v1.jsonl` drops below `99.5%`.
2. **Unit Cost:** Mean inference cost exceeds `$0.004` per end-to-end capture across the 100-case golden set.
3. **Latency:** Model inference accounts for `> 8.0 s` P95 within the `12.0 s` total async compilation budget.
4. **Adapter Overhead:** Adapter normalization blocks required multimodal keyframe input formats during Phase 2 OCR benchmarks.
