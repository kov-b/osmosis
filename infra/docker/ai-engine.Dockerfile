# syntax=docker/dockerfile:1.7
# Multi-stage production Dockerfile for Osmosis AI Engine (FastAPI + LangGraph + ARQ)

FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS builder

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

WORKDIR /app/apps/ai-engine

COPY apps/ai-engine/pyproject.toml apps/ai-engine/uv.lock apps/ai-engine/README.md ./
RUN uv sync --frozen --no-dev --no-install-project

COPY apps/ai-engine/ ./
RUN uv sync --frozen --no-dev


FROM python:3.12-slim-bookworm AS runtime

# Install minimal ffmpeg runtime for Tier-1 16kHz WAV audio & scene-change keyframe extraction
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg curl ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 osmosis \
    && useradd --uid 10001 --gid osmosis --shell /usr/sbin/nologin --create-home osmosis

WORKDIR /app/apps/ai-engine

COPY --from=builder --chown=osmosis:osmosis /app/apps/ai-engine /app/apps/ai-engine

ENV PATH="/app/apps/ai-engine/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    APP_ENV=production \
    LITELLM_LOCAL_MODEL_COST_MAP=True \
    PORT=8080

USER osmosis

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl --fail --silent http://127.0.0.1:${PORT}/health || exit 1

CMD ["sh", "-c", "uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8080} --workers 2"]
