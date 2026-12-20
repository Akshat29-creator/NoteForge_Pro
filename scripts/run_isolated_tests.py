"""Isolated test runner for NoteForge Pro.

Creates a fresh disposable PostgreSQL database (`noteforge_test`), a fresh private MinIO
bucket (`noteforge-test-files`), and isolated Redis DB indices (`14` cache, `15` queue),
starts an ephemeral uvicorn app pointed strictly at those test resources, runs pytest
(`tests/integration` + `tests/unit`), and ALWAYS drops/deletes/flushes them on exit.

Never reads or writes the live `noteforge` database, `noteforge-files` bucket, or Redis DB 0/1.
"""

from __future__ import annotations

import asyncio
import os
import secrets
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlparse, urlunparse

import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

ROOT = Path(__file__).resolve().parent.parent
TEST_DB_NAME = "noteforge_test"
TEST_MINIO_BUCKET = "noteforge-test-files"
TEST_REDIS_CACHE_DB = "14"
TEST_REDIS_QUEUE_DB = "15"
TEST_APP_PORT = 18080


def _swap_url_path(raw_url: str, new_path: str) -> str:
    p = urlparse(raw_url)
    return urlunparse(p._replace(path=f"/{new_path.lstrip('/')}"))


def _db_name_from_url(raw_url: str) -> str:
    return (urlparse(raw_url).path or "").lstrip("/").split("?")[0]


async def _create_test_db(admin_base_url: str, app_user: str, meta_user: str) -> None:
    eng = create_async_engine(admin_base_url, isolation_level="AUTOCOMMIT", pool_size=1, max_overflow=0)
    try:
        async with eng.connect() as conn:
            # Drop stale noteforge_test if left behind by an interrupted run
            await conn.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = :db AND pid <> pg_backend_pid()"
                ),
                {"db": TEST_DB_NAME},
            )
            await conn.execute(text(f'DROP DATABASE IF EXISTS "{TEST_DB_NAME}"'))
            await conn.execute(text(f'CREATE DATABASE "{TEST_DB_NAME}"'))
    finally:
        await eng.dispose()

    test_owner_url = _swap_url_path(admin_base_url, TEST_DB_NAME)
    t_eng = create_async_engine(test_owner_url, isolation_level="AUTOCOMMIT", pool_size=1, max_overflow=0)
    try:
        async with t_eng.connect() as conn:
            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS pgcrypto"))
            await conn.execute(text(f'GRANT CONNECT ON DATABASE "{TEST_DB_NAME}" TO "{app_user}", "{meta_user}"'))
    finally:
        await t_eng.dispose()


async def _drop_test_db(admin_base_url: str) -> None:
    eng = create_async_engine(admin_base_url, isolation_level="AUTOCOMMIT", pool_size=1, max_overflow=0)
    try:
        async with eng.connect() as conn:
            await conn.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = :db AND pid <> pg_backend_pid()"
                ),
                {"db": TEST_DB_NAME},
            )
            await conn.execute(text(f'DROP DATABASE IF EXISTS "{TEST_DB_NAME}"'))
    finally:
        await eng.dispose()


async def _flush_redis(urls: list[str]) -> None:
    import redis.asyncio as aioredis

    for u in urls:
        r = aioredis.from_url(u, socket_connect_timeout=5.0)
        try:
            await r.flushdb()
        finally:
            await r.aclose()


def _create_test_bucket(endpoint: str, access_key: str, secret_key: str, bucket: str) -> None:
    from minio import Minio

    parsed = urlparse(endpoint)
    client = Minio(
        parsed.netloc,
        access_key=access_key,
        secret_key=secret_key,
        secure=(parsed.scheme == "https"),
    )
    if client.bucket_exists(bucket):
        for obj in list(client.list_objects(bucket, recursive=True)):
            client.remove_object(bucket, obj.object_name)
    else:
        client.make_bucket(bucket)


def _drop_test_bucket(endpoint: str, access_key: str, secret_key: str, bucket: str) -> None:
    from minio import Minio

    parsed = urlparse(endpoint)
    client = Minio(
        parsed.netloc,
        access_key=access_key,
        secret_key=secret_key,
        secure=(parsed.scheme == "https"),
    )
    if not client.bucket_exists(bucket):
        return
    for obj in list(client.list_objects(bucket, recursive=True)):
        client.remove_object(bucket, obj.object_name)
    client.remove_bucket(bucket)


def _wait_ready(url: str, timeout_s: float = 30.0) -> None:
    deadline = time.monotonic() + timeout_s
    last_err = ""
    while time.monotonic() < deadline:
        try:
            r = httpx.get(f"{url}/readyz", timeout=2.0)
            if r.status_code == 200 and r.json().get("ready") is True:
                return
            last_err = f"{r.status_code} {r.text[:200]}"
        except Exception as exc:
            last_err = str(exc)
        time.sleep(0.4)
    raise RuntimeError(f"Test app did not become ready in {timeout_s}s: {last_err}")


def main() -> int:
    live_mig = os.environ["MIGRATION_DATABASE_URL"]
    live_app = os.environ["DATABASE_URL"]
    live_meta = os.environ["ADMIN_META_DATABASE_URL"]
    live_rc = os.environ["REDIS_CACHE_URL"]
    live_rq = os.environ["REDIS_QUEUE_URL"]
    minio_ep = os.environ["MINIO_ENDPOINT"]
    minio_user = os.environ["MINIO_ROOT_USER"]
    minio_pw = os.environ["MINIO_ROOT_PASSWORD"]

    live_db_name = _db_name_from_url(live_mig)
    app_user = os.getenv("POSTGRES_APP_USER", "noteforge_app")
    meta_user = os.getenv("POSTGRES_ADMIN_META_USER", "noteforge_admin_meta")

    test_env = os.environ.copy()
    test_env.update(
        {
            "PYTHONPATH": str(ROOT),
            "NOTEFORGE_DB_MODE": "postgres",
            "LIVE_POSTGRES_DB": live_db_name,
            "DATABASE_URL": _swap_url_path(live_app, TEST_DB_NAME),
            "MIGRATION_DATABASE_URL": _swap_url_path(live_mig, TEST_DB_NAME),
            "ADMIN_META_DATABASE_URL": _swap_url_path(live_meta, TEST_DB_NAME),
            "REDIS_CACHE_URL": _swap_url_path(live_rc, TEST_REDIS_CACHE_DB),
            "REDIS_QUEUE_URL": _swap_url_path(live_rq, TEST_REDIS_QUEUE_DB),
            "MINIO_BUCKET": TEST_MINIO_BUCKET,
            "ADMIN_BOOTSTRAP_USERNAME": "test_bootstrap_owner",
            "ADMIN_BOOTSTRAP_PASSWORD": f"TestBoot!{secrets.token_urlsafe(18)}",
            "NOTEFORGE_TEST_URL": f"http://127.0.0.1:{TEST_APP_PORT}",
            "ALLOWED_ORIGINS": f"http://127.0.0.1:{TEST_APP_PORT}",
        }
    )

    server_proc: subprocess.Popen[bytes] | None = None
    exit_code = 1
    try:
        print(f"[test-iso] Creating DB '{TEST_DB_NAME}', MinIO bucket '{TEST_MINIO_BUCKET}', Redis DB {TEST_REDIS_CACHE_DB}/{TEST_REDIS_QUEUE_DB}")
        asyncio.run(_create_test_db(live_mig, app_user, meta_user))
        _create_test_bucket(minio_ep, minio_user, minio_pw, TEST_MINIO_BUCKET)
        asyncio.run(_flush_redis([test_env["REDIS_CACHE_URL"], test_env["REDIS_QUEUE_URL"]]))

        print("[test-iso] Running Alembic migrations on noteforge_test...")
        subprocess.run(["alembic", "upgrade", "head"], cwd=str(ROOT), env=test_env, check=True)

        print(f"[test-iso] Starting ephemeral test app on 127.0.0.1:{TEST_APP_PORT}...")
        server_proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "backend.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(TEST_APP_PORT),
                "--log-level",
                "warning",
            ],
            cwd=str(ROOT),
            env=test_env,
        )
        _wait_ready(f"http://127.0.0.1:{TEST_APP_PORT}")

        print("[test-iso] Running integration tests first (fresh DB bootstrap check)...")
        rc_int = subprocess.run(
            [sys.executable, "-m", "pytest", "tests/integration", "-p", "no:cacheprovider", "-q", "--tb=short"],
            cwd=str(ROOT),
            env=test_env,
        ).returncode

        print("[test-iso] Running unit tests against isolated stack...")
        rc_unit = subprocess.run(
            [sys.executable, "-m", "pytest", "tests/unit", "-p", "no:cacheprovider", "-q", "--tb=short"],
            cwd=str(ROOT),
            env=test_env,
        ).returncode

        exit_code = 0 if (rc_int == 0 and rc_unit == 0) else 1
    finally:
        if server_proc is not None and server_proc.poll() is None:
            server_proc.terminate()
            try:
                server_proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                server_proc.kill()
        print("[test-iso] Tearing down isolated DB, bucket, and Redis DB 14/15...")
        try:
            asyncio.run(_drop_test_db(live_mig))
        except Exception as exc:
            print(f"[test-iso] Drop DB warning: {exc}", file=sys.stderr)
        try:
            _drop_test_bucket(minio_ep, minio_user, minio_pw, TEST_MINIO_BUCKET)
        except Exception as exc:
            print(f"[test-iso] Drop bucket warning: {exc}", file=sys.stderr)
        try:
            asyncio.run(_flush_redis([test_env["REDIS_CACHE_URL"], test_env["REDIS_QUEUE_URL"]]))
        except Exception as exc:
            print(f"[test-iso] Flush Redis warning: {exc}", file=sys.stderr)
        print("[test-iso] Teardown complete. Live DB/bucket/Redis DB 0-1 untouched.")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
