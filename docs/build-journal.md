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
