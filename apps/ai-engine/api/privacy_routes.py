"""Phase 4 Neo4j Relationship Explorer, One-Click Export & Cascading Delete REST routes."""

import json
import uuid
import weakref
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status

from api.ingestion_routes import OrchestratorDep, get_ingestion_orchestrator
from api.lifestyle_routes import RepoDep, UserIdDep, get_lifestyle_repository
from db.lifestyle_repo import LifestyleRepository
from db.privacy_lifecycle import (
    CascadingDeleteReceiptOut,
    PrivacyLifecycleManager,
    R2ArtifactStore,
    UserDataExportResponse,
)
from ingestion.orchestrator import IngestionOrchestrator
from retrieval.neo4j_sync import GraphExplorerResponse

router = APIRouter(tags=["privacy-and-graph"])

_R2_BY_REPO: weakref.WeakKeyDictionary[Any, R2ArtifactStore] = weakref.WeakKeyDictionary()


def get_r2_artifact_store(
    repo: Annotated[LifestyleRepository, Depends(get_lifestyle_repository)],
) -> R2ArtifactStore:
    existing = _R2_BY_REPO.get(repo)
    if existing is None:
        existing = R2ArtifactStore()
        _R2_BY_REPO[repo] = existing
    return existing


def get_privacy_manager(
    repo: Annotated[LifestyleRepository, Depends(get_lifestyle_repository)],
    orchestrator: Annotated[IngestionOrchestrator, Depends(get_ingestion_orchestrator)],
    r2_store: Annotated[R2ArtifactStore, Depends(get_r2_artifact_store)],
) -> PrivacyLifecycleManager:
    return PrivacyLifecycleManager(
        lifestyle_repo=repo,
        graph_store=orchestrator.graph_store,
        r2_store=r2_store,
        orchestrator=orchestrator,
    )


PrivacyManagerDep = Annotated[PrivacyLifecycleManager, Depends(get_privacy_manager)]
R2StoreDep = Annotated[R2ArtifactStore, Depends(get_r2_artifact_store)]


def _assert_same_tenant(target_user_id: uuid.UUID, current_user_id: uuid.UUID) -> None:
    if target_user_id != current_user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-user access forbidden by Osmosis tenant boundary.",
        )


@router.get("/v1/lifestyle/graph", response_model=GraphExplorerResponse)
async def get_current_user_graph(
    repo: RepoDep,
    orchestrator: OrchestratorDep,
    user_id: UserIdDep,
) -> GraphExplorerResponse:
    dash = await repo.get_dashboard(user_id)
    return await orchestrator.graph_store.build_user_graph(user_id, dash)


@router.get("/v1/users/{target_user_id}/graph", response_model=GraphExplorerResponse)
async def get_tenant_graph(
    target_user_id: uuid.UUID,
    repo: RepoDep,
    orchestrator: OrchestratorDep,
    current_user_id: UserIdDep,
) -> GraphExplorerResponse:
    _assert_same_tenant(target_user_id, current_user_id)
    dash = await repo.get_dashboard(target_user_id)
    return await orchestrator.graph_store.build_user_graph(target_user_id, dash)


@router.get("/v1/lifestyle/export", response_model=UserDataExportResponse)
async def export_current_user_data(
    manager: PrivacyManagerDep,
    r2_store: R2StoreDep,
    user_id: UserIdDep,
) -> UserDataExportResponse:
    exported = await manager.export_user_data(user_id)
    r2_store.put_user_object(
        user_id,
        "exports/latest.json",
        json.dumps(exported.model_dump(mode="json")).encode("utf-8"),
    )
    return exported


@router.get("/v1/users/{target_user_id}/export", response_model=UserDataExportResponse)
async def export_tenant_data(
    target_user_id: uuid.UUID,
    manager: PrivacyManagerDep,
    r2_store: R2StoreDep,
    current_user_id: UserIdDep,
) -> UserDataExportResponse:
    _assert_same_tenant(target_user_id, current_user_id)
    exported = await manager.export_user_data(target_user_id)
    r2_store.put_user_object(
        target_user_id,
        "exports/latest.json",
        json.dumps(exported.model_dump(mode="json")).encode("utf-8"),
    )
    return exported


@router.delete("/v1/lifestyle/data", response_model=CascadingDeleteReceiptOut)
async def delete_current_user_data(
    manager: PrivacyManagerDep,
    user_id: UserIdDep,
) -> CascadingDeleteReceiptOut:
    return await manager.delete_user_data_cascade(user_id)


@router.delete("/v1/users/{target_user_id}/data", response_model=CascadingDeleteReceiptOut)
async def delete_tenant_data(
    target_user_id: uuid.UUID,
    manager: PrivacyManagerDep,
    current_user_id: UserIdDep,
) -> CascadingDeleteReceiptOut:
    _assert_same_tenant(target_user_id, current_user_id)
    return await manager.delete_user_data_cascade(target_user_id)
