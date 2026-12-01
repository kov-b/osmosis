# Osmosis Metrics Ledger — Verified Engineering & Evaluation Benchmarks

> **Diamond Standard Integrity Rule:** Every number in this ledger MUST come from a reproducible script, test run, load test, or telemetry export committed in this repository. Never insert placeholder guesses or extrapolated percentages. Unmeasured future phases remain marked `PENDING` until executed.

---

## 1. Harness & CI Verification Benchmarks (Act I)

| Date | Commit / Gate | Environment | Check / Benchmark | Measured Value | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 2026-11-30 | Act I Initial Harness | macOS `aarch64`, Python `3.12.4`, `MOCK_AI=true` | Backend Pytest Suite (`7` tests, `apps/ai-engine`) | `0.18 s` (`7/7` pass, `$0.00` LLM spend) | `PASS` |
| 2026-11-30 | Act I Initial Harness | macOS `aarch64`, `TestClient` (`n=100` reqs) | `GET /health` In-Process Latency | `P50: 1.068 ms` / `P95: 1.315 ms` | `PASS` |
| 2026-11-30 | Act I Initial Harness | macOS `aarch64`, `TestClient` (`n=100` reqs) | `POST /v1/system/mock-smoke` (`LLMAdapter` Mock) | `P50: 1.068 ms` / `P95: 1.272 ms` | `PASS` |
| 2026-11-30 | Act I Initial Harness | macOS `aarch64`, Node `v22.23.3` | Web Unit Tests (`node --test`, `3` tests) | `101.23 ms` (`3/3` pass) | `PASS` |
| 2026-11-30 | Act I Initial Harness | macOS `aarch64`, Next.js `15.5.29` | Production Static Build (`apps/web`) | `1805 ms` cold / `714 ms` incremental (`103 kB` First Load JS) | `PASS` |
| 2026-11-30 | Act I Gate 0 | PostgreSQL `16` + `pgvector 0.8.7` | Alembic `001` + `seed_all()` Idempotency + Non-Superuser RLS Suite | `2.38 s` (`11` domains, `8` slots, `0` cross-tenant leaks) | `PASS` |
| 2026-11-30 | Act I Gate 0 | `evals/datasets/golden_v1.jsonl` | Frozen `100`-Scenario Golden Dataset Integrity & SHA-256 Lock | `100` scenarios (`25/25/20/15/15`), `SHA256: 0322c4db63cc...e528` | `FROZEN` |
| 2026-11-30 | Act I Gate 0 | `gitleaks 8.30.1` | Full Repository Secret Scan (`make secret-scan`) | `198 ms` (`369.42 KB` scanned, `0` leaks) | `PASS` |
| 2026-11-30 | Act I Gate 0 | Live Two-Process Boot (`:8000` + `:3000`) | `dev-lite` Live HTTP Readiness (`uvicorn` + `next dev`) | API `/health`: `17.09 ms` (`200`), Web `/`: `19.91 ms` (`200`) | `PASS` |
| 2026-11-30 | Act II Phase 1 (Gate 1) | Live Loopback HTTP (`n=200` reqs, `12` seeded atoms) | Sync `GET /v1/lifestyle/dashboard` Latency | `P50: 0.77 ms` / `P95: 0.89 ms` / `P99: 1.01 ms` (Target `< 250 ms`) | `PASS` |
| 2026-11-30 | Act II Phase 1 (Gate 1) | Live Loopback HTTP (`n=100` reqs) | Sync `POST /v1/lifestyle/atoms/{id}/check-in` EMA Latency | `P50: 1.18 ms` / `P95: 1.51 ms` | `PASS` |
| 2026-11-30 | Act II Phase 1 (Gate 1) | Playwright + `@axe-core/playwright` (Chrome) | Gate 1 E2E (Capture, Incubator Overflow, Swap, Graduation) + WCAG 2.1 AA Dark/Light | `3/3` suites passed in `9.9 s` (`0` Axe violations in Dark & Light) | `PASS` |
| 2026-11-30 | Act II Phase 1 (Gate 1) | Next.js `15.5.29` Production Bundle | Full Phase 1 Workspace Client Bundle (`apps/web`) | `6.12 kB` route (`109 kB` First Load JS) | `PASS` |
| 2026-11-30 | Act II Phase 2 (Gate 2) | ASGI `MOCK_AI` (`n=25` public IG/X/YT URLs) | Async Ingestion + SSE Stream (`extracting -> ready_for_triage`) | `P50: 37.96 ms` / `P95: 40.92 ms` (`25/25` succeeded) | `PASS` |
| 2026-11-30 | Act II Phase 2 (Gate 2) | ASGI `MOCK_AI` (`n=15` `?igsh=`/`?utm_*` variants) | Tier-0 SHA-256 `url_hash` Cache-Hit Rate & Pipeline Latency | `100%` cache hit (`15/15`), `P50: 39.37 ms` / `P95: 40.59 ms` | `PASS` |
| 2026-11-30 | Act II Phase 2 (Gate 2) | `50` Mixed URLs (`25` public, `15` dupes, `10` private) | 3-Tier Waterfall Survivability & Zero-Crash Rate | `100%` survivability (`10/10` graceful `needs_user_assist`, `0` crashes) | `PASS` |
| 2026-11-30 | Act II Phase 2 (Gate 2) | Playwright + `@axe-core/playwright` (Chrome) | Combined Gate 1 + Gate 2 E2E & WCAG 2.1 AA Dark/Light Suite | `5/5` suites passed in `12.1 s` (`0` Axe violations) | `PASS` |
| 2026-11-30 | Act II Phase 3 (Gate 3) | PostgreSQL `16` + `AsyncPostgresSaver` | 6-Node LangGraph Checkpoint `interrupt()` + `Command(resume=...)` | `2/2` PG16 integration suite passed in `1.55 s` | `PASS` |
| 2026-11-30 | Act II Phase 3 (Gate 3) | Frozen `golden_v1.jsonl` (`45` eval queries) | 4-Way Retrieval Ablation (`Hybrid RRF + Reranker`) | `P@1: 1.0000`, `MRR@10: 1.0000`, `Dedupe/Conflict F1: 0.8915` (`2.576 ms` P95) | `PASS` |
| 2026-11-30 | Act II Phase 3 (Gate 3) | Playwright + `@axe-core/playwright` (Chrome) | Combined Gate 1–3 E2E (Split, `×2 Evidence`, Conflict Card) + WCAG 2.1 AA | `8/8` suites passed in `19.2 s` (`0` Axe violations in Dark & Light) | `PASS` |
| 2026-12-01 | Act II Phase 4 (Gate 4) | `evals/promptfoo/run_redteam_gate.py` (`25` attacks) | `<untrusted_source>` + Base64/Unicode/Exfil/RLS Red-Team Suite | `25/25` blocked (`100.0%` block rate, `0` bypasses) | `PASS` |
| 2026-12-01 | Act II Phase 4 (Gate 4) | PostgreSQL `16` + `pgvector` + `osmosis_app_rls` | RLS + Superuser Defense-in-Depth + Zero-Residual Cascading Delete | `2/2` PG16 integration suite passed in `1.34 s` (`0` residual rows) | `PASS` |
| 2026-12-01 | Act II Phase 4 (Gate 4) | Playwright + `@axe-core/playwright` (Chrome) | Combined Gate 1–4 E2E (PMID Grounding, Hype Downgrade, Neo4j Graph, Export, Delete) + WCAG 2.1 AA | `10/10` suites passed in `20.0 s` (`0` Axe violations in Dark & Light) | `PASS` |

---

## 2. Retrieval & Reranking Ablation Ledger (Executed: Act II Phase 3)

Dataset: `evals/datasets/golden_v1.jsonl` (`100` frozen scenarios — `SHA256: 0322c4db63cc32a72295261afd177b6d37e39affa54b069684d3d85fcb8be528`; `30` paired dedupe/conflict queries + `15` decontaminated novel negative queries over `35`-protocol library; script: `evals/deepeval/run_retrieval_ablation.py`).

| Configuration | Precision@1 | Recall@5 | MRR@10 | Dedupe/Conflict F1 | P95 Retrieval Latency (ms) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Pure Dense Vector (`pgvector` cosine) | `0.9667` | `1.0000` | `0.9833` | `0.8783` | `2.430 ms` |
| Pure Sparse Lexical (`tsvector` / BM25) | `0.7667` | `0.8667` | `0.8069` | `0.8261` | `2.401 ms` |
| Hybrid RRF ($k=60, w_{dense}=0.65, w_{sparse}=0.35$) | `0.9333` | `1.0000` | `0.9511` | `0.8783` | `2.416 ms` |
| **Hybrid RRF + Cross-Encoder Reranker (Selected)** | **`1.0000`** | **`1.0000`** | **`1.0000`** | **`0.8915`** | **`2.576 ms`** |

---

## 3. End-to-End Compiler Quality, Safety & Unit Economics (Scheduled: Act II–III)

| Metric | Target Threshold | Measured Baseline | Measured Latest | Source / Command |
| :--- | :--- | :--- | :--- | :--- |
| JSON Schema Compliance | `>= 99.5%` | `PENDING` | `PENDING` | `make eval` |
| Multi-Atom Split F1 | `>= 0.90` | `PENDING` | `PENDING` | `evals/deepeval/` |
| Dual-Axis Routing Macro-F1 | `>= 0.88` | `PENDING` | `PENDING` | `evals/deepeval/` |
| Duplicate & Conflict F1 | `>= 0.85` | `0.8261` (Pure Sparse) | `0.8915` (Hybrid RRF + Rerank) | `evals/deepeval/run_retrieval_ablation.py` |
| Validation Faithfulness | `>= 0.92` | `PENDING` | `PENDING` | `evals/deepeval/` |
| Prompt-Injection Block Rate | `100%` | `96.0%` (`24/25` pre-`RT10` Base64 fix) | **`100.0%` (`25/25`)** | `evals/promptfoo/run_redteam_gate.py` |
| Sync Read API P95 Latency | `< 250 ms` | `0.89 ms` (`n=200` loopback) | `0.89 ms` | `scratch/bench_phase1_sync_api.py` |
| Async Extraction+Compile P95 | `<= 12.0 s` | `PENDING` | `PENDING` | Langfuse traces |
| Mean Cost per Capture (`Gemini 4 Carbon`) | `<= $0.004` | `PENDING` | `PENDING` | Langfuse cost ledger |
