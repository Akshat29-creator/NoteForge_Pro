"""Admin isolation, auth separation, RBAC, privacy boundary, audit-chain immutability, and GPU scheduler tests (PostgreSQL).

Runs against the live Docker PostgreSQL stack without touching the real `akshat_owner` account.
Creates ephemeral synthetic admins/users and removes them in teardown.
"""

from __future__ import annotations

import asyncio
import secrets
import uuid

import httpx
import pyotp
from sqlalchemy import text

from backend.admin.security import (
    ADMIN_COOKIE_NAME,
    ADMIN_COOKIE_PATH,
    encrypt_secret,
)
from backend.auth.gpu_queue import (
    PRIORITY_EDIT,
    PRIORITY_GENERATE,
    PRIORITY_IMAGE,
    PRIORITY_QA,
    GpuScheduler,
)
from backend.auth.security import hash_password
from backend.db.uuids import uuid7
from tests.conftest import get_test_base_url as api_base_url
from tests.conftest import run_async, signup_http_user, temp_pg_engines


def _create_temp_admin(role: str = "owner") -> tuple[str, str, str, str]:
    """Create a temporary enrolled admin in Postgres; returns (admin_id, username, password, totp_secret)."""
    aid = uuid7()
    uname = f"adm_tmp_{secrets.token_hex(4)}"
    pw = f"Glacier!{secrets.token_hex(6)}#9"
    totp_sec = pyotp.random_base32()
    enc = encrypt_secret(totp_sec)
    pw_h = hash_password(pw)

    async def _ins():
        async with temp_pg_engines() as (owner_eng, _a, _sf):
            async with owner_eng.begin() as conn:
                await conn.execute(
                    text(
                        """INSERT INTO admins
                           (id, username, display_name, password_hash, role, status, totp_secret_enc, totp_enrolled, must_change_password)
                           VALUES (:id, :u, :d, :ph, :role, 'active', :ts, true, false)"""
                    ),
                    {"id": aid, "u": uname, "d": f"Temp {role}", "ph": pw_h, "role": role, "ts": enc},
                )

    run_async(_ins())
    return str(aid), uname, pw, totp_sec


def _delete_temp_admin(admin_id: str) -> None:
    async def _del():
        async with temp_pg_engines() as (owner_eng, _a, _sf):
            async with owner_eng.begin() as conn:
                await conn.execute(text("DELETE FROM admins WHERE id = :id"), {"id": uuid.UUID(admin_id)})

    run_async(_del())


def _admin_login(base_url: str, username: str, password: str, totp_sec: str) -> tuple[httpx.Client, dict]:
    c = httpx.Client(base_url=base_url, timeout=15.0)
    r = c.post(
        "/admin/api/auth/login",
        json={"username": username, "password": password, "totp_code": pyotp.TOTP(totp_sec).now()},
    )
    assert r.status_code == 200, f"admin login failed ({r.status_code}): {r.text}"
    return c, r.json()


# 1. Rewritten: Docker env-bootstrap model has NO public /admin/setup & NO public admin signup
def test_bootstrap_env_only_no_public_setup():
    with httpx.Client(base_url=api_base_url(), timeout=15.0) as c:
        assert c.get("/admin/api/auth/setup/check?token=bogus").status_code == 404
        assert c.post("/admin/api/auth/setup/complete", json={}).status_code in {404, 405}
        st = c.get("/api/auth/status").json()
        assert st.get("needs_setup", False) is False
        ast = c.get("/admin/api/auth/status").json()
        assert ast["has_admin"] is True


# 2. Separate entrances, cookies, and CSRF tokens
def test_auth_entrance_and_cookie_separation(pg_owner_cleanup):
    aid, a_user, a_pw, a_totp = _create_temp_admin("owner")
    u_name = f"sep_u_{secrets.token_hex(4)}"
    u_pw = "Mango!River#4821"
    u_client, u_data, u_hdr = signup_http_user(api_base_url(), u_name, u_pw)
    pg_owner_cleanup([u_data["user"]["id"]])
    a_client = None
    try:
        a_client, a_login = _admin_login(api_base_url(), a_user, a_pw, a_totp)
        assert a_client.cookies.get(ADMIN_COOKIE_NAME, path=ADMIN_COOKIE_PATH)

        with httpx.Client(base_url=api_base_url(), timeout=15.0) as anon:
            # Admin creds fail generically at USER /login
            r1 = anon.post("/api/auth/login", json={"identifier": a_user, "password": a_pw})
            assert r1.status_code == 401
            # User creds fail generically at ADMIN /admin/api/auth/login
            r2 = anon.post("/admin/api/auth/login", json={"username": u_name, "password": u_pw, "totp_code": "123456"})
            assert r2.status_code == 401

        assert u_client.get("/admin/api/overview").status_code == 401
        assert u_client.get("/api/admin/overview").status_code == 401
        assert a_client.get("/api/projects").status_code == 401
        assert a_client.post("/admin/api/gpu/pause", headers={"X-Admin-CSRF": u_hdr["X-CSRF-Token"]}).status_code == 403
    finally:
        u_client.close()
        if a_client:
            a_client.close()
        _delete_temp_admin(aid)


# 3. Admin RBAC: support read-only, owner can invite & revoke
def test_admin_lifecycle_rbac_and_revoke():
    o_id, o_user, o_pw, o_totp = _create_temp_admin("owner")
    s_id, s_user, s_pw, s_totp = _create_temp_admin("support")
    c_owner = c_supp = None
    try:
        c_owner, lo = _admin_login(api_base_url(), o_user, o_pw, o_totp)
        hdr_o = {"X-CSRF-Token": lo["csrf_token"]}
        c_supp, ls = _admin_login(api_base_url(), s_user, s_pw, s_totp)
        hdr_s = {"X-CSRF-Token": ls["csrf_token"]}

        # Support is read-only
        assert c_supp.get("/admin/api/overview").status_code == 200
        assert c_supp.post("/admin/api/gpu/pause", headers=hdr_s).status_code == 403
        assert c_supp.post("/admin/api/invites", json={"name": "Bad", "username": "nope", "role": "admin"}, headers=hdr_s).status_code == 403

        # Owner can generate invite & revoke it cleanly
        inv_u = f"inv_{secrets.token_hex(4)}"
        r_inv = c_owner.post("/admin/api/invites", json={"name": "Revoke Test", "username": inv_u, "role": "support", "expires_hours": 1}, headers=hdr_o)
        assert r_inv.status_code == 200, r_inv.text
        inv_id = r_inv.json()["id"]
        assert c_owner.post(f"/admin/api/invites/{inv_id}/revoke", headers=hdr_o).status_code == 200
    finally:
        if c_owner:
            c_owner.close()
        if c_supp:
            c_supp.close()
        _delete_temp_admin(s_id)
        _delete_temp_admin(o_id)


# 4. Privacy boundary: ZERO user content across all admin GET endpoints
def test_privacy_boundary_zero_user_content(pg_owner_cleanup):
    a_id, a_user, a_pw, a_totp = _create_temp_admin("owner")
    u_name = f"priv_{secrets.token_hex(4)}"
    canary = f"ULTRA_SECRET_CANARY_{secrets.token_hex(6)}"
    u_client, u_data, u_hdr = signup_http_user(api_base_url(), u_name, "Timber!Quartz#2026")
    pg_owner_cleanup([u_data["user"]["id"]])
    a_client = None
    try:
        proj = u_client.post("/api/projects", json={"title": f"Title {canary}"}, headers=u_hdr).json()
        u_client.put(f"/api/projects/{proj['id']}/document", json={"markdown": f"Body {canary}", "summary": "s"}, headers=u_hdr)
        u_client.post(f"/api/projects/{proj['id']}/messages", json={"role": "user", "content": f"Prompt {canary}"}, headers=u_hdr)

        a_client, lo = _admin_login(api_base_url(), a_user, a_pw, a_totp)
        uid = u_data["user"]["id"]
        for ep in [
            "/admin/api/overview",
            "/admin/api/users",
            f"/admin/api/users/{uid}/usage",
            "/admin/api/admins",
            "/admin/api/invites",
            "/admin/api/access",
            "/admin/api/gpu",
            "/admin/api/jobs",
            "/admin/api/storage",
            "/admin/api/security/overview",
            "/admin/api/audit",
            "/admin/api/diagnostics",
            "/admin/api/system-settings",
        ]:
            resp = a_client.get(ep)
            assert resp.status_code == 200, f"{ep} -> {resp.status_code}: {resp.text}"
            assert canary not in resp.text, f"PRIVACY BREACH: canary leaked via {ep}!"
        assert a_client.post(f"/admin/api/users/{uid}/impersonate", headers={"X-CSRF-Token": lo["csrf_token"]}).status_code in {404, 405}
    finally:
        u_client.close()
        if a_client:
            a_client.close()
        _delete_temp_admin(a_id)


# 5. Step-up verification, append-only audit_log immutability trigger, and admin lockout
def test_step_up_audit_chain_lockout_and_timeouts():
    a_id, a_user, a_pw, a_totp = _create_temp_admin("owner")
    a_client = None
    try:
        a_client, lo = _admin_login(api_base_url(), a_user, a_pw, a_totp)
        hdr = {"X-CSRF-Token": lo["csrf_token"]}

        # Audit verify endpoint confirms hash-chain integrity
        rv = a_client.get("/admin/api/audit/verify")
        assert rv.status_code == 200 and rv.json()["valid"] is True

        # Step-up endpoint validates fresh password + TOTP
        r_su = a_client.post("/admin/api/auth/step-up", json={"password": a_pw, "totp_code": pyotp.TOTP(a_totp).now()}, headers=hdr)
        assert r_su.status_code == 200

        # PostgreSQL append-only trigger forbids UPDATE and DELETE on audit_log!
        async def _assert_immutable():
            async with temp_pg_engines() as (owner_eng, _a, _sf):
                blocked_upd = blocked_del = False
                try:
                    async with owner_eng.begin() as conn:
                        await conn.execute(text("UPDATE audit_log SET action = 'tampered' WHERE id = (SELECT MIN(id) FROM audit_log)"))
                except Exception:
                    blocked_upd = True
                try:
                    async with owner_eng.begin() as conn:
                        await conn.execute(text("DELETE FROM audit_log WHERE id = (SELECT MIN(id) FROM audit_log)"))
                except Exception:
                    blocked_del = True
                assert blocked_upd and blocked_del

        run_async(_assert_immutable())

        # Admin lockout bucket works independently
        with httpx.Client(base_url=api_base_url(), timeout=15.0) as attacker:
            codes = []
            for _ in range(6):
                r = attacker.post("/admin/api/auth/login", json={"username": a_user, "password": "wrongpassword", "totp_code": "000000"})
                codes.append(r.status_code)
            assert 429 in codes
    finally:
        if a_client:
            a_client.close()
        _delete_temp_admin(a_id)


# 6. Pure GPU scheduler priority & VRAM hand-off test
def test_gpu_scheduler_priority_and_vram_handoff():
    events: list[str] = []
    vram_state = {"used": 6000.0, "total": 8192.0}

    sched = GpuScheduler(per_user_limit=5, vram_safety_mb=768)
    sched.get_vram_fn = lambda: (vram_state["used"], vram_state["total"])

    async def unload_llm():
        events.append("unload_llm")
        vram_state["used"] = 600.0
        return True

    async def unload_comfy():
        events.append("unload_comfy")
        vram_state["used"] = 400.0
        return True

    sched.unload_llm_fn = unload_llm
    sched.unload_comfy_fn = unload_comfy

    async def run():
        async with sched.slot(user_id="u1", user_display_name="Alice", job_type="illustrate", priority=PRIORITY_IMAGE):
            events.append("run_image")
        return await sched.admin_queue_snapshot()

    snap = asyncio.run(run())
    assert events == ["unload_llm", "run_image", "unload_comfy"]
    assert snap["recent"][0]["vram_before_mb"] == 6000.0
    assert snap["recent"][0]["vram_after_mb"] == 400.0
    assert PRIORITY_QA < PRIORITY_EDIT < PRIORITY_GENERATE < PRIORITY_IMAGE
