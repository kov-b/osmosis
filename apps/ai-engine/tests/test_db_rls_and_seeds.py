"""Integration & offline DDL verifiers for Alembic 001, pgvector/tsvector, RLS, and seeds."""

import getpass
import io
import os
import shutil
import subprocess
import uuid
from collections.abc import Iterator
from contextlib import redirect_stdout
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select, text
from sqlalchemy.exc import ProgrammingError

from api.config import Settings
from db.lifestyle_repo import (
    CrossTenantAccessError,
    EntityNotFoundError,
    PostgresLifestyleRepository,
)
from db.models import ActionEvent, KnowledgeAtom, LifestyleSlot, RawCapture, TaxonomyNode
from db.seeds import SEEDED_CIRCADIAN_SLOTS, SEEDED_DOMAINS, seed_all
from db.session import build_async_engine, build_session_factory, rls_user_session
from graph.compiler import LangGraphLifestyleCompiler
from lifestyle.schemas import ManualCaptureRequest


def _find_pg_bin(binary_name: str) -> str | None:
    candidates = [
        f"/opt/homebrew/opt/postgresql@16/bin/{binary_name}",
        f"/usr/lib/postgresql/16/bin/{binary_name}",
        shutil.which(binary_name),
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return candidate
    return None


def _build_alembic_config(admin_url: str) -> Config:
    ai_engine_root = Path(__file__).resolve().parents[1]
    cfg = Config(str(ai_engine_root / "alembic.ini"))
    cfg.set_main_option("script_location", str(ai_engine_root / "db" / "migrations"))
    cfg.set_main_option("sqlalchemy.url", admin_url)
    cfg.set_main_option("osmosis_override_locked", "true")
    cfg.set_main_option("configure_logger", "false")
    return cfg


def test_seed_constants_and_alembic_offline_ddl_invariants() -> None:
    """Verify canonical 11 domains, 8 slots, and offline Alembic DDL without daemon IPC."""
    assert len(SEEDED_DOMAINS) == 11
    assert len({d.slug for d in SEEDED_DOMAINS}) == 11
    assert len(SEEDED_CIRCADIAN_SLOTS) == 8
    assert len({s.slot_key for s in SEEDED_CIRCADIAN_SLOTS}) == 8

    cfg = _build_alembic_config("postgresql+psycopg://postgres:postgres@127.0.0.1:5432/osmosis")
    sql_buffer = io.StringIO()
    with redirect_stdout(sql_buffer):
        command.upgrade(cfg, "head", sql=True)
    ddl = sql_buffer.getvalue()

    assert "CREATE EXTENSION IF NOT EXISTS vector" in ddl
    assert "CREATE EXTENSION IF NOT EXISTS pgcrypto" in ddl
    assert "USING hnsw (embedding vector_cosine_ops)" in ddl
    assert "USING gin (search_tsv)" in ddl

    for rls_table in ("lifestyle_slots", "raw_captures", "knowledge_atoms", "action_events"):
        assert f"ALTER TABLE {rls_table} ENABLE ROW LEVEL SECURITY" in ddl
        assert f"ALTER TABLE {rls_table} FORCE ROW LEVEL SECURITY" in ddl
        assert f"CREATE POLICY tenant_isolation_{rls_table} ON {rls_table}" in ddl


@pytest.fixture(scope="module")
def postgres_urls(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[str, str]]:
    """Yield `(admin_url, app_rls_url)` backed by CI Postgres or ephemeral Unix-socket PG16."""
    ci_admin_url = os.environ.get("TEST_DATABASE_URL")
    if ci_admin_url:
        engine_sync_url = ci_admin_url.replace("postgresql://", "postgresql+psycopg://", 1)
        import psycopg

        raw_conn_url = ci_admin_url.replace("postgresql+psycopg://", "postgresql://", 1)
        with psycopg.connect(raw_conn_url, autocommit=True) as conn:
            conn.execute(
                "DO $$ BEGIN "
                "IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'osmosis_app_rls') THEN "
                "CREATE ROLE osmosis_app_rls LOGIN PASSWORD 'rls_test_pw' "
                "NOSUPERUSER NOBYPASSRLS; "
                "END IF; END $$;"
            )
            conn.execute("GRANT CONNECT ON DATABASE current_database() TO osmosis_app_rls")
        rls_url = engine_sync_url.replace(
            "://postgres:postgres@",
            "://osmosis_app_rls:rls_test_pw@",
            1,
        )
        yield engine_sync_url, rls_url
        return

    initdb_bin = _find_pg_bin("initdb")
    pg_ctl_bin = _find_pg_bin("pg_ctl")
    createdb_bin = _find_pg_bin("createdb")
    psql_bin = _find_pg_bin("psql")
    if not (initdb_bin and pg_ctl_bin and createdb_bin and psql_bin):
        pytest.skip("PostgreSQL 16 binaries not found and TEST_DATABASE_URL is unset.")

    pg_root = tmp_path_factory.mktemp("pg16")
    data_dir = pg_root / "data"
    sock_dir = Path(f"/tmp/osm_pg_{uuid.uuid4().hex[:8]}")
    sock_dir.mkdir(parents=True, exist_ok=True)
    log_file = pg_root / "postgres.log"
    os_user = getpass.getuser()

    init_proc = subprocess.run(
        [
            initdb_bin,
            "-D",
            str(data_dir),
            "-A",
            "trust",
            "-U",
            os_user,
            "--no-locale",
            "-E",
            "UTF8",
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    if init_proc.returncode != 0:
        shutil.rmtree(sock_dir, ignore_errors=True)
        if "shared memory" in init_proc.stderr or "Operation not permitted" in init_proc.stderr:
            pytest.skip(
                "OS sandbox restricts PostgreSQL SysV shared memory; "
                "run with host IPC permission or TEST_DATABASE_URL."
            )
        raise RuntimeError(f"initdb failed: {init_proc.stderr}")

    with (data_dir / "postgresql.conf").open("a", encoding="utf-8") as conf:
        conf.write("\nlisten_addresses = ''\n")
        conf.write(f"unix_socket_directories = '{sock_dir}'\n")
        conf.write("shared_buffers = 32MB\n")

    subprocess.run(
        [pg_ctl_bin, "-D", str(data_dir), "-l", str(log_file), "-w", "start"],
        check=True,
        capture_output=True,
    )
    try:
        subprocess.run(
            [createdb_bin, "-h", str(sock_dir), "-U", os_user, "osmosis_test"],
            check=True,
            capture_output=True,
        )
        subprocess.run(
            [
                psql_bin,
                "-h",
                str(sock_dir),
                "-U",
                os_user,
                "-d",
                "osmosis_test",
                "-c",
                "CREATE ROLE osmosis_app_rls LOGIN NOSUPERUSER NOBYPASSRLS;",
            ],
            check=True,
            capture_output=True,
        )
        admin_url = f"postgresql+psycopg://{os_user}@/osmosis_test?host={sock_dir}"
        rls_url = f"postgresql+psycopg://osmosis_app_rls@/osmosis_test?host={sock_dir}"
        yield admin_url, rls_url
    finally:
        subprocess.run(
            [pg_ctl_bin, "-D", str(data_dir), "-m", "immediate", "stop"],
            check=False,
            capture_output=True,
        )
        shutil.rmtree(sock_dir, ignore_errors=True)


async def test_alembic_migration_idempotent_seeds_and_rls_isolation(
    postgres_urls: tuple[str, str],
) -> None:
    admin_url, rls_url = postgres_urls
    alembic_cfg = _build_alembic_config(admin_url)

    # 1. Run Alembic migration 001 to head
    command.upgrade(alembic_cfg, "head")

    admin_engine = build_async_engine(admin_url)
    try:
        async with admin_engine.begin() as conn:
            await conn.execute(text("GRANT USAGE ON SCHEMA public TO osmosis_app_rls"))
            await conn.execute(
                text(
                    "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public "
                    "TO osmosis_app_rls"
                )
            )

        # 2. Prove idempotency of seeding 11 domains + 8 circadian slots across two runs
        first_domains, first_slots = await seed_all(admin_url)
        second_domains, second_slots = await seed_all(admin_url)
        assert first_domains == 11
        assert first_slots == 8
        assert second_domains == 11
        assert second_slots == 8

        # 3. Verify Row-Level Security (RLS) under non-superuser `osmosis_app_rls`
        app_engine = build_async_engine(rls_url)
        app_sessions = build_session_factory(app_engine)
        user_a = uuid.uuid4()
        user_b = uuid.uuid4()

        try:
            async with app_sessions() as unauth_sess:
                tax_row = (
                    await unauth_sess.execute(
                        select(TaxonomyNode).where(TaxonomyNode.slug == "sleep-circadian")
                    )
                ).scalar_one()

            embedding_vec = [0.02] * 768
            async with rls_user_session(app_sessions, user_id=user_a) as sess_a:
                slot_a = LifestyleSlot(
                    user_id=user_a,
                    slot_key="upon_waking",
                    label="Upon Waking",
                    zeitgeber_cue="Feet hit floor",
                    default_window="06:30-07:30",
                    max_active_capacity=3,
                    sort_order=1,
                )
                capture_a = RawCapture(
                    user_id=user_a,
                    source_type="instagram_reel",
                    canonical_url="https://instagram.com/reel/abc123",
                    url_hash="a" * 64,
                    raw_text="Get 10 minutes of outdoor sunlight within 30 minutes of waking.",
                    status="compiled",
                )
                sess_a.add_all([slot_a, capture_a])
                await sess_a.flush()

                atom_a = KnowledgeAtom(
                    user_id=user_a,
                    capture_id=capture_a.id,
                    taxonomy_node_id=tax_row.id,
                    slot_id=slot_a.id,
                    primitive_type="micro_habit",
                    status="active",
                    title="Morning Outdoor Sunlight",
                    claim_summary="View outdoor morning sunlight for 10 minutes upon waking.",
                    anchor_cue="After drinking morning water",
                    validation_lens="empirical",
                    embedding=embedding_vec,
                )
                sess_a.add(atom_a)
                await sess_a.flush()

                event_a = ActionEvent(
                    user_id=user_a,
                    atom_id=atom_a.id,
                    event_type="completed",
                    previous_automaticity=0.0,
                    new_automaticity=0.045,
                )
                sess_a.add(event_a)
                capture_a_id = capture_a.id

            # User B MUST see zero rows across every user-scoped table
            async with rls_user_session(app_sessions, user_id=user_b) as sess_b:
                assert (await sess_b.execute(select(RawCapture))).scalars().all() == []
                assert (await sess_b.execute(select(LifestyleSlot))).scalars().all() == []
                assert (await sess_b.execute(select(KnowledgeAtom))).scalars().all() == []
                assert (await sess_b.execute(select(ActionEvent))).scalars().all() == []

            # User B attempting to spoof User A's user_id MUST fail RLS WITH CHECK
            with pytest.raises(ProgrammingError):
                async with rls_user_session(app_sessions, user_id=user_b) as sess_spoof:
                    sess_spoof.add(
                        RawCapture(
                            user_id=user_a,
                            source_type="manual_text",
                            raw_text="Cross-tenant write attempt",
                            status="queued",
                        )
                    )
                    await sess_spoof.flush()

            # Unauthenticated session (no app.current_user_id) MUST see zero user rows
            async with app_sessions() as unauth_check:
                assert (await unauth_check.execute(select(KnowledgeAtom))).scalars().all() == []

            # User A hybrid query (pgvector <=> cosine + tsvector @@ FTS) succeeds
            async with rls_user_session(app_sessions, user_id=user_a) as sess_a_read:
                hybrid_rows = (
                    (
                        await sess_a_read.execute(
                            select(KnowledgeAtom)
                            .where(
                                KnowledgeAtom.search_tsv.op("@@")(
                                    text("plainto_tsquery('english', 'sunlight')")
                                )
                            )
                            .order_by(KnowledgeAtom.embedding.cosine_distance(embedding_vec))
                        )
                    )
                    .scalars()
                    .all()
                )
                assert len(hybrid_rows) == 1
                assert hybrid_rows[0].title == "Morning Outdoor Sunlight"

                # Cascading delete from raw_captures removes child atoms & action_events
                parent_capture = await sess_a_read.get(RawCapture, capture_a_id)
                assert parent_capture is not None
                await sess_a_read.delete(parent_capture)

            async with rls_user_session(app_sessions, user_id=user_a) as sess_a_after:
                assert (await sess_a_after.execute(select(KnowledgeAtom))).scalars().all() == []
                assert (await sess_a_after.execute(select(ActionEvent))).scalars().all() == []
        finally:
            await app_engine.dispose()
    finally:
        await admin_engine.dispose()

    # 4. Verify clean Alembic downgrade and re-upgrade path
    command.downgrade(alembic_cfg, "base")
    command.upgrade(alembic_cfg, "head")

    # 5. Verify PostgresLifestyleRepository end-to-end under non-superuser RLS
    admin_engine_post = build_async_engine(admin_url)
    try:
        async with admin_engine_post.begin() as conn:
            await conn.execute(text("GRANT USAGE ON SCHEMA public TO osmosis_app_rls"))
            await conn.execute(
                text(
                    "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public "
                    "TO osmosis_app_rls"
                )
            )
        await seed_all(admin_url)
    finally:
        await admin_engine_post.dispose()

    pg_repo = PostgresLifestyleRepository(rls_url)
    try:
        tenant_1 = uuid.uuid4()
        tenant_2 = uuid.uuid4()
        created = await pg_repo.create_manual_capture(
            tenant_1,
            ManualCaptureRequest(
                title="PG16 RLS Verified Habit",
                claim_summary="Verified through PostgresLifestyleRepository under RLS.",
                domain_slug="sleep-circadian",
                slot_key="upon_waking",
                primitive_type="micro_habit",
            ),
        )
        assert created.atom.status == "active"
        checkin = await pg_repo.check_in_atom(tenant_1, created.atom.id, completed=True)
        assert checkin.new_automaticity == 0.045

        dash_t2 = await pg_repo.get_dashboard(tenant_2)
        assert dash_t2.stats.total_active_habits == 0

        # 6. Verify LangGraph 6-Node DAG backed by real PostgreSQL AsyncPostgresSaver
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

        pg_conn_uri = admin_url.replace("postgresql+psycopg://", "postgresql://", 1)
        async with AsyncPostgresSaver.from_conn_string(pg_conn_uri) as pg_saver:
            await pg_saver.setup()
            pg_compiler = LangGraphLifestyleCompiler(
                settings=Settings(MOCK_AI=True),
                lifestyle_repo=pg_repo,
                checkpointer=pg_saver,
            )
            tid = f"pg_thread_{uuid.uuid4().hex[:10]}"
            paused = await pg_compiler.compile_until_interrupt(
                thread_id=tid,
                user_id=tenant_1,
                source_url="https://instagram.com/reel/pgcheck",
                source_type="instagram_reel",
                untrusted_raw_text="Step outdoors for 10m morning sunlight upon waking.",
            )
            assert len(paused["slotted_proposals"]) == 1
            assert await pg_compiler.get_checkpoint_next_nodes(tid) == ("node_6_hitl_interrupt",)
            resumed = await pg_compiler.resume_from_interrupt(
                thread_id=tid,
                decision_payload={"action": "approve"},
            )
            assert resumed["triage_resolution"] == {"action": "approve"}
            assert await pg_compiler.get_checkpoint_next_nodes(tid) == ()

        # 7. Verify Phase 4 Defense-in-Depth Tenant Guard, Export & Zero-Residual Cascade on PG16
        t2_created = await pg_repo.create_manual_capture(
            tenant_2,
            ManualCaptureRequest(
                title="Tenant 2 Isolated Protocol",
                claim_summary="Must survive tenant_1 cascading delete untouched.",
                domain_slug="sleep-circadian",
                slot_key="upon_waking",
                primitive_type="micro_habit",
            ),
        )
        # Under NOBYPASSRLS role (`osmosis_app_rls`), kernel RLS hides tenant_1's row completely
        with pytest.raises(EntityNotFoundError):
            await pg_repo.check_in_atom(tenant_2, created.atom.id, completed=True)

        # Even if connected as SUPERUSER (bypassing RLS), app-layer raises CrossTenantAccessError
        admin_repo = PostgresLifestyleRepository(admin_url)
        try:
            with pytest.raises(CrossTenantAccessError):
                await admin_repo.check_in_atom(tenant_2, created.atom.id, completed=True)
        finally:
            await admin_repo.close()

        exported_t1 = await pg_repo.export_user_bundle(tenant_1)
        assert len(exported_t1["atoms"]) == 1
        assert len(exported_t1["action_events"]) == 1

        deleted_counts = await pg_repo.purge_all_user_data(tenant_1)
        assert deleted_counts["atoms"] == 1
        assert deleted_counts["captures"] == 1
        assert deleted_counts["action_events"] == 1
        assert deleted_counts["slots"] == 8
        assert await pg_repo.count_user_records(tenant_1) == 0

        # Tenant 2 remains completely intact
        assert (await pg_repo.get_dashboard(tenant_2)).stats.total_active_habits == 1
        assert t2_created.atom.id is not None
    finally:
        await pg_repo.close()
