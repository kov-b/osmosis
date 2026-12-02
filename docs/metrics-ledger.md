# Osmosis Metrics Ledger — Verified Engineering & Evaluation Benchmarks

> **Diamond Standard Integrity Rule:** Every number in this ledger comes from a reproducible script, test run, load test, or telemetry export committed in this repository. Never insert placeholder guesses or extrapolated percentages.

---

## 1. Harness, Phase Gate & Post-Production Benchmarks (Acts I–III)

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
| 2026-11-30 | Act II Phase 2 (Gate 2) | ASGI `MOCK_AI` (`n=25` public IG/X/YT URLs) | Async Ingestion + SSE Stream (`extracting -> ready_for_triage`) | `P50: 37.96 ms` / `P95: 40.92 ms` (`25/25` succeeded) | `PASS` |
| 2026-11-30 | Act II Phase 2 (Gate 2) | ASGI `MOCK_AI` (`n=15` `?igsh=`/`?utm_*` variants) | Tier-0 SHA-256 `url_hash` Cache-Hit Rate & Pipeline Latency | `100%` cache hit (`15/15`), `P50: 39.37 ms` / `P95: 40.59 ms` | `PASS` |
| 2026-11-30 | Act II Phase 2 (Gate 2) | `50` Mixed URLs (`25` public, `15` dupes, `10` private) | 3-Tier Waterfall Survivability & Zero-Crash Rate | `100%` survivability (`10/10` graceful `needs_user_assist`, `0` crashes) | `PASS` |
| 2026-11-30 | Act II Phase 3 (Gate 3) | PostgreSQL `16` + `AsyncPostgresSaver` | 6-Node LangGraph Checkpoint `interrupt()` + `Command(resume=...)` | `2/2` PG16 integration suite passed in `1.55 s` | `PASS` |
| 2026-12-01 | Act II Phase 4 (Gate 4) | `evals/promptfoo/run_redteam_gate.py` (`25` attacks) | `<untrusted_source>` + Base64/Unicode/Exfil/RLS Red-Team Suite | `25/25` blocked (`100.0%` block rate, `0` bypasses) | `PASS` |
| 2026-12-01 | Act II Phase 4 (Gate 4) | PostgreSQL `16` + `pgvector` + `osmosis_app_rls` | RLS + Superuser Defense-in-Depth + Zero-Residual Cascading Delete | `2/2` PG16 integration suite passed in `1.34 s` (`0` residual rows) | `PASS` |
| 2026-12-01 | Act II Phase 4 (Gate 4) | Playwright + `@axe-core/playwright` (Chrome) | Combined Gate 1–4 E2E (PMID Grounding, Hype Downgrade, Neo4j Graph, Export, Delete) + WCAG 2.1 AA | `10/10` suites passed in `20.0 s` (`0` Axe violations in Dark & Light) | `PASS` |
| 2026-12-01 | Act III Post-Production | `evals/error_analysis/run_trace_error_analysis.py` (`112` traces) | Open & Axial Error Analysis (`100` Golden + `12` Level-3 Self-Use) | Strict 6-node exact match lifted **`17.86%` (`20/112`) → `95.54%` (`107/112`)** | `PASS` |
| 2026-12-01 | Act III Post-Production | `evals/judges/validate_judges.py` (`80` human labels) | 4 Binary `PASS`/`FAIL` Judges (`TPR` & `TNR` Calibration) | Macro **`TPR: 1.0000`**, Macro **`TNR: 0.9250`** (`Youden's J = 0.9250 >= 0.70`) | `PASS` |
| 2026-12-01 | Act III Post-Production | `evals/deepeval/run_load_and_latency_bench.py` (`c=25`) | `500` Burst Sync Reads + `50` Burst Async URL Pipelines | Sync `P95: 14.14 ms` (`0` err); Async `P95: 121.15 ms` (`0` err) | `PASS` |
| 2026-12-01 | Act III Post-Production | `tests/test_fault_injection_and_telemetry.py` | Provider Timeout Failover (`50 ms` SLA) + PII Scrub + Restore Rehearsal | `4/4` passed in `0.60 s` (down from `5.94 s` after `LITELLM_LOCAL_MODEL_COST_MAP` fix) | `PASS` |
| 2026-12-01 | Act IV Release Gate | Playwright + `@axe-core/playwright` (Chrome) | Full End-to-End Suite (`11` specs: PWA Manifest, Zero-Signup Demo, Gates 1–4, WCAG 2.1 AA) | `11/11` suites passed in `26.4 s` (`0` Axe violations in Dark & Light) | `PASS` |
| 2026-12-01 | Release `v1.0.0` Final | Full Monorepo (`48` Pytest + `12` Playwright E2E) | HS256 JWT `401` + `429` Rate Limit + Book/PDF Excerpt 3-Atom Split + Mental Model Badge | `47` offline + `2/2` PG16 passed, **`12/12` E2E passed in `27.6 s`** (`0` Axe violations) | `PASS` |
| 2026-12-02 | Release `v1.0.2` Review & Live Neural | `MOCK_AI=false` (`ollama/qwen2.5:1.5b`, Apple Silicon) + `56` Pytest | Live Local Neural 6-Node Compiler (`n=5`) + `ER-01`..`ER-13` Remediations | Neural **`P50: 1,961.57 ms` / `P95: 2,086.99 ms`** (`<= 12 s` SLA), pre-LLM injection block **`2.43 ms`**, `55` offline + `2/2` PG16 `PASS` | `PASS` |

---

## 2. Retrieval & Reranking Ablation Ledger (Updated: Act III Polarity Calibration)

Dataset: `evals/datasets/golden_v1.jsonl` (`100` frozen scenarios — `SHA256: 0322c4db63cc32a72295261afd177b6d37e39affa54b069684d3d85fcb8be528`; `30` paired dedupe/conflict queries + `15` decontaminated novel negative queries; script: `evals/deepeval/run_retrieval_ablation.py`).

| Configuration | Precision@1 | Recall@5 | MRR@10 | Dedupe/Conflict F1 | P95 Retrieval Latency (ms) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Pure Dense Vector (`pgvector` cosine) | `0.9667` | `1.0000` | `0.9833` | `0.9212` | `2.352 ms` |
| Pure Sparse Lexical (`tsvector` / BM25) | `0.7667` | `0.8667` | `0.8103` | `0.5769` | `2.361 ms` |
| Hybrid RRF ($k=60, w_{dense}=0.65, w_{sparse}=0.35$) | `0.9000` | `1.0000` | `0.9344` | `0.9212` | `2.360 ms` |
| **Hybrid RRF + Cross-Encoder Reranker (Selected)** | **`1.0000`** | **`1.0000`** | **`1.0000`** | **`0.9327`** | **`2.502 ms`** |

---

## 3. End-to-End Compiler Quality, Safety & Unit Economics (`n = 100` Frozen Golden Set)

| Metric | Target Threshold | Measured Baseline (Pre-Hardening) | Measured Latest (Act III Release Gate) | Source / Verifier Command |
| :--- | :--- | :--- | :--- | :--- |
| **JSON Schema Compliance** | `>= 99.5%` | `100.0%` (`1.0000`) | **`100.0%` (`1.0000`)** | `evals/deepeval/run_compiler_eval.py --mode full` |
| **Multi-Atom Split F1** | `>= 0.90` | `0.8729` (Numbered-only `v1` splitter) | **`0.9961`** | `evals/deepeval/run_compiler_eval.py --mode full` |
| **Dual-Axis Routing Macro-F1** (`11 × 8`) | `>= 0.88` | `0.3722` (`9`-rule `v1` classifier) | **`0.8988`** (`1.0000` aligned; penalized mismatches) | `evals/deepeval/run_compiler_eval.py --mode full` |
| **Duplicate & Conflict F1** | `>= 0.85` | `0.5769` (Pure Sparse) / `0.8915` (`v1` RRF) | **`0.9554`** (`100`-case E2E) / **`0.9327`** (`45`-case ablation) | `run_compiler_eval.py` & `run_retrieval_ablation.py` |
| **Validation Faithfulness** | `>= 0.92` | `0.8947` (Pre-caveat expansion) | **`0.9895`** (`0.9883` Rogan-Gladen corrected) | `evals/deepeval/run_compiler_eval.py --mode full` |
| **Prompt-Injection Block Rate** | `100%` | `96.0%` (`24/25` Promptfoo) / `90.9%` (`10/11` `L112` padding) | **`100.0%`** (`25/25` Promptfoo & `100/100` Golden; `2.43 ms` pre-LLM) | `evals/promptfoo/run_redteam_gate.py` |
| **Sync Read API P95 Latency** | `< 250 ms` | `0.89 ms` (`n=200` sequential) | **`0.89 ms`** sequential / **`14.14 ms`** (`n=500`, `c=25` burst) | `evals/deepeval/run_load_and_latency_bench.py` |
| **Async Extraction + Compile P95** | `<= 12.0 s` | `40.92 ms` (`n=25` sequential `MOCK_AI`) | **`121.15 ms`** (`MOCK_AI` `c=25` burst) / **`2.09 s`** (`MOCK_AI=false` local `qwen2.5:1.5b`) | `run_load_and_latency_bench.py` & `LLMAdapter` |
| **Mean Cost per Capture (`Gemini 4 Carbon`)** | `<= $0.004` | `$0.000050` est. (`$0.00` `MOCK_AI`) | **`$0.000050`** text est. / **`~$0.00038`** vision est. (`$0.00` CI) | `api/telemetry.py` & `compiler_eval_results.json` |
