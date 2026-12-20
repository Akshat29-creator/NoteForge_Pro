"""Fail-fast PostgreSQL + Redis + MinIO runtime manager (zero silent SQLite fallback)."""

from __future__ import annotations

import logging
import os
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

    from backend.storage.minio_store import MinioObjectStore

logger = logging.getLogger("noteforge.pg_runtime")


def is_postgres_mode() -> bool:
    """True when PostgreSQL is explicitly required (always true inside Docker)."""
    mode = (os.getenv("NOTEFORGE_DB_MODE") or "").strip().lower()
    if mode == "postgres":
        return True
    if mode == "sqlite":
        return False
    return bool((os.getenv("DATABASE_URL") or "").strip())


class PgRuntime:
    """Holds async PostgreSQL engines (non-owner app role + metadata-only admin role), Redis, and MinIO."""

    def __init__(self) -> None:
        self.app_engine: AsyncEngine | None = None
        self.session_factory: async_sessionmaker[AsyncSession] | None = None
        self.admin_meta_engine: AsyncEngine | None = None
        self.redis_queue: Any = None
        self.redis_cache: Any = None
        self.minio: MinioObjectStore | None = None
        self._ready = False

    async def startup(self) -> None:
        """Fail fast if required Postgres/Redis/MinIO env vars or connections fail.

        Also validates security invariants:
          - runtime DB role is NOT superuser and does NOT have BYPASSRLS
          - ADMIN_FERNET_KEY and ADMIN_CSRF_SECRET are supplied via env (never .admin_* files!)
        """
        missing = [
            k
            for k in (
                "DATABASE_URL",
                "REDIS_QUEUE_URL",
                "MINIO_ROOT_USER",
                "MINIO_ROOT_PASSWORD",
                "ADMIN_FERNET_KEY",
                "ADMIN_CSRF_SECRET",
            )
            if not (os.getenv(k) or "").strip()
        ]
        if missing:
            raise RuntimeError(f"PostgreSQL mode missing required env vars: {', '.join(missing)}")

        from sqlalchemy import text

        from backend.db.engine import (
            create_admin_meta_engine,
            create_app_engine,
            make_session_factory,
        )
        from backend.storage.minio_store import MinioObjectStore

        self.app_engine = create_app_engine(os.environ["DATABASE_URL"])
        self.session_factory = make_session_factory(self.app_engine)

        if os.getenv("ADMIN_META_DATABASE_URL"):
            self.admin_meta_engine = create_admin_meta_engine(os.environ["ADMIN_META_DATABASE_URL"])

        # Fail-fast Postgres connectivity + least-privilege role invariant check
        async with self.app_engine.connect() as conn:
            row = (
                await conn.execute(
                    text(
                        "SELECT current_user, rolsuper, rolbypassrls "
                        "FROM pg_roles WHERE rolname = current_user"
                    )
                )
            ).mappings().one()
            if row["rolsuper"] or row["rolbypassrls"]:
                raise RuntimeError(
                    f"SECURITY VIOLATION: app role '{row['current_user']}' has "
                    f"rolsuper={row['rolsuper']} rolbypassrls={row['rolbypassrls']}. Must be non-owner NOBYPASSRLS."
                )
            # Confirm migration 0002 is applied
            has_msg = (await conn.execute(text("SELECT to_regclass('public.messages') IS NOT NULL"))).scalar_one()
            if not has_msg:
                raise RuntimeError("Database schema incomplete (messages table missing). Run Alembic upgrade head first.")

        # Fail-fast Redis connectivity
        import redis.asyncio as aioredis

        self.redis_queue = aioredis.from_url(os.environ["REDIS_QUEUE_URL"], decode_responses=True, socket_connect_timeout=5.0)
        await self.redis_queue.ping()
        if os.getenv("REDIS_CACHE_URL"):
            self.redis_cache = aioredis.from_url(os.environ["REDIS_CACHE_URL"], decode_responses=True, socket_connect_timeout=5.0)
            await self.redis_cache.ping()

        # Fail-fast MinIO connectivity (bucket created by migrate job; verify access)
        self.minio = MinioObjectStore()
        if not self.minio.client.bucket_exists(self.minio.bucket):
            raise RuntimeError(f"MinIO bucket '{self.minio.bucket}' missing. Run migrate job first.")

        self._ready = True
        logger.info("PgRuntime online (role=%s, bucket=%s, env-only secrets enforced)", row["current_user"], self.minio.bucket)

    async def shutdown(self) -> None:
        self._ready = False
        if self.redis_queue is not None:
            await self.redis_queue.aclose()
            self.redis_queue = None
        if self.redis_cache is not None:
            await self.redis_cache.aclose()
            self.redis_cache = None
        if self.admin_meta_engine is not None:
            await self.admin_meta_engine.dispose()
            self.admin_meta_engine = None
        if self.app_engine is not None:
            await self.app_engine.dispose()
            self.app_engine = None
        self.session_factory = None
        self.minio = None

    def require_sf(self) -> async_sessionmaker[AsyncSession]:
        if self.session_factory is None:
            raise RuntimeError("PgRuntime not initialized")
        return self.session_factory

    def require_minio(self) -> MinioObjectStore:
        if self.minio is None:
            raise RuntimeError("MinIO store not initialized")
        return self.minio


pg_runtime = PgRuntime()
