# Outside Engineer Design & Code Review Packet (`docs/reviews/engineer-review-01.md`)

> **Review Status:** `READY_FOR_EXTERNAL_ENGINEER_REVIEW` (Packet prepared; populate Section 3 only after a real peer/senior engineer completes independent review).

---

## 1. 5-Minute Reviewer Onboarding & Reproduction Commands

```bash
git clone <repo-url> osmosis && cd osmosis
make setup
make ci          # Ruff, Mypy --strict, ESLint, tsc, Pytest, Judge TPR/TNR, 25-case Smoke Eval, Ablation, Promptfoo 100%, Next Build, Gitleaks
make test-e2e    # 10 Playwright E2E + Axe WCAG 2.1 AA Dark/Light suites
```

---

## 2. High-Value Review Focus Areas

1. **Trust & Mutation Boundary (`ADR-003`, `ADR-006`, `SECURITY.md`):**
   - `apps/ai-engine/guardrails/prompt_defense.py` (`<untrusted_source>` escaping + normalized Base64 padding decode)
   - `apps/ai-engine/graph/compiler.py` (`Node 6 interrupt()` gate)
   - `apps/ai-engine/db/lifestyle_repo.py` (PostgreSQL `FORCE ROW LEVEL SECURITY` + explicit `.where(user_id == ...)` defense-in-depth)
2. **Retrieval & Evaluation Rigor (`ADR-005`, `ADR-007`):**
   - `evals/datasets/golden_v1.jsonl` (`SHA-256` cryptographic freeze lock)
   - `evals/error_analysis/error_analysis_report.md` (`112` traces, `FM-00`..`FM-06` axial taxonomy)
   - `evals/judges/README.md` (`80` human calibration labels, `TPR = 1.0000`, `TNR = 0.9250`, Rogan-Gladen correction)
3. **Resilience & Cold-Start Hygiene (`ADR-004`, `ADR-008`):**
   - `apps/ai-engine/llm/adapter.py` (`LITELLM_LOCAL_MODEL_COST_MAP=True` + bounded `asyncio.wait_for` failover)
   - `docs/runbooks/` (`deploy.md`, `rollback.md`, `incident-response.md`, `backup-restore.md`)

---

## 3. External Engineer Review Findings Log (Populate Upon Live Review)

| Finding ID | Reviewer Handle / Role | Severity | File / Component | Finding Summary | Resolution Commit |
| :--- | :--- | :---: | :--- | :--- | :--- |
| `ER-01` | *Pending external reviewer* | — | — | — | — |
