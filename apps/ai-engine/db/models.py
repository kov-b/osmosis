"""SQLAlchemy 2.0 async ORM models for Osmosis (PostgreSQL 16 + pgvector + tsvector)."""

import uuid
from datetime import datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Computed,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import TSVECTOR, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

EMBEDDING_DIM = 768


class Base(DeclarativeBase):
    """Declarative base for all Osmosis relational + vector tables."""


class TaxonomyNode(Base):
    """Structural classification axis: Domain -> Sub-category -> Micro-topic."""

    __tablename__ = "taxonomy_nodes"
    __table_args__ = (
        CheckConstraint(
            "axis_level IN ('domain', 'subcategory', 'micro_topic')",
            name="ck_taxonomy_nodes_axis_level",
        ),
        CheckConstraint(
            "validation_lens IN ('empirical', 'technical', 'traditional')",
            name="ck_taxonomy_nodes_validation_lens",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    axis_level: Mapped[str] = mapped_column(String(24), nullable=False, default="domain")
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("taxonomy_nodes.id", ondelete="CASCADE"),
        nullable=True,
    )
    validation_lens: Mapped[str] = mapped_column(String(24), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class LifestyleSlot(Base):
    """Operational chronobiological slot with hard cognitive-load capacity budget."""

    __tablename__ = "lifestyle_slots"
    __table_args__ = (
        UniqueConstraint("user_id", "slot_key", name="uq_lifestyle_slots_user_slot_key"),
        CheckConstraint(
            "max_active_capacity >= 1 AND max_active_capacity <= 6",
            name="ck_lifestyle_slots_capacity",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    slot_key: Mapped[str] = mapped_column(String(48), nullable=False)
    label: Mapped[str] = mapped_column(String(80), nullable=False)
    zeitgeber_cue: Mapped[str] = mapped_column(String(160), nullable=False)
    default_window: Mapped[str] = mapped_column(String(32), nullable=False)
    max_active_capacity: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class RawCapture(Base):
    """User-submitted raw link, excerpt, or screenshot (root of cascading delete)."""

    __tablename__ = "raw_captures"
    __table_args__ = (
        CheckConstraint(
            "source_type IN ('instagram_reel', 'x_thread', 'youtube', 'pdf_book', 'manual_text')",
            name="ck_raw_captures_source_type",
        ),
        CheckConstraint(
            "status IN ("
            "'queued', 'extracting', 'needs_user_assist', "
            "'ready_for_triage', 'compiled', 'failed'"
            ")",
            name="ck_raw_captures_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    canonical_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    url_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    raw_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    extraction_tier: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class KnowledgeAtom(Base):
    """Atomized protocol primitive indexed for hybrid pgvector + tsvector retrieval."""

    __tablename__ = "knowledge_atoms"
    __table_args__ = (
        CheckConstraint(
            "primitive_type IN ('micro_habit', 'contextual_rule', 'experiment', 'mental_model')",
            name="ck_knowledge_atoms_primitive_type",
        ),
        CheckConstraint(
            "status IN ("
            "'pending_triage', 'active', 'incubator', "
            "'second_nature', 'archived', 'rejected'"
            ")",
            name="ck_knowledge_atoms_status",
        ),
        CheckConstraint(
            "validation_lens IN ('empirical', 'technical', 'traditional')",
            name="ck_knowledge_atoms_validation_lens",
        ),
        CheckConstraint(
            "automaticity_score >= 0.0 AND automaticity_score <= 1.0",
            name="ck_knowledge_atoms_automaticity_range",
        ),
        CheckConstraint(
            "evidence_count >= 1",
            name="ck_knowledge_atoms_evidence_count_pos",
        ),
        Index(
            "ix_knowledge_atoms_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
        Index(
            "ix_knowledge_atoms_search_tsv_gin",
            "search_tsv",
            postgresql_using="gin",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    capture_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("raw_captures.id", ondelete="CASCADE"),
        nullable=True,
    )
    taxonomy_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("taxonomy_nodes.id", ondelete="RESTRICT"),
        nullable=False,
    )
    slot_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("lifestyle_slots.id", ondelete="SET NULL"),
        nullable=True,
    )
    primitive_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending_triage")
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    claim_summary: Mapped[str] = mapped_column(Text, nullable=False)
    anchor_cue: Mapped[str | None] = mapped_column(String(240), nullable=True)
    validation_lens: Mapped[str] = mapped_column(String(24), nullable=False)
    safety_caveat: Mapped[str | None] = mapped_column(Text, nullable=True)
    hype_flagged: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    evidence_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    automaticity_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    embedding: Mapped[Any | None] = mapped_column(Vector(EMBEDDING_DIM), nullable=True)
    search_tsv: Mapped[Any] = mapped_column(
        TSVECTOR,
        Computed(
            "to_tsvector('english', coalesce(title, '') || ' ' || coalesce(claim_summary, ''))",
            persisted=True,
        ),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class ActionEvent(Base):
    """Audit and EMA automaticity trajectory log for active knowledge atoms."""

    __tablename__ = "action_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('completed', 'missed', 'graduated', 'promoted', 'archived')",
            name="ck_action_events_event_type",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    atom_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("knowledge_atoms.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    event_type: Mapped[str] = mapped_column(String(24), nullable=False)
    previous_automaticity: Mapped[float] = mapped_column(Float, nullable=False)
    new_automaticity: Mapped[float] = mapped_column(Float, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
