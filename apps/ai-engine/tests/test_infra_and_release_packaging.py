"""Contract tests verifying multi-stage Dockerfiles, Compose & Terraform IaC (Act IV)."""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]


def test_ai_engine_dockerfile_enforces_multistage_nonroot_and_costmap() -> None:
    dockerfile = (REPO_ROOT / "infra/docker/ai-engine.Dockerfile").read_text(encoding="utf-8")
    assert "FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS builder" in dockerfile
    assert "FROM python:3.12-slim-bookworm AS runtime" in dockerfile
    assert "uv sync --frozen --no-dev" in dockerfile
    assert "USER osmosis" in dockerfile
    assert "LITELLM_LOCAL_MODEL_COST_MAP=True" in dockerfile
    assert "HEALTHCHECK" in dockerfile


def test_web_dockerfile_and_compose_enforce_nonroot_and_pgvector() -> None:
    web_df = (REPO_ROOT / "infra/docker/web.Dockerfile").read_text(encoding="utf-8")
    compose = (REPO_ROOT / "infra/docker/docker-compose.yml").read_text(encoding="utf-8")

    assert "FROM node:22-alpine AS builder" in web_df
    assert "USER nextjs" in web_df
    assert "pgvector/pgvector:pg16" in compose
    assert "redis:7-alpine" in compose


def test_terraform_iac_enforces_least_privilege_secret_manager_and_budget_guard() -> None:
    main_tf = (REPO_ROOT / "infra/terraform/main.tf").read_text(encoding="utf-8")
    vars_tf = (REPO_ROOT / "infra/terraform/variables.tf").read_text(encoding="utf-8")

    assert 'resource "google_service_account" "ai_engine_runtime"' in main_tf
    assert 'resource "google_secret_manager_secret" "runtime_secrets"' in main_tf
    assert 'resource "google_cloud_run_v2_service" "ai_engine"' in main_tf
    assert 'resource "cloudflare_r2_bucket" "artifacts"' in main_tf
    assert 'resource "google_billing_budget" "osmosis_cost_guard"' in main_tf
    assert "gemini/gemini-4-carbon" in main_tf
    assert "LITELLM_LOCAL_MODEL_COST_MAP" in main_tf
    assert 'variable "monthly_budget_usd"' in vars_tf
