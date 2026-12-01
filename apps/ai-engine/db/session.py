"""Async SQLAlchemy engine, session factory, and Row-Level Security (RLS) helpers."""

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)


def normalize_async_database_url(raw_url: str) -> str:
    """Normalize PostgreSQL URLs to an async driver dialect (psycopg or asyncpg)."""
    if raw_url.startswith("postgresql://"):
        return raw_url.replace("postgresql://", "postgresql+psycopg://", 1)
    if raw_url.startswith("postgres://"):
        return raw_url.replace("postgres://", "postgresql+psycopg://", 1)
    return raw_url


def normalize_sync_database_url(raw_url: str) -> str:
    """Normalize PostgreSQL URLs to psycopg v3 sync dialect for Alembic migrations."""
    for prefix in (
        "postgresql+asyncpg://",
        "postgresql+psycopg://",
        "postgresql://",
        "postgres://",
    ):
        if raw_url.startswith(prefix):
            return raw_url.replace(prefix, "postgresql+psycopg://", 1)
    return raw_url


def build_async_engine(database_url: str) -> AsyncEngine:
    """Construct an async SQLAlchemy engine configured for serverless connection hygiene."""
    return create_async_engine(
        normalize_async_database_url(database_url),
        pool_pre_ping=True,
    )


def build_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Return an async sessionmaker with expire_on_commit disabled."""
    return async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


@asynccontextmanager
async def rls_user_session(
    session_factory: async_sessionmaker[AsyncSession],
    user_id: uuid.UUID,
) -> AsyncIterator[AsyncSession]:
    """Open a transactional session scoped strictly to `user_id` via PostgreSQL RLS."""
    async with session_factory() as session, session.begin():
        await session.execute(
            text("SELECT set_config('app.current_user_id', :uid, true)"),
            {"uid": str(user_id)},
        )
        yield session
