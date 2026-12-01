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
