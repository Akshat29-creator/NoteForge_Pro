"""SQLAlchemy 2.x async engines, pooling, statement timeouts, and RLS-scoped sessions."""

from __future__ import annotations

import os
import uuid
from contextlib import asynccontextmanager
from typing import AsyncIterator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine


def _engine_kwargs() -> dict:
    timeout_ms = int(os.getenv("DB_STATEMENT_TIMEOUT_MS", "30000"))
    return {
        "pool_size": int(os.getenv("DB_POOL_SIZE", "10")),
        "max_overflow": int(os.getenv("DB_MAX_OVERFLOW", "10")),
        "pool_pre_ping": True,
        "pool_recycle": 1800,
        "connect_args": {
            "command_timeout": max(5.0, timeout_ms / 1000.0),
            "server_settings": {"statement_timeout": str(timeout_ms)},
        },
    }


def create_app_engine(url: str | None = None) -> AsyncEngine:
    dsn = url or os.environ["DATABASE_URL"]
    return create_async_engine(dsn, **_engine_kwargs())


def create_migration_engine(url: str | None = None) -> AsyncEngine:
    dsn = url or os.environ["MIGRATION_DATABASE_URL"]
    return create_async_engine(dsn, pool_size=2, max_overflow=2, pool_pre_ping=True)


def create_admin_meta_engine(url: str | None = None) -> AsyncEngine:
    dsn = url or os.environ["ADMIN_META_DATABASE_URL"]
    return create_async_engine(dsn, pool_size=4, max_overflow=4, pool_pre_ping=True)


def make_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)


@asynccontextmanager
async def user_scoped_session(
    session_factory: async_sessionmaker[AsyncSession],
    user_id: uuid.UUID | str,
) -> AsyncIterator[AsyncSession]:
    """Open a DB transaction with PostgreSQL RLS tenant context strictly bound via SET LOCAL."""
    uid = str(uuid.UUID(str(user_id)))
    async with session_factory() as session:
        async with session.begin():
            # Parameterized set_config(..., is_local=true) prevents SQL injection and leaks across pool reuses!
            await session.execute(
                text("SELECT set_config('app.current_user_id', :uid, true)"),
                {"uid": uid},
            )
            yield session


@asynccontextmanager
async def unscoped_session(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    """Transaction without user RLS context (used ONLY for login/signup/health/admin bootstrap)."""
    async with session_factory() as session:
        async with session.begin():
            await session.execute(text("SELECT set_config('app.current_user_id', '', true)"))
            yield session
