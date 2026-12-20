"""Phase 1 live integration test: PostgreSQL 17 + pgvector, FORCE RLS raw SQL isolation,
admin metadata boundary, append-only audit log, single env bootstrap, hybrid RRF,
MinIO private bucket/ownership/60s presign, Redis DB 0/1, and /healthz + /readyz.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

import httpx
import pytest
import redis.asyncio as aioredis
from fastapi import FastAPI
from sqlalchemy import text


def _mk_app() -> FastAPI:
    a = FastAPI()
    a.include_router(health_router)
    return a

from backend.api.health_routes import router as health_router
from backend.db.bootstrap import bootstrap_admin_from_env
from backend.db.engine import (
    create_admin_meta_engine,
    create_app_engine,
    create_migration_engine,
    make_session_factory,
    user_scoped_session,
)
from backend.db.retrieval import hybrid_search_chunks
from backend.db.uuids import uuid7
from backend.storage.minio_store import MinioObjectStore


@pytest.mark.asyncio
async def test_phase1_full_stack_rls_isolation_minio_redis_bootstrap() -> None:
    mig_eng = create_migration_engine()
    app_eng = create_app_engine()
    meta_eng = create_admin_meta_engine()
    app_sf = make_session_factory(app_eng)

    try:
        # 1. Verify noteforge_app & noteforge_admin_meta are NOT owners and have NOBYPASSRLS
        async with app_eng.connect() as conn:
            role_row = (
                await conn.execute(
                    text("SELECT rolname, rolsuper, rolcreatedb, rolcreaterole, rolbypassrls FROM pg_roles WHERE rolname = current_user")
                )
            ).mappings().one()
            assert role_row["rolname"] == "noteforge_app"
            assert role_row["rolsuper"] is False
            assert role_row["rolbypassrls"] is False

            owner_cnt = (
                await conn.execute(
                    text("SELECT COUNT(*) FROM pg_tables WHERE schemaname='public' AND tableowner=current_user")
                )
            ).scalar_one()
            assert owner_cnt == 0, f"App role must NOT own any table, owns {owner_cnt}"

        # 2. Env-based bootstrap creates EXACTLY ONE owner admin (idempotent!)
        b1 = await bootstrap_admin_from_env(mig_eng)
        b2 = await bootstrap_admin_from_env(mig_eng)
        async with mig_eng.connect() as conn:
            adm_rows = (await conn.execute(text("SELECT username, role, status, must_change_password, totp_enrolled FROM admins"))).mappings().all()
            assert len(adm_rows) == 1
            assert adm_rows[0]["username"] == os.environ["ADMIN_BOOTSTRAP_USERNAME"]
            assert adm_rows[0]["role"] == "owner"
            assert adm_rows[0]["must_change_password"] is True
            assert adm_rows[0]["totp_enrolled"] is False
            assert b2["created"] is False

            audit_rows = (
                await conn.execute(
                    text("SELECT id, actor_type, actor_id, action, success, details, prev_hash, entry_hash FROM audit_log ORDER BY id")
                )
            ).mappings().all()
            assert len(audit_rows) >= 1
            for ar in audit_rows:
                raw_det = json.dumps(ar["details"])
                assert os.environ["ADMIN_BOOTSTRAP_PASSWORD"] not in raw_det
                assert "password_hash" not in raw_det.lower()
            print("FIRST_BOOT_AUDIT_ENTRY:", json.dumps(dict(audit_rows[-1]), default=str))

        # 3. Create two fresh users + projects + documents + chunks (with 768-dim pgvector embedding)
        uid_a, uid_b = uuid7(), uuid7()
        pid_a, pid_b = uuid7(), uuid7()
        ua_name, ub_name = f"user_a_{str(uid_a)[:8]}", f"user_b_{str(uid_b)[:8]}"
        emb_a = [0.1] * 768
        emb_b = [0.9] * 768
        emb_a_s = "[" + ",".join(str(x) for x in emb_a) + "]"
        emb_b_s = "[" + ",".join(str(x) for x in emb_b) + "]"

        async with app_eng.begin() as conn:
            await conn.execute(
                text("INSERT INTO users (id, username, display_name, password_hash) VALUES (:ia,:ua,'User A','h_a'), (:ib,:ub,'User B','h_b')"),
                {"ia": uid_a, "ua": ua_name, "ib": uid_b, "ub": ub_name},
            )
        async with user_scoped_session(app_sf, uid_a) as sa:
            await sa.execute(text("INSERT INTO projects (id, user_id, title) VALUES (:p, :u, 'Secret Notes A')"), {"p": pid_a, "u": uid_a})
            await sa.execute(text("INSERT INTO documents (id, user_id, project_id, markdown, word_count) VALUES (:d, :u, :p, 'Latency measures single request speed secretA', 6)"), {"d": uuid7(), "u": uid_a, "p": pid_a})
            await sa.execute(
                text("INSERT INTO chunks (id, user_id, project_id, chunk_code, content, content_hash, embedding) VALUES (:c, :u, :p, 'c1', 'Latency measures single request speed secretA', 'hashA', CAST(:e AS vector))"),
                {"c": uuid7(), "u": uid_a, "p": pid_a, "e": emb_a_s},
            )
        async with user_scoped_session(app_sf, uid_b) as sb:
            await sb.execute(text("INSERT INTO projects (id, user_id, title) VALUES (:p, :u, 'Notes B')"), {"p": pid_b, "u": uid_b})
            await sb.execute(
                text("INSERT INTO chunks (id, user_id, project_id, chunk_code, content, content_hash, embedding) VALUES (:c, :u, :p, 'c1', 'Throughput counts requests per second noteB', 'hashB', CAST(:e AS vector))"),
                {"c": uuid7(), "u": uid_b, "p": pid_b, "e": emb_b_s},
            )

        # 4. RAW SQL RLS isolation proof through noteforge_app!
        async with app_eng.begin() as conn:
            # No tenant context -> 0 rows!
            c_empty = (await conn.execute(text("SELECT COUNT(*) FROM projects"))).scalar_one()
            assert c_empty == 0
            # Set tenant = User B -> CANNOT read or mutate User A rows even with explicit ID filter!
            await conn.execute(text("SELECT set_config('app.current_user_id', :uid, true)"), {"uid": str(uid_b)})
            b_projs = (await conn.execute(text("SELECT id, title FROM projects"))).mappings().all()
            assert [r["id"] for r in b_projs] == [pid_b]
            leak_proj = (await conn.execute(text("SELECT * FROM projects WHERE id = :pa"), {"pa": pid_a})).all()
            leak_doc = (await conn.execute(text("SELECT * FROM documents WHERE project_id = :pa"), {"pa": pid_a})).all()
            leak_chk = (await conn.execute(text("SELECT * FROM chunks WHERE project_id = :pa"), {"pa": pid_a})).all()
            assert leak_proj == [] and leak_doc == [] and leak_chk == []
            upd = await conn.execute(text("UPDATE projects SET title='hijacked' WHERE id = :pa"), {"pa": pid_a})
            assert upd.rowcount == 0

        # 5. Hybrid retrieval (FTS + pgvector + RRF) strictly scoped to User A!
        async with user_scoped_session(app_sf, uid_a) as sa:
            hits_a = await hybrid_search_chunks(sa, query_text="latency throughput", query_embedding=emb_a, top_k=5)
            assert len(hits_a) == 1 and "secretA" in hits_a[0]["content"]
        async with user_scoped_session(app_sf, uid_b) as sb:
            hits_b = await hybrid_search_chunks(sb, query_text="secretA", query_embedding=emb_a, top_k=5)
            assert all("secretA" not in h["content"] for h in hits_b)

        # 6. Restricted admin metadata role CANNOT read content tables, CAN read metadata views!
        for forbidden in ("projects", "documents", "chunks", "figures", "objects"):
            async with meta_eng.connect() as mconn:
                with pytest.raises(Exception):
                    await mconn.execute(text(f"SELECT 1 FROM {forbidden} LIMIT 1"))
        async with meta_eng.connect() as mconn:
            meta_cols = (
                await mconn.execute(
                    text("SELECT column_name FROM information_schema.columns WHERE table_name='admin_meta_projects'")
                )
            ).scalars().all()
            assert "title" not in meta_cols and "markdown" not in meta_cols
            m_cnt = (await mconn.execute(text("SELECT COUNT(*) FROM admin_meta_projects"))).scalar_one()
            assert m_cnt >= 2

        # 7. audit_log append-only enforcement (UPDATE & DELETE blocked!)
        async with mig_eng.begin() as conn:
            with pytest.raises(Exception, match="append-only"):
                await conn.execute(text("UPDATE audit_log SET action='tampered'"))
        async with mig_eng.begin() as conn:
            with pytest.raises(Exception, match="append-only"):
                await conn.execute(text("DELETE FROM audit_log"))

        # Cleanup synthetic test users (cascades projects/docs/chunks!)
        async with mig_eng.begin() as conn:
            await conn.execute(text("DELETE FROM users WHERE id IN (:a, :b)"), {"a": uid_a, "b": uid_b})

        # 8. MinIO private bucket + ownership + 60s presign
        store = MinioObjectStore()
        store.ensure_private_bucket()
        put_meta = store.put_user_object(user_id=uid_a, project_id=pid_a, data=b"%PDF-1.4 test payload", content_type="application/pdf")
        assert put_meta["object_key"].startswith(f"{uid_a}/{pid_a}/")
        assert store.get_user_object(user_id=uid_a, object_key=put_meta["object_key"]).startswith(b"%PDF-1.4")
        url = store.presign_get_url(user_id=uid_a, object_key=put_meta["object_key"], ttl_seconds=60)
        assert "X-Amz-Expires=60" in url
        with pytest.raises(PermissionError):
            store.get_user_object(user_id=uid_b, object_key=put_meta["object_key"])
        with pytest.raises(PermissionError):
            store.presign_get_url(user_id=uid_b, object_key=put_meta["object_key"])
        store.delete_user_object(user_id=uid_a, object_key=put_meta["object_key"])

        # 9. Redis DB 0 (cache) & DB 1 (queue)
        rc0 = aioredis.from_url(os.environ["REDIS_CACHE_URL"])
        rc1 = aioredis.from_url(os.environ["REDIS_QUEUE_URL"])
        try:
            assert await rc0.ping() is True
            assert await rc1.ping() is True
            await rc0.set("nf_phase1_smoke", "ok", ex=15)
            assert await rc0.get("nf_phase1_smoke") == b"ok"
            await rc0.delete("nf_phase1_smoke")
        finally:
            await rc0.aclose()
            await rc1.aclose()

        # 10. /healthz & /readyz HTTP checks (run async directly inside event loop)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=_mk_app()), base_url="http://test") as ac:
            hz = await ac.get("/healthz")
            rz = await ac.get("/readyz")
        assert hz.status_code == 200 and hz.json()["status"] == "ok"
        assert rz.status_code == 200 and rz.json()["ready"] is True
        print("HEALTHZ_OUTPUT:", hz.text)
        print("READYZ_OUTPUT:", rz.text)
    finally:
        await mig_eng.dispose()
        await app_eng.dispose()
        await meta_eng.dispose()
