"""ARQ + Upstash Redis async worker integration for Phase 2 Multimodal Ingestion."""

import uuid
from collections.abc import Callable, Coroutine
from typing import Any, ClassVar

from arq import create_pool
from arq.connections import RedisSettings

from api.config import get_settings


async def enqueue_arq_ingestion_job(
    redis_url: str,
    job_id: uuid.UUID,
    *,
    user_id: uuid.UUID | None = None,
    canonical_url: str = "",
) -> None:
    """Enqueue an ingestion job payload onto Upstash/Redis ARQ stream."""
    pool = await create_pool(RedisSettings.from_dsn(redis_url))
    try:
        await pool.enqueue_job(
            "arq_run_ingestion_job",
            str(job_id),
            str(user_id) if user_id is not None else "",
            canonical_url,
        )
    finally:
        await pool.aclose()


async def arq_run_ingestion_job(
    ctx: dict[str, Any],
    job_id_str: str,
    user_id_str: str = "",
    canonical_url: str = "",
) -> None:
    """ARQ worker entrypoint executing Tier 0 -> Tier 1 -> Tier 2 extraction."""
    from api.ingestion_routes import get_ingestion_orchestrator
    from api.lifestyle_routes import get_lifestyle_repository

    settings = get_settings()
    repo = get_lifestyle_repository(settings)
    orchestrator = get_ingestion_orchestrator(settings, repo)
    await orchestrator.process_job_by_id(
        uuid.UUID(job_id_str),
        user_id=uuid.UUID(user_id_str) if user_id_str else None,
        canonical_url=canonical_url,
    )


class WorkerSettings:
    """ARQ CLI worker configuration (`uv run arq ingestion.worker.WorkerSettings`)."""

    functions: ClassVar[list[Callable[..., Coroutine[Any, Any, None]]]] = [arq_run_ingestion_job]
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
    max_jobs = 8
    job_timeout = 60
