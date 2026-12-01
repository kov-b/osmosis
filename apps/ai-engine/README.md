# Osmosis AI Engine (`apps/ai-engine`)

FastAPI gateway, thin **Gemini 4 Carbon** / LiteLLM / `MOCK_AI` provider adapter, and upcoming LangGraph compiler service for Osmosis.

## Local Commands
```bash
uv sync --dev
uv run ruff check .
uv run mypy .
MOCK_AI=true uv run pytest -v
```
