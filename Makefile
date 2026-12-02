.PHONY: help setup dev-lite dev-api dev-web migrate seed lint format typecheck test test-e2e eval secret-scan build-web ci deploy

SHELL := /bin/bash
AI_DIR := apps/ai-engine
WEB_DIR := apps/web

help: ## Show available Osmosis workflow commands
	@grep -E '^[a-zA-Z0-9_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-16s\033[0m %s\n", $$1, $$2}'

setup: ## Install Python (uv) and Web (npm) dependencies
	cd $(AI_DIR) && uv sync --dev
	cd $(WEB_DIR) && npm install

dev-api: ## Start FastAPI service on :8000 with MOCK_AI=true
	cd $(AI_DIR) && MOCK_AI=true uv run uvicorn api.main:app --reload --host 127.0.0.1 --port 8000

dev-web: ## Start Next.js web app on :3000
	cd $(WEB_DIR) && NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000 npm run dev

dev-lite: ## Boot lightweight two-process local dev stack (FastAPI + Next.js, MOCK_AI=true)
	@echo "Starting Osmosis dev-lite stack (MOCK_AI=true)..."
	@trap 'kill 0' INT TERM EXIT; \
		(cd $(AI_DIR) && MOCK_AI=true uv run uvicorn api.main:app --reload --host 127.0.0.1 --port 8000) & \
		(cd $(WEB_DIR) && NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000 npm run dev) & \
		wait

migrate: ## Run Alembic database migrations to head against DATABASE_URL
	cd $(AI_DIR) && uv run alembic upgrade head

seed: ## Idempotently seed 11 life domains and 8 circadian slots into DATABASE_URL
	cd $(AI_DIR) && uv run python -m db.seeds

format: ## Auto-format Python code with Ruff
	cd $(AI_DIR) && uv run --no-sync ruff format .
	cd $(AI_DIR) && uv run --no-sync ruff check --fix .

lint: ## Run Ruff lint/format checks, Mypy strict typecheck, and Web lint/typecheck
	cd $(AI_DIR) && uv run --no-sync ruff check .
	cd $(AI_DIR) && uv run --no-sync ruff format --check .
	cd $(AI_DIR) && uv run --no-sync mypy .
	cd $(WEB_DIR) && npm run lint
	cd $(WEB_DIR) && npm run typecheck

typecheck: ## Run strict static type checks across Python and TypeScript
	cd $(AI_DIR) && uv run --no-sync mypy .
	cd $(WEB_DIR) && npm run typecheck

test: ## Run deterministic backend pytest suite (MOCK_AI=true) and web unit checks
	cd $(AI_DIR) && MOCK_AI=true uv run --no-sync pytest -v
	cd $(WEB_DIR) && npm test

test-e2e: ## Run Playwright E2E and Axe WCAG 2.1 AA Dark/Light contrast suite
	cd $(WEB_DIR) && npm run test:e2e

eval: ## Verify frozen golden_v1.jsonl, judge TPR/TNR calibration, 25-case smoke gate, ablation & Promptfoo
	cd $(AI_DIR) && MOCK_AI=true uv run --no-sync pytest tests/test_golden_dataset.py tests/test_adapter.py tests/test_langgraph_compiler.py tests/test_phase4_security_and_privacy.py -v
	cd $(AI_DIR) && MOCK_AI=true uv run --no-sync python ../../evals/judges/validate_judges.py
	cd $(AI_DIR) && MOCK_AI=true uv run --no-sync python ../../evals/deepeval/run_compiler_eval.py --mode smoke
	cd $(AI_DIR) && MOCK_AI=true uv run --no-sync python ../../evals/deepeval/run_retrieval_ablation.py > /dev/null
	cd $(AI_DIR) && MOCK_AI=true uv run --no-sync python ../../evals/promptfoo/run_redteam_gate.py

secret-scan: ## Scan repository for leaked secrets using gitleaks (if installed)
	@if command -v gitleaks >/dev/null 2>&1; then \
		gitleaks detect --source . --no-banner -v; \
	else \
		echo "gitleaks not found in PATH; skipping local binary scan"; \
	fi

build-web: ## Verify production Next.js build
	cd $(WEB_DIR) && npm run build

ci: lint test eval build-web secret-scan ## Run full local CI verification gate
	@echo "All Osmosis Diamond Standard CI & Eval Gates passed."

deploy: ## Run pre-flight Diamond Release Gate check & print Cloud Run / Vercel rollout commands
	@test -f docs/reviews/diamond-release-gate.md || (echo "Missing diamond-release-gate.md" && exit 1)
	@test -f infra/terraform/main.tf || (echo "Missing Terraform configuration" && exit 1)
	@test -f infra/docker/ai-engine.Dockerfile || (echo "Missing AI Engine Dockerfile" && exit 1)
	@echo "Diamond Release Gate verified. Execute rollout per docs/runbooks/deploy.md:"
	@echo "  1. terraform -chdir=infra/terraform init && terraform -chdir=infra/terraform plan"
	@echo "  2. gcloud run deploy osmosis-ai-engine --source apps/ai-engine --no-traffic"
	@echo "  3. vercel deploy --prod --cwd apps/web"
