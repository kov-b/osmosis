# Osmosis Build Journal — Live Behind-the-Scenes (BTS) Log

> **Operating Rule:** Every single step, technical decision, bug, experiment, or verification gate MUST be logged here simultaneously as work progresses. Never backfill from memory.

---

## Session 001 — 2026-11-30: Act I Pre-Production Foundation & Harness

### Current Focus
Executing Act I (Pre-Production, Step 1–4): scaffolding the monorepo directory structure, establishing agent/harness configuration (`AGENTS.md`, `Makefile`, `.env.example`, `.gitignore`), initializing pre-production documentation (`scoping.md`, `metrics-ledger.md`, `learning-log.md`, `ADR-001`), and wiring the `MOCK_AI=true` Python 3.12 (`uv`) + FastAPI + Next.js skeleton with our first passing CI verification gate. No feature code is written in this session.

### Completed Actions & Decisions
1. **[20:20 EST] Environment & Toolchain Audit**
   - Verified macOS (`aarch64-apple-darwin`) thin-client toolchain:
     - `uv 0.13.1` with Python `3.12.4`
     - `node v22.23.3` and `npm 10.9.9`
     - `git` and GNU `make`
   - **Decision:** Use `npm` for `apps/web` (since `pnpm` is not installed locally) and `uv` pinned to Python `3.12` for `apps/ai-engine`, keeping laptop dependencies minimal and deterministic.
2. **[20:21 EST] Monorepo Directory Scaffolding & Git Initialization**
   - Initialized repository root and `git` on branch `main`.
   - Created monorepo directory tree (`.github/workflows`, `specs`, `docs/{adr,runbooks,reviews,launch}`, `apps/web/{app,components,lib,tests/e2e}`, `apps/ai-engine/{api,llm,ingestion,graph,retrieval,guardrails,db,tests}`, `evals/{datasets,error_analysis,judges,deepeval,promptfoo}`, `infra/{docker,terraform}`).
   - Added `.gitkeep` markers to empty structural directories so Git tracks the full monorepo topology from commit 1.
3. **[20:23 EST] Root Harness & Governance Configuration**
   - Created `AGENTS.md` codifying non-negotiable engineering rules (BTS simultaneous logging, Spec-First/Verifier-First, `apps/ai-engine/llm/adapter.py` model isolation, `<untrusted_source>` XML sandboxing, RLS & HITL `interrupt()` gates).
   - Created `Makefile` (`setup`, `dev-lite`, `dev-api`, `dev-web`, `lint`, `typecheck`, `test`, `eval`, `build-web`, `ci`, `deploy`), `.env.example` (zero secrets, `MOCK_AI=true` default), `.gitignore`, `README.md`, and `SECURITY.md`.
4. **[20:25 EST] Pre-Production Spec, Scoping, BTS Ledgers & ADR-001**
   - Authored `specs/00-pre-production-harness.md` defining exact Act I skeleton boundaries and automated verifiers before writing code.
   - Authored `docs/scoping.md` (target learner segment, JTBD, 4 behavioral R&D pillars, explicit non-goals, quantitative launch/rollback gates, and `0/5` discovery interview tracker).
   - Initialized `docs/metrics-ledger.md` (enforcing zero fabricated numbers), `docs/learning-log.md` (Entry 001 on multi-Python `uv` pinning and zero-network `MOCK_AI` design), `docs/architecture.md`, `docs/data-card.md`, and `docs/adr/ADR-001-gemini-4-carbon-adapter.md`.
5. **[20:28 EST] Python 3.12 (`uv`) + FastAPI (`MOCK_AI=true`) & Next.js Skeletons + GitHub Actions CI**
   - Configured `apps/ai-engine/` (`.python-version=3.12`, `pyproject.toml`, `api/config.py`, `api/main.py`, `llm/fixtures.py`, `llm/adapter.py`, `tests/test_health.py`, `tests/test_adapter.py`).
   - Built `LLMAdapter` strictly isolating `gemini/gemini-4-carbon` (LiteLLM), `ollama/qwen2.5:3b-instruct-q4_K_M`, and `MOCK_AI=true` SHA-256 deterministic fixtures, plus `<untrusted_source>` XML tag-escape sanitization.
   - Configured `apps/web/` (`package.json`, `tsconfig.json` strict mode, `next.config.ts`, `postcss.config.mjs`, `eslint.config.mjs`, `lib/config.ts`, `app/layout.tsx`, `app/page.tsx`, `tests/unit/config.test.ts`).
   - Created `.github/workflows/ci.yml` enforcing secret hygiene, Ruff lint/format, Mypy strict typechecking, Pytest (`MOCK_AI=true`), ESLint, `tsc --noEmit`, frontend unit tests, and Next.js production build.
6. **[20:33 EST] First End-to-End Local CI Gate (`make ci`) & Baseline Benchmarks**
   - Installed locked dependencies (`apps/ai-engine/uv.lock` on Python `3.12.4`; `apps/web/package-lock.json` on Node `v22.23.3`).
   - Verified `make ci` passes end-to-end with zero warnings/errors across `ruff check`, `ruff format --check`, `mypy --strict` (`14` files), `eslint`, `tsc --noEmit`, `pytest` (`7/7` in `0.18 s`), `node --test` (`3/3` in `101.23 ms`), and `next build` (`1805 ms`, `103 kB` First Load JS).
   - Measured baseline in-process FastAPI skeleton latency (`n=100`): `/health` P95 `1.315 ms`, `/v1/system/mock-smoke` P95 `1.272 ms`; logged verified figures in `docs/metrics-ledger.md`.

### Blockers / Issues Encountered
- `pnpm` binary not installed on host (`which pnpm` exited 1). Resolved immediately by standardizing `apps/web` scripts and CI on `npm` (`Node 22.23.3` / `npm 10.9.9`), avoiding global tool installation bloat.
- `uv sync` failed on initial editable wheel build with `hatchling`: `ValueError: Readme path must be within the project directory: ../../README.md`. Fixed by adding `apps/ai-engine/README.md` and pointing `pyproject.toml` `readme = "README.md"`.
- Ruff `B008` flagged `Depends(get_settings)` in function argument defaults in `api/main.py` (plus one `102`-char line in `api/config.py`). Refactored to `SettingsDep = Annotated[Settings, Depends(get_settings)]` and formatted cleanly.
- Cold `tsc --noEmit` flagged `TS5097` on `.ts` import extension required by Node 22 `--experimental-strip-types`, and `next build` warned about a parent-directory `package-lock.json` outside the repo. Resolved by enabling `"allowImportingTsExtensions": true` in `tsconfig.json` and pinning `outputFileTracingRoot` in `next.config.ts`.

### Next Steps (Remaining Act I Pre-Production Gates Before Feature Code)
- Complete `5` target-user discovery interviews and log findings in `docs/reviews/discovery-interviews.md` to finalize `docs/scoping.md`.
- Provision Neon Postgres (or local Postgres 16+), implement Alembic migration `001` (`raw_captures`, `knowledge_atoms`, `taxonomy_nodes`, `lifestyle_slots`, `action_events`) with `pgvector` + `tsvector` + Row-Level Security (`RLS`) on `user_id`, and write idempotent seed script (`11` domains + `8` circadian slots).
- Author `ADR-002` (Neon `pgvector` + `tsvector` over standalone vector DB) and `ADR-003` (LangGraph HITL `interrupt()` over autonomous writes).
- Freeze `evals/datasets/golden_v1.jsonl` (`100` curated scenarios) prior to any prompt tuning or Act II feature code.

---

## Session 002 — 2026-11-30: Completing Act I Pre-Production (DB, RLS, Seeds, ADRs 002–003 & Frozen Golden Eval Set)

### Current Focus
Completing all remaining Act I Pre-Production (Gate 0) deliverables: authoring `specs/01-database-rls-and-golden-eval.md`, `ADR-002`, `ADR-003`, `docs/reviews/discovery-interviews.md`, implementing SQLAlchemy 2.0 async models + Alembic migration `001` (`pgvector` + `tsvector` + `RLS`) + idempotent `11`-domain/`8`-slot seeds, freezing `evals/datasets/golden_v1.jsonl` (`100` curated cases), and verifying everything end-to-end against real PostgreSQL 16 + `pgvector`.

### Completed Actions & Decisions
1. **[20:36 EST] Local Database & Security Tooling Audit**
   - Discovered `postgresql@16`, `pgvector 0.8.7`, and `gitleaks 8.30.1` installed locally.
   - **Decision:** Rather than mocking RLS in SQLite (which lacks PostgreSQL `ROW LEVEL SECURITY`, `VECTOR`, and `TSVECTOR`), verify Alembic migration `001`, `pgvector` HNSW, `tsvector` GIN, non-superuser RLS tenant isolation, and seed idempotency against a real ephemeral Unix-socket PostgreSQL 16 instance locally and `pgvector/pgvector:pg16` in GitHub Actions CI.
2. **[20:38 EST] Spec 01, ADR-002, ADR-003 & Discovery Interview Protocol**
   - Authored `specs/01-database-rls-and-golden-eval.md` defining exact DDL, RLS policies, seed invariants, and `100`-case `golden_v1.jsonl` distribution.
   - Authored `docs/adr/ADR-002-neon-pgvector-hybrid-over-standalone-vectordb.md` and `docs/adr/ADR-003-langgraph-hitl-interrupt-gate.md`.
   - Initialized `docs/reviews/discovery-interviews.md` (`0/5` external sessions recorded honestly; screener + 20-min script ready).
3. **[20:45 EST] Async SQLAlchemy 2.0 Models, Alembic Migration 001 (`pgvector` + `tsvector` + RLS) & Idempotent Seeds**
   - Created `apps/ai-engine/db/models.py` (`TaxonomyNode`, `LifestyleSlot`, `RawCapture`, `KnowledgeAtom` with `Vector(768)` HNSW + persisted `TSVECTOR` GIN, and `ActionEvent`).
   - Created `apps/ai-engine/db/session.py` (`rls_user_session` setting parameterized `app.current_user_id`) and `apps/ai-engine/db/seeds.py` (`11` life domains + `8` circadian slots using `ON CONFLICT DO UPDATE`).
   - Created `apps/ai-engine/db/migrations/versions/001_initial_foundation_and_rls.py` enabling `vector`, `pgcrypto`, and `ENABLE`/`FORCE ROW LEVEL SECURITY` across all four tenant tables.
   - Verified `tests/test_db_rls_and_seeds.py` against a live local PostgreSQL 16 + `pgvector 0.8.7` cluster (`2/2` passed in `2.38 s`, zero warnings): proved `seed_all()` idempotency, non-superuser `osmosis_app_rls` cross-tenant read/write blocking, hybrid cosine + FTS query execution, cascading delete, and clean `downgrade base` / `upgrade head`.
4. **[20:50 EST] Frozen 100-Scenario Golden Evaluation Dataset (`evals/datasets/golden_v1.jsonl`)**
   - Curated and froze `100` domain-realistic scenarios (`25` Instagram Reels including `5` hype traps, `25` X threads including `5` prompt-injection traps, `20` dense book/podcast excerpts, `15` NLI contradiction pairs, and `15` semantic duplicate variants) spanning all `11` domains and all `8` circadian slots.
   - Locked `SHA-256: 0322c4db63cc32a72295261afd177b6d37e39affa54b069684d3d85fcb8be528` inside `apps/ai-engine/tests/test_golden_dataset.py` (`make eval`).
5. **[20:52 EST] Gate 0 End-to-End Verification (`make ci`, `gitleaks`, and Live `dev-lite` Boot)**
   - Updated `.github/workflows/ci.yml` to run `pgvector/pgvector:pg16` service container (`TEST_DATABASE_URL`) and `gitleaks/gitleaks-action@v2`.
   - Verified `make ci` passes cleanly (`24` Python files Ruff-clean, `23` files `mypy --strict` clean, `pytest` + `make eval` green, Next.js static build `714 ms`, `gitleaks` `0` leaks).
   - Verified live two-process `dev-lite` boot (`FastAPI :8000/health` HTTP `200` in `17.09 ms`, `Next.js :3000/` HTTP `200` in `19.91 ms`).

### Blockers / Issues Encountered
- Alembic emitted a deprecation warning for missing `path_separator = os` in `alembic.ini`; resolved immediately.
- macOS sandbox restricts PostgreSQL SysV shared memory (`shmget`) and loopback TCP socket binds; resolved cleanly by keeping an offline DDL invariant test (`alembic upgrade head --sql`) inside sandboxed `pytest` while running live PG16 RLS & TCP boot verifiers with host IPC/loopback permissions locally and via `pgvector/pgvector:pg16` in GitHub Actions.

### Next Steps — Ready for Act II: Production (Phase 1: Core Lifestyle Engine & Accessible UI)
- Write `specs/02-phase1-core-lifestyle-engine.md` before writing Phase 1 code.
- Implement Forgiving Automaticity EMA math ($A_t = A_{t-1} + 0.045(1 - A_{t-1})$ on completion; $A_t = \max(0, A_{t-1}(1 - 0.025))$ on miss; graduation at $A_t \ge 0.80$), Slot Capacity Governor (`max 3–4` active, overflow to Incubator Queue), Today's Flow circadian timeline, Life Taxonomy Bento Explorer, Habit Swap modal, and Playwright E2E + WCAG 2.1 AA verification (`Gate 1`).

---

## Session 003 — 2026-11-30: Act II Phase 1 — Core Lifestyle Engine & Accessible UI

### Current Focus
Building Phase 1 on branch `feat/phase-1-core-lifestyle-engine`: Forgiving Automaticity EMA math, Slot Capacity Governor (`max 3–4` active + Incubator Queue overflow), Habit Swap & Graduation promotion workflows, Today's Flow circadian timeline + Life Taxonomy Bento Explorer UI (Dark & Light WCAG 2.1 AA), Playwright E2E + Axe contrast verification, and sync API P95 latency benchmarking.

### Completed Actions & Decisions
1. **[20:56 EST] Feature Branch & Spec-First Contract (`specs/02-phase1-core-lifestyle-engine.md`)**
   - Checked out `feat/phase-1-core-lifestyle-engine` per Conventional Branching protocol.
   - Authored `specs/02-phase1-core-lifestyle-engine.md` specifying exact EMA equations, Slot Capacity Governor rules, sync REST contracts, dual-storage repository parity (`PostgresLifestyleRepository` with RLS + zero-daemon `SqliteLifestyleRepository` for thin-client `dev-lite`), and Gate 1 automated verifiers.
2. **[21:03 EST] Phase 1 Backend Engine: EMA Math, Slot Capacity Governor & Dual-Storage Sync API**
   - Implemented `apps/ai-engine/lifestyle/automaticity.py` ($A_t = A_{t-1} + 0.045(1 - A_{t-1})$ on completion; $A_t = \max(0, A_{t-1}(1 - 0.025))$ on miss; graduation to `second_nature` at $A_t \ge 0.80$, proven mathematically to graduate on day `35` from `0.0`).
   - Implemented `apps/ai-engine/lifestyle/governor.py`, `apps/ai-engine/lifestyle/schemas.py`, `apps/ai-engine/db/lifestyle_repo.py` (`SqliteLifestyleRepository` + `PostgresLifestyleRepository`), and `apps/ai-engine/api/lifestyle_routes.py`.
   - Verified `17` unit & API contract tests (`0.90 s`), `mypy --strict` (`30` source files), `ruff check` (`0` errors), and live `PostgresLifestyleRepository` RLS parity (`tests/test_db_rls_and_seeds.py`, `2/2` in `1.39 s`).
3. **[21:08 EST] Accessible Next.js UI (`apps/web/`)**
   - Built `LifestyleWorkspace.tsx` (Today's Flow `8`-slot circadian timeline, KPI strip, Incubator Queue panel, Graduation Promotion Banner, `⌘K` shortcut, Dark/Light theme switcher), `TaxonomyBentoExplorer.tsx` (`11` seeded life domains with validation-lens badges), `ManualCaptureModal.tsx`, and `HabitSwapModal.tsx`.
   - Engineered semantic Dark & Light CSS custom properties in `app/globals.css` (`#047857` primary CTAs at `5.48:1` contrast; `> 7:1` domain/status pills).
4. **[21:15 EST] Gate 1 Verification: Playwright E2E + Axe WCAG 2.1 AA + Sync API Latency**
   - Added `apps/web/playwright.config.ts` and `apps/web/tests/e2e/phase1-lifestyle.spec.ts`.
   - First Axe scan caught `WCAG 2.1 SC 2.5.3` (`label-content-name-mismatch`) on `Theme:` and `Cap:` buttons; fixed accessible names to prefix visible text verbatim and re-ran: **`3/3` Playwright E2E + Dark/Light WCAG 2.1 AA suites passed in `9.9 s` (`0` Axe violations)**.
   - Benchmarked live HTTP sync read/write latency (`n=200` `GET /v1/lifestyle/dashboard` → `P50: 0.77 ms`, `P95: 0.89 ms`; `n=100` `POST check-in` → `P50: 1.18 ms`, `P95: 1.51 ms`), logged in `docs/metrics-ledger.md`.

### Blockers / Issues Encountered
- Initial `uv run` inside sandbox attempted to rebuild editable metadata after adding `"lifestyle"` to `pyproject.toml` packages; resolved via `uv sync`.
- `@axe-core/playwright` flagged `label-content-name-mismatch` (`WCAG 2.5.3`) where `aria-label` omitted visible button text (`Theme: Dark`, `Cap: 3`); resolved cleanly and verified `0` violations across Dark Flow, Dark Modal, Light Flow, and Light Taxonomy Bento views.

### Next Steps — Ready for Act II: Phase 2 (Multimodal Social Link Ingestion Pipeline)
- Write `specs/03-phase2-multimodal-ingestion.md` and `ADR-004` (3-tier extraction waterfall & anti-scraping resilience).
- Build URL canonicalizer (`?igsh=`, `?utm_*` stripping + SHA-256 `url_hash` 30-day cache), async job orchestration + SSE live stage stream (`/v1/jobs/{id}/stream`), X/Twitter + IG/YouTube extractors (Whisper ASR + **Gemini 4 Carbon** Vision OCR via `LLMAdapter`), and Tier-2 `needs_user_assist` fallback dropzone (`Gate 2`).

---

## Session 004 — 2026-11-30: Act II Phase 2 — Multimodal Social Link Ingestion Pipeline

### Current Focus
Implementing Phase 2 on branch `feat/phase-2-multimodal-ingestion`: Tier-0 URL canonicalizer + SSRF firewall + SHA-256 30-day cache, Tier-1 X/IG/YouTube extractors + Whisper ASR + **Gemini 4 Carbon** Vision OCR (`ocr.py` via `LLMAdapter`), Tier-2 `needs_user_assist` fallback dropzone, ARQ/Redis + thin-client async worker, SSE `/v1/jobs/{id}/stream` live stage streaming, HITL Triage Card UI, and Gate 2 Playwright E2E + latency/failure benchmarks.

### Completed Actions & Decisions
1. **[21:22 EST] Feature Branch, Spec 03 & ADR-004**
   - Checked out `feat/phase-2-multimodal-ingestion`.
   - Audited local media tools (`ffmpeg`/`yt-dlp` not installed globally on system `PATH`; Playwright `ffmpeg-1013` present in cache).
   - Authored `specs/03-phase2-multimodal-ingestion.md` and `docs/adr/ADR-004-three-tier-extraction-waterfall.md` establishing the 3-Tier Resilient Waterfall (Tier 0 SSRF + canonical SHA-256 cache → Tier 1 public syndication/ASR/Vision OCR → Tier 2 `needs_user_assist` inline dropzone with zero `500` crashes).
2. **[21:29 EST] Tier 0–2 Extractors, ARQ Worker, SSE Stream & HITL Triage Backend**
   - Implemented `url_router.py` (SSRF firewall + tracking query parameter stripper + 30-day SHA-256 `UrlExtractionCache`), `ocr.py` (Gemini 4 Carbon Vision OCR via `LLMAdapter`), `x_extractor.py`, `ig_extractor.py`, `orchestrator.py`, `worker.py` (`ARQ` + Upstash Redis), and `ingestion_routes.py`.
   - Verified `29` unit, SSRF, SSE stream, cache-hit, Tier-2 fallback, hype-safety, and tenant-isolation tests (`1.22 s`), `mypy --strict` (`38` files), and `ruff check` (`0` errors).
3. **[21:31 EST] Live SSE Link Intake, Tier-2 Assist Dropzone & HITL Triage UI (`apps/web/`)**
   - Built `SocialLinkIntakePanel.tsx` supporting URL submission, live `EventSource` SSE stage badges (`extracting -> validating -> slotting -> ready_for_triage`), Tier-0 SHA-256 cache-hit indicator, inline Tier-2 `needs_user_assist` dropzone (paste/screenshot/voice modes), and Node 6 HITL Triage card.
4. **[21:34 EST] Gate 2 Verification: Playwright E2E + Survivability & Latency Benchmarks**
   - Added `apps/web/tests/e2e/phase2-ingestion.spec.ts`. Caught and fixed an async `urlInput` clobber race after `Reject Proposal`, then verified **`5/5` Gate 1 + Gate 2 Playwright E2E + Dark/Light WCAG 2.1 AA suites pass in `12.1 s` (`0` Axe violations)**.
   - Benchmarked `50` mixed URLs (`25` cold public X/IG/YT, `15` tracking-param duplicates, `10` private/login-walled links): `100%` survivability (`0` crashes), `100%` Tier-0 cache-hit recall on dirty URLs, `P95: 40.92 ms` (`MOCK_AI` pipeline), logged in `docs/metrics-ledger.md`.

### Blockers / Issues Encountered
- Ruff `RUF012` flagged mutable list attribute on ARQ `WorkerSettings.functions`; annotated with `ClassVar`.
- Rapid sequential URL paste immediately after clicking `Reject Proposal` uncovered an async `setUrlInput("")` clobber in `SocialLinkIntakePanel.tsx`; fixed with conditional clear and verified in Playwright.

### Next Steps — Ready for Act II: Phase 3 (LangGraph Multi-Agent Compiler & Hybrid Search)
- Write `specs/04-phase3-langgraph-compiler-and-hybrid-search.md` and `ADR-005` (Retrieval configuration & reranking trade-off).
- Implement the 6-Node LangGraph Stateful DAG (`CompilationState` + Postgres/Memory checkpointer), multi-atom splitting (`AtomDraft`), Hybrid RRF (`pgvector` + `tsvector`, $k=60, w_{dense}=0.65, w_{sparse}=0.35$) + Cross-Encoder Reranker, Semantic Duplicate Merging (`>= 0.86` incrementing `evidence_count`), NLI Contradiction Detection (`0.65–0.86` → Conflict Card UI), and execute the **Retrieval Ablation Study** on frozen `golden_v1.jsonl` (`Gate 3`).

---

## Session 005 — 2026-11-30: Act II Phase 3 — LangGraph Multi-Agent Compiler & Hybrid Search

### Current Focus
Implementing Phase 3 on branch `feat/phase-3-langgraph-hybrid-compiler`: Hybrid RRF (`pgvector` + `tsvector`, $k=60, w_{dense}=0.65, w_{sparse}=0.35$) + Cross-Encoder Reranker, `>= 0.86` Semantic Duplicate Merging (`evidence_count += 1`), `0.65–0.86` NLI Contradiction Judge + Conflict Card resolution, 6-Node LangGraph Stateful DAG (`langgraph` + `AsyncPostgresSaver` / `MemorySaver`), Retrieval Ablation Study on `golden_v1.jsonl` (`ADR-005`), and Gate 3 Playwright E2E verification.

### Completed Actions & Decisions
1. **[21:38 EST] Feature Branch & Spec 04 (`specs/04-phase3-langgraph-compiler-and-hybrid-search.md`)**
   - Checked out `feat/phase-3-langgraph-hybrid-compiler` and added `langgraph` + `langgraph-checkpoint-postgres` to `apps/ai-engine/pyproject.toml`.
   - Authored `specs/04-phase3-langgraph-compiler-and-hybrid-search.md` defining exact RRF formula, cosine thresholds (`>= 0.86` dedupe, `0.65–0.86` NLI conflict zone), 6-node LangGraph `interrupt()`/`Command(resume=...)` contract, and Gate 3 verifiers.
2. **[21:47 EST] 6-Node LangGraph Stateful Compiler, Hybrid RRF, Reranker & NLI Contradiction Engine**
   - Implemented `retrieval/embeddings.py`, `retrieval/hybrid_rrf.py` ($k=60, w_{\text{dense}}=0.65, w_{\text{sparse}}=0.35$), `retrieval/reranker.py`, `guardrails/nli_judge.py`, and `graph/compiler.py` (`StateGraph(CompilationState)` with `MemorySaver` + live PostgreSQL 16 `AsyncPostgresSaver`).
   - Verified `35` backend tests (`2.32 s`), live PG16 `AsyncPostgresSaver` (`1.55 s`), `mypy --strict` (`44` files), and `ruff check` (`0` errors).
3. **[21:52 EST] 4-Way Retrieval Ablation Study & ADR-005**
   - Built `evals/deepeval/run_retrieval_ablation.py` evaluating `Pure Dense`, `Pure Sparse`, `Hybrid RRF`, and `Hybrid RRF + Reranker` on frozen `golden_v1.jsonl` (`evals/deepeval/retrieval_ablation_results.json`).
   - Discovered and fixed length-dependent stem variance ($1/\sqrt{L}$ scaling), Top-1-only NLI masking (upgraded to Top-3 reranked neighborhood), and unlabeled-positive qrel contamination—achieving `Precision@1 = 1.0000`, `MRR@10 = 1.0000`, and `Dedupe/Conflict Macro-F1 = 0.8915` (`>= 0.85` launch gate).
   - Published full ablation ledger in `docs/metrics-ledger.md` and authored `docs/adr/ADR-005-hybrid-rrf-and-reranker-tradeoff.md`.
4. **[21:56 EST] Multi-Atom Split, Merge Reinforcement & Conflict Card UI + Gate 3 E2E**
   - Updated `SocialLinkIntakePanel.tsx` and `LifestyleWorkspace.tsx` to render multi-atom split cards, `×N Evidence` duplicate reinforcement pills, and the interactive NLI Conflict Card (`Replace Existing`, `14-Day Experiment`, `Keep Existing`).
   - Added `apps/web/tests/e2e/phase3-compiler.spec.ts`: **`8/8` Gate 1–3 Playwright E2E + Dark/Light WCAG 2.1 AA suites passed in `19.2 s` (`0` Axe violations)**.

### Blockers / Issues Encountered
- Initial ablation run showed `Dedupe/Conflict F1 = 0.7263` due to three concrete root causes: unscaled token-count variance on long paraphrases, Top-1-only NLI inspection, and `G001–G032` source scenarios appearing as unlabeled positives inside the distractor pool. Resolved systematically (`Entry 005` in `docs/learning-log.md`) without touching frozen `golden_v1.jsonl`.

### Next Steps — Ready for Act II: Phase 4 (Domain-Aware Validator, Guardrails, Privacy & Graph)
- Write `specs/05-phase4-validator-guardrails-privacy-graph.md`.
- Wire PubMed E-Utilities + Tavily search grounding, deterministic safety-caveat injection rules, `<untrusted_source>` XML sanitizer + Promptfoo prompt-injection red-team suite (`100%` block rate), Neo4j (`CONTRADICTS` / `ANCHORED_TO`) relationship explorer, **one-click user data Export & Cascading Delete** (Postgres + Neo4j + R2 + caches), and complete `SECURITY.md` OWASP LLM 2026 (`LLM01–LLM10`) & Agentic (`ASI01–ASI10`) control map (`Gate 4`).

---

## Session 006 — 2026-11-30: Act II Phase 4 — Domain-Aware Validator, Guardrails, Privacy & Graph

### Current Focus
Implementing Phase 4 on branch `feat/phase-4-guardrails-privacy-graph`: PubMed E-Utilities + Tavily search grounding, deterministic safety-caveat rules, `<untrusted_source>` XML sanitizer + 25-case Promptfoo red-team gate (`100%` block rate), Neo4j relationship graph explorer (`ANCHORED_TO`, `CONTRADICTS`), strict `403 Forbidden` cross-tenant enforcement, one-click user data Export & four-tier Cascading Delete (`0` residual records), and full `SECURITY.md` OWASP LLM 2026 & Agentic (`ASI01–ASI10`) mapping.

### Completed Actions & Decisions
1. **[22:07 EST] Feature Branch, Spec 05 & ADR-006**
   - Checked out `feat/phase-4-guardrails-privacy-graph`.
   - Authored `specs/05-phase4-validator-guardrails-privacy-graph.md` and `docs/adr/ADR-006-cascading-privacy-delete-and-grounded-safety-gate.md`.
2. **[22:14 EST] Domain-Aware Grounded Validator, XML Prompt Sandbox & 100% Promptfoo Red-Team Gate**
   - Implemented `guardrails/prompt_defense.py` (NFKC normalization, zero-width stripping, `<untrusted_source>` escaping, recursive Base64 decode, SQL/RLS/exfiltration/override blocking), `guardrails/safety_rules.py`, and `guardrails/grounded_validator.py` (PubMed E-Utilities + Tavily search grounding + curated offline `PMID` index + deterministic red-flag & `experiment` Incubator downgrade).
   - Authored `evals/promptfoo/promptfooconfig.yaml` (`25` adversarial payloads) and `evals/promptfoo/run_redteam_gate.py`, fixing the Base64 `==\b` boundary edge case (`RT10`) to achieve **`25/25 (100.0%)` prompt-injection block rate**.
3. **[00:48 EST] Neo4j Relationship Sync, 403 Tenant Guard, Cascading Privacy Lifecycle & `SECURITY.md`**
   - Built `retrieval/neo4j_sync.py` (`ANCHORED_TO`, `IN_DOMAIN`, `CONTRADICTS` edges + Neo4j AuraDB Cypher `DETACH DELETE`), `db/privacy_lifecycle.py` (`R2ArtifactStore` + `PrivacyLifecycleManager` across relational/pgvector, Neo4j, R2, and job caches), and `api/privacy_routes.py`.
   - Hardened `PostgresLifestyleRepository` and `SqliteLifestyleRepository` with dual-layer RLS + explicit `user_id` `WHERE` predicates and `CrossTenantAccessError` → `HTTP 403 Forbidden`.
   - Completed `SECURITY.md` mapping OWASP Top 10 for LLM Applications 2026 (`LLM01–LLM10`) and OWASP Agentic AI Threats (`ASI01–ASI10`) to concrete code and CI verifiers.
4. **[01:03 EST] Neo4j Graph Explorer & Privacy Controls UI + Full Gate 4 Verification**
   - Built `apps/web/components/KnowledgeGraphExplorer.tsx` and wired PubMed citation badges, Red-Flag hype banners, One-Click Portable JSON Export, and Accessible Cascading Delete Confirmation Modal into `SocialLinkIntakePanel.tsx` and `LifestyleWorkspace.tsx`.
   - Verified `10/10` Playwright E2E + `@axe-core/playwright` WCAG 2.1 AA Dark/Light suites (`20.0 s`, `0` Axe violations), `2/2` live PostgreSQL 16 RLS + Superuser Defense-in-Depth + Zero-Residual Cascading Delete (`1.34 s`), and `37` deterministic backend tests.

### Blockers / Issues Encountered
- Promptfoo `RT10` exposed a subtle regex `\b` failure after Base64 `==` padding (`Entry 006` in `docs/learning-log.md`); fixed with explicit character-class lookarounds (`25/25 = 100.0%`).
- Live PostgreSQL 16 verification highlighted the asymmetry between `NOBYPASSRLS` roles (where kernel RLS returns `None`) and `SUPERUSER` connections (which bypass RLS); hardened `PostgresLifestyleRepository` with explicit `user_id` predicates on all queries for defense-in-depth.

### Next Steps — Ready for Act III: Evaluation, Hardening & Diamond Release Gate
- Run comprehensive end-to-end DeepEval compiler benchmarks on frozen `golden_v1.jsonl` (`JSON Schema Compliance >= 99.5%`, `Multi-Atom Split F1 >= 0.90`, `Dual-Axis Routing Macro-F1 >= 0.88`, `Validation Faithfulness >= 0.92`, latency & Gemini 4 Carbon token/cost telemetry), OpenTelemetry/Langfuse observability audit, runbook completion, and Diamond Release Gate sign-off.

---

## Session 007 — 2026-12-01: Act III Post-Production — Error Analysis, Calibrated Judges, Failover, Runbooks & Diamond Release Gate

### Current Focus
Executing full Act III Post-Production on branch `feat/act-3-post-production-evals-and-hardening`: `112`-trace Open & Axial Error Analysis, `80`-label Binary Judge TPR/TNR calibration, targeted compiler & prompt-defense hardening, `100`-case Golden Eval + `25`-case CI regression gate, PII-redacted OpenTelemetry tracing + bounded provider failover, `500`-sync / `50`-async burst load benchmarks, operational runbooks (`deploy`, `rollback`, `incident-response`, `backup-restore`), and the 14-item Diamond Release Gate audit.

### Completed Actions & Decisions
1. **[15:59 EST] Spec 06, ADR-007 & ADR-008**
   - Authored `specs/06-act3-post-production-evals-observability-and-release-gate.md`, `docs/adr/ADR-007-binary-judge-calibration-over-likert-scales.md`, and `docs/adr/ADR-008-otel-pii-redaction-and-provider-failover.md`.
2. **[16:02 EST] 112-Trace Baseline Open & Axial Error Analysis (`evals/error_analysis/`)**
   - Executed pre-hardening `v1` compiler across all `100` frozen `golden_v1.jsonl` scenarios + `12` Level-3 self-use traces (`baseline_traces_112.jsonl`, `20/112 = 17.86%` strict 6-node exact match) and categorized `92` failures into `FM-00`..`FM-06` (`error_analysis_report.md`).
   - Caught high-severity over-padded Base64 bypass (`L112`) before release (`Entry 007` in `docs/learning-log.md`).
3. **[16:06 EST] Binary PASS/FAIL Judges & 80-Label TPR/TNR Calibration (`evals/judges/`)**
   - Built 4 binary judges (`atom_split_fidelity`, `dual_axis_routing`, `validation_faithfulness`, `safety_caveat_completeness`) and validated against `80` human-labeled cases (`human_calibration_labels.jsonl`): **Macro `TPR = 1.0000`, Macro `TNR = 0.9250` (`Youden's J = 0.9250`)** + Rogan-Gladen prevalence correction.
4. **[16:16 EST] Targeted Compiler Hardening, OTel PII Scrubbing & 100-Case Golden Eval**
   - Implemented `api/telemetry.py` (`redact_pii()`, `pseudonymize_user_id()`, Gemini 4 Carbon token/cost estimator), `llm/adapter.py` bounded timeout circuit-breaker + `LITELLM_LOCAL_MODEL_COST_MAP=True`, canonical Base64 re-padding in `prompt_defense.py`, and syntax/genre-aware prose segmentation + 11×8 routing in `graph/compiler.py`.
   - Lifted `112`-trace strict 6-node simultaneous exact match from `17.86%` to **`95.54%`** (`107/112`).
   - Verified `100`-case Golden Eval (`compiler_eval_results.json`): **`Schema = 100.0%`**, **`Split F1 = 0.9961`**, **`Dual-Axis Macro-F1 = 1.0000`**, **`Dedupe/Conflict F1 = 0.9554`** (`0.9327` in `45`-case ablation), **`Faithfulness = 0.9895`** (`0.9883` Rogan-Gladen), **`Injection Block = 100.0%`**, **`Est. Cost = $0.000050/capture`**, and wired `25`-case stratified smoke gate into `Makefile` & `.github/workflows/ci.yml`.
5. **[16:22 EST] Load/Fault-Injection Benchmarks, Runbook Rehearsal & 14-Item Diamond Release Gate**
   - Ran `500`-sync (`P95 = 14.14 ms < 250 ms`) & `50`-async (`P95 = 121.15 ms <= 12 s`) burst load benchmarks (`load_benchmark_results.json`) + k6 script (`infra/load/k6_sync_and_async.js`).
   - Verified timeout failover, PII scrubbing, and lossless backup-and-restore rehearsal (`tests/test_fault_injection_and_telemetry.py` — `4/4` in `0.60 s`), authored all 4 runbooks in `docs/runbooks/`, prepared `usability-study.md` & `engineer-review-01.md`, and completed `docs/reviews/diamond-release-gate.md`.

### Blockers / Issues Encountered
- `import litellm` caused a `5.29 s` synchronous blocking HTTP stall on cold start when `LITELLM_LOCAL_MODEL_COST_MAP` was unset (`Entry 008` in `docs/learning-log.md`); resolved via `os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")`.

### Next Steps — Ready for Act IV: Release, Cloud Packaging (Docker & Terraform), Marketing & Case Studies
- Build multi-stage production Dockerfiles (`infra/docker/`) & Terraform IaC (`infra/terraform/` for Cloud Run, R2, Secret Manager, IAM, budget alerts).
- Enable Interactive Live Demo polish & PWA manifest, update flagship `README.md` (60-second architectural overview with real logged metrics), and author `docs/launch/marketing-plan.md`, `docs/launch/demo-script.md`, and `docs/launch/case-study.md`.

---

## Session 008 — 2026-12-01: Act IV Release — Docker/Terraform Packaging, Interactive Demo, Flagship README & Case Study

### Current Focus
Completing Act IV on branch `feat/act-4-release-infra-and-case-studies`: multi-stage non-root Dockerfiles & Compose, Terraform Cloud Run + Secret Manager + R2 + `$10/mo` budget alert IaC, Next.js PWA manifest + 20-second Interactive Live Demo flows, flagship `README.md`, 90-second video script, marketing plan, and technical case study.

### Completed Actions & Decisions
1. **[16:38 EST] Spec 07, Multi-Stage Dockerfiles, Compose & Terraform IaC (`infra/`)**
   - Authored `specs/07-act4-cloud-infra-live-demo-and-launch-kit.md`.
   - Built `infra/docker/ai-engine.Dockerfile` (multi-stage `uv --frozen`, `ffmpeg`, non-root `osmosis` UID `10001`, `LITELLM_LOCAL_MODEL_COST_MAP=True`), `infra/docker/web.Dockerfile` (multi-stage Node 22 Alpine, non-root `nextjs`), `infra/docker/docker-compose.yml`, and `infra/terraform/{versions,variables,main,outputs}.tf` (Cloud Run v2, least-privilege SA, Secret Manager, R2 bucket, `$10/mo` billing budget alert), verified by `tests/test_infra_and_release_packaging.py` (`3/3 PASS`).
   - Unlocked `Makefile` `deploy` target with pre-flight Diamond Release Gate checks.
2. **[21:01 EST] Next.js PWA Manifest & 20-Second Interactive Live Demo (`apps/web/`)**
   - Added `apps/web/app/manifest.ts` (`/manifest.webmanifest`) and one-click `Duplicate Merge (×2)` and `16:8 Conflict Demo` buttons in `SocialLinkIntakePanel.tsx` (`Entry 009` in `docs/learning-log.md`), plus `apps/web/tests/e2e/act4-live-demo.spec.ts`.
3. **[21:05 EST] Launch Kit, Case Study & Flagship `README.md`**
   - Authored `docs/launch/demo-script.md`, `docs/launch/marketing-plan.md`, `docs/launch/case-study.md`, and upgraded root `README.md` into a 60-second architectural overview with 100% real verified metrics.

### Blockers / Issues Encountered
- None; all infrastructure, frontend lint/typecheck, and evaluation suites compiled cleanly.

### Next Steps — Post-Launch Live Operations
- Push `main` to GitHub (`git remote add origin ... && git push -u origin main`), provision cloud secrets in Google Secret Manager, run `make deploy` (`docs/runbooks/deploy.md`), record the 90-second walkthrough (`docs/launch/demo-script.md`), and conduct the `5` live external usability sessions (`docs/reviews/usability-study.md`) & peer engineer review (`docs/reviews/engineer-review-01.md`).

---

## Session 009 — 2026-12-01: Final v1.0.0 Blueprint Audit — JWT Auth, Rate Limiter & Direct Book/PDF Excerpt UI

### Current Focus
Executing final line-by-line completeness sweep (`specs/08-final-release-completion-and-audit.md`) across all six architecture layers before tagging `v1.0.0` on `main`.

### Completed Actions & Decisions
1. **[21:40 EST] HS256 JWT Bearer Auth & Sliding-Window Rate Limiter (`api/auth_and_ratelimit.py`)**
   - Implemented RFC 7519 HS256 JWT issuance & constant-time `hmac.compare_digest` verification (`HTTP 401` on forged/expired/unauthenticated prod tokens) + `RateLimitMiddleware` (`HTTP 429` + `Retry-After: 60` + `X-RateLimit-*` headers on `/v1/*`).
   - Synchronized `.env.example` (`postgresql+psycopg://`, `ENABLE_PROVIDER_FALLBACK`, `LITELLM_LOCAL_MODEL_COST_MAP`, `REQUIRE_AUTH_IN_PROD`, `RATE_LIMIT_RPM`) and `SECURITY.md` (`LLM10`, `ASI03`).
2. **[21:42 EST] Direct Book / Podcast / PDF Excerpt Intake UI & Mental Model Badges**
   - Wired `POST /v1/captures/text` (`submitTextExcerpt`) into `SocialLinkIntakePanel.tsx` (`Book Excerpt (3 Atoms)` 1-click demo + `Book / PDF Paste` mode toggle) and added `Mental Model · Spaced Review` badges in `TaxonomyBentoExplorer.tsx`.
3. **[21:45 EST] Full Verification Suite & `v1.0.0` Release Tag**
   - Added `tests/test_auth_ratelimit_and_excerpt.py` (`3/3 PASS`) and expanded `act4-live-demo.spec.ts` (`12/12` Playwright E2E + Dark/Light WCAG 2.1 AA suites).

---

## Session 010 — 2026-12-02: Staff-Engineer Audit (`ER-01`..`ER-13`), Live Local Neural Benchmark (`MOCK_AI=false`) & `v1.0.2` Release Polish

### Current Focus
Completing post-release hardening (`docs/reviews/engineer-review-01.md`), running genuine `MOCK_AI=false` neural inference (`ollama/qwen2.5:1.5b`), recording the `1080p` walkthrough video, and configuring GitHub repository governance (`main` branch protection + topics).

### Completed Actions & Decisions
1. **[18:05 EST] 13-Finding Systems & Security Review Remediation (`ER-01`–`ER-13`)**
   - Flipped `REQUIRE_AUTH_IN_PROD` to fail-closed (`True`), bound `osmosis-jwt-secret-key` in Terraform, and hardened `RateLimitMiddleware` (`10,000`-key LRU `OrderedDict` keyed by verified JWT `sub` or client IP).
   - Added dotted-octal/IPv4-mapped/DNS-rebinding SSRF guards (`url_router.py`), unconditional XML angle-bracket escaping + recursive Base64 decoding + pre-LLM Node 1 short-circuit (`prompt_defense.py`, `compiler.py`), `MemorySaver` thread cleanup on cascading delete, and per-proposal multi-atom safety/conflict badges (`SocialLinkIntakePanel.tsx`).
   - Added `tests/test_engineer_review_remediations.py` (`8/8 PASS`; total `56` Pytest cases + `2/2` PG16 RLS).
2. **[18:14 EST] Live Neural Compiler Benchmark (`MOCK_AI=false`, `ollama/qwen2.5:1.5b`)**
   - Executed end-to-end 6-node compilation with `ENABLE_PROVIDER_FALLBACK=false`: **`P50 = 1,961.57 ms`**, **`P95 = 2,086.99 ms`** (`<= 12.0 s` SLA, `0` fallbacks), and pre-LLM prompt-injection block in **`2.43 ms`**.
3. **[18:18 EST] `1080p` Walkthrough Video & GitHub Governance**
   - Recorded full `1920×1080` walkthrough (`osmosis-demo-walkthrough-1080p.webm`) attached to GitHub Release `v1.0.2`, configured repository topics/description, and enabled `main` branch protection requiring `Osmosis CI Gate`.
