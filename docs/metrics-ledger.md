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
| 2026-11-30 | Act I Initial Harness | macOS `aarch64`, Next.js `15.5.29` | Production Static Build (`apps/web`) | `1805 ms` compile (`103 kB` First Load JS) | `PASS` |

---

## 2. Retrieval & Reranking Ablation Ledger (Scheduled: Act II Phase 3)

Dataset: `evals/datasets/golden_v1.jsonl` (`100` frozen scenarios — pending freeze in Act I Step 4).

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
