# Osmosis — Knowledge-to-Lifestyle Compiler

> **Primary Model:** **Gemini 4 Carbon** (isolated behind thin `LLMAdapter` / LiteLLM + `MOCK_AI=true` `$0.00` deterministic CI harness)  
> **Stack:** Next.js 15 PWA · React 19 · FastAPI (Python `3.12`) · LangGraph (`AsyncPostgresSaver`) · PostgreSQL 16 (`pgvector` HNSW + `tsvector` BM25 + `FORCE RLS`) · Neo4j · Cloudflare R2 · Terraform  
> **Release Gate:** [`docs/reviews/diamond-release-gate.md`](docs/reviews/diamond-release-gate.md) · **Full Metrics:** [`docs/metrics-ledger.md`](docs/metrics-ledger.md) · **Case Study:** [`docs/launch/case-study.md`](docs/launch/case-study.md) · **1080p Walkthrough Video:** [`Release v1.0.2`](https://github.com/kov-b/osmosis/releases/tag/v1.0.2)

---

## 1. Why Osmosis Exists (60-Second Overview)

Saved Instagram Reels, X/Twitter threads, YouTube talks, and book highlights decay in write-only Notion/Obsidian graveyards, while traditional habit trackers strip away scientific context, ignore contradictory advice, and punish single missed days by resetting streaks to zero.

**Osmosis** compiles raw links and excerpts into a **cognitive-load-governed circadian routine**:
1. **3-Tier Multimodal Ingestion (`ADR-004`):** Canonicalizes URLs + checks a 30-day `SHA-256` cache (`100%` hit on `?igsh=`/`?utm_*` variants) → extracts X threads or `16 kHz` WAV Whisper ASR + **Gemini 4 Carbon** Vision keyframe OCR → falls back gracefully (`0%` crash rate) to a `needs_user_assist` dropzone on private/login-walled links.
2. **6-Node Stateful LangGraph Compiler (`ADR-003`, `ADR-005`):** Splits multi-point dumps into strict Pydantic `AtomDraft` objects, runs **Hybrid RRF (`pgvector` + `tsvector`) + Cross-Encoder Reranking**, reinforces semantic duplicates (`>= 0.86` → `×2 Evidence`), surfaces an **NLI Conflict Card** on opposing protocols (`16:8` fasting vs. `35g` waking protein), grounds empirical claims via **PubMed E-Utilities + Tavily + deterministic safety caveats**, and pauses at **Node 6 `interrupt()`** before mutating user state.
3. **Chronobiology & Forgiving Automaticity EMA:** Maps protocols onto **`11` life domains × `8` biological zeitgeber slots** (`Cap: 3–4` active habits/slot; overflow routes to **Incubator**). Daily check-ins follow $A_t = A_{t-1} + 0.045(1 - A_{t-1})$ (`35` completions to `>= 80%` **Second Nature** graduation) and $A_t = \max(0, A_{t-1}(1 - 0.025))$ on misses.

```mermaid
flowchart LR
    Client["Next.js 15 PWA\n(Dark/Light WCAG AA)"] <-->|"Sync REST (<250ms)\n+ Replay SSE"| API["FastAPI + Tenant 403\n+ Prompt Defense"]
    API -->|"3-Tier Waterfall"| DAG["6-Node LangGraph DAG\n(Node 6 interrupt())"]
    DAG <-->|"Hybrid RRF + FORCE RLS"| PG["PostgreSQL 16\n(pgvector + tsvector)"]
    DAG <-->|"CONTRADICTS / ANCHORED_TO"| Neo["Neo4j Graph"]
    DAG -->|"PII-Scrubbed OTel + Failover"| LLM["Gemini 4 Carbon\n(or MOCK_AI=true)"]
```

---

## 2. 30-Second Local Quickstart (`MOCK_AI=true` — Zero API Keys Required)

```bash
cp .env.example .env
make setup          # uv sync --dev (Python 3.12) + npm install (Node 22+)
make dev-lite       # Starts FastAPI (:8000) + Next.js (:3000) in MOCK_AI=true mode
```

Open **`http://127.0.0.1:3000`** and click the **Interactive Demo** buttons (`Multi-Tip Reel`, `Clickbait Hype Reel`, `Duplicate Merge (×2)`, `16:8 Conflict Demo`, `Relationship Graph`, `Export My Data`, `Delete All My Data`) in `< 20 seconds`.

```bash
make ci             # Ruff, Mypy --strict (57 files), ESLint, tsc, Pytest (56), Judge TPR/TNR, 25-case Smoke Eval, Ablation, Promptfoo 100%, Next Build, Gitleaks
make test-e2e       # 12 Playwright E2E + @axe-core/playwright WCAG 2.1 AA Dark/Light suites
```

---

## 3. Verified Evaluation, Retrieval Ablation & Latency Benchmarks

All figures are reproducible from [`evals/`](evals/) against the cryptographically frozen `100`-scenario dataset ([`golden_v1.jsonl`](evals/datasets/golden_v1.jsonl), `SHA256: 0322c4db63cc...e528`).

### 3.1 End-to-End Compiler, Security & Latency Gate (`docs/metrics-ledger.md`)

| Dimension | Launch Threshold | Pre-Hardening Baseline | Verified Release Result | Verifier |
| :--- | :---: | :---: | :---: | :--- |
| **JSON Schema Compliance** | `>= 99.5%` | `100.0%` | **`100.0%` (`1.0000`)** | `evals/deepeval/run_compiler_eval.py` |
| **Multi-Atom Split F1** | `>= 0.90` | `0.8729` | **`0.9961`** | `evals/deepeval/run_compiler_eval.py` |
| **Dual-Axis Routing Macro-F1** (`11 × 8`) | `>= 0.88` | `0.3722` | **`0.8988`** (`1.0000` aligned) | `evals/deepeval/run_compiler_eval.py` |
| **Duplicate & Conflict Macro-F1** | `>= 0.85` | `0.5769` (BM25) | **`0.9554`** (`100`-case E2E) | `evals/deepeval/run_compiler_eval.py` |
| **Validation Faithfulness** | `>= 0.92` | `0.8947` | **`0.9895`** (`0.9883` Rogan-Gladen) | `evals/judges/validate_judges.py` (`TPR=1.00, TNR=0.93`) |
| **Prompt-Injection Block Rate** | `100.0%` | `96.0%` (`24/25`) | **`100.0%`** (`25/25` Promptfoo; `2.43 ms` pre-LLM) | `evals/promptfoo/run_redteam_gate.py` |
| **Sync Dashboard Read P95** | `< 250 ms` | `0.89 ms` | **`0.89 ms`** (`14.14 ms` @ `500` burst) | `evals/deepeval/run_load_and_latency_bench.py` |
| **Async Pipeline P95** | `<= 12.0 s` | `40.92 ms` | **`121.15 ms`** (`MOCK_AI` burst) / **`2.09 s`** (live `qwen2.5:1.5b`) | `evals/deepeval/run_load_and_latency_bench.py` |
| **Est. Cost / Capture (`Gemini 4 Carbon`)** | `<= $0.004` | `$0.000050` | **`$0.000067`–`$0.00038`** (`$0.00` CI) | `apps/ai-engine/api/telemetry.py` |

### 3.2 4-Way Retrieval & Reranking Ablation (`evals/deepeval/run_retrieval_ablation.py`)

| Configuration | Precision@1 | Recall@5 | MRR@10 | Dedupe/Conflict F1 | P95 Latency |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Pure Sparse (`tsvector` BM25) | `0.7667` | `0.8667` | `0.8103` | `0.5769` | `2.361 ms` |
| Pure Dense (`pgvector` `768`-d cosine) | `0.9667` | `1.0000` | `0.9833` | `0.9212` | `2.352 ms` |
| Hybrid RRF ($k=60, 0.65/0.35$) | `0.9000` | `1.0000` | `0.9344` | `0.9212` | `2.360 ms` |
| **Hybrid RRF + Reranker (Selected)** | **`1.0000`** | **`1.0000`** | **`1.0000`** | **`0.9327`** | **`2.502 ms`** |

---

## 4. Security, Privacy & Production Documentation Sitemap

- **Security & OWASP 2026 Control Matrix (`LLM01–LLM10` & `ASI01–ASI10`):** [`SECURITY.md`](SECURITY.md)
- **System Architecture & State Invariants:** [`docs/architecture.md`](docs/architecture.md) · [`docs/scoping.md`](docs/scoping.md) · [`docs/data-card.md`](docs/data-card.md)
- **Error Analysis (`112` Traces) & Calibrated Binary Judges (`80` Labels):** [`evals/error_analysis/error_analysis_report.md`](evals/error_analysis/error_analysis_report.md) · [`evals/judges/README.md`](evals/judges/README.md)
- **Behind-the-Scenes Engineering Logs:** [`docs/build-journal.md`](docs/build-journal.md) · [`docs/metrics-ledger.md`](docs/metrics-ledger.md) · [`docs/learning-log.md`](docs/learning-log.md)
- **Architecture Decision Records (`ADR-001`..`008`):**
  - [`ADR-001`](docs/adr/ADR-001-gemini-4-carbon-adapter.md) Gemini 4 Carbon Thin Adapter · [`ADR-002`](docs/adr/ADR-002-neon-pgvector-hybrid-over-standalone-vectordb.md) Neon `pgvector` + `tsvector` · [`ADR-003`](docs/adr/ADR-003-langgraph-hitl-interrupt-gate.md) LangGraph HITL `interrupt()` · [`ADR-004`](docs/adr/ADR-004-three-tier-extraction-waterfall.md) 3-Tier Extraction Waterfall
  - [`ADR-005`](docs/adr/ADR-005-hybrid-rrf-and-reranker-tradeoff.md) Hybrid RRF & Reranker Ablation · [`ADR-006`](docs/adr/ADR-006-cascading-privacy-delete-and-grounded-safety-gate.md) Safety Gate & 4-Tier Cascading Delete · [`ADR-007`](docs/adr/ADR-007-binary-judge-calibration-over-likert-scales.md) Binary Judge `TPR`/`TNR` Calibration · [`ADR-008`](docs/adr/ADR-008-otel-pii-redaction-and-provider-failover.md) PII-Redacted OTel & Failover
- **Operational Runbooks & Cloud IaC:** [`deploy.md`](docs/runbooks/deploy.md) · [`rollback.md`](docs/runbooks/rollback.md) · [`incident-response.md`](docs/runbooks/incident-response.md) · [`backup-restore.md`](docs/runbooks/backup-restore.md) · [`infra/docker/`](infra/docker/) · [`infra/terraform/`](infra/terraform/)
- **Case Study & Launch Guides:** [`case-study.md`](docs/launch/case-study.md) · [`marketing-plan.md`](docs/launch/marketing-plan.md) · [`demo-script.md`](docs/launch/demo-script.md)
