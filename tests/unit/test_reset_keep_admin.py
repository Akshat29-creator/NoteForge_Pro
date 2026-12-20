"""Isolated tests for scripts/reset_all.py keep-admin default and empty-password guard."""

from __future__ import annotations

import os
import secrets
import uuid

import pytest
import redis.asyncio as aioredis
from sqlalchemy import text

from backend.db.engine import user_scoped_session
from backend.db.pg_repo import PgUserRepo
from backend.db.uuids import uuid7
from backend.storage.minio_store import MinioObjectStore
from scripts.reset_all import _do_reset, guard_include_admins
from tests.conftest import create_temp_user_row, run_async, temp_pg_engines


def test_include_admins_refused_when_bootstrap_password_empty() -> None:
    with pytest.raises(ValueError, match="ADMIN_BOOTSTRAP_PASSWORD is empty"):
        guard_include_admins(True, "")
    with pytest.raises(ValueError, match="ADMIN_BOOTSTRAP_PASSWORD is empty"):
        guard_include_admins(True, "   ")
    # Default keep-admins mode is allowed even when password is empty!
    guard_include_admins(False, "")


def test_keep_admin_reset_preserves_admin_and_audit_chain_on_isolated_db() -> None:
    async def _run() -> None:
        async with temp_pg_engines() as (owner_eng, _app_eng, app_sf):
            # Seed 1 admin + 1 user + project + doc + job + job_event + MinIO object + Redis queue key
            aid = uuid7()
            admin_uname = f"keepadm_{secrets.token_hex(4)}"
            async with owner_eng.begin() as conn:
                await conn.execute(
                    text(
                        """INSERT INTO admins (id, username, display_name, password_hash, role, status, must_change_password, totp_enrolled)
                           VALUES (:id, :u, 'Keep Owner', 'h', 'owner', 'active', false, true)"""
                    ),
                    {"id": aid, "u": admin_uname},
                )
            uid, _ = await create_temp_user_row(owner_eng)
            repo = PgUserRepo(app_sf, uid)
            proj = await repo.create_project(title="To Wipe")
            await repo.save_document(proj["id"], "# Wipe Me\nTemporary content.")
            jid = await repo.create_job(project_id=proj["id"], job_type="pipeline_run", model_used="mock")

            store = MinioObjectStore()
            put = store.put_user_object(user_id=uid, project_id=proj["id"], data=b"test-blob", content_type="text/plain")
            await repo.record_object(
                project_id=proj["id"],
                bucket=store.bucket,
                object_key=put["object_key"],
                filename="wipe.txt",
                content_type="text/plain",
                size_bytes=put["size_bytes"],
                sha256=put["sha256"],
                kind="upload",
            )

            rq_url = os.environ["REDIS_QUEUE_URL"]
            rc_url = os.environ["REDIS_CACHE_URL"]
            rq = aioredis.from_url(rq_url)
            try:
                await rq.set("nf_reset_test_q", "1")
            finally:
                await rq.aclose()

            # Execute keep-admins reset on noteforge_test ONLY (never live!)
            res = await _do_reset(
                include_admins=False,
                migration_url=os.environ["MIGRATION_DATABASE_URL"],
                redis_queue_url=rq_url,
                redis_cache_url=rc_url,
                minio_bucket=os.environ["MINIO_BUCKET"],
                actor_id="pytest:keep_admin_reset",
            )
            assert res["admins"] >= 1
            assert res["users"] == 0
            assert res["projects"] == 0
            assert res["documents"] == 0
            assert res["jobs"] == 0
            assert res["job_events"] == 0
            assert res["figures"] == 0
            assert res["objects"] == 0
            assert res["minio_objects"] == 0
            assert res["audit_chain_valid"] is True

            # Verify our admin row survived and system.reset entry exists in audit_log
            async with owner_eng.connect() as conn:
                kept = (await conn.execute(text("SELECT COUNT(*) FROM admins WHERE id = :id"), {"id": aid})).scalar_one()
                assert kept == 1
                rst_entry = (await conn.execute(text("SELECT COUNT(*) FROM audit_log WHERE action = 'system.reset'"))).scalar_one()
                assert rst_entry >= 1
                # Also clean up synthetic admin row so later bootstrap tests remain predictable
            async with owner_eng.begin() as conn:
                await conn.execute(text("DELETE FROM admins WHERE id = :id"), {"id": uuid.UUID(str(aid))})

            rq2 = aioredis.from_url(rq_url)
            try:
                assert await rq2.dbsize() == 0
            finally:
                await rq2.aclose()

    run_async(_run())
