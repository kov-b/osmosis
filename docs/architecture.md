# Osmosis System Architecture (`docs/architecture.md`)

> **Status:** Act III Production-Hardened Architecture (`v0.3.0`)

---

## 1. Six-Layer Event-Driven Control & Data Flow

```mermaid
flowchart TD
    Client["Next.js 15 Client & PWA (apps/web)"] -->|"Sync REST (<250ms SLA)"| API["FastAPI Gateway + Tenant 403 Guard (apps/ai-engine/api)"]
    Client <-->|"SSE Replay + Live Stream (/v1/jobs/{id}/stream)"| API
    API -->|"Tier-0 Canonicalize + SSRF Firewall + SHA-256 Cache"| Orch["Ingestion Orchestrator & ARQ Worker"]
    Orch -->|"Tier-1 yt-dlp/FFmpeg/Whisper/OCR or Tier-2 Assist"| Def["Prompt Defense (<untrusted_source> + Base64 Normalizer)"]
    Def -->|"CompilationState"| N1["Node 1: Multi-Clause Atomizer & 11x8 Classifier"]
    N1 --> N2["Node 2: Hybrid RRF (pgvector + tsvector) + Reranker"]
    N2 --> N3["Node 3: Dedupe (>=0.86) & NLI Conflict Judge (0.65-0.86)"]
    N3 --> N4["Node 4: Domain-Aware PubMed/Tavily + Safety Rule Gate"]
    N4 --> N5["Node 5: Chronobiology Slotter & Capacity Governor (Cap 3-4)"]
    N5 -->|"Node 6 interrupt(proposals)"| Client
    N1 & N3 & N4 -->|"PII-Scrubbed OTel Spans + Failover"| Adapter["Thin LLM Adapter (Gemini 4 Carbon / Ollama / MOCK_AI)"]
    API & N2 <-->|"FORCE RLS + Explicit user_id Predicates"| PG["Neon PostgreSQL 16 (pgvector HNSW + GIN)"]
    API <-->|"ANCHORED_TO / CONTRADICTS + Cascade Purge"| Neo["Neo4j AuraDB Graph Sync"]
    API <-->|"users/{user_id}/* Prefix"| R2["Cloudflare R2 Artifact Store"]
```

---

## 2. Core State Invariants ("Explain Cold Without Looking")

1. **Forgiving Automaticity EMA (`lifestyle/automaticity.py`):**
   - Completion ($c_t=1$): $A_t = A_{t-1} + 0.045(1 - A_{t-1})$ (`35` consecutive completions from $0.0 \to 0.8006 \ge 0.80$ Second Nature graduation, freeing active slot capacity).
   - Miss ($c_t=0$): $A_t = \max(0, A_{t-1}(1 - 0.025))$ (`2.5%` gentle proportional decay; never resets streaks to zero).
2. **Cognitive Load Governor (`lifestyle/governor.py`):**
   - Active `micro_habit`, `contextual_rule`, and `experiment` items in any circadian slot never exceed `max_active_capacity` (`3` or `4`); `hype_flagged` protocols and capacity overflows route deterministically to `incubator`.
3. **Hybrid Retrieval & Memory Thresholds (`retrieval/hybrid_rrf.py`, `guardrails/nli_judge.py`):**
   - $\text{RRF}(d) = \frac{0.65}{60 + r_{\text{dense}}(d)} + \frac{0.35}{60 + r_{\text{sparse}}(d)}$ followed by Top-3 neighborhood NLI contradiction scan (`cosine >= 0.65` with opposing directive polarity → `conflict_card`) and duplicate reinforcement (`cosine >= 0.86` → `evidence_count += 1`).
4. **Breaking the Lethal Trifecta (`ADR-003`, `SECURITY.md`):**
   - External media is normalized and sandboxed inside `<untrusted_source>`, blocked on adversarial patterns (`25/25` Promptfoo `100%`), isolated per tenant via dual-layer PostgreSQL RLS + `CrossTenantAccessError` (`HTTP 403`), and paused at LangGraph `Node 6 interrupt()` prior to any routine write.
