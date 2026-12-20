"""End-to-end live verification for NoteForge Pro PostgreSQL + MinIO vertical slice.

Modes:
  --mode run      : Full test (temp first-login admin flow, auth separation, user A signup +
                    create project + upload source to MinIO + generate doc + export PDF to MinIO +
                    SSE stream, user B HTTP-level IDOR tests). Writes state file to /tmp/nf_slice_state.json.
  --mode persist  : Reads /tmp/nf_slice_state.json and verifies user login, project, document,
                    source file, and exported PDF all survived restart / down+up!
  --mode cleanup  : Removes test users & test objects created by --mode run (keeps akshat_owner untouched!).
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import httpx  # noqa: E402
import pyotp  # noqa: E402

BASE = os.getenv("NOTEFORGE_TEST_URL", "http://127.0.0.1:8080")
STATE_PATH = Path(os.getenv("NF_SLICE_STATE", "/tmp/nf_slice_state.json"))
ORIGIN = BASE


def _headers(csrf: str | None = None) -> dict[str, str]:
    h = {"Origin": ORIGIN}
    if csrf:
        h["X-CSRF-Token"] = csrf
    return h


def _admin_first_login_check() -> None:
    """Create temporary owner admin directly in Postgres, test full first-login flow via HTTP, then remove it."""
    import asyncio

    from argon2 import PasswordHasher
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    from backend.db.uuids import uuid7

    mig_url = os.environ["MIGRATION_DATABASE_URL"]
    tmp_user = f"slice_adm_{secrets.token_hex(3)}"
    init_pw = f"Init!{secrets.token_urlsafe(18)}"
    new_pw = f"Strong!{secrets.token_urlsafe(18)}"
    aid = uuid7()

    async def _seed() -> None:
        eng = create_async_engine(mig_url, pool_size=1, max_overflow=0)
        try:
            async with eng.begin() as conn:
                await conn.execute(
                    text(
                        """INSERT INTO admins (id, username, display_name, password_hash, role, status,
                                               must_change_password, totp_enrolled, backup_codes_hash)
                           VALUES (:id, :u, :u, :ph, 'owner', 'active', true, false, '[]'::jsonb)"""
                    ),
                    {"id": aid, "u": tmp_user, "ph": PasswordHasher().hash(init_pw)},
                )
        finally:
            await eng.dispose()

    async def _drop() -> None:
        eng = create_async_engine(mig_url, pool_size=1, max_overflow=0)
        try:
            async with eng.begin() as conn:
                await conn.execute(text("DELETE FROM sessions WHERE admin_id = :id"), {"id": aid})
                await conn.execute(text("DELETE FROM admins WHERE id = :id"), {"id": aid})
        finally:
            await eng.dispose()

    asyncio.run(_seed())
    try:
        with httpx.Client(base_url=BASE, timeout=15.0) as c:
            # Step 1: initial login triggers forced password change + TOTP enrollment
            r1 = c.post("/admin/api/auth/login", json={"username": tmp_user, "password": init_pw}, headers=_headers())
            assert r1.status_code == 403, f"expected 403 first-login, got {r1.status_code} {r1.text}"
            assert r1.headers.get("X-Admin-Password-Reset-Required") == "1"
            assert r1.headers.get("X-Admin-Totp-Enroll-Required") == "1"
            enroll_tok = r1.headers["X-Admin-Enroll-Token"]

            # Step 2: init offline TOTP QR
            r2 = c.post("/admin/api/auth/enroll-totp/init", json={"enroll_token": enroll_tok}, headers=_headers())
            assert r2.status_code == 200, r2.text
            d2 = r2.json()
            assert d2["qr_data_url"].startswith("data:image/png;base64,")
            totp_code = pyotp.TOTP(d2["secret_manual"]).now()

            # Step 3: complete enrollment with strong password + live 6-digit code
            r3 = c.post(
                "/admin/api/auth/enroll-totp/complete",
                json={
                    "enroll_token": enroll_tok,
                    "new_password": new_pw,
                    "totp_handle": d2["totp_handle"],
                    "totp_code": totp_code,
                },
                headers=_headers(),
            )
            assert r3.status_code == 200, r3.text
            d3 = r3.json()
            assert len(d3["backup_codes"]) == 10
            assert "nf_admin" in c.cookies
            admin_csrf = d3["csrf_token"]

            # Admin session loads protected /admin/api/auth/me and /admin console HTML
            assert c.get("/admin/api/auth/me", headers=_headers(admin_csrf)).status_code == 200
            assert c.get("/admin", headers=_headers()).status_code == 200

            # Admin cookie MUST NOT grant access to user endpoints!
            assert c.get("/api/auth/me").status_code == 401
            assert c.get("/api/projects").status_code == 401

            # Admin credentials MUST fail at normal user /api/auth/login with generic 401!
            ru = c.post("/api/auth/login", json={"username": tmp_user, "password": new_pw}, headers=_headers())
            assert ru.status_code == 401, f"admin login succeeded on user endpoint: {ru.status_code}"

            # Logout and verify login with one-time backup code works!
            c.post("/admin/api/auth/logout", headers=_headers(admin_csrf))
            rb = c.post(
                "/admin/api/auth/login",
                json={"username": tmp_user, "password": new_pw, "totp_code": d3["backup_codes"][0]},
                headers=_headers(),
            )
            assert rb.status_code == 200, f"backup code login failed: {rb.status_code} {rb.text}"
            print("PASS [1/4]: Admin first-login (forced pw change + TOTP QR + 10 backup codes + backup login + cookie isolation)")
    finally:
        asyncio.run(_drop())


def run_slice_tests() -> None:
    _admin_first_login_check()

    tag = secrets.token_hex(3)
    user_a = f"alice_{tag}"
    user_b = f"bob_{tag}"
    pw_a = f"AlicePass!{secrets.token_hex(6)}"
    pw_b = f"BobPass!{secrets.token_hex(6)}"

    ca = httpx.Client(base_url=BASE, timeout=60.0)
    cb = httpx.Client(base_url=BASE, timeout=30.0)
    try:
        # User A signup
        ra = ca.post("/api/auth/signup", json={"username": user_a, "password": pw_a, "display_name": "Alice Slice"}, headers=_headers())
        assert ra.status_code == 200, ra.text
        da = ra.json()
        csrf_a = da["csrf_token"]
        assert len(da["recovery_codes"]) == 10
        assert "nf_user" in ca.cookies

        # User credentials MUST fail at /admin/api/auth/login identically!
        radm = ca.post("/admin/api/auth/login", json={"username": user_a, "password": pw_a, "totp_code": "000000"}, headers=_headers())
        assert radm.status_code == 401
        # User cookie MUST NOT access /admin/api/auth/me!
        assert ca.get("/admin/api/auth/me").status_code == 401
        # CSRF enforcement: POST without token MUST return 403!
        assert ca.post("/api/projects", json={"title": "No CSRF"}, headers=_headers()).status_code == 403
        print("PASS [2/4]: Auth separation (user vs admin credentials, cookies, CSRF enforcement)")

        # Create project -> upload source (MinIO) -> generate doc -> export PDF (MinIO) -> read SSE
        rp = ca.post("/api/projects", json={"title": "Binary Search Persistence Test", "theme": "parchment"}, headers=_headers(csrf_a))
        assert rp.status_code == 200, rp.text
        pid = rp.json()["id"]

        ru = ca.post(
            f"/api/projects/{pid}/upload",
            files={"file": ("notes.txt", b"Binary search halves a sorted array in O(log n).", "text/plain")},
            headers=_headers(csrf_a),
        )
        assert ru.status_code == 200, ru.text
        src_id = ru.json()["source"]["id"]

        rg = ca.post(
            f"/api/projects/{pid}/generate",
            json={"prompt": "Binary search invariants and edge cases", "theme": "parchment"},
            headers=_headers(csrf_a),
        )
        assert rg.status_code == 200, rg.text
        doc_md = rg.json()["document"]["markdown"]

        rexp = ca.post(
            "/api/export/pdf",
            json={"project_id": pid, "title": "Binary Search Persistence Test", "theme": "parchment", "layout": "flowing"},
            headers=_headers(csrf_a),
        )
        assert rexp.status_code == 200, rexp.text
        exp_data = rexp.json()
        assert exp_data["stored_in"] == "minio"
        pdf_obj_id = exp_data["object_id"]

        rpdf = ca.get(f"/api/exports/{pdf_obj_id}", headers=_headers(csrf_a))
        assert rpdf.status_code == 200 and rpdf.content.startswith(b"%PDF-")

        rsse = ca.get(f"/api/projects/{pid}/events", headers=_headers(csrf_a))
        assert rsse.status_code == 200 and "event: job_event" in rsse.text
        print(f"PASS [3/4]: Vertical slice (project={pid}, src={src_id}, pdf={pdf_obj_id}, pages={exp_data['page_count']}, bytes={len(rpdf.content)})")

        # User B signup + HTTP-level IDOR matrix
        rb = cb.post("/api/auth/signup", json={"username": user_b, "password": pw_b, "display_name": "Bob IDOR"}, headers=_headers())
        assert rb.status_code == 200, rb.text
        csrf_b = rb.json()["csrf_token"]

        b_list = cb.get("/api/projects", headers=_headers(csrf_b)).json()
        assert all(p["id"] != pid for p in b_list), "IDOR leak in GET /api/projects!"
        for method, path, kwargs in [
            ("GET", f"/api/projects/{pid}", {}),
            ("PATCH", f"/api/projects/{pid}", {"json": {"title": "Hacked"}}),
            ("PUT", f"/api/projects/{pid}/document", {"json": {"markdown": "hacked"}}),
            ("DELETE", f"/api/projects/{pid}", {}),
            ("GET", f"/api/projects/{pid}/messages", {}),
            ("GET", f"/api/projects/{pid}/events", {}),
            ("GET", f"/api/sources/{src_id}/file", {}),
            ("GET", f"/api/exports/{pdf_obj_id}", {}),
        ]:
            resp = cb.request(method, path, headers=_headers(csrf_b), **kwargs)
            assert resp.status_code == 404, f"IDOR FAILURE: {method} {path} returned {resp.status_code}"
        print("PASS [4/4]: HTTP-level IDOR matrix (8/8 cross-user endpoints returned 404 including SSE + MinIO files)")

        state: dict[str, Any] = {
            "user_a": user_a,
            "pw_a": pw_a,
            "user_b": user_b,
            "pw_b": pw_b,
            "project_id": pid,
            "source_id": src_id,
            "pdf_object_id": pdf_obj_id,
            "pdf_size": len(rpdf.content),
            "doc_prefix": doc_md[:80],
        }
        STATE_PATH.write_text(json.dumps(state), encoding="utf-8")
    finally:
        ca.close()
        cb.close()


def verify_persistence() -> None:
    st = json.loads(STATE_PATH.read_text(encoding="utf-8-sig"))
    with httpx.Client(base_url=BASE, timeout=30.0) as c:
        r = c.post("/api/auth/login", json={"username": st["user_a"], "password": st["pw_a"]}, headers=_headers())
        assert r.status_code == 200, f"re-login failed: {r.status_code} {r.text}"
        csrf = r.json()["csrf_token"]
        bundle = c.get(f"/api/projects/{st['project_id']}", headers=_headers(csrf))
        assert bundle.status_code == 200, bundle.text
        assert bundle.json()["document"]["markdown"].startswith(st["doc_prefix"])
        src = c.get(f"/api/sources/{st['source_id']}/file", headers=_headers(csrf))
        assert src.status_code == 200 and b"Binary search halves" in src.content
        pdf = c.get(f"/api/exports/{st['pdf_object_id']}", headers=_headers(csrf))
        assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-") and len(pdf.content) == st["pdf_size"]
    print(f"PASS: Persistence verified for project={st['project_id']} ({st['pdf_size']} B PDF + source + doc survived!)")


def cleanup() -> None:
    if not STATE_PATH.exists():
        return
    st = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    for uname, pw in [(st["user_a"], st["pw_a"]), (st["user_b"], st["pw_b"])]:
        with httpx.Client(base_url=BASE, timeout=20.0) as c:
            r = c.post("/api/auth/login", json={"username": uname, "password": pw}, headers=_headers())
            if r.status_code == 200:
                csrf = r.json()["csrf_token"]
                c.post("/api/auth/delete-account", json={"confirm_username": uname}, headers=_headers(csrf))
    STATE_PATH.unlink(missing_ok=True)
    print("Cleanup complete (test users & MinIO objects removed; akshat_owner untouched).")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["run", "persist", "cleanup"], default="run")
    args = parser.parse_args()
    if args.mode == "run":
        run_slice_tests()
    elif args.mode == "persist":
        verify_persistence()
    else:
        cleanup()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
