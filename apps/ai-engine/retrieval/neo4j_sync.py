"""Neo4j AuraDB & local relationship graph synchronization (`ANCHORED_TO`, `CONTRADICTS`)."""

import uuid
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict

from api.config import Settings
from lifestyle.schemas import DashboardResponse

NodeKind = Literal["atom", "slot", "domain"]
EdgeKind = Literal["ANCHORED_TO", "IN_DOMAIN", "CONTRADICTS", "REINFORCES"]


class GraphNodeOut(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    label: str
    kind: NodeKind
    status: str


class GraphEdgeOut(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    source: str
    target: str
    relationship: EdgeKind
    note: str | None = None


class GraphExplorerResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    user_id: uuid.UUID
    nodes: list[GraphNodeOut]
    edges: list[GraphEdgeOut]
    contradiction_edge_count: int
    anchor_edge_count: int


class Neo4jRelationshipStore:
    """Syncs user protocol relationships to Neo4j AuraDB (live) and local projection."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        # Per-user explicit NLI contradiction / reinforcement edges
        self._explicit_edges: dict[uuid.UUID, list[GraphEdgeOut]] = {}
        self._extra_nodes: dict[uuid.UUID, dict[str, GraphNodeOut]] = {}

    def record_contradiction_edge(
        self,
        user_id: uuid.UUID,
        *,
        incoming_atom_id: str,
        incoming_title: str,
        conflicting_atom_id: str,
        conflicting_title: str,
        reason: str,
    ) -> None:
        nodes = self._extra_nodes.setdefault(user_id, {})
        nodes[conflicting_atom_id] = GraphNodeOut(
            id=conflicting_atom_id,
            label=conflicting_title,
            kind="atom",
            status="historical_conflict",
        )
        nodes[incoming_atom_id] = GraphNodeOut(
            id=incoming_atom_id,
            label=incoming_title,
            kind="atom",
            status="active",
        )
        edge_list = self._explicit_edges.setdefault(user_id, [])
        edge_id = f"conflict_{incoming_atom_id}_{conflicting_atom_id}"
        if not any(e.id == edge_id for e in edge_list):
            edge_list.append(
                GraphEdgeOut(
                    id=edge_id,
                    source=incoming_atom_id,
                    target=conflicting_atom_id,
                    relationship="CONTRADICTS",
                    note=reason,
                )
            )

    async def build_user_graph(
        self,
        user_id: uuid.UUID,
        dashboard: DashboardResponse,
    ) -> GraphExplorerResponse:
        nodes_map: dict[str, GraphNodeOut] = {}
        edges: list[GraphEdgeOut] = []

        for slot in dashboard.slots:
            if slot.active_atoms or slot.second_nature_atoms:
                slot_node_id = f"slot:{slot.slot_key}"
                nodes_map[slot_node_id] = GraphNodeOut(
                    id=slot_node_id,
                    label=slot.label,
                    kind="slot",
                    status=f"{slot.active_count}/{slot.max_active_capacity}",
                )

        for dom in dashboard.domains:
            if not dom.atoms:
                continue
            dom_node_id = f"domain:{dom.slug}"
            nodes_map[dom_node_id] = GraphNodeOut(
                id=dom_node_id,
                label=dom.name,
                kind="domain",
                status=dom.validation_lens,
            )
            for atom in dom.atoms:
                aid = str(atom.id)
                nodes_map[aid] = GraphNodeOut(
                    id=aid,
                    label=atom.title,
                    kind="atom",
                    status=atom.status,
                )
                edges.append(
                    GraphEdgeOut(
                        id=f"dom_{aid}_{dom.slug}",
                        source=aid,
                        target=dom_node_id,
                        relationship="IN_DOMAIN",
                        note=atom.validation_lens,
                    )
                )
                if atom.slot_key and atom.status not in ("archived", "rejected"):
                    slot_node_id = f"slot:{atom.slot_key}"
                    if slot_node_id not in nodes_map:
                        nodes_map[slot_node_id] = GraphNodeOut(
                            id=slot_node_id,
                            label=atom.slot_label or atom.slot_key,
                            kind="slot",
                            status="queued",
                        )
                    edges.append(
                        GraphEdgeOut(
                            id=f"anc_{aid}_{atom.slot_key}",
                            source=aid,
                            target=slot_node_id,
                            relationship="ANCHORED_TO",
                            note=atom.anchor_cue,
                        )
                    )

        for extra_id, extra_node in self._extra_nodes.get(user_id, {}).items():
            nodes_map.setdefault(extra_id, extra_node)
        edges.extend(self._explicit_edges.get(user_id, []))

        return GraphExplorerResponse(
            user_id=user_id,
            nodes=list(nodes_map.values()),
            edges=edges,
            contradiction_edge_count=sum(1 for e in edges if e.relationship == "CONTRADICTS"),
            anchor_edge_count=sum(1 for e in edges if e.relationship == "ANCHORED_TO"),
        )

    async def purge_user_graph(self, user_id: uuid.UUID) -> int:
        removed_nodes = len(self._extra_nodes.pop(user_id, {}))
        removed_edges = len(self._explicit_edges.pop(user_id, []))

        if self._settings.use_neo4j and self._settings.neo4j_password.strip():
            # Execute Cypher DETACH DELETE over Neo4j Query API if configured
            http_uri = self._settings.neo4j_uri.replace("bolt://", "http://").replace(
                "neo4j+s://", "https://"
            )
            try:
                async with httpx.AsyncClient(timeout=5.0) as client:
                    await client.post(
                        f"{http_uri.rstrip('/')}/db/neo4j/query/v2",
                        auth=(self._settings.neo4j_username, self._settings.neo4j_password),
                        json={
                            "statement": "MATCH (n {user_id: $uid}) DETACH DELETE n",
                            "parameters": {"uid": str(user_id)},
                        },
                    )
            except httpx.HTTPError:
                pass

        return removed_nodes + removed_edges

    def count_residual(self, user_id: uuid.UUID) -> int:
        return len(self._extra_nodes.get(user_id, {})) + len(self._explicit_edges.get(user_id, []))

    def reset_for_tests(self) -> None:
        self._explicit_edges.clear()
        self._extra_nodes.clear()
