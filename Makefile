.PHONY: help setup dev-lite dev-api dev-web lint format typecheck test eval build-web ci deploy

SHELL := /bin/bash
AI_DIR := apps/ai-engine
WEB_DIR := apps/web

help: ## Show available Osmosis workflow commands
	@grep -E '^[a-zA-Z0-9_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-16s\033[0m %s\n", $$1, $$2}'

setup: ## Install Python (uv) and Web (npm) dependencies
	cd $(AI_DIR) && uv sync --all-extras --dev
	cd $(WEB_DIR) && npm install

dev-api: ## Start FastAPI skeleton on :8000 with MOCK_AI=true
	cd $(AI_DIR) && MOCK_AI=true uv run uvicorn api.main:app --reload --host 127.0.0.1 --port 8000

dev-web: ## Start Next.js web app on :3000
	cd $(WEB_DIR) && NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000 npm run dev

dev-lite: ## Boot lightweight two-process local dev stack (FastAPI + Next.js, MOCK_AI=true)
	@echo "Starting Osmosis dev-lite stack (MOCK_AI=true)..."
	@trap 'kill 0' INT TERM EXIT; \
		(cd $(AI_DIR) && MOCK_AI=true uv run uvicorn api.main:app --reload --host 127.0.0.1 --port 8000) & \
		(cd $(WEB_DIR) && NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000 npm run dev) & \
		wait

format: ## Auto-format Python code with Ruff
	cd $(AI_DIR) && uv run ruff format .
	cd $(AI_DIR) && uv run ruff check --fix .

lint: ## Run Ruff lint/format checks, Mypy strict typecheck, and Web lint/typecheck
	cd $(AI_DIR) && uv run ruff check .
	cd $(AI_DIR) && uv run ruff format --check .
	cd $(AI_DIR) && uv run mypy .
	cd $(WEB_DIR) && npm run lint
	cd $(WEB_DIR) && npm run typecheck

typecheck: ## Run strict static type checks across Python and TypeScript
	cd $(AI_DIR) && uv run mypy .
	cd $(WEB_DIR) && npm run typecheck

test: ## Run deterministic backend pytest suite (MOCK_AI=true) and web unit checks
	cd $(AI_DIR) && MOCK_AI=true uv run pytest -v
	cd $(WEB_DIR) && npm test

eval: ## Run evaluation smoke gate (stubbed in Act I until golden_v1.jsonl is frozen)
	@echo "[Act I Gate] Golden dataset freeze scheduled in Act I Step 4 (evals/datasets/golden_v1.jsonl)."
	cd $(AI_DIR) && MOCK_AI=true uv run pytest tests/test_adapter.py -v

build-web: ## Verify production Next.js build
	cd $(WEB_DIR) && npm run build

ci: lint test build-web ## Run full local CI verification gate (lint + typecheck + test + build)
	@echo "All Act I CI checks passed."

deploy: ## Placeholder deployment target (unlocked in Act IV after Diamond Release Gate)
	@echo "Deployment is gated behind Act III Diamond Release Gate audit. See docs/runbooks/deploy.md."
	@exit 1
