"""Alembic environment runner supporting DATABASE_URL override."""

import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from db.models import Base
from db.session import normalize_sync_database_url

config = context.config

if config.config_file_name is not None and config.get_main_option("configure_logger") != "false":
    fileConfig(config.config_file_name)

env_db_url = os.environ.get("DATABASE_URL")
if env_db_url and not config.get_main_option("osmosis_override_locked"):
    config.set_main_option("sqlalchemy.url", normalize_sync_database_url(env_db_url))

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations in offline SQL generation mode."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations against an active PostgreSQL connection."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
