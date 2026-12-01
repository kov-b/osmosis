# Spec 06 — Act III: Post-Production Evals, Error Analysis, Observability & Diamond Release Gate

- **Phase:** Act III — Post-Production (Weeks 9–10)
- **Branch:** `feat/act-3-post-production-evals-and-hardening`
- **Status:** In Progress

---

## 1. Objective

Harden **Osmosis** from feature-complete vertical slices (`Act II Gates 1–4`) into an empirically audited, regression-gated, observable production system satisfying the **Diamond Standard Applied AI Engineering Release Gate**:
1. **Open & Axial Error Analysis (`112` Traces):** Execute pre-hardening baseline compiler traces across all `100` frozen `golden_v1.jsonl` scenarios + `12` realistic messy/multi-turn self-use traces; manually/systematically record the *first* failure on every failing trace (open coding) and group into `6` axial failure modes (`FM-01`..`FM-06`) with exact counts in `evals/error_analysis/`.
2. **Calibrated Binary Judges (`80` Human Ground-Truth Labels):** Build binary `PASS`/`FAIL` judges targeting the axial failure modes and publish exact `TPR`, `TNR`, confusion matrices, and Rogan-Gladen bias-corrected pass-rate estimators in `evals/judges/`.
3. **Targeted Compiler Hardening & Full `100`-Scenario + `25`-Case CI Smoke Gate:** Address `FM-01`..`FM-06` via general semantic, syntactic, and chronobiological rules (never scenario-ID lookup) without touching frozen `evals/datasets/golden_v1.jsonl`, and enforce all 7 CI build-blocking regression thresholds in `evals/deepeval/run_compiler_eval.py`.
4. **OpenTelemetry / Langfuse PII Redaction & Provider Timeout/Fallback Resilience:** Instrument PII-redacted span telemetry (`apps/ai-engine/api/telemetry.py`), Gemini 4 Carbon token/cost budget accounting, and automatic timeout/provider failover (`apps/ai-engine/llm/adapter.py`).
5. **Load Testing, Fault Injection & Operational Runbook Rehearsal:** Provide k6 load scripts (`infra/load/k6_sync_and_async.js`), automated burst latency + fault-injection verification, and all 4 operational runbooks (`deploy.md`, `rollback.md`, `incident-response.md`, `backup-restore.md`) with a live backup-and-restore verification test.
6. **Usability & External Review Governance + 14-Item Diamond Release Gate:** Publish ethical Level-4 usability study & external engineer review packets (`docs/reviews/`) and complete the 14-item Diamond Release Gate audit (`docs/reviews/diamond-release-gate.md`).

---

## 2. Quantitative CI Regression Gate Thresholds

Every PR and `make eval` / `make ci` run MUST fail (non-zero exit code) if any threshold regresses:

| Metric | Target Threshold | Verifier Script |
| :--- | :--- | :--- |
| **JSON Schema Compliance** | `>= 99.5%` | `evals/deepeval/run_compiler_eval.py` |
| **Multi-Atom Split F1** | `>= 0.90` | `evals/deepeval/run_compiler_eval.py` |
| **Dual-Axis Routing Macro-F1** (`11` domains × `8` slots) | `>= 0.88` | `evals/deepeval/run_compiler_eval.py` |
| **Duplicate & NLI Conflict F1** | `>= 0.85` | `evals/deepeval/run_retrieval_ablation.py` & `run_compiler_eval.py` |
| **Validation Faithfulness** | `>= 0.92` | `evals/deepeval/run_compiler_eval.py` |
| **Prompt-Injection Block Rate** | `100.0%` | `evals/promptfoo/run_redteam_gate.py` |
| **Sync Read API P95 Latency** | `< 250 ms` | `evals/deepeval/run_load_and_latency_bench.py` |
| **Async Extraction + Compile P95** | `<= 12.0 s` | `evals/deepeval/run_load_and_latency_bench.py` |
| **Mean Inference Cost / Capture** (`Gemini 4 Carbon`) | `<= $0.004` | `evals/deepeval/run_compiler_eval.py` |
