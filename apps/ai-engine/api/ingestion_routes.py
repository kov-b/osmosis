"""FastAPI routes for Phase 2-3 Social URL & Text Intake, SSE Stream, Assist & HITL Triage."""

import uuid
import weakref
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse

from api.config import Settings, get_settings
from api.lifestyle_routes import RepoDep, UserIdDep, get_lifestyle_repository
from db.lifestyle_repo import InvalidDomainInputError, LifestyleRepository
from ingestion.orchestrator import (
    IngestionJobOut,
    IngestionOrchestrator,
    TextCaptureCreateRequest,
    TriageDecisionRequest,
    TriageDecisionResponse,
    UrlCaptureAcceptedResponse,
    UrlCaptureCreateRequest,
    UserAssistSubmitRequest,
)
from ingestion.url_router import UnsafeUrlError

router = APIRouter(tags=["ingestion"])

_ORCHESTRATOR_BY_REPO: weakref.WeakKeyDictionary[Any, IngestionOrchestrator] = (
    weakref.WeakKeyDictionary()
)


def get_ingestion_orchestrator(
    cfg: Annotated[Settings, Depends(get_settings)],
    repo: Annotated[LifestyleRepository, Depends(get_lifestyle_repository)],
) -> IngestionOrchestrator:
    existing = _ORCHESTRATOR_BY_REPO.get(repo)
    if existing is None:
        existing = IngestionOrchestrator(settings=cfg, lifestyle_repo=repo)
        _ORCHESTRATOR_BY_REPO[repo] = existing
    return existing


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


@router.post(
    "/v1/captures/text",
    response_model=UrlCaptureAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def submit_raw_text_excerpt(
    payload: TextCaptureCreateRequest,
    orchestrator: OrchestratorDep,
    user_id: UserIdDep,
) -> UrlCaptureAcceptedResponse:
    return await orchestrator.submit_raw_text(user_id=user_id, raw_text=payload.text)


@router.get("/v1/jobs/{job_id}", response_model=IngestionJobOut)
async def get_ingestion_job(
    job_id: uuid.UUID,
    orchestrator: OrchestratorDep,
    user_id: UserIdDep,
) -> IngestionJobOut:
    try:
        return orchestrator.get_job_snapshot(user_id=user_id, job_id=job_id)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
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
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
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
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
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
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except InvalidDomainInputError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
