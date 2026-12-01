"""001: Initial polyglot schema, pgvector HNSW, tsvector GIN, and Row-Level Security.

Revision ID: 001_initial_foundation
Revises: None
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision: str = "001_initial_foundation"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

RLS_TABLES: tuple[str, ...] = (
    "lifestyle_slots",
    "raw_captures",
    "knowledge_atoms",
    "action_events",
)

RLS_EXPRESSION = "user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid"


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "taxonomy_nodes",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("slug", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("axis_level", sa.String(length=24), nullable=False),
        sa.Column(
            "parent_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("taxonomy_nodes.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("validation_lens", sa.String(length=24), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "axis_level IN ('domain', 'subcategory', 'micro_topic')",
            name="ck_taxonomy_nodes_axis_level",
        ),
        sa.CheckConstraint(
            "validation_lens IN ('empirical', 'technical', 'traditional')",
            name="ck_taxonomy_nodes_validation_lens",
        ),
    )
    op.create_index("ix_taxonomy_nodes_slug", "taxonomy_nodes", ["slug"], unique=True)

    op.create_table(
        "lifestyle_slots",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("slot_key", sa.String(length=48), nullable=False),
        sa.Column("label", sa.String(length=80), nullable=False),
        sa.Column("zeitgeber_cue", sa.String(length=160), nullable=False),
        sa.Column("default_window", sa.String(length=32), nullable=False),
        sa.Column("max_active_capacity", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("user_id", "slot_key", name="uq_lifestyle_slots_user_slot_key"),
        sa.CheckConstraint(
            "max_active_capacity >= 1 AND max_active_capacity <= 6",
            name="ck_lifestyle_slots_capacity",
        ),
    )
    op.create_index("ix_lifestyle_slots_user_id", "lifestyle_slots", ["user_id"])

    op.create_table(
        "raw_captures",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("canonical_url", sa.Text(), nullable=True),
        sa.Column("url_hash", sa.String(length=64), nullable=True),
        sa.Column("raw_text", sa.Text(), nullable=True),
        sa.Column("extraction_tier", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="queued"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "source_type IN ('instagram_reel', 'x_thread', 'youtube', 'pdf_book', 'manual_text')",
            name="ck_raw_captures_source_type",
        ),
        sa.CheckConstraint(
            "status IN ("
            "'queued', 'extracting', 'needs_user_assist', "
            "'ready_for_triage', 'compiled', 'failed'"
            ")",
            name="ck_raw_captures_status",
        ),
    )
    op.create_index("ix_raw_captures_user_id", "raw_captures", ["user_id"])
    op.create_index("ix_raw_captures_url_hash", "raw_captures", ["url_hash"])

    op.create_table(
        "knowledge_atoms",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "capture_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("raw_captures.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "taxonomy_node_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("taxonomy_nodes.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "slot_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("lifestyle_slots.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("primitive_type", sa.String(length=32), nullable=False),
        sa.Column(
            "status",
            sa.String(length=32),
            nullable=False,
            server_default="pending_triage",
        ),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("claim_summary", sa.Text(), nullable=False),
        sa.Column("anchor_cue", sa.String(length=240), nullable=True),
        sa.Column("validation_lens", sa.String(length=24), nullable=False),
        sa.Column("safety_caveat", sa.Text(), nullable=True),
        sa.Column("hype_flagged", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("evidence_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("automaticity_score", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("embedding", Vector(768), nullable=True),
        sa.Column(
            "search_tsv",
            postgresql.TSVECTOR(),
            sa.Computed(
                "to_tsvector('english', coalesce(title, '') || ' ' || coalesce(claim_summary, ''))",
                persisted=True,
            ),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "primitive_type IN ('micro_habit', 'contextual_rule', 'experiment', 'mental_model')",
            name="ck_knowledge_atoms_primitive_type",
        ),
        sa.CheckConstraint(
            "status IN ("
            "'pending_triage', 'active', 'incubator', "
            "'second_nature', 'archived', 'rejected'"
            ")",
            name="ck_knowledge_atoms_status",
        ),
        sa.CheckConstraint(
            "validation_lens IN ('empirical', 'technical', 'traditional')",
            name="ck_knowledge_atoms_validation_lens",
        ),
        sa.CheckConstraint(
            "automaticity_score >= 0.0 AND automaticity_score <= 1.0",
            name="ck_knowledge_atoms_automaticity_range",
        ),
        sa.CheckConstraint(
            "evidence_count >= 1",
            name="ck_knowledge_atoms_evidence_count_pos",
        ),
    )
    op.create_index("ix_knowledge_atoms_user_id", "knowledge_atoms", ["user_id"])
    op.create_index(
        "ix_knowledge_atoms_embedding_hnsw",
        "knowledge_atoms",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )
    op.create_index(
        "ix_knowledge_atoms_search_tsv_gin",
        "knowledge_atoms",
        ["search_tsv"],
        postgresql_using="gin",
    )

    op.create_table(
        "action_events",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "atom_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("knowledge_atoms.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("event_type", sa.String(length=24), nullable=False),
        sa.Column("previous_automaticity", sa.Float(), nullable=False),
        sa.Column("new_automaticity", sa.Float(), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "event_type IN ('completed', 'missed', 'graduated', 'promoted', 'archived')",
            name="ck_action_events_event_type",
        ),
    )
    op.create_index("ix_action_events_user_id", "action_events", ["user_id"])
    op.create_index("ix_action_events_atom_id", "action_events", ["atom_id"])

    for table_name in RLS_TABLES:
        op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation_{table_name} ON {table_name} "
            f"FOR ALL USING ({RLS_EXPRESSION}) WITH CHECK ({RLS_EXPRESSION})"
        )


def downgrade() -> None:
    for table_name in reversed(RLS_TABLES):
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{table_name} ON {table_name}")
        op.execute(f"ALTER TABLE {table_name} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table_name} DISABLE ROW LEVEL SECURITY")

    op.drop_table("action_events")
    op.drop_table("knowledge_atoms")
    op.drop_table("raw_captures")
    op.drop_table("lifestyle_slots")
    op.drop_table("taxonomy_nodes")
    op.execute("DROP EXTENSION IF EXISTS vector")
    op.execute("DROP EXTENSION IF EXISTS pgcrypto")
