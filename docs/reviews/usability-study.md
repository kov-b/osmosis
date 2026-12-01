# 5-Person Outside Usability Study Protocol & Ledger (`docs/reviews/usability-study.md`)

> **Status:** `0 / 5` Live External Sessions Recorded (`READY_FOR_PARTICIPANT_ONBOARDING`)  
> **Diamond Standard Integrity Rule:** Never fabricate synthetic participant quotes, completion rates, or fake human sessions. All technical privacy prerequisites required prior to recruiting outside participants are verified below.

---

## 1. Pre-Recruitment Security & Privacy Gate Receipt (Mandatory Prerequisite)

Per security and privacy governance (`SECURITY.md`), outside participants may **only** be recruited after access control, export, and cascading deletion tests pass:
- [x] **PostgreSQL 16 `NOBYPASSRLS` + Superuser Defense-in-Depth:** Verified (`tests/test_db_rls_and_seeds.py` — `2/2 PASS`).
- [x] **Cross-User `HTTP 403 Forbidden` Boundary:** Verified (`tests/test_phase4_security_and_privacy.py` & `phase4-guardrails-privacy.spec.ts` — `PASS`).
- [x] **One-Click Portable JSON Export (`GET /v1/lifestyle/export`):** Verified (`PASS`).
- [x] **Zero-Residual Four-Tier Cascading Delete (`DELETE /v1/lifestyle/data`):** Verified (`0` residual records across DB, Neo4j, R2, and job caches).
- [x] **OpenTelemetry PII Scrubbing (`redact_pii`):** Verified (`tests/test_fault_injection_and_telemetry.py` — `PASS`).

---

## 2. 25-Minute Moderated Task Script (5 Tasks, Think-Aloud)

1. **Task 1 — Multi-Tip Reel Compilation (5 min):** Click or paste `Multi-Tip Reel (3 Atoms)`, watch the live SSE stages (`extracting → validating → slotting → ready_for_triage`), inspect the 3 split protocols, and approve into Today's Flow.
2. **Task 2 — Anti-Bro-Science Hype Filter (5 min):** Submit `Clickbait Hype Reel` (`undiluted oregano oil`), inspect the `RED FLAG` warning + safety caveat + automatic `Experiment` downgrade, and verify that approving places it in the **Incubator Queue** rather than active habits.
3. **Task 3 — NLI Protocol Conflict Resolution & Graph Lineage (6 min):** With `16:8 Time-Restricted Fasting` active, submit `35g Waking Protein`, resolve the **NLI Conflict Card**, and inspect the `CONTRADICTS` edge in `Relationship Graph (Neo4j)`.
4. **Task 4 — Cognitive Load Overflow & Habit Swap (5 min):** Fill `Upon Waking` to `3/3` capacity, observe automatic Incubator routing on a 4th capture, and execute an atomic **Habit Swap**.
5. **Task 5 — Sovereign Data Export & Cascading Delete (4 min):** Export personal JSON archive and execute **Delete All My Data**, confirming `0 residual records remaining`.

---

## 3. Live Session Synthesis Table (Populate With Real Consenting Users Only)

| Participant ID | Background (Outside Household) | Consent Signed | Tasks Completed (`/5`) | Proposal Acceptance Rate | Top Observed Friction | Post-Session Data Deleted? |
| :--- | :--- | :---: | :---: | :---: | :--- | :---: |
| `U01` | *Pending live session* | — | — | — | — | — |
| `U02` | *Pending live session* | — | — | — | — | — |
| `U03` | *Pending live session* | — | — | — | — | — |
| `U04` | *Pending live session* | — | — | — | — | — |
| `U05` | *Pending live session* | — | — | — | — | — |
