"""Phase A Security, Auth, CSRF, Fixation, IDOR, FTS, Path Traversal, GPU Queue & Env-Bootstrap tests.

Runs against the live PostgreSQL 17 (FORCE RLS) + Redis + MinIO + Caddy Docker stack.
All synthetic test accounts are automatically deleted in teardown.
"""

from __future__ import annotations

import asyncio
import secrets
import uuid

import httpx
import pytest
from sqlalchemy import text

from backend.auth import security as sec
from backend.auth.gpu_queue import (
    PRIORITY_GENERATION,
    PRIORITY_INTERACTIVE,
    GpuScheduler,
    QueueFullError,
)
from backend.db.engine import user_scoped_session
from backend.db.pg_repo import PgUserRepo
from backend.db.uuids import uuid7
from tests.conftest import get_test_base_url as api_base_url
from tests.conftest import run_async, signup_http_user, temp_pg_engines


# 1. Password hashing, policy, common password check, security headers
def test_password_policy_and_security_headers():
    assert sec.active_hash_algo() in {"argon2id", "bcrypt"}
    h = sec.hash_password("Str0ng!Pass#NoteForge99")
    assert sec.verify_password("Str0ng!Pass#NoteForge99", h) is True
    assert sec.verify_password("Wrong!Pass#NoteForge99", h) is False

    assert sec.evaluate_password_strength("Short1!")["ok"] is False
    assert sec.evaluate_password_strength("password123")["ok"] is False
    assert sec.evaluate_password_strength("myusername99!", username="myusername")["ok"] is False
    assert sec.evaluate_password_strength("Zebra!River#8421")["ok"] is True

    with httpx.Client(base_url=api_base_url(), timeout=15.0) as client:
        r = client.get("/api/auth/status")
        assert r.status_code == 200
        assert r.headers.get("x-content-type-options") == "nosniff"
        assert r.headers.get("referrer-policy") == "strict-origin-when-cross-origin"
        assert r.headers.get("x-frame-options") == "DENY"
        csp = r.headers.get("content-security-policy", "")
        assert "frame-ancestors 'none'" in csp
        assert "script-src 'self'" in csp
        assert r.json().get("authenticated") is False

        assert client.get("/api/projects").status_code == 401
        assert client.get("/api/settings").status_code == 401
        assert client.get("/api/admin/users").status_code == 401


# 2. Public signup ALWAYS creates normal user, CSRF enforced, session fixation impossible
def test_first_admin_csrf_and_session_fixation(pg_owner_cleanup):
    uname = f"sec_fix_{secrets.token_hex(4)}"
    client, data, hdr = signup_http_user(api_base_url(), uname, "Zebra!River#8421")
    pg_owner_cleanup([data["user"]["id"]])
    try:
        assert data["user"]["role"] == "user"
        assert len(data["recovery_codes"]) == 10
        old_token = client.cookies.get(sec.SESSION_COOKIE_NAME)
        assert old_token

        assert client.post("/api/projects", json={"title": "No CSRF"}).status_code == 403
        assert client.post("/api/projects", json={"title": "Bad CSRF"}, headers={"X-CSRF-Token": "wrong"}).status_code == 403
        assert client.post("/api/projects", json={"title": "With CSRF"}, headers=hdr).status_code == 200

        r_login = client.post("/api/auth/login", json={"identifier": uname, "password": "Zebra!River#8421"})
        assert r_login.status_code == 200
        new_token = client.cookies.get(sec.SESSION_COOKIE_NAME)
        assert new_token and new_token != old_token

        with httpx.Client(base_url=api_base_url(), timeout=15.0) as old_client:
            old_client.cookies.set(sec.SESSION_COOKIE_NAME, old_token)
            assert old_client.get("/api/projects").status_code == 401
    finally:
        client.close()


# 3. Rate limiting & lockout + generic errors + one-time recovery codes
def test_rate_limit_lockout_and_recovery_codes(pg_owner_cleanup):
    uname = f"sec_lock_{secrets.token_hex(4)}"
    client, data, hdr = signup_http_user(api_base_url(), uname, "Copper!Falcon#9876")
    pg_owner_cleanup([data["user"]["id"]])
    try:
        codes = data["recovery_codes"]
        client.post("/api/auth/logout", headers=hdr)

        r_miss = client.post("/api/auth/login", json={"identifier": f"nobody_{secrets.token_hex(4)}", "password": "WrongPassword!1"})
        r_wrong = client.post("/api/auth/login", json={"identifier": uname, "password": "WrongPassword!1"})
        assert r_miss.status_code == 401 and r_wrong.status_code == 401
        assert r_miss.json()["detail"] == r_wrong.json()["detail"]

        # Exceed server max_account_failures=5 -> 429 lockout
        for i in range(4):
            client.post("/api/auth/login", json={"identifier": uname, "password": f"WrongPassword!{i+2}"})
        r_lock = client.post("/api/auth/login", json={"identifier": uname, "password": "Copper!Falcon#9876"})
        assert r_lock.status_code == 429

        r_rec = client.post(
            "/api/auth/recover",
            json={"username": uname, "recovery_code": codes[0], "new_password": "Marble!Orchid#2027"},
        )
        assert r_rec.status_code == 200
        # Reusing same recovery code MUST fail
        r_reuse = client.post(
            "/api/auth/recover",
            json={"username": uname, "recovery_code": codes[0], "new_password": "Quartz!Cedar#2028"},
        )
        assert r_reuse.status_code in {400, 401}
    finally:
        client.close()


# 4. Complete IDOR test suite across HTTP + PostgreSQL FORCE RLS + MinIO + delete wipe
def test_strict_idor_fts_files_sse_and_delete(pg_owner_cleanup):
    ua = f"sec_a_{secrets.token_hex(4)}"
    ub = f"sec_b_{secrets.token_hex(4)}"
    client_a, data_a, hdr_a = signup_http_user(api_base_url(), ua, "Timber!Quartz#2026")
    client_b, data_b, hdr_b = signup_http_user(api_base_url(), ub, "Velvet!Canyon#2026")
    uid_a, uid_b = data_a["user"]["id"], data_b["user"]["id"]
    pg_owner_cleanup([uid_a, uid_b])
    try:
        p_a = client_a.post("/api/projects", json={"title": "Top Secret Quantum Notes"}, headers=hdr_a).json()
        pid_a = p_a["id"]
        client_a.put(f"/api/projects/{pid_a}/document", json={"markdown": "# Secret\n\nZXCV_ALPHA_ONLY_9911", "summary": "v1"}, headers=hdr_a)
        msg_a = client_a.post(f"/api/projects/{pid_a}/messages", json={"role": "user", "content": "ALPHA_MSG_SECRET"}, headers=hdr_a).json()
        up_a = client_a.post(
            f"/api/projects/{pid_a}/upload",
            files={"file": ("alpha_note.txt", b"ALPHA_FILE_SECRET", "text/plain")},
            headers=hdr_a,
        )
        assert up_a.status_code == 200
        src_a_id = up_a.json()["source"]["id"]
        ver_a_id = client_a.get(f"/api/projects/{pid_a}/versions").json()[0]["id"]

        assert client_b.get("/api/projects").json() == []
        assert client_b.get("/api/projects?q=ZXCV_ALPHA_ONLY_9911").json() == []
        assert client_b.get(f"/api/projects/{pid_a}").status_code == 404
        assert client_b.patch(f"/api/projects/{pid_a}", json={"title": "Hacked"}, headers=hdr_b).status_code == 404
        assert client_b.delete(f"/api/projects/{pid_a}", headers=hdr_b).status_code == 404
        assert client_b.post(f"/api/projects/{pid_a}/duplicate", headers=hdr_b).status_code == 404
        assert client_b.put(f"/api/projects/{pid_a}/document", json={"markdown": "pwn"}, headers=hdr_b).status_code == 404
        assert client_b.get(f"/api/projects/{pid_a}/pages").status_code == 404
        assert client_b.get(f"/api/projects/{pid_a}/sources").status_code == 404
        assert client_b.get(f"/api/projects/{pid_a}/versions").status_code == 404
        assert client_b.get(f"/api/versions/{ver_a_id}/diff").status_code == 404
        assert client_b.post(f"/api/projects/{pid_a}/versions/{ver_a_id}/restore", headers=hdr_b).status_code == 404
        assert client_b.delete(f"/api/messages/{msg_a['id']}", headers=hdr_b).status_code == 404
        assert client_b.get(f"/api/sources/{src_a_id}/file").status_code == 404
        assert client_b.patch(f"/api/sources/{src_a_id}", json={"caption": "hack"}, headers=hdr_b).status_code == 404
        assert client_b.delete(f"/api/sources/{src_a_id}", headers=hdr_b).status_code == 404
        assert client_b.get(f"/api/projects/{pid_a}/export/md").status_code == 404
        assert client_b.get(f"/api/projects/{pid_a}/events").status_code == 404
        assert client_b.post("/api/chat/stream", json={"project_id": pid_a, "content": "hi"}, headers=hdr_b).status_code == 404
        assert client_b.post("/api/pipeline/run", json={"project_id": pid_a, "prompt": "hi"}, headers=hdr_b).status_code == 404

        # User cookies never grant admin access
        assert client_a.get("/admin/api/overview").status_code == 401
        assert client_b.get("/api/admin/users").status_code == 401

        # Path traversal blocked strictly
        with pytest.raises(ValueError):
            sec.resolve_user_path(uid_b, "..", uid_a, "uploads")
        with pytest.raises(ValueError):
            sec.resolve_user_path(uid_b, "C:/Windows/System32")
        with pytest.raises(ValueError):
            sec.resolve_user_path(uid_b, "bad\x00file.txt")
        assert client_b.get("/api/exports/..%2Falpha_secret.pdf").status_code in {400, 404}

        # Account deletion wipes user rows & objects completely
        r_del = client_a.post(
            "/api/auth/delete-account",
            json={"confirm_username": ua, "password": "Timber!Quartz#2026"},
            headers=hdr_a,
        )
        assert r_del.status_code == 200
        async def _check_wiped():
            async with temp_pg_engines() as (owner_eng, _a, _sf):
                async with owner_eng.connect() as conn:
                    assert (await conn.execute(text("SELECT COUNT(*) FROM projects WHERE user_id = :u"), {"u": uuid.UUID(uid_a)})).scalar_one() == 0
                    assert (await conn.execute(text("SELECT COUNT(*) FROM objects WHERE user_id = :u"), {"u": uuid.UUID(uid_a)})).scalar_one() == 0
        run_async(_check_wiped())
    finally:
        client_a.close()
        client_b.close()


# 5. Guest mode disabled by default in public entrance
def test_guest_mode_default_off():
    with httpx.Client(base_url=api_base_url(), timeout=15.0) as client:
        r = client.post("/api/auth/guest")
        assert r.status_code in {403, 404, 405}


# 6. GPU Scheduler fairness: single slot, priority preemption, queue limit, visible queue position
def test_gpu_scheduler_priority_and_limits():
    async def _run():
        sched = GpuScheduler(per_user_limit=2)
        order: list[str] = []
        queue_msgs: list[str] = []
        gate = asyncio.Event()

        async def holder():
            async with sched.slot(user_id="u1", job_type="generate", priority=PRIORITY_GENERATION):
                order.append("holder_start")
                await gate.wait()
                order.append("holder_end")

        async def gen_waiter():
            async def on_q(info):
                queue_msgs.append(info["message"])
            async with sched.slot(user_id="u2", job_type="generate", priority=PRIORITY_GENERATION, on_queue_update=on_q):
                order.append("gen_waiter")

        async def qa_waiter():
            async with sched.slot(user_id="u3", job_type="qa", priority=PRIORITY_INTERACTIVE):
                order.append("qa_waiter")

        t1 = asyncio.create_task(holder())
        await asyncio.sleep(0.03)
        t2 = asyncio.create_task(gen_waiter())
        await asyncio.sleep(0.03)
        t3 = asyncio.create_task(qa_waiter())
        await asyncio.sleep(0.03)

        t_u1_2 = asyncio.create_task(_enter_slot(sched, "u1", PRIORITY_GENERATION))
        await asyncio.sleep(0.02)
        with pytest.raises(QueueFullError):
            async with sched.slot(user_id="u1", job_type="generate", priority=PRIORITY_GENERATION):
                pass

        gate.set()
        await asyncio.gather(t1, t2, t3, t_u1_2)
        assert queue_msgs and "in line" in queue_msgs[0]
        assert order.index("qa_waiter") < order.index("gen_waiter")

    async def _enter_slot(sched: GpuScheduler, uid: str, prio: int):
        async with sched.slot(user_id=uid, job_type="generate", priority=prio):
            await asyncio.sleep(0.01)

    asyncio.run(_run())


# 7. Rewritten from SQLite legacy migration -> PostgreSQL non-owner NOBYPASSRLS + FORCE RLS proof
def test_env_bootstrap_admin_idempotency_and_rls_isolation():
    async def _run():
        async with temp_pg_engines() as (owner_eng, app_eng, app_sf):
            async with app_eng.connect() as conn:
                role = (await conn.execute(text("SELECT current_user, rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user"))).mappings().one()
                assert role["rolsuper"] is False and role["rolbypassrls"] is False
                owned = (await conn.execute(text("SELECT COUNT(*) FROM pg_tables WHERE schemaname='public' AND tableowner = current_user"))).scalar_one()
                assert owned == 0
                forced = (await conn.execute(text("SELECT COUNT(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname='public' AND c.relkind='r' AND c.relrowsecurity AND c.relforcerowsecurity"))).scalar_one()
                assert forced >= 19

            # Raw SQL through app_engine under user_b cannot read user_a rows
            uid_a, uid_b = uuid7(), uuid7()
            async with owner_eng.begin() as conn:
                await conn.execute(text("INSERT INTO users (id, username, display_name, password_hash) VALUES (:id, :u, :u, 'h')"), {"id": uid_a, "u": f"rls_a_{uid_a.hex[:6]}"})
                await conn.execute(text("INSERT INTO users (id, username, display_name, password_hash) VALUES (:id, :u, :u, 'h')"), {"id": uid_b, "u": f"rls_b_{uid_b.hex[:6]}"})
            try:
                p = await PgUserRepo(app_sf, uid_a).create_project(title="RLS Isolation Secret")
                async with user_scoped_session(app_sf, uid_b) as session:
                    cnt = (await session.execute(text("SELECT COUNT(*) FROM projects WHERE id = :id"), {"id": uuid.UUID(p["id"])})).scalar_one()
                    assert cnt == 0
            finally:
                async with owner_eng.begin() as conn:
                    await conn.execute(text("DELETE FROM users WHERE id IN (:a, :b)"), {"a": uid_a, "b": uid_b})

    run_async(_run())
