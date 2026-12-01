"""FastAPI routes for Phase 2 Social URL Intake, SSE Progress Stream, Assist & HITL Triage."""

import uuid
from functools import lru_cache
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse

from api.config import Settings, get_settings
from api.lifestyle_routes import RepoDep, UserIdDep
from db.lifestyle_repo import InvalidDomainInputError
from ingestion.orchestrator import (
    IngestionJobOut,
    IngestionOrchestrator,
    TriageDecisionRequest,
    TriageDecisionResponse,
    UrlCaptureAcceptedResponse,
    UrlCaptureCreateRequest,
    UserAssistSubmitRequest,
)
from ingestion.url_router import UnsafeUrlError

router = APIRouter(tags=["ingestion"])


@lru_cache(maxsize=4)
def _cached_orchestrator(
    mock_ai: bool,
    use_redis_queue: bool,
    redis_url: str,
) -> IngestionOrchestrator:
    cfg = get_settings()
    return IngestionOrchestrator(
        settings=cfg.model_copy(
            update={
                "mock_ai": mock_ai,
                "use_redis_queue": use_redis_queue,
                "redis_url": redis_url,
            }
        )
    )


def get_ingestion_orchestrator(
    cfg: Annotated[Settings, Depends(get_settings)],
) -> IngestionOrchestrator:
    return _cached_orchestrator(cfg.mock_ai, cfg.use_redis_queue, cfg.redis_url)


OrchestratorDep = Annotated[IngestionOrchestrator, Depends(get_ingestion_orchestrator)]


@router.post(
    "/v1/captures/url",
    response_model=UrlCaptureAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def submit_social_url(
    payload: UrlCaptureCreateRequest,
    orchestrator: OrchestratorDep,
    user_id: UserIdDep,
) -> UrlCaptureAcceptedResponse:
    try:
        return await orchestrator.submit_url(user_id=user_id, raw_url=payload.url)
    except UnsafeUrlError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.get("/v1/jobs/{job_id}", response_model=IngestionJobOut)
async def get_ingestion_job(
    job_id: uuid.UUID,
    orchestrator: OrchestratorDep,
    user_id: UserIdDep,
) -> IngestionJobOut:
    try:
        return orchestrator.get_job_snapshot(user_id=user_id, job_id=job_id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/v1/jobs/{job_id}/stream")
async def stream_ingestion_job_sse(
    job_id: uuid.UUID,
    orchestrator: OrchestratorDep,
    user_id: UserIdDep,
) -> StreamingResponse:
    try:
        orchestrator.get_job_snapshot(user_id=user_id, job_id=job_id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    return StreamingResponse(
        orchestrator.stream_sse(user_id=user_id, job_id=job_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/v1/jobs/{job_id}/assist", response_model=IngestionJobOut)
async def submit_tier2_user_assist(
    job_id: uuid.UUID,
    payload: UserAssistSubmitRequest,
    orchestrator: OrchestratorDep,
    user_id: UserIdDep,
) -> IngestionJobOut:
    try:
        return await orchestrator.submit_user_assist(
            user_id=user_id,
            job_id=job_id,
            payload=payload,
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.post("/v1/jobs/{job_id}/triage", response_model=TriageDecisionResponse)
async def submit_hitl_triage_decision(
    job_id: uuid.UUID,
    payload: TriageDecisionRequest,
    orchestrator: OrchestratorDep,
    repo: RepoDep,
    user_id: UserIdDep,
) -> TriageDecisionResponse:
    try:
        return await orchestrator.triage_job(
            user_id=user_id,
            job_id=job_id,
            decision=payload,
            lifestyle_repo=repo,
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except InvalidDomainInputError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
