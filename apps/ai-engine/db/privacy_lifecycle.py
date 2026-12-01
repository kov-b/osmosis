"""Cloudflare R2 / S3 artifact lifecycle & Four-Tier Cascading Privacy Delete (ADR-006)."""

import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from db.lifestyle_repo import LifestyleRepository
from ingestion.orchestrator import IngestionOrchestrator
from retrieval.neo4j_sync import GraphExplorerResponse, Neo4jRelationshipStore


class R2ArtifactStore:
    """User-namespaced object store (`users/{user_id}/*`) for keyframes & export bundles."""

    def __init__(self) -> None:
        self._objects: dict[str, bytes] = {}

    def put_user_object(self, user_id: uuid.UUID, key_suffix: str, payload: bytes) -> str:
        full_key = f"users/{user_id}/{key_suffix.lstrip('/')}"
        self._objects[full_key] = payload
        return full_key

    def list_user_keys(self, user_id: uuid.UUID) -> list[str]:
        prefix = f"users/{user_id}/"
        return [k for k in self._objects if k.startswith(prefix)]

    def purge_user_prefix(self, user_id: uuid.UUID) -> int:
        keys = self.list_user_keys(user_id)
        for k in keys:
            self._objects.pop(k, None)
        return len(keys)


class UserDataExportResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: str
    user_id: uuid.UUID
    exported_at: datetime
    slots: list[dict[str, Any]]
    captures: list[dict[str, Any]]
    atoms: list[dict[str, Any]]
    action_events: list[dict[str, Any]]
    graph: GraphExplorerResponse


class CascadingDeleteReceiptOut(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    user_id: uuid.UUID
    deleted_at: datetime
    deleted_captures: int
    deleted_atoms: int
    deleted_action_events: int
    deleted_slots: int
    deleted_graph_entities: int
    deleted_r2_objects: int
    deleted_jobs: int
    residual_records_remaining: int


class PrivacyLifecycleManager:
    """Executes one-click portable export and zero-residual cascading delete."""

    def __init__(
        self,
        *,
        lifestyle_repo: LifestyleRepository,
        graph_store: Neo4jRelationshipStore,
        r2_store: R2ArtifactStore,
        orchestrator: IngestionOrchestrator,
    ) -> None:
        self._repo = lifestyle_repo
        self._graph = graph_store
        self._r2 = r2_store
        self._orchestrator = orchestrator

    async def export_user_data(self, user_id: uuid.UUID) -> UserDataExportResponse:
        raw_db_bundle = await self._repo.export_user_bundle(user_id)
        dashboard = await self._repo.get_dashboard(user_id)
        graph = await self._graph.build_user_graph(user_id, dashboard)
        return UserDataExportResponse(
            schema_version="1.0.0",
            user_id=user_id,
            exported_at=datetime.now(UTC),
            slots=raw_db_bundle["slots"],
            captures=raw_db_bundle["captures"],
            atoms=raw_db_bundle["atoms"],
            action_events=raw_db_bundle["action_events"],
            graph=graph,
        )

    async def delete_user_data_cascade(self, user_id: uuid.UUID) -> CascadingDeleteReceiptOut:
        db_counts = await self._repo.purge_all_user_data(user_id)
        deleted_graph = await self._graph.purge_user_graph(user_id)
        deleted_r2 = self._r2.purge_user_prefix(user_id)
        deleted_jobs = self._orchestrator.purge_user_jobs(user_id)

        residual = (
            await self._repo.count_user_records(user_id)
            + self._graph.count_residual(user_id)
            + len(self._r2.list_user_keys(user_id))
            + self._orchestrator.count_user_jobs(user_id)
        )

        return CascadingDeleteReceiptOut(
            user_id=user_id,
            deleted_at=datetime.now(UTC),
            deleted_captures=db_counts["captures"],
            deleted_atoms=db_counts["atoms"],
            deleted_action_events=db_counts["action_events"],
            deleted_slots=db_counts["slots"],
            deleted_graph_entities=deleted_graph,
            deleted_r2_objects=deleted_r2,
            deleted_jobs=deleted_jobs,
            residual_records_remaining=residual,
        )
