# Spec 00: Act I Pre-Production Harness & Skeleton Contract

> **Phase:** Act I — Pre-Production (Foundation, Scoping & Harness)  
> **Status:** Active  
> **Feature Code Policy:** Strictly NO product feature logic (no ingestion parsers, no LangGraph compiler nodes, no routine CRUD) until Act I foundation gates complete.

## 1. Objective
Establish a deterministic, laptop-friendly monorepo skeleton with strict static typing, linting, zero-cost `MOCK_AI=true` adapter isolation, Behind-the-Scenes (BTS) documentation logs, and an automated GitHub Actions CI gate (`ci.yml`).

## 2. Deliverables & Contracts

### 2.1 Thin LLM Adapter Skeleton (`apps/ai-engine/llm/adapter.py`)
- Defines typed request/response Pydantic v2 envelopes (`LLMRequest`, `LLMResponse`, `ProviderMode`).
- Enforces `MOCK_AI=true` deterministic fixture responses with zero network calls and `$0.00` token cost.
- Isolates `gemini/gemini-4-carbon` (via LiteLLM) and `ollama/qwen2.5:3b-instruct-q4_K_M` behind a single `LLMAdapter` interface (per `ADR-001`).
- Rejects live provider invocation if `MOCK_AI=false` and required credentials are absent, failing fast with an explicit typed configuration error.

### 2.2 FastAPI Skeleton (`apps/ai-engine/api/main.py`)
- Exposes `GET /health` returning service status, version, environment, and active `mock_ai` / `llm_provider` configuration (never exposing secrets).
- Exposes `POST /v1/system/mock-smoke` (skeleton harness check only) exercising `LLMAdapter` in `MOCK_AI=true` mode to prove end-to-end typed serialization.

### 2.3 Next.js Skeleton (`apps/web/`)
- App Router (`app/layout.tsx`, `app/page.tsx`) with TypeScript `strict: true` and Tailwind CSS.
- Displays Act I Pre-Production system status shell (no unverified feature UI) meeting semantic HTML and WCAG contrast baselines.

## 3. Verifiers (Definition of Done)
1. `cd apps/ai-engine && uv run ruff check . && uv run ruff format --check .` exits `0`.
2. `cd apps/ai-engine && uv run mypy .` (`strict = true`) exits `0`.
3. `cd apps/ai-engine && MOCK_AI=true uv run pytest -v` passes unit tests covering `/health`, `LLMAdapter` mock mode, deterministic fixture hashing, and missing-key guardrails.
4. `cd apps/web && npm run lint && npm run typecheck && npm test && npm run build` exits `0`.
5. `.github/workflows/ci.yml` mirrors `make ci` cleanly across Python `3.12` and Node `22`.
