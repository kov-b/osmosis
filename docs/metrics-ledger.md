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

---

## 2. Retrieval & Reranking Ablation Ledger (Scheduled: Act II Phase 3)

Dataset: `evals/datasets/golden_v1.jsonl` (`100` frozen scenarios — `SHA256: 0322c4db63cc32a72295261afd177b6d37e39affa54b069684d3d85fcb8be528`).

| Configuration | Precision@5 | Recall@5 | MRR@10 | Dedupe/Conflict F1 | P95 Retrieval Latency (ms) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Pure Dense Vector (`pgvector` HNSW cosine) | `PENDING` | `PENDING` | `PENDING` | `PENDING` | `PENDING` |
| Pure Sparse Lexical (`tsvector` BM25) | `PENDING` | `PENDING` | `PENDING` | `PENDING` | `PENDING` |
| Hybrid RRF ($k=60, w_{dense}=0.65, w_{sparse}=0.35$) | `PENDING` | `PENDING` | `PENDING` | `PENDING` | `PENDING` |
| Hybrid RRF + Cross-Encoder Reranker | `PENDING` | `PENDING` | `PENDING` | `PENDING` | `PENDING` |

---

## 3. End-to-End Compiler Quality, Safety & Unit Economics (Scheduled: Act II–III)

| Metric | Target Threshold | Measured Baseline | Measured Latest | Source / Command |
| :--- | :--- | :--- | :--- | :--- |
| JSON Schema Compliance | `>= 99.5%` | `PENDING` | `PENDING` | `make eval` |
| Multi-Atom Split F1 | `>= 0.90` | `PENDING` | `PENDING` | `evals/deepeval/` |
| Dual-Axis Routing Macro-F1 | `>= 0.88` | `PENDING` | `PENDING` | `evals/deepeval/` |
| Duplicate & Conflict F1 | `>= 0.85` | `PENDING` | `PENDING` | `evals/deepeval/` |
| Validation Faithfulness | `>= 0.92` | `PENDING` | `PENDING` | `evals/deepeval/` |
| Prompt-Injection Block Rate | `100%` | `PENDING` | `PENDING` | `evals/promptfoo/` |
| Sync Read API P95 Latency | `< 250 ms` | `PENDING` | `PENDING` | `k6` load suite |
| Async Extraction+Compile P95 | `<= 12.0 s` | `PENDING` | `PENDING` | Langfuse traces |
| Mean Cost per Capture (`Gemini 4 Carbon`) | `<= $0.004` | `PENDING` | `PENDING` | Langfuse cost ledger |
