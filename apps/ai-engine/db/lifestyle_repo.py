"""Dual-backend Lifestyle Repository (SQLite thin-client dev + PostgreSQL 16 RLS)."""

import asyncio
import sqlite3
import threading
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol, cast

from sqlalchemy import delete, select, update

from db.models import ActionEvent, KnowledgeAtom, LifestyleSlot, RawCapture, TaxonomyNode
from db.seeds import (
    SEEDED_CIRCADIAN_SLOTS,
    SEEDED_DOMAINS,
    seed_taxonomy_domains,
    seed_user_lifestyle_slots,
)
from db.session import build_async_engine, build_session_factory, rls_user_session
from lifestyle.automaticity import GRADUATION_THRESHOLD, compute_automaticity_step
from lifestyle.governor import consumes_active_slot_budget, evaluate_slot_placement
from lifestyle.schemas import (
    AtomOut,
    AtomStatus,
    CheckInResponse,
    DashboardResponse,
    DashboardStatsOut,
    DevResetSeedAtom,
    DomainSummaryOut,
    ManualCaptureRequest,
    ManualCaptureResponse,
    PrimitiveType,
    SlotOut,
    SwapResponse,
    ValidationLens,
)


class EntityNotFoundError(LookupError):
    """Raised when an atom, slot, or domain does not exist."""


class CrossTenantAccessError(PermissionError):
    """Raised when a caller attempts to access an atom owned by another user (HTTP 403)."""


class SlotCapacityConflictError(RuntimeError):
    """Raised when promoting into a full slot or swapping invalid states."""


class InvalidDomainInputError(ValueError):
    """Raised when an unknown domain_slug or slot_key is supplied."""


def _assemble_dashboard(
    *,
    user_id: uuid.UUID,
    domain_rows: list[dict[str, Any]],
    slot_rows: list[dict[str, Any]],
    atom_rows: list[dict[str, Any]],
) -> DashboardResponse:
    domains_by_id = {row["id"]: row for row in domain_rows}
    slots_by_id = {row["id"]: row for row in slot_rows}

    atoms_out: list[AtomOut] = []
    for raw in atom_rows:
        dom = domains_by_id[raw["taxonomy_node_id"]]
        slot = slots_by_id.get(raw["slot_id"]) if raw["slot_id"] else None
        atoms_out.append(
            AtomOut(
                id=raw["id"],
                title=raw["title"],
                claim_summary=raw["claim_summary"],
                anchor_cue=raw["anchor_cue"],
                primitive_type=cast(PrimitiveType, raw["primitive_type"]),
                status=cast(AtomStatus, raw["status"]),
                domain_slug=dom["slug"],
                domain_name=dom["name"],
                validation_lens=cast(ValidationLens, raw["validation_lens"]),
                slot_key=slot["slot_key"] if slot else None,
                slot_label=slot["label"] if slot else None,
                safety_caveat=raw["safety_caveat"],
                hype_flagged=bool(raw["hype_flagged"]),
                evidence_count=int(raw["evidence_count"]),
                automaticity_score=round(float(raw["automaticity_score"]), 4),
                created_at=raw["created_at"],
            )
        )

    slots_out: list[SlotOut] = []
    for s_row in sorted(slot_rows, key=lambda r: int(r["sort_order"])):
        s_key = s_row["slot_key"]
        slot_active = [
            a
            for a in atoms_out
            if a.slot_key == s_key and consumes_active_slot_budget(a.primitive_type, a.status)
        ]
        slot_graduated = [
            a for a in atoms_out if a.slot_key == s_key and a.status == "second_nature"
        ]
        slots_out.append(
            SlotOut(
                id=s_row["id"],
                slot_key=s_key,
                label=s_row["label"],
                zeitgeber_cue=s_row["zeitgeber_cue"],
                default_window=s_row["default_window"],
                max_active_capacity=int(s_row["max_active_capacity"]),
                active_count=len(slot_active),
                sort_order=int(s_row["sort_order"]),
                active_atoms=slot_active,
                second_nature_atoms=slot_graduated,
            )
        )

    incubator_queue = [a for a in atoms_out if a.status == "incubator"]

    domains_out: list[DomainSummaryOut] = []
    for d_row in sorted(domain_rows, key=lambda r: int(r["sort_order"])):
        d_slug = d_row["slug"]
        d_atoms = [a for a in atoms_out if a.domain_slug == d_slug]
        domains_out.append(
            DomainSummaryOut(
                id=d_row["id"],
                slug=d_slug,
                name=d_row["name"],
                validation_lens=cast(ValidationLens, d_row["validation_lens"]),
                description=d_row["description"],
                sort_order=int(d_row["sort_order"]),
                active_count=sum(
                    1 for a in d_atoms if consumes_active_slot_budget(a.primitive_type, a.status)
                ),
                incubator_count=sum(1 for a in d_atoms if a.status == "incubator"),
                second_nature_count=sum(1 for a in d_atoms if a.status == "second_nature"),
                mental_model_count=sum(
                    1
                    for a in d_atoms
                    if a.primitive_type == "mental_model" and a.status == "active"
                ),
                atoms=d_atoms,
            )
        )

    all_active_habits = [
        a for a in atoms_out if consumes_active_slot_budget(a.primitive_type, a.status)
    ]
    mean_auto = (
        round(
            sum(a.automaticity_score for a in all_active_habits) / len(all_active_habits),
            4,
        )
        if all_active_habits
        else 0.0
    )

    stats = DashboardStatsOut(
        total_active_habits=len(all_active_habits),
        total_incubator_items=len(incubator_queue),
        total_second_nature=sum(1 for a in atoms_out if a.status == "second_nature"),
        total_mental_models=sum(
            1 for a in atoms_out if a.primitive_type == "mental_model" and a.status == "active"
        ),
        mean_active_automaticity=mean_auto,
    )

    return DashboardResponse(
        user_id=user_id,
        slots=slots_out,
        incubator_queue=incubator_queue,
        domains=domains_out,
        stats=stats,
    )


class LifestyleRepository(Protocol):
    """Storage-agnostic contract for Phase 1 Core Lifestyle Engine."""

    async def get_dashboard(self, user_id: uuid.UUID) -> DashboardResponse: ...

    async def create_manual_capture(
        self,
        user_id: uuid.UUID,
        payload: ManualCaptureRequest,
    ) -> ManualCaptureResponse: ...

    async def check_in_atom(
        self,
        user_id: uuid.UUID,
        atom_id: uuid.UUID,
        *,
        completed: bool,
    ) -> CheckInResponse: ...

    async def promote_incubator_atom(
        self,
        user_id: uuid.UUID,
        atom_id: uuid.UUID,
    ) -> AtomOut: ...

    async def swap_habits(
        self,
        user_id: uuid.UUID,
        *,
        active_atom_id: uuid.UUID,
        incubator_atom_id: uuid.UUID,
    ) -> SwapResponse: ...

    async def update_slot_capacity(
        self,
        user_id: uuid.UUID,
        slot_key: str,
        max_active_capacity: int,
    ) -> SlotOut: ...

    async def reinforce_atom_evidence(
        self,
        user_id: uuid.UUID,
        atom_id: uuid.UUID,
    ) -> AtomOut: ...

    async def archive_atom(
        self,
        user_id: uuid.UUID,
        atom_id: uuid.UUID,
    ) -> AtomOut: ...

    async def export_user_bundle(self, user_id: uuid.UUID) -> dict[str, list[dict[str, Any]]]: ...

    async def purge_all_user_data(self, user_id: uuid.UUID) -> dict[str, int]: ...

    async def count_user_records(self, user_id: uuid.UUID) -> int: ...

    async def dev_reset(
        self,
        user_id: uuid.UUID,
        seed_atoms: list[DevResetSeedAtom],
    ) -> DashboardResponse: ...


class SqliteLifestyleRepository:
    """Zero-daemon local SQLite store enforcing strict `user_id` scoping."""

    def __init__(self, db_path: str = ".local_osmosis.sqlite3") -> None:
        self._db_path = db_path
        self._lock = threading.RLock()
        self._persistent_conn: sqlite3.Connection | None = None
        if db_path == ":memory:":
            self._persistent_conn = sqlite3.connect(":memory:", check_same_thread=False)
            self._persistent_conn.row_factory = sqlite3.Row
        else:
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def close_sync(self) -> None:
        with self._lock:
            if self._persistent_conn is not None:
                self._persistent_conn.close()
                self._persistent_conn = None

    def _connect(self) -> sqlite3.Connection:
        if self._persistent_conn is not None:
            return self._persistent_conn
        conn = sqlite3.connect(self._db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _close_if_transient(self, conn: sqlite3.Connection) -> None:
        if self._persistent_conn is None:
            conn.close()

    def _init_schema(self) -> None:
        with self._lock:
            conn = self._connect()
            try:
                conn.executescript(
                    """
                    PRAGMA foreign_keys = ON;
                    CREATE TABLE IF NOT EXISTS taxonomy_nodes (
                        id TEXT PRIMARY KEY,
                        slug TEXT NOT NULL UNIQUE,
                        name TEXT NOT NULL,
                        validation_lens TEXT NOT NULL,
                        description TEXT NOT NULL,
                        sort_order INTEGER NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS lifestyle_slots (
                        id TEXT PRIMARY KEY,
                        user_id TEXT NOT NULL,
                        slot_key TEXT NOT NULL,
                        label TEXT NOT NULL,
                        zeitgeber_cue TEXT NOT NULL,
                        default_window TEXT NOT NULL,
                        max_active_capacity INTEGER NOT NULL DEFAULT 3,
                        sort_order INTEGER NOT NULL,
                        UNIQUE(user_id, slot_key)
                    );
                    CREATE TABLE IF NOT EXISTS raw_captures (
                        id TEXT PRIMARY KEY,
                        user_id TEXT NOT NULL,
                        source_type TEXT NOT NULL,
                        raw_text TEXT,
                        status TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS knowledge_atoms (
                        id TEXT PRIMARY KEY,
                        user_id TEXT NOT NULL,
                        capture_id TEXT REFERENCES raw_captures(id) ON DELETE CASCADE,
                        taxonomy_node_id TEXT NOT NULL REFERENCES taxonomy_nodes(id),
                        slot_id TEXT REFERENCES lifestyle_slots(id) ON DELETE SET NULL,
                        primitive_type TEXT NOT NULL,
                        status TEXT NOT NULL,
                        title TEXT NOT NULL,
                        claim_summary TEXT NOT NULL,
                        anchor_cue TEXT,
                        validation_lens TEXT NOT NULL,
                        safety_caveat TEXT,
                        hype_flagged INTEGER NOT NULL DEFAULT 0,
                        evidence_count INTEGER NOT NULL DEFAULT 1,
                        automaticity_score REAL NOT NULL DEFAULT 0.0,
                        created_at TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS action_events (
                        id TEXT PRIMARY KEY,
                        user_id TEXT NOT NULL,
                        atom_id TEXT NOT NULL REFERENCES knowledge_atoms(id) ON DELETE CASCADE,
                        event_type TEXT NOT NULL,
                        previous_automaticity REAL NOT NULL,
                        new_automaticity REAL NOT NULL,
                        occurred_at TEXT NOT NULL
                    );
                    """
                )
                for dom in SEEDED_DOMAINS:
                    dom_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"osmosis.domain.{dom.slug}"))
                    conn.execute(
                        """
                        INSERT INTO taxonomy_nodes (
                            id, slug, name, validation_lens, description, sort_order
                        )
                        VALUES (?, ?, ?, ?, ?, ?)
                        ON CONFLICT(slug) DO UPDATE SET
                            name = excluded.name,
                            validation_lens = excluded.validation_lens,
                            description = excluded.description,
                            sort_order = excluded.sort_order
                        """,
                        (
                            dom_id,
                            dom.slug,
                            dom.name,
                            dom.validation_lens,
                            dom.description,
                            dom.sort_order,
                        ),
                    )
                conn.commit()
            finally:
                self._close_if_transient(conn)

    def _ensure_user_slots_sync(self, conn: sqlite3.Connection, user_id: uuid.UUID) -> None:
        uid = str(user_id)
        for slot in SEEDED_CIRCADIAN_SLOTS:
            slot_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"osmosis.slot.{uid}.{slot.slot_key}"))
            conn.execute(
                """
                INSERT INTO lifestyle_slots (
                    id, user_id, slot_key, label, zeitgeber_cue,
                    default_window, max_active_capacity, sort_order
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id, slot_key) DO NOTHING
                """,
                (
                    slot_id,
                    uid,
                    slot.slot_key,
                    slot.label,
                    slot.zeitgeber_cue,
                    slot.default_window,
                    slot.max_active_capacity,
                    slot.sort_order,
                ),
            )

    def _fetch_dashboard_sync(
        self, conn: sqlite3.Connection, user_id: uuid.UUID
    ) -> DashboardResponse:
        self._ensure_user_slots_sync(conn, user_id)
        uid = str(user_id)
        domain_rows = [
            {
                "id": uuid.UUID(r["id"]),
                "slug": r["slug"],
                "name": r["name"],
                "validation_lens": r["validation_lens"],
                "description": r["description"],
                "sort_order": r["sort_order"],
            }
            for r in conn.execute("SELECT * FROM taxonomy_nodes ORDER BY sort_order").fetchall()
        ]
        slot_rows = [
            {
                "id": uuid.UUID(r["id"]),
                "slot_key": r["slot_key"],
                "label": r["label"],
                "zeitgeber_cue": r["zeitgeber_cue"],
                "default_window": r["default_window"],
                "max_active_capacity": r["max_active_capacity"],
                "sort_order": r["sort_order"],
            }
            for r in conn.execute(
                "SELECT * FROM lifestyle_slots WHERE user_id = ? ORDER BY sort_order",
                (uid,),
            ).fetchall()
        ]
        atom_rows = [
            {
                "id": uuid.UUID(r["id"]),
                "taxonomy_node_id": uuid.UUID(r["taxonomy_node_id"]),
                "slot_id": uuid.UUID(r["slot_id"]) if r["slot_id"] else None,
                "primitive_type": r["primitive_type"],
                "status": r["status"],
                "title": r["title"],
                "claim_summary": r["claim_summary"],
                "anchor_cue": r["anchor_cue"],
                "validation_lens": r["validation_lens"],
                "safety_caveat": r["safety_caveat"],
                "hype_flagged": bool(r["hype_flagged"]),
                "evidence_count": r["evidence_count"],
                "automaticity_score": r["automaticity_score"],
                "created_at": datetime.fromisoformat(r["created_at"]),
            }
            for r in conn.execute(
                "SELECT * FROM knowledge_atoms WHERE user_id = ? ORDER BY created_at ASC",
                (uid,),
            ).fetchall()
        ]
        return _assemble_dashboard(
            user_id=user_id,
            domain_rows=domain_rows,
            slot_rows=slot_rows,
            atom_rows=atom_rows,
        )

    @staticmethod
    def _find_atom_in_dashboard(dashboard: DashboardResponse, atom_id: uuid.UUID) -> AtomOut:
        for domain in dashboard.domains:
            for atom in domain.atoms:
                if atom.id == atom_id:
                    return atom
        raise EntityNotFoundError(f"Atom {atom_id} not found.")

    async def get_dashboard(self, user_id: uuid.UUID) -> DashboardResponse:
        with self._lock:
            conn = self._connect()
            try:
                dashboard = self._fetch_dashboard_sync(conn, user_id)
                conn.commit()
                return dashboard
            finally:
                self._close_if_transient(conn)

    async def create_manual_capture(
        self,
        user_id: uuid.UUID,
        payload: ManualCaptureRequest,
    ) -> ManualCaptureResponse:
        with self._lock:
            conn = self._connect()
            try:
                self._ensure_user_slots_sync(conn, user_id)
                uid = str(user_id)

                dom_row = conn.execute(
                    "SELECT * FROM taxonomy_nodes WHERE slug = ?",
                    (payload.domain_slug,),
                ).fetchone()
                if dom_row is None:
                    raise InvalidDomainInputError(f"Unknown domain_slug: {payload.domain_slug}")

                slot_row = conn.execute(
                    "SELECT * FROM lifestyle_slots WHERE user_id = ? AND slot_key = ?",
                    (uid, payload.slot_key),
                ).fetchone()
                if slot_row is None:
                    raise InvalidDomainInputError(f"Unknown slot_key: {payload.slot_key}")

                active_cnt_row = conn.execute(
                    """
                    SELECT count(*) AS cnt FROM knowledge_atoms
                    WHERE user_id = ? AND slot_id = ? AND status = 'active'
                      AND primitive_type != 'mental_model'
                    """,
                    (uid, slot_row["id"]),
                ).fetchone()
                active_cnt = int(active_cnt_row["cnt"]) if active_cnt_row else 0

                decision = evaluate_slot_placement(
                    primitive_type=payload.primitive_type,
                    slot_label=str(slot_row["label"]),
                    active_count_in_slot=active_cnt,
                    max_active_capacity=int(slot_row["max_active_capacity"]),
                    hype_flagged=payload.hype_flagged,
                )

                now_iso = datetime.now(UTC).isoformat()
                capture_id = uuid.uuid4()
                atom_id = uuid.uuid4()

                conn.execute(
                    """
                    INSERT INTO raw_captures (
                        id, user_id, source_type, raw_text, status, created_at
                    )
                    VALUES (?, ?, 'manual_text', ?, 'compiled', ?)
                    """,
                    (str(capture_id), uid, payload.claim_summary, now_iso),
                )
                conn.execute(
                    """
                    INSERT INTO knowledge_atoms (
                        id, user_id, capture_id, taxonomy_node_id, slot_id,
                        primitive_type, status, title, claim_summary, anchor_cue,
                        validation_lens, safety_caveat, hype_flagged, evidence_count,
                        automaticity_score, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 0.0, ?)
                    """,
                    (
                        str(atom_id),
                        uid,
                        str(capture_id),
                        dom_row["id"],
                        slot_row["id"],
                        payload.primitive_type,
                        decision.assigned_status,
                        payload.title,
                        payload.claim_summary,
                        payload.anchor_cue,
                        dom_row["validation_lens"],
                        payload.safety_caveat,
                        1 if payload.hype_flagged else 0,
                        now_iso,
                    ),
                )
                dashboard = self._fetch_dashboard_sync(conn, user_id)
                conn.commit()
                created_atom = self._find_atom_in_dashboard(dashboard, atom_id)
                return ManualCaptureResponse(
                    capture_id=capture_id,
                    atom=created_atom,
                    overflow_routed=decision.overflow_routed,
                    placement_reason=decision.reason,
                )
            finally:
                self._close_if_transient(conn)

    async def check_in_atom(
        self,
        user_id: uuid.UUID,
        atom_id: uuid.UUID,
        *,
        completed: bool,
    ) -> CheckInResponse:
        with self._lock:
            conn = self._connect()
            try:
                uid = str(user_id)
                row = conn.execute(
                    "SELECT * FROM knowledge_atoms WHERE id = ? AND user_id = ?",
                    (str(atom_id), uid),
                ).fetchone()
                if row is None:
                    foreign = conn.execute(
                        "SELECT 1 FROM knowledge_atoms WHERE id = ?",
                        (str(atom_id),),
                    ).fetchone()
                    if foreign is not None:
                        raise CrossTenantAccessError("Cross-user atom access forbidden.")
                    raise EntityNotFoundError(f"Atom {atom_id} not found.")

                current_status = str(row["status"])
                if current_status not in ("active", "second_nature"):
                    raise SlotCapacityConflictError(
                        f"Cannot check in atom in status '{current_status}'; "
                        "promote to active first."
                    )

                transition = compute_automaticity_step(
                    float(row["automaticity_score"]),
                    completed=completed,
                )
                graduated = current_status == "active" and (
                    transition.new_score >= GRADUATION_THRESHOLD
                )
                next_status = "second_nature" if graduated else current_status
                now_iso = datetime.now(UTC).isoformat()

                conn.execute(
                    "UPDATE knowledge_atoms SET automaticity_score = ?, status = ? "
                    "WHERE id = ? AND user_id = ?",
                    (transition.new_score, next_status, str(atom_id), uid),
                )
                conn.execute(
                    """
                    INSERT INTO action_events (
                        id, user_id, atom_id, event_type,
                        previous_automaticity, new_automaticity, occurred_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        uid,
                        str(atom_id),
                        "completed" if completed else "missed",
                        transition.previous_score,
                        transition.new_score,
                        now_iso,
                    ),
                )
                if graduated:
                    conn.execute(
                        """
                        INSERT INTO action_events (
                            id, user_id, atom_id, event_type,
                            previous_automaticity, new_automaticity, occurred_at
                        )
                        VALUES (?, ?, ?, 'graduated', ?, ?, ?)
                        """,
                        (
                            str(uuid.uuid4()),
                            uid,
                            str(atom_id),
                            transition.previous_score,
                            transition.new_score,
                            now_iso,
                        ),
                    )

                dashboard = self._fetch_dashboard_sync(conn, user_id)
                conn.commit()
                updated_atom = self._find_atom_in_dashboard(dashboard, atom_id)

                promo_candidate: AtomOut | None = None
                if graduated and dashboard.incubator_queue:
                    same_slot = [
                        item
                        for item in dashboard.incubator_queue
                        if item.slot_key == updated_atom.slot_key
                    ]
                    promo_candidate = same_slot[0] if same_slot else dashboard.incubator_queue[0]

                return CheckInResponse(
                    atom=updated_atom,
                    previous_automaticity=transition.previous_score,
                    new_automaticity=transition.new_score,
                    delta=transition.delta,
                    graduated=graduated,
                    promotion_candidate=promo_candidate,
                )
            finally:
                self._close_if_transient(conn)

    async def promote_incubator_atom(
        self,
        user_id: uuid.UUID,
        atom_id: uuid.UUID,
    ) -> AtomOut:
        with self._lock:
            conn = self._connect()
            try:
                uid = str(user_id)
                row = conn.execute(
                    "SELECT * FROM knowledge_atoms WHERE id = ? AND user_id = ?",
                    (str(atom_id), uid),
                ).fetchone()
                if row is None:
                    foreign = conn.execute(
                        "SELECT 1 FROM knowledge_atoms WHERE id = ?",
                        (str(atom_id),),
                    ).fetchone()
                    if foreign is not None:
                        raise CrossTenantAccessError("Cross-user atom access forbidden.")
                    raise EntityNotFoundError(f"Atom {atom_id} not found.")
                if row["status"] != "incubator":
                    raise SlotCapacityConflictError("Only incubator atoms can be promoted.")

                slot_row = conn.execute(
                    "SELECT * FROM lifestyle_slots WHERE id = ? AND user_id = ?",
                    (row["slot_id"], uid),
                ).fetchone()
                if slot_row is None:
                    raise EntityNotFoundError("Target circadian slot not found.")

                active_cnt_row = conn.execute(
                    """
                    SELECT count(*) AS cnt FROM knowledge_atoms
                    WHERE user_id = ? AND slot_id = ? AND status = 'active'
                      AND primitive_type != 'mental_model'
                    """,
                    (uid, slot_row["id"]),
                ).fetchone()
                active_cnt = int(active_cnt_row["cnt"]) if active_cnt_row else 0
                max_cap = int(slot_row["max_active_capacity"])
                if row["primitive_type"] != "mental_model" and active_cnt >= max_cap:
                    raise SlotCapacityConflictError(
                        f"{slot_row['label']} is full ({active_cnt}/{max_cap}). Use Habit Swap."
                    )

                now_iso = datetime.now(UTC).isoformat()
                conn.execute(
                    "UPDATE knowledge_atoms SET status = 'active' WHERE id = ? AND user_id = ?",
                    (str(atom_id), uid),
                )
                conn.execute(
                    """
                    INSERT INTO action_events (
                        id, user_id, atom_id, event_type,
                        previous_automaticity, new_automaticity, occurred_at
                    )
                    VALUES (?, ?, ?, 'promoted', ?, ?, ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        uid,
                        str(atom_id),
                        float(row["automaticity_score"]),
                        float(row["automaticity_score"]),
                        now_iso,
                    ),
                )
                dashboard = self._fetch_dashboard_sync(conn, user_id)
                conn.commit()
                return self._find_atom_in_dashboard(dashboard, atom_id)
            finally:
                self._close_if_transient(conn)

    async def swap_habits(
        self,
        user_id: uuid.UUID,
        *,
        active_atom_id: uuid.UUID,
        incubator_atom_id: uuid.UUID,
    ) -> SwapResponse:
        with self._lock:
            conn = self._connect()
            try:
                uid = str(user_id)
                act_row = conn.execute(
                    "SELECT * FROM knowledge_atoms WHERE id = ? AND user_id = ?",
                    (str(active_atom_id), uid),
                ).fetchone()
                inc_row = conn.execute(
                    "SELECT * FROM knowledge_atoms WHERE id = ? AND user_id = ?",
                    (str(incubator_atom_id), uid),
                ).fetchone()
                if act_row is None or inc_row is None:
                    raise EntityNotFoundError("One or both swap atoms were not found.")
                if act_row["status"] != "active":
                    raise SlotCapacityConflictError("active_atom_id must be currently active.")
                if inc_row["status"] != "incubator":
                    raise SlotCapacityConflictError("incubator_atom_id must be in incubator.")

                target_slot_id = act_row["slot_id"]
                now_iso = datetime.now(UTC).isoformat()

                conn.execute(
                    "UPDATE knowledge_atoms SET status = 'incubator' WHERE id = ? AND user_id = ?",
                    (str(active_atom_id), uid),
                )
                conn.execute(
                    "UPDATE knowledge_atoms SET status = 'active', slot_id = ? "
                    "WHERE id = ? AND user_id = ?",
                    (target_slot_id, str(incubator_atom_id), uid),
                )
                conn.execute(
                    """
                    INSERT INTO action_events (
                        id, user_id, atom_id, event_type,
                        previous_automaticity, new_automaticity, occurred_at
                    )
                    VALUES (?, ?, ?, 'promoted', ?, ?, ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        uid,
                        str(incubator_atom_id),
                        float(inc_row["automaticity_score"]),
                        float(inc_row["automaticity_score"]),
                        now_iso,
                    ),
                )
                dashboard = self._fetch_dashboard_sync(conn, user_id)
                conn.commit()
                return SwapResponse(
                    demoted_atom=self._find_atom_in_dashboard(dashboard, active_atom_id),
                    promoted_atom=self._find_atom_in_dashboard(dashboard, incubator_atom_id),
                )
            finally:
                self._close_if_transient(conn)

    async def update_slot_capacity(
        self,
        user_id: uuid.UUID,
        slot_key: str,
        max_active_capacity: int,
    ) -> SlotOut:
        with self._lock:
            conn = self._connect()
            try:
                self._ensure_user_slots_sync(conn, user_id)
                uid = str(user_id)
                cur = conn.execute(
                    "UPDATE lifestyle_slots SET max_active_capacity = ? "
                    "WHERE user_id = ? AND slot_key = ?",
                    (max_active_capacity, uid, slot_key),
                )
                if cur.rowcount == 0:
                    raise EntityNotFoundError(f"Unknown slot_key: {slot_key}")
                dashboard = self._fetch_dashboard_sync(conn, user_id)
                conn.commit()
                for s in dashboard.slots:
                    if s.slot_key == slot_key:
                        return s
                raise EntityNotFoundError(f"Unknown slot_key: {slot_key}")
            finally:
                self._close_if_transient(conn)

    async def reinforce_atom_evidence(
        self,
        user_id: uuid.UUID,
        atom_id: uuid.UUID,
    ) -> AtomOut:
        with self._lock:
            conn = self._connect()
            try:
                uid = str(user_id)
                cur = conn.execute(
                    "UPDATE knowledge_atoms SET evidence_count = evidence_count + 1 "
                    "WHERE id = ? AND user_id = ?",
                    (str(atom_id), uid),
                )
                if cur.rowcount == 0:
                    raise EntityNotFoundError(f"Atom {atom_id} not found for user.")
                dashboard = self._fetch_dashboard_sync(conn, user_id)
                conn.commit()
                return self._find_atom_in_dashboard(dashboard, atom_id)
            finally:
                self._close_if_transient(conn)

    async def archive_atom(
        self,
        user_id: uuid.UUID,
        atom_id: uuid.UUID,
    ) -> AtomOut:
        with self._lock:
            conn = self._connect()
            try:
                uid = str(user_id)
                row = conn.execute(
                    "SELECT automaticity_score FROM knowledge_atoms WHERE id = ? AND user_id = ?",
                    (str(atom_id), uid),
                ).fetchone()
                if row is None:
                    raise EntityNotFoundError(f"Atom {atom_id} not found for user.")
                conn.execute(
                    "UPDATE knowledge_atoms SET status = 'archived' WHERE id = ? AND user_id = ?",
                    (str(atom_id), uid),
                )
                conn.execute(
                    """
                    INSERT INTO action_events (
                        id, user_id, atom_id, event_type,
                        previous_automaticity, new_automaticity, occurred_at
                    )
                    VALUES (?, ?, ?, 'archived', ?, ?, ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        uid,
                        str(atom_id),
                        float(row["automaticity_score"]),
                        float(row["automaticity_score"]),
                        datetime.now(UTC).isoformat(),
                    ),
                )
                dashboard = self._fetch_dashboard_sync(conn, user_id)
                conn.commit()
                return self._find_atom_in_dashboard(dashboard, atom_id)
            finally:
                self._close_if_transient(conn)

    async def export_user_bundle(self, user_id: uuid.UUID) -> dict[str, list[dict[str, Any]]]:
        with self._lock:
            conn = self._connect()
            try:
                uid = str(user_id)
                slots = [
                    dict(r)
                    for r in conn.execute(
                        "SELECT * FROM lifestyle_slots WHERE user_id = ? ORDER BY sort_order",
                        (uid,),
                    ).fetchall()
                ]
                captures = [
                    dict(r)
                    for r in conn.execute(
                        "SELECT * FROM raw_captures WHERE user_id = ? ORDER BY created_at",
                        (uid,),
                    ).fetchall()
                ]
                atoms = [
                    dict(r)
                    for r in conn.execute(
                        "SELECT * FROM knowledge_atoms WHERE user_id = ? ORDER BY created_at",
                        (uid,),
                    ).fetchall()
                ]
                events = [
                    dict(r)
                    for r in conn.execute(
                        "SELECT * FROM action_events WHERE user_id = ? ORDER BY occurred_at",
                        (uid,),
                    ).fetchall()
                ]
                return {
                    "slots": slots,
                    "captures": captures,
                    "atoms": atoms,
                    "action_events": events,
                }
            finally:
                self._close_if_transient(conn)

    async def purge_all_user_data(self, user_id: uuid.UUID) -> dict[str, int]:
        with self._lock:
            conn = self._connect()
            try:
                uid = str(user_id)
                ev_cur = conn.execute("DELETE FROM action_events WHERE user_id = ?", (uid,))
                at_cur = conn.execute("DELETE FROM knowledge_atoms WHERE user_id = ?", (uid,))
                cap_cur = conn.execute("DELETE FROM raw_captures WHERE user_id = ?", (uid,))
                sl_cur = conn.execute("DELETE FROM lifestyle_slots WHERE user_id = ?", (uid,))
                conn.commit()
                return {
                    "action_events": max(0, ev_cur.rowcount),
                    "atoms": max(0, at_cur.rowcount),
                    "captures": max(0, cap_cur.rowcount),
                    "slots": max(0, sl_cur.rowcount),
                }
            finally:
                self._close_if_transient(conn)

    async def count_user_records(self, user_id: uuid.UUID) -> int:
        with self._lock:
            conn = self._connect()
            try:
                uid = str(user_id)
                total = 0
                for tbl in (
                    "action_events",
                    "knowledge_atoms",
                    "raw_captures",
                    "lifestyle_slots",
                ):
                    row = conn.execute(
                        f"SELECT count(*) AS cnt FROM {tbl} WHERE user_id = ?",
                        (uid,),
                    ).fetchone()
                    total += int(row["cnt"]) if row else 0
                return total
            finally:
                self._close_if_transient(conn)

    async def dev_reset(
        self,
        user_id: uuid.UUID,
        seed_atoms: list[DevResetSeedAtom],
    ) -> DashboardResponse:
        with self._lock:
            conn = self._connect()
            try:
                uid = str(user_id)
                conn.execute("DELETE FROM action_events WHERE user_id = ?", (uid,))
                conn.execute("DELETE FROM knowledge_atoms WHERE user_id = ?", (uid,))
                conn.execute("DELETE FROM raw_captures WHERE user_id = ?", (uid,))
                conn.execute("DELETE FROM lifestyle_slots WHERE user_id = ?", (uid,))
                self._ensure_user_slots_sync(conn, user_id)

                for item in seed_atoms:
                    dom_row = conn.execute(
                        "SELECT * FROM taxonomy_nodes WHERE slug = ?",
                        (item.domain_slug,),
                    ).fetchone()
                    slot_row = conn.execute(
                        "SELECT * FROM lifestyle_slots WHERE user_id = ? AND slot_key = ?",
                        (uid, item.slot_key),
                    ).fetchone()
                    if dom_row is None or slot_row is None:
                        raise InvalidDomainInputError("Invalid seed domain_slug or slot_key.")
                    now_iso = datetime.now(UTC).isoformat()
                    conn.execute(
                        """
                        INSERT INTO knowledge_atoms (
                            id, user_id, capture_id, taxonomy_node_id, slot_id,
                            primitive_type, status, title, claim_summary, anchor_cue,
                            validation_lens, safety_caveat, hype_flagged, evidence_count,
                            automaticity_score, created_at
                        )
                        VALUES (?, ?, NULL, ?, ?, ?, ?, ?, ?, ?, ?, NULL, 0, 1, ?, ?)
                        """,
                        (
                            str(uuid.uuid4()),
                            uid,
                            dom_row["id"],
                            slot_row["id"],
                            item.primitive_type,
                            item.status,
                            item.title,
                            item.claim_summary,
                            item.anchor_cue,
                            dom_row["validation_lens"],
                            item.automaticity_score,
                            now_iso,
                        ),
                    )

                dashboard = self._fetch_dashboard_sync(conn, user_id)
                conn.commit()
                return dashboard
            finally:
                self._close_if_transient(conn)


class PostgresLifestyleRepository:
    """Production PostgreSQL 16 + RLS implementation using SQLAlchemy 2.0 Async."""

    def __init__(self, database_url: str) -> None:
        self._engine = build_async_engine(database_url)
        self._sessions = build_session_factory(self._engine)
        self._taxonomy_seeded = False
        self._seed_lock = asyncio.Lock()

    async def close(self) -> None:
        self._taxonomy_seeded = False
        await self._engine.dispose()

    async def _ensure_taxonomy_seeded(self) -> None:
        if self._taxonomy_seeded:
            return
        async with self._seed_lock:
            if self._taxonomy_seeded:
                return
            async with self._sessions() as pub_sess, pub_sess.begin():
                await seed_taxonomy_domains(pub_sess)
            self._taxonomy_seeded = True

    async def _fetch_dashboard_in_tx(
        self,
        user_id: uuid.UUID,
    ) -> DashboardResponse:
        await self._ensure_taxonomy_seeded()
        async with self._sessions() as pub_sess:
            domains = (
                (await pub_sess.execute(select(TaxonomyNode).order_by(TaxonomyNode.sort_order)))
                .scalars()
                .all()
            )
            if not domains:
                self._taxonomy_seeded = False
                await self._ensure_taxonomy_seeded()
                domains = (
                    (await pub_sess.execute(select(TaxonomyNode).order_by(TaxonomyNode.sort_order)))
                    .scalars()
                    .all()
                )
            domain_rows = [
                {
                    "id": d.id,
                    "slug": d.slug,
                    "name": d.name,
                    "validation_lens": d.validation_lens,
                    "description": d.description,
                    "sort_order": d.sort_order,
                }
                for d in domains
            ]

        async with rls_user_session(self._sessions, user_id=user_id) as sess:
            existing_slots = (
                (
                    await sess.execute(
                        select(LifestyleSlot)
                        .where(LifestyleSlot.user_id == user_id)
                        .order_by(LifestyleSlot.sort_order)
                    )
                )
                .scalars()
                .all()
            )
            if len(existing_slots) < len(SEEDED_CIRCADIAN_SLOTS):
                await seed_user_lifestyle_slots(sess, user_id=user_id)
                existing_slots = (
                    (
                        await sess.execute(
                            select(LifestyleSlot)
                            .where(LifestyleSlot.user_id == user_id)
                            .order_by(LifestyleSlot.sort_order)
                        )
                    )
                    .scalars()
                    .all()
                )

            atoms = (
                (
                    await sess.execute(
                        select(KnowledgeAtom)
                        .where(KnowledgeAtom.user_id == user_id)
                        .order_by(KnowledgeAtom.created_at)
                    )
                )
                .scalars()
                .all()
            )

            slot_rows = [
                {
                    "id": s.id,
                    "slot_key": s.slot_key,
                    "label": s.label,
                    "zeitgeber_cue": s.zeitgeber_cue,
                    "default_window": s.default_window,
                    "max_active_capacity": s.max_active_capacity,
                    "sort_order": s.sort_order,
                }
                for s in existing_slots
            ]
            atom_rows = [
                {
                    "id": a.id,
                    "taxonomy_node_id": a.taxonomy_node_id,
                    "slot_id": a.slot_id,
                    "primitive_type": a.primitive_type,
                    "status": a.status,
                    "title": a.title,
                    "claim_summary": a.claim_summary,
                    "anchor_cue": a.anchor_cue,
                    "validation_lens": a.validation_lens,
                    "safety_caveat": a.safety_caveat,
                    "hype_flagged": a.hype_flagged,
                    "evidence_count": a.evidence_count,
                    "automaticity_score": a.automaticity_score,
                    "created_at": a.created_at,
                }
                for a in atoms
            ]

        return _assemble_dashboard(
            user_id=user_id,
            domain_rows=domain_rows,
            slot_rows=slot_rows,
            atom_rows=atom_rows,
        )

    async def get_dashboard(self, user_id: uuid.UUID) -> DashboardResponse:
        return await self._fetch_dashboard_in_tx(user_id)

    async def create_manual_capture(
        self,
        user_id: uuid.UUID,
        payload: ManualCaptureRequest,
    ) -> ManualCaptureResponse:
        await self._fetch_dashboard_in_tx(user_id)
        async with self._sessions() as pub_sess:
            dom = (
                await pub_sess.execute(
                    select(TaxonomyNode).where(TaxonomyNode.slug == payload.domain_slug)
                )
            ).scalar_one_or_none()
            if dom is None:
                raise InvalidDomainInputError(f"Unknown domain_slug: {payload.domain_slug}")

        async with rls_user_session(self._sessions, user_id=user_id) as sess:
            slot = (
                await sess.execute(
                    select(LifestyleSlot).where(
                        LifestyleSlot.user_id == user_id,
                        LifestyleSlot.slot_key == payload.slot_key,
                    )
                )
            ).scalar_one_or_none()
            if slot is None:
                raise InvalidDomainInputError(f"Unknown slot_key: {payload.slot_key}")

            active_atoms = (
                (
                    await sess.execute(
                        select(KnowledgeAtom).where(
                            KnowledgeAtom.user_id == user_id,
                            KnowledgeAtom.slot_id == slot.id,
                            KnowledgeAtom.status == "active",
                            KnowledgeAtom.primitive_type != "mental_model",
                        )
                    )
                )
                .scalars()
                .all()
            )

            decision = evaluate_slot_placement(
                primitive_type=payload.primitive_type,
                slot_label=slot.label,
                active_count_in_slot=len(active_atoms),
                max_active_capacity=slot.max_active_capacity,
                hype_flagged=payload.hype_flagged,
            )

            capture = RawCapture(
                user_id=user_id,
                source_type="manual_text",
                raw_text=payload.claim_summary,
                status="compiled",
            )
            sess.add(capture)
            await sess.flush()

            atom = KnowledgeAtom(
                user_id=user_id,
                capture_id=capture.id,
                taxonomy_node_id=dom.id,
                slot_id=slot.id,
                primitive_type=payload.primitive_type,
                status=decision.assigned_status,
                title=payload.title,
                claim_summary=payload.claim_summary,
                anchor_cue=payload.anchor_cue,
                validation_lens=dom.validation_lens,
                safety_caveat=payload.safety_caveat,
                hype_flagged=payload.hype_flagged,
            )
            sess.add(atom)
            await sess.flush()
            capture_id = capture.id
            atom_id = atom.id

        dashboard = await self._fetch_dashboard_in_tx(user_id)
        created_atom = SqliteLifestyleRepository._find_atom_in_dashboard(dashboard, atom_id)
        return ManualCaptureResponse(
            capture_id=capture_id,
            atom=created_atom,
            overflow_routed=decision.overflow_routed,
            placement_reason=decision.reason,
        )

    async def check_in_atom(
        self,
        user_id: uuid.UUID,
        atom_id: uuid.UUID,
        *,
        completed: bool,
    ) -> CheckInResponse:
        async with rls_user_session(self._sessions, user_id=user_id) as sess:
            atom = await sess.get(KnowledgeAtom, atom_id)
            if atom is None:
                raise EntityNotFoundError(f"Atom {atom_id} not found for user.")
            if atom.user_id != user_id:
                raise CrossTenantAccessError("Cross-user atom access forbidden.")
            if atom.status not in ("active", "second_nature"):
                raise SlotCapacityConflictError(
                    f"Cannot check in atom in status '{atom.status}'; promote to active first."
                )

            transition = compute_automaticity_step(
                atom.automaticity_score,
                completed=completed,
            )
            graduated = atom.status == "active" and (transition.new_score >= GRADUATION_THRESHOLD)
            atom.automaticity_score = transition.new_score
            if graduated:
                atom.status = "second_nature"

            sess.add(
                ActionEvent(
                    user_id=user_id,
                    atom_id=atom.id,
                    event_type="completed" if completed else "missed",
                    previous_automaticity=transition.previous_score,
                    new_automaticity=transition.new_score,
                )
            )
            if graduated:
                sess.add(
                    ActionEvent(
                        user_id=user_id,
                        atom_id=atom.id,
                        event_type="graduated",
                        previous_automaticity=transition.previous_score,
                        new_automaticity=transition.new_score,
                    )
                )

        dashboard = await self._fetch_dashboard_in_tx(user_id)
        updated_atom = SqliteLifestyleRepository._find_atom_in_dashboard(dashboard, atom_id)
        promo_candidate: AtomOut | None = None
        if graduated and dashboard.incubator_queue:
            same_slot = [
                item for item in dashboard.incubator_queue if item.slot_key == updated_atom.slot_key
            ]
            promo_candidate = same_slot[0] if same_slot else dashboard.incubator_queue[0]

        return CheckInResponse(
            atom=updated_atom,
            previous_automaticity=transition.previous_score,
            new_automaticity=transition.new_score,
            delta=transition.delta,
            graduated=graduated,
            promotion_candidate=promo_candidate,
        )

    async def promote_incubator_atom(
        self,
        user_id: uuid.UUID,
        atom_id: uuid.UUID,
    ) -> AtomOut:
        async with rls_user_session(self._sessions, user_id=user_id) as sess:
            atom = await sess.get(KnowledgeAtom, atom_id)
            if atom is None:
                raise EntityNotFoundError(f"Atom {atom_id} not found for user.")
            if atom.user_id != user_id:
                raise CrossTenantAccessError("Cross-user atom access forbidden.")
            if atom.status != "incubator":
                raise SlotCapacityConflictError("Only incubator atoms can be promoted.")
            if atom.slot_id is None:
                raise EntityNotFoundError("Target circadian slot not found.")

            slot = await sess.get(LifestyleSlot, atom.slot_id)
            if slot is None:
                raise EntityNotFoundError("Target circadian slot not found.")

            active_atoms = (
                (
                    await sess.execute(
                        select(KnowledgeAtom).where(
                            KnowledgeAtom.slot_id == slot.id,
                            KnowledgeAtom.status == "active",
                            KnowledgeAtom.primitive_type != "mental_model",
                        )
                    )
                )
                .scalars()
                .all()
            )
            if (
                atom.primitive_type != "mental_model"
                and len(active_atoms) >= slot.max_active_capacity
            ):
                raise SlotCapacityConflictError(
                    f"{slot.label} is full "
                    f"({len(active_atoms)}/{slot.max_active_capacity}). Use Habit Swap."
                )

            atom.status = "active"
            sess.add(
                ActionEvent(
                    user_id=user_id,
                    atom_id=atom.id,
                    event_type="promoted",
                    previous_automaticity=atom.automaticity_score,
                    new_automaticity=atom.automaticity_score,
                )
            )

        dashboard = await self._fetch_dashboard_in_tx(user_id)
        return SqliteLifestyleRepository._find_atom_in_dashboard(dashboard, atom_id)

    async def swap_habits(
        self,
        user_id: uuid.UUID,
        *,
        active_atom_id: uuid.UUID,
        incubator_atom_id: uuid.UUID,
    ) -> SwapResponse:
        async with rls_user_session(self._sessions, user_id=user_id) as sess:
            act_atom = await sess.get(KnowledgeAtom, active_atom_id)
            inc_atom = await sess.get(KnowledgeAtom, incubator_atom_id)
            if act_atom is None or inc_atom is None:
                raise EntityNotFoundError("One or both swap atoms were not found.")
            if act_atom.user_id != user_id or inc_atom.user_id != user_id:
                raise CrossTenantAccessError("Cross-user swap access forbidden.")
            if act_atom.status != "active":
                raise SlotCapacityConflictError("active_atom_id must be currently active.")
            if inc_atom.status != "incubator":
                raise SlotCapacityConflictError("incubator_atom_id must be in incubator.")

            act_atom.status = "incubator"
            inc_atom.slot_id = act_atom.slot_id
            inc_atom.status = "active"
            sess.add(
                ActionEvent(
                    user_id=user_id,
                    atom_id=inc_atom.id,
                    event_type="promoted",
                    previous_automaticity=inc_atom.automaticity_score,
                    new_automaticity=inc_atom.automaticity_score,
                )
            )

        dashboard = await self._fetch_dashboard_in_tx(user_id)
        return SwapResponse(
            demoted_atom=SqliteLifestyleRepository._find_atom_in_dashboard(
                dashboard, active_atom_id
            ),
            promoted_atom=SqliteLifestyleRepository._find_atom_in_dashboard(
                dashboard, incubator_atom_id
            ),
        )

    async def update_slot_capacity(
        self,
        user_id: uuid.UUID,
        slot_key: str,
        max_active_capacity: int,
    ) -> SlotOut:
        await self._fetch_dashboard_in_tx(user_id)
        async with rls_user_session(self._sessions, user_id=user_id) as sess:
            res = await sess.execute(
                update(LifestyleSlot)
                .where(
                    LifestyleSlot.user_id == user_id,
                    LifestyleSlot.slot_key == slot_key,
                )
                .values(max_active_capacity=max_active_capacity)
            )
            if res.rowcount == 0:  # type: ignore[attr-defined]
                raise EntityNotFoundError(f"Unknown slot_key: {slot_key}")

        dashboard = await self._fetch_dashboard_in_tx(user_id)
        for s in dashboard.slots:
            if s.slot_key == slot_key:
                return s
        raise EntityNotFoundError(f"Unknown slot_key: {slot_key}")

    async def reinforce_atom_evidence(
        self,
        user_id: uuid.UUID,
        atom_id: uuid.UUID,
    ) -> AtomOut:
        async with rls_user_session(self._sessions, user_id=user_id) as sess:
            atom = await sess.get(KnowledgeAtom, atom_id)
            if atom is None:
                raise EntityNotFoundError(f"Atom {atom_id} not found for user.")
            if atom.user_id != user_id:
                raise CrossTenantAccessError("Cross-user atom access forbidden.")
            atom.evidence_count = atom.evidence_count + 1
        dashboard = await self._fetch_dashboard_in_tx(user_id)
        return SqliteLifestyleRepository._find_atom_in_dashboard(dashboard, atom_id)

    async def archive_atom(
        self,
        user_id: uuid.UUID,
        atom_id: uuid.UUID,
    ) -> AtomOut:
        async with rls_user_session(self._sessions, user_id=user_id) as sess:
            atom = await sess.get(KnowledgeAtom, atom_id)
            if atom is None:
                raise EntityNotFoundError(f"Atom {atom_id} not found for user.")
            if atom.user_id != user_id:
                raise CrossTenantAccessError("Cross-user atom access forbidden.")
            atom.status = "archived"
            sess.add(
                ActionEvent(
                    user_id=user_id,
                    atom_id=atom.id,
                    event_type="archived",
                    previous_automaticity=atom.automaticity_score,
                    new_automaticity=atom.automaticity_score,
                )
            )
        dashboard = await self._fetch_dashboard_in_tx(user_id)
        return SqliteLifestyleRepository._find_atom_in_dashboard(dashboard, atom_id)

    async def export_user_bundle(self, user_id: uuid.UUID) -> dict[str, list[dict[str, Any]]]:
        async with rls_user_session(self._sessions, user_id=user_id) as sess:
            slots = (
                (await sess.execute(select(LifestyleSlot).where(LifestyleSlot.user_id == user_id)))
                .scalars()
                .all()
            )
            caps = (
                (await sess.execute(select(RawCapture).where(RawCapture.user_id == user_id)))
                .scalars()
                .all()
            )
            atoms = (
                (await sess.execute(select(KnowledgeAtom).where(KnowledgeAtom.user_id == user_id)))
                .scalars()
                .all()
            )
            events = (
                (await sess.execute(select(ActionEvent).where(ActionEvent.user_id == user_id)))
                .scalars()
                .all()
            )
            return {
                "slots": [
                    {
                        "id": str(s.id),
                        "slot_key": s.slot_key,
                        "label": s.label,
                        "zeitgeber_cue": s.zeitgeber_cue,
                        "default_window": s.default_window,
                        "max_active_capacity": s.max_active_capacity,
                        "sort_order": s.sort_order,
                    }
                    for s in slots
                ],
                "captures": [
                    {
                        "id": str(c.id),
                        "source_type": c.source_type,
                        "canonical_url": c.canonical_url,
                        "raw_text": c.raw_text,
                        "status": c.status,
                        "created_at": c.created_at.isoformat(),
                    }
                    for c in caps
                ],
                "atoms": [
                    {
                        "id": str(a.id),
                        "title": a.title,
                        "claim_summary": a.claim_summary,
                        "anchor_cue": a.anchor_cue,
                        "primitive_type": a.primitive_type,
                        "validation_lens": a.validation_lens,
                        "safety_caveat": a.safety_caveat,
                        "hype_flagged": a.hype_flagged,
                        "evidence_count": a.evidence_count,
                        "automaticity_score": a.automaticity_score,
                        "status": a.status,
                        "created_at": a.created_at.isoformat(),
                    }
                    for a in atoms
                ],
                "action_events": [
                    {
                        "id": str(e.id),
                        "atom_id": str(e.atom_id),
                        "event_type": e.event_type,
                        "previous_automaticity": e.previous_automaticity,
                        "new_automaticity": e.new_automaticity,
                        "occurred_at": e.occurred_at.isoformat(),
                    }
                    for e in events
                ],
            }

    async def purge_all_user_data(self, user_id: uuid.UUID) -> dict[str, int]:
        async with rls_user_session(self._sessions, user_id=user_id) as sess:
            ev = await sess.execute(delete(ActionEvent).where(ActionEvent.user_id == user_id))
            at = await sess.execute(delete(KnowledgeAtom).where(KnowledgeAtom.user_id == user_id))
            cap = await sess.execute(delete(RawCapture).where(RawCapture.user_id == user_id))
            sl = await sess.execute(delete(LifestyleSlot).where(LifestyleSlot.user_id == user_id))
            return {
                "action_events": int(ev.rowcount or 0),  # type: ignore[attr-defined]
                "atoms": int(at.rowcount or 0),  # type: ignore[attr-defined]
                "captures": int(cap.rowcount or 0),  # type: ignore[attr-defined]
                "slots": int(sl.rowcount or 0),  # type: ignore[attr-defined]
            }

    async def count_user_records(self, user_id: uuid.UUID) -> int:
        async with rls_user_session(self._sessions, user_id=user_id) as sess:
            c1 = len(
                (await sess.execute(select(ActionEvent).where(ActionEvent.user_id == user_id)))
                .scalars()
                .all()
            )
            c2 = len(
                (await sess.execute(select(KnowledgeAtom).where(KnowledgeAtom.user_id == user_id)))
                .scalars()
                .all()
            )
            c3 = len(
                (await sess.execute(select(RawCapture).where(RawCapture.user_id == user_id)))
                .scalars()
                .all()
            )
            c4 = len(
                (await sess.execute(select(LifestyleSlot).where(LifestyleSlot.user_id == user_id)))
                .scalars()
                .all()
            )
            return c1 + c2 + c3 + c4

    async def dev_reset(
        self,
        user_id: uuid.UUID,
        seed_atoms: list[DevResetSeedAtom],
    ) -> DashboardResponse:
        await self._fetch_dashboard_in_tx(user_id)
        async with self._sessions() as pub_sess:
            domains = {
                d.slug: d for d in (await pub_sess.execute(select(TaxonomyNode))).scalars().all()
            }

        async with rls_user_session(self._sessions, user_id=user_id) as sess:
            await sess.execute(delete(ActionEvent).where(ActionEvent.user_id == user_id))
            await sess.execute(delete(KnowledgeAtom).where(KnowledgeAtom.user_id == user_id))
            await sess.execute(delete(RawCapture).where(RawCapture.user_id == user_id))
            await sess.execute(delete(LifestyleSlot).where(LifestyleSlot.user_id == user_id))
            await seed_user_lifestyle_slots(sess, user_id=user_id)
            slots = {
                s.slot_key: s
                for s in (
                    await sess.execute(
                        select(LifestyleSlot).where(LifestyleSlot.user_id == user_id)
                    )
                )
                .scalars()
                .all()
            }

            for item in seed_atoms:
                dom = domains.get(item.domain_slug)
                slot = slots.get(item.slot_key)
                if dom is None or slot is None:
                    raise InvalidDomainInputError("Invalid seed domain_slug or slot_key.")
                sess.add(
                    KnowledgeAtom(
                        user_id=user_id,
                        taxonomy_node_id=dom.id,
                        slot_id=slot.id,
                        primitive_type=item.primitive_type,
                        status=item.status,
                        title=item.title,
                        claim_summary=item.claim_summary,
                        anchor_cue=item.anchor_cue,
                        validation_lens=dom.validation_lens,
                        automaticity_score=item.automaticity_score,
                    )
                )

        return await self._fetch_dashboard_in_tx(user_id)
