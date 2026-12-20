"""Shared PostgreSQL + MinIO + HTTP fixtures for NoteForge Pro unit and integration tests.

Runs cleanly inside the Docker `migrate` container against the live PostgreSQL 17 (pgvector),
Redis, MinIO, and Caddy proxy (`http://proxy:8080`). Every synthetic user/admin/project created
by a fixture is strictly prefixed and wiped on teardown so existing accounts are never touched.
"""

from __future__ import annotations

import asyncio
import os
import secrets
import uuid
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Callable
from urllib.parse import urlparse

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from backend.db.engine import create_app_engine, make_session_factory
from backend.db.pg_repo import PgUserRepo
from backend.db.uuids import uuid7


def _validate_isolated_test_env() -> None:
    """HARD ABORT GUARD: refuse to run pytest if any target points at the live DB, bucket, or Redis DB 0/1."""
    live_db = (os.getenv("LIVE_POSTGRES_DB") or os.getenv("POSTGRES_DB") or "noteforge").strip().lower()
    for key in ("DATABASE_URL", "MIGRATION_DATABASE_URL", "ADMIN_META_DATABASE_URL"):
        raw = (os.getenv(key) or "").strip()
        if not raw:
            continue
        parsed = urlparse(raw)
        db_name = (parsed.path or "").lstrip("/").split("?")[0].strip().lower()
        if not db_name or db_name == live_db or not db_name.endswith("_test"):
            pytest.exit(
                f"ABORT: {key} points at non-test database '{db_name}' (live='{live_db}'). "
                "Tests MUST run against a '*_test' database (e.g. noteforge_test) via scripts/run_isolated_tests.py.",
                returncode=2,
            )

    bucket = (os.getenv("MINIO_BUCKET") or "").strip().lower()
    if bucket and (bucket == "noteforge-files" or "test" not in bucket):
        pytest.exit(
            f"ABORT: MINIO_BUCKET='{bucket}' is not an isolated test bucket (must contain 'test').",
            returncode=2,
        )

    for rkey in ("REDIS_CACHE_URL", "REDIS_QUEUE_URL"):
        raw = (os.getenv(rkey) or "").strip()
        if not raw:
            continue
        parsed = urlparse(raw)
        db_idx = (parsed.path or "").lstrip("/").split("?")[0].strip()
        if db_idx in {"", "0", "1"}:
            pytest.exit(
                f"ABORT: {rkey} points at live Redis DB '{db_idx or 0}' (must use isolated DB >= 2, e.g. 14/15).",
                returncode=2,
            )


def pytest_configure(config: pytest.Config) -> None:
    _validate_isolated_test_env()


def pg_app_url() -> str:
    url = os.getenv("DATABASE_URL", "").strip()
    if not url:
        pytest.skip("DATABASE_URL not set — run tests inside Docker with PostgreSQL.")
    return url


def pg_owner_url() -> str:
    url = os.getenv("MIGRATION_DATABASE_URL", "").strip()
    if not url:
        pytest.skip("MIGRATION_DATABASE_URL not set — run tests inside Docker with PostgreSQL.")
    return url


def pg_meta_url() -> str:
    url = os.getenv("ADMIN_META_DATABASE_URL", "").strip()
    if not url:
        pytest.skip("ADMIN_META_DATABASE_URL not set — run tests inside Docker with PostgreSQL.")
    return url


def get_test_base_url() -> str:
    return os.getenv("NOTEFORGE_TEST_URL", "http://proxy:8080").rstrip("/")


def run_async(coro: Any) -> Any:
    """Run an async coroutine cleanly inside synchronous pytest tests."""
    return asyncio.run(coro)


@asynccontextmanager
async def temp_pg_engines() -> AsyncIterator[tuple[AsyncEngine, AsyncEngine, async_sessionmaker[AsyncSession]]]:
    """Create disposable (owner_engine, app_engine, app_session_factory) bound to the current event loop."""
    owner_eng = create_async_engine(pg_owner_url(), pool_size=2, max_overflow=2)
    app_eng = create_app_engine(pg_app_url())
    app_sf = make_session_factory(app_eng)
    try:
        yield owner_eng, app_eng, app_sf
    finally:
        await app_eng.dispose()
        await owner_eng.dispose()


async def create_temp_user_row(owner_eng: AsyncEngine, username: str | None = None) -> tuple[str, str]:
    """Insert a synthetic user row via owner engine; returns (user_id_str, username)."""
    uid = uuid7()
    uname = username or f"pt_{secrets.token_hex(5)}"
    async with owner_eng.begin() as conn:
        await conn.execute(
            text(
                """INSERT INTO users (id, username, display_name, password_hash)
                   VALUES (:id, :u, :d, 'argon2id$testplaceholder')"""
            ),
            {"id": uid, "u": uname, "d": uname},
        )
    return str(uid), uname


async def delete_temp_user_row(owner_eng: AsyncEngine, user_id: str) -> None:
    """Cascade-delete a synthetic user row via owner engine (never touches real accounts)."""
    async with owner_eng.begin() as conn:
        await conn.execute(text("DELETE FROM users WHERE id = :id"), {"id": uuid.UUID(str(user_id))})


@asynccontextmanager
async def temp_pg_user_repo() -> AsyncIterator[tuple[str, str, PgUserRepo, AsyncEngine, async_sessionmaker[AsyncSession]]]:
    """Yield (user_id, username, PgUserRepo, owner_engine, app_sf) with automatic cascade cleanup."""
    async with temp_pg_engines() as (owner_eng, _app_eng, app_sf):
        uid, uname = await create_temp_user_row(owner_eng)
        repo = PgUserRepo(app_sf, uid)
        try:
            yield uid, uname, repo, owner_eng, app_sf
        finally:
            await delete_temp_user_row(owner_eng, uid)


@pytest.fixture()
def http_base_url() -> str:
    return get_test_base_url()


@pytest.fixture()
def pg_owner_cleanup() -> Callable[[list[str]], None]:
    """Register synthetic user IDs to be cascade-deleted on test teardown."""
    uids: list[str] = []

    def _register(items: list[str]) -> None:
        uids.extend(items)

    yield _register
    if uids:
        async def _wipe() -> None:
            owner_eng = create_async_engine(pg_owner_url(), pool_size=1, max_overflow=0)
            try:
                async with owner_eng.begin() as conn:
                    for uid in uids:
                        await conn.execute(text("DELETE FROM users WHERE id = :id"), {"id": uuid.UUID(str(uid))})
            finally:
                await owner_eng.dispose()

        asyncio.run(_wipe())


def signup_http_user(
    base_url: str,
    username: str,
    password: str,
    *,
    email: str | None = None,
) -> tuple[httpx.Client, dict[str, Any], dict[str, str]]:
    """Sign up a fresh user via live HTTP proxy; returns (client, response_json, csrf_headers)."""
    client = httpx.Client(base_url=base_url, timeout=30.0)
    payload: dict[str, Any] = {"username": username, "password": password, "display_name": username}
    if email is not None:
        payload["email"] = email
    r = client.post("/api/auth/signup", json=payload)
    assert r.status_code == 200, f"signup failed ({r.status_code}): {r.text}"
    data = r.json()
    return client, data, {"X-CSRF-Token": data["csrf_token"]}
