# AGENTS.md — Osmosis Operating Directives & Engineering Harness

> **System:** Osmosis — Knowledge-to-Lifestyle Compiler  
> **Primary Model:** Gemini 4 Carbon (via `apps/ai-engine/llm/adapter.py` + LiteLLM)  
> **Default Test/CI Mode:** `MOCK_AI=true` (zero-cost deterministic fixtures)  
> **Architecture Reference:** `docs/architecture.md`

---

## 1. Non-Negotiable Operating Rules

1. **Evidence Over "It Runs":** No phase, slice, or PR is complete until automated tests (`make test`), linters/typecheckers (`make lint`), security checks, and phase-specific evals (`make eval`) pass cleanly.
2. **Simultaneous Behind-the-Scenes (BTS) Logging:** Every time you finish a task, make an architectural/library choice, debug a failure, or measure a benchmark, update **in the same work session**:
   - `docs/build-journal.md` — chronological log of actions, decisions, blockers, and next steps.
   - `docs/adr/ADR-XXX-*.md` — context, decision, alternatives rejected, consequences, and revisit triggers.
   - `docs/metrics-ledger.md` — real, measured latency, token cost, eval scores, and ablations (**never invent or extrapolate metrics**).
   - `docs/learning-log.md` — root-cause analyses, concepts proven, and systems engineering lessons.
3. **Spec-First & Verifier-First:** Before writing feature code for any phase, create or update `specs/<phase>.md` defining exact inputs, schemas, edge cases, and the automated verifier (`pytest` / `Playwright` / `DeepEval` / `Promptfoo`) that proves completion.
4. **Model Boundary Discipline:** Never import vendor LLM SDKs directly inside API routes, ingestion workers, or LangGraph nodes. Route **all** model invocations through `apps/ai-engine/llm/adapter.py` supporting:
   - `MOCK_AI=true` — deterministic, offline fixtures for unit tests, CI smoke checks, and UI development.
   - `LLM_PROVIDER=gemini` — **Gemini 4 Carbon** via LiteLLM.
   - `LLM_PROVIDER=ollama` — optional 4-bit local fallback (`qwen2.5:3b-instruct-q4_K_M`).
5. **Safety, Privacy & Human-in-the-Loop (HITL):**
   - Never allow extracted claims to write directly to active user routines without passing LangGraph `interrupt()` and explicit user approval.
   - Wrap all scraped or user-pasted external text in `<untrusted_source>` XML tags before passing to prompts.
   - Enforce PostgreSQL Row-Level Security (RLS) on `user_id` across user-owned tables.
   - Never commit `.env`, API keys, tokens, or raw PII traces.
6. **Laptop-First Resource Hygiene:** Keep local memory footprint bounded to two dev processes (`apps/web` and `apps/ai-engine`). Offload stateful backing services in cloud/staging to serverless tiers (Neon, Upstash, AuraDB, R2, Langfuse).

---

## 2. Standard Commands (`Makefile` Contract)

Run all commands from the repository root:

| Command | Purpose |
| :--- | :--- |
| `make setup` | Install Python (`uv sync`) and Node (`npm install`) dependencies |
| `make dev-lite` | Run FastAPI (`:8000`) and Next.js (`:3000`) locally with `MOCK_AI=true` |
| `make lint` | Run `ruff check`, `ruff format --check`, `mypy`, ESLint, and `tsc --noEmit` |
| `make test` | Run backend `pytest` suite (`MOCK_AI=true`) and frontend checks |
| `make eval` | Run golden dataset evaluation / smoke gate (`evals/`) |
| `make ci` | Execute the full local CI gate (`lint` + `test` + Next.js production build) |

---

## 3. Repository Boundaries & Code Conventions

- **Backend (`apps/ai-engine/`):**
  - Python `3.12` managed strictly via `uv` (`pyproject.toml` + `uv.lock`).
  - Strict typing enforced via `mypy` (`strict = true`) and Pydantic v2 models (`extra="forbid"` on structured contracts).
  - Formatting and linting enforced via `ruff` (line length `100`).
- **Frontend (`apps/web/`):**
  - Next.js App Router, React 19, TypeScript (`"strict": true`), Tailwind CSS.
  - Keep layout directly under `apps/web/{app,components,lib,tests/e2e}`.
  - Meet WCAG 2.1 AA contrast and keyboard navigation requirements on all interactive surfaces.
- **Git & Commits:**
  - Use Conventional Commits: `feat:`, `fix:`, `eval:`, `docs:`, `adr:`, `sec:`, `infra:`, `chore:`.
  - Protect `main` once remote is connected; merge feature branches only when `make ci` passes.
