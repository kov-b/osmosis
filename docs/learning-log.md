# Osmosis Learning Log — Root Causes & Systems Engineering Insights

> **Purpose:** Capture concrete engineering lessons, debugging root causes, disproved hypotheses, and architectural patterns as they happen—forming the empirical backbone for post-production reviews and technical case studies.

---

## Entry 001 — 2026-11-30: Multi-Interpreter Python Hygiene & Zero-Network `MOCK_AI` Harness

### Context
Initializing the Osmosis monorepo on macOS (`aarch64`) where multiple Python 3.x installations coexist (`Python 3.15`, `Python 3.13`, `Python 3.12.4`, and `Python 3.9.6`), while the architecture requires Python `3.12` compatibility across AI/ML libraries (`Pydantic v2`, `FastAPI`, `LangGraph`, `SQLAlchemy 2.0`).

### Root Cause / Risk Identified
- Default system `python3` resolved to `Python 3.15.0`, where several compiled C/Rust wheels in the Python AI ecosystem either lack prebuilt wheels or exhibit pre-release ABI incompatibilities.
- Additionally, `pnpm` was absent from the host machine, whereas Node `v22.23.3` and `npm 10.9.9` were already installed via Homebrew.

### Engineering Resolution
1. **Explicit `uv` Python Pinning:** Configured `.python-version` (`3.12`) and `requires-python = ">=3.12,<3.13"` in `apps/ai-engine/pyproject.toml` so `uv` deterministically binds Python `3.12` locally and in GitHub Actions without touching global shell `PATH` aliases.
2. **Zero-Bloat Package Manager Choice:** Standardized `apps/web` scripts and CI workflows on `npm` (`package-lock.json`) rather than installing a redundant global package manager.
3. **Strict `MOCK_AI=true` Default Boundary:** Designed `apps/ai-engine/llm/adapter.py` so deterministic SHA-256-keyed fixtures execute completely in-memory when `MOCK_AI=true`. This guarantees CI checks, unit tests, and frontend UI development incur `$0.00` API spend and zero external network flakiness.

### Engineering Takeaway
- Always inspect installed interpreter versions (`uv python list --only-installed`) *before* scaffolding `pyproject.toml` so local virtualenvs match CI minor versions (`3.12`) on the first try.
- Enforce directory layout parity with architectural docs (`apps/web/{app,components,lib,tests/e2e}` and `apps/ai-engine/{api,llm,...}`) from commit `0` to prevent import-path drift across iterations.
- In monorepo Python subprojects built with `hatchling`, never point `project.readme` outside the subproject root (`../../README.md` raises `ValueError: Readme path must be within the project directory`); maintain a focused `README.md` inside `apps/ai-engine/`.
- Use `Annotated[Settings, Depends(get_settings)]` rather than default-argument `Depends(...)` in FastAPI routes so Ruff `flake8-bugbear` (`B008`) and `mypy --strict` both pass without `# noqa` suppressions.
- When pairing Node 22 native `--experimental-strip-types` tests with `tsc --noEmit`, enable `"allowImportingTsExtensions": true` in `tsconfig.json` and pin `outputFileTracingRoot` in `next.config.ts` to prevent stray parent-directory lockfiles from skewing Next.js build tracing.

---

## Entry 002 — 2026-11-30: Verifying PostgreSQL Row-Level Security (RLS) Without False Confidence

### Context
Implementing Act I Gate 0 database foundations (`Alembic 001`, `pgvector`, `tsvector`, `user_id` Row-Level Security, and idempotent reference seeds).

### Root Cause / Risk Identified
1. **Superuser RLS Trap:** In PostgreSQL, `ALTER TABLE ... FORCE ROW LEVEL SECURITY` enforces policies against the *table owner*, **not** against roles carrying the `SUPERUSER` or `BYPASSRLS` attribute. Running multi-tenant tests connected as default `postgres` superuser gives a 100% false-positive sense of security because `postgres` silently bypasses all RLS policies.
2. **Sandbox SysV Shared Memory Constraint:** `initdb` allocates System V / POSIX shared memory segments, which macOS seatbelt sandboxes block (`Operation not permitted`), whereas offline DDL verification (`alembic upgrade head --sql`) requires zero IPC.

### Engineering Resolution
1. **Explicit `NOSUPERUSER NOBYPASSRLS` Verification Role:** `tests/test_db_rls_and_seeds.py` provisions an explicit `osmosis_app_rls` (`NOSUPERUSER NOBYPASSRLS`) role and proves both read isolation (`User B` sees `0` rows across all 4 tables) and write-spoof rejection (`WITH CHECK` raises `ProgrammingError` when `User B` attempts to insert a row stamped with `User A`'s `user_id`).
2. **Dual-Tier DB Verification:** Split `tests/test_db_rls_and_seeds.py` into (a) an always-on offline DDL invariant check (`vector`, `hnsw`, `gin`, `ENABLE/FORCE ROW LEVEL SECURITY` across all 4 tables) that executes in `<100 ms` inside any restricted sandbox, and (b) full live PostgreSQL 16 + `pgvector` execution locally and via `pgvector/pgvector:pg16` in GitHub Actions CI.
3. **Cryptographic Golden Dataset Lock:** Locked `evals/datasets/golden_v1.jsonl` (`100` scenarios covering all `11` domains and all `8` circadian slots) behind a SHA-256 assertion (`0322c4db63cc32a72295261afd177b6d37e39affa54b069684d3d85fcb8be528`) in `tests/test_golden_dataset.py` so future prompt-tuning sessions cannot silently edit benchmark expectations.

---

## Entry 003 — 2026-11-30: WCAG 2.1 SC 2.5.3 (`label-content-name-mismatch`) & Dual-Theme Contrast Engineering

### Context
Running `@axe-core/playwright` (`wcag2a`, `wcag2aa`, `wcag21a`, `wcag21aa`) across Today's Flow, Manual Capture Modal, and Life Taxonomy Bento Explorer in both Dark Mode and Light Mode (`Gate 1`).

### Root Cause / Risk Identified
1. **Voice-Control Label Mismatch (`WCAG 2.1 SC 2.5.3`):** On the first Playwright Axe scan, color contrast had `0` violations, but Axe flagged `label-content-name-mismatch` (`serious` impact) on buttons whose visible text (`"Theme: Dark"`, `"Cap: 3"`) was not a substring of their `aria-label` (`"Switch to light theme"`, `"Toggle max active capacity for Upon Waking"`). Speech-input / voice-control users speak the visible text on screen; overriding it with a disjoint `aria-label` breaks voice navigation.
2. **Emerald Accent Contrast Trap:** Standard Tailwind `emerald-500` (`#10b981`) with white `#ffffff` text yields only `2.54:1` contrast (failing WCAG AA `4.5:1`).

### Engineering Resolution
1. **Accessible Name Substring Discipline:** Updated all interactive button `aria-label` attributes so the visible label appears verbatim at the start of the accessible name (e.g., `aria-label="Cap: 3 (Upon Waking capacity)"`, `aria-label="Theme: Dark (switch theme)"`, `aria-label="Complete Morning Sunlight Anchor"`).
2. **Semantic CSS Theme Variables (`globals.css`):** Engineered explicit `[data-theme="dark"]` and `[data-theme="light"]` CSS custom properties using `#047857` (`emerald-700`) for primary white-text CTAs (`5.48:1` contrast) and paired `#064e3b`/`#a7f3d0` (dark) and `#d1fae5`/`#065f46` (light) for status pills (`> 7:1` contrast), achieving `0` Axe violations across all four theme/view permutations.

---

## Entry 004 — 2026-11-30: Race-Free SSE Stage Replay & Async Input Clobber Prevention

### Context
Implementing Phase 2 Server-Sent Events (`/v1/jobs/{job_id}/stream`) and testing rapid back-to-back URL intake in Playwright (`phase2-ingestion.spec.ts`).

### Root Cause / Risk Identified
1. **Fast-Producer / Late-Subscriber SSE Race:** When Tier-0 cache hits or `MOCK_AI=true` tasks complete in `< 40 ms`, a browser `EventSource` opening `/v1/jobs/{job_id}/stream` after receiving `202 Accepted` can connect *after* `extracting -> validating -> slotting` already fired, missing intermediate stage events if the broker is pure fire-and-forget pub/sub.
2. **Async Triage State Clobber:** In `SocialLinkIntakePanel.tsx`, unconditionally calling `setUrlInput("")` at the end of an async `POST /triage` handler clobbered newly typed URL text if a user (or fast Playwright test) began typing the next URL before the prior reject/approve network round-trip settled.

### Engineering Resolution
1. **Replay-Then-Subscribe SSE Broker (`orchestrator.py`):** Each job records an ordered `stage_history` list alongside live `asyncio.Queue` subscribers. New SSE streams replay `stage_history` from index `0` and terminate cleanly if a paused/terminal stage (`needs_user_assist` or `ready_for_triage`) was already reached, guaranteeing deterministic stage delivery regardless of network timing.
2. **Conditional Input Clear:** Updated `setUrlInput((prev) => (prev === canonicalUrl ? "" : prev))` so settling triage callbacks never overwrite fresh user input.
