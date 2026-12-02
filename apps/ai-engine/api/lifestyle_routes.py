"""Synchronous Phase 1 Lifestyle Engine REST routes (< 200ms SLA)."""

import uuid
from functools import lru_cache
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, status

from api.auth_and_ratelimit import GLOBAL_RATE_LIMITER, resolve_authenticated_user
from api.config import Settings, get_settings
from db.lifestyle_repo import (
    CrossTenantAccessError,
    EntityNotFoundError,
    InvalidDomainInputError,
    LifestyleRepository,
    PostgresLifestyleRepository,
    SlotCapacityConflictError,
    SqliteLifestyleRepository,
)
from lifestyle.schemas import (
    AtomOut,
    CheckInRequest,
    CheckInResponse,
    DashboardResponse,
    DevResetRequest,
    ManualCaptureRequest,
    ManualCaptureResponse,
    SlotCapacityUpdateRequest,
    SlotOut,
    SwapRequest,
    SwapResponse,
)

router = APIRouter(tags=["lifestyle"])


@lru_cache(maxsize=4)
def _cached_repo(use_postgres: bool, db_url: str, sqlite_path: str) -> LifestyleRepository:
    if use_postgres:
        return PostgresLifestyleRepository(database_url=db_url)
    return SqliteLifestyleRepository(db_path=sqlite_path)


def get_lifestyle_repository(
    cfg: Annotated[Settings, Depends(get_settings)],
) -> LifestyleRepository:
    """Resolve configured storage backend (SQLite dev-lite default or PostgreSQL 16 RLS)."""
    return _cached_repo(cfg.use_postgres_storage, cfg.database_url, cfg.sqlite_db_path)


def resolve_current_user_id(
    cfg: Annotated[Settings, Depends(get_settings)],
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
    x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
    x_osmosis_user_id: Annotated[str | None, Header(alias="X-Osmosis-User-Id")] = None,
) -> uuid.UUID:
    """Authenticate Bearer JWT (if present/required) or validate tenant UUID header."""
    return resolve_authenticated_user(
        authorization=authorization,
        x_user_id=x_user_id,
        x_osmosis_user_id=x_osmosis_user_id,
        settings=cfg,
    )


RepoDep = Annotated[LifestyleRepository, Depends(get_lifestyle_repository)]
UserIdDep = Annotated[uuid.UUID, Depends(resolve_current_user_id)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


@router.get("/v1/lifestyle/dashboard", response_model=DashboardResponse)
async def get_dashboard(repo: RepoDep, user_id: UserIdDep) -> DashboardResponse:
    return await repo.get_dashboard(user_id)


@router.post(
    "/v1/lifestyle/captures/manual",
    response_model=ManualCaptureResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_manual_capture(
    payload: ManualCaptureRequest,
    repo: RepoDep,
    user_id: UserIdDep,
) -> ManualCaptureResponse:
    try:
        return await repo.create_manual_capture(user_id, payload)
    except InvalidDomainInputError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


@router.post("/v1/lifestyle/atoms/{atom_id}/check-in", response_model=CheckInResponse)
async def check_in_atom(
    atom_id: uuid.UUID,
    payload: CheckInRequest,
    repo: RepoDep,
    user_id: UserIdDep,
) -> CheckInResponse:
    try:
        return await repo.check_in_atom(user_id, atom_id, completed=payload.completed)
    except CrossTenantAccessError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except EntityNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except SlotCapacityConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.post("/v1/lifestyle/atoms/{atom_id}/promote", response_model=AtomOut)
async def promote_atom(
    atom_id: uuid.UUID,
    repo: RepoDep,
    user_id: UserIdDep,
) -> AtomOut:
    try:
        return await repo.promote_incubator_atom(user_id, atom_id)
    except CrossTenantAccessError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except EntityNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except SlotCapacityConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.post("/v1/lifestyle/swap", response_model=SwapResponse)
async def swap_habits(
    payload: SwapRequest,
    repo: RepoDep,
    user_id: UserIdDep,
) -> SwapResponse:
    try:
        return await repo.swap_habits(
            user_id,
            active_atom_id=payload.active_atom_id,
            incubator_atom_id=payload.incubator_atom_id,
        )
    except CrossTenantAccessError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except EntityNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except SlotCapacityConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.patch("/v1/lifestyle/slots/{slot_key}/capacity", response_model=SlotOut)
async def update_slot_capacity(
    slot_key: str,
    payload: SlotCapacityUpdateRequest,
    repo: RepoDep,
    user_id: UserIdDep,
) -> SlotOut:
    try:
        return await repo.update_slot_capacity(user_id, slot_key, payload.max_active_capacity)
    except EntityNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/v1/system/dev-reset", response_model=DashboardResponse, tags=["system"])
async def dev_reset_state(
    payload: DevResetRequest,
    repo: RepoDep,
    user_id: UserIdDep,
    cfg: SettingsDep,
) -> DashboardResponse:
    if not cfg.mock_ai:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="dev-reset is strictly restricted to MOCK_AI=true local/CI harness runs.",
        )
    from api.ingestion_routes import get_ingestion_orchestrator
    from api.privacy_routes import get_r2_artifact_store

    GLOBAL_RATE_LIMITER.reset()
    get_ingestion_orchestrator(cfg, repo).reset_for_tests()
    get_r2_artifact_store(repo).purge_user_prefix(user_id)
    try:
        return await repo.dev_reset(user_id, payload.seed_atoms)
    except InvalidDomainInputError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
