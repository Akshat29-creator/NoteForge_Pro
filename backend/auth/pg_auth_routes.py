"""PostgreSQL-only isolated User Authentication routes (`/api/auth/*`).

Strictly separated from admin auth:
  - Queries `users` table ONLY (admin credentials ALWAYS fail identically)
  - Cookie `nf_user` with `Path=/`, HttpOnly, SameSite=Lax
  - Separate `SECRET_KEY`/`SESSION_PEPPER` from env
  - Account deletion wipes MinIO objects + cascades PostgreSQL rows
"""

from __future__ import annotations

import io
import json
import uuid
import zipfile
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import text

from backend.auth.middleware import STATE_CHANGING_METHODS, client_ip, is_https_request, is_same_origin
from backend.auth.security import (
    ABS_TIMEOUT_REMEMBER_S,
    ABS_TIMEOUT_STANDARD_S,
    DEFAULT_QUOTA_BYTES,
    IDLE_TIMEOUT_REMEMBER_S,
    IDLE_TIMEOUT_STANDARD_S,
    SESSION_COOKIE_NAME,
    LoginRateLimiter,
    active_hash_algo,
    constant_time_equals,
    dummy_password_verify,
    evaluate_password_strength,
    generate_recovery_codes,
    hash_password,
    hash_recovery_code,
    normalize_username,
    validate_email_optional,
    validate_username,
    verify_password,
)
from backend.config import RECOMMENDED_OLLAMA_ENV, get_ollama_env_status
from backend.db.engine import unscoped_session, user_scoped_session
from backend.db.pg_repo import (
    append_pg_audit,
    create_pg_session,
    lookup_pg_session,
    revoke_pg_session,
    sign_user_csrf,
)
from backend.db.runtime import pg_runtime
from backend.db.uuids import uuid7

router = APIRouter(prefix="/api/auth", tags=["user-auth-pg"])

_user_limiter = LoginRateLimiter(max_account_failures=5, lockout_s=900.0)


def _set_user_cookie(response: Response, raw_token: str, request: Request, *, remember_me: bool = False) -> None:
    max_age = ABS_TIMEOUT_REMEMBER_S if remember_me else ABS_TIMEOUT_STANDARD_S
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_token,
        max_age=max_age,
        path="/",
        httponly=True,
        samesite="lax",
        secure=is_https_request(request),
    )


def _clear_user_cookie(response: Response) -> None:
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/", httponly=True, samesite="lax")


def _public_user(row: dict[str, Any], *, disk_bytes_used: int = 0) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "username": row["username"],
        "email": row.get("email"),
        "display_name": row.get("display_name") or row["username"],
        "avatar": row.get("avatar") or "",
        "role": "user",
        "is_guest": bool(row.get("is_guest")),
        "disabled": not bool(row.get("is_active", True)),
        "storage_quota_bytes": DEFAULT_QUOTA_BYTES,
        "disk_bytes_used": int(disk_bytes_used),
        "gpu_seconds": round(float(row.get("gpu_seconds") or 0.0), 2),
        "onboarding_done": bool(row.get("onboarding_done")),
        "default_model": row.get("default_model"),
        "default_theme": row.get("default_theme"),
        "created_at": row["created_at"].isoformat() if row.get("created_at") else None,
        "last_login_at": row["last_seen_at"].isoformat() if row.get("last_seen_at") else None,
    }


async def get_pg_user_context(request: Request) -> dict[str, Any] | None:
    raw = request.cookies.get(SESSION_COOKIE_NAME)
    if not raw:
        return None
    sf = pg_runtime.require_sf()
    sess = await lookup_pg_session(sf, raw_token=raw, principal_type="user", extend_idle_s=IDLE_TIMEOUT_STANDARD_S)
    if not sess or not sess.get("user_id"):
        return None
    async with unscoped_session(sf) as session:
        user = (
            await session.execute(
                text("SELECT * FROM users WHERE id = :uid AND is_active = true AND deleted_at IS NULL"),
                {"uid": sess["user_id"]},
            )
        ).mappings().first()
    if not user:
        return None
    return {"user": dict(user), "session": sess}


async def require_pg_user(request: Request) -> dict[str, Any]:
    ctx = await get_pg_user_context(request)
    if ctx is None:
        raise HTTPException(status_code=401, detail="Authentication required.")
    if request.method in STATE_CHANGING_METHODS:
        if not is_same_origin(request):
            raise HTTPException(status_code=403, detail="Cross-origin request blocked.")
        provided = request.headers.get("X-CSRF-Token") or request.headers.get("x-csrf-token") or ""
        expected = sign_user_csrf(str(ctx["session"]["id"]), str(ctx["session"]["csrf_token"]))
        if not provided or not constant_time_equals(provided, expected):
            raise HTTPException(status_code=403, detail="Invalid CSRF token.")
    return ctx


class PasswordCheckReq(BaseModel):
    password: str
    username: str = ""


class SignupReq(BaseModel):
    username: str
    password: str
    email: str | None = None
    display_name: str | None = None
    remember_me: bool = False


class LoginReq(BaseModel):
    identifier: str | None = None
    username: str | None = None
    password: str
    remember_me: bool = False


class RecoverReq(BaseModel):
    username: str
    recovery_code: str
    new_password: str


class UpdateMeReq(BaseModel):
    display_name: str | None = None
    avatar: str | None = None
    default_model: str | None = None
    default_theme: str | None = None
    onboarding_done: bool | None = None


class ChangePwReq(BaseModel):
    current_password: str
    new_password: str


class DeleteAccountReq(BaseModel):
    confirm_username: str


@router.get("/status")
async def auth_status(request: Request) -> dict[str, Any]:
    ctx = await get_pg_user_context(request)
    if ctx is None:
        return {"authenticated": False, "hash_algo": active_hash_algo(), "storage_mode": "postgres"}
    csrf = sign_user_csrf(str(ctx["session"]["id"]), str(ctx["session"]["csrf_token"]))
    return {
        "authenticated": True,
        "user": _public_user(ctx["user"]),
        "csrf_token": csrf,
        "hash_algo": active_hash_algo(),
        "storage_mode": "postgres",
    }


@router.post("/password-strength")
async def password_strength(body: PasswordCheckReq) -> dict[str, Any]:
    return evaluate_password_strength(body.password, username=body.username)


@router.post("/signup")
async def signup(body: SignupReq, request: Request, response: Response) -> dict[str, Any]:
    if not is_same_origin(request):
        raise HTTPException(status_code=403, detail="Cross-origin request blocked.")
    ok_u, u_err = validate_username(body.username)
    if not ok_u:
        raise HTTPException(status_code=400, detail=u_err)
    uname = normalize_username(body.username)
    ok_e, raw_email = validate_email_optional(body.email)
    if not ok_e:
        raise HTTPException(status_code=400, detail="Invalid email format.")
    clean_email = (raw_email or "").strip().lower() or None
    strength = evaluate_password_strength(body.password, username=uname)
    if not strength["ok"]:
        raise HTTPException(status_code=400, detail=" ".join(strength["errors"]))

    ip = client_ip(request)
    allowed, retry_s = _user_limiter.check_signup_allowed(ip)
    if not allowed:
        raise HTTPException(status_code=429, detail=f"Too many signups. Try again in {retry_s} s.")

    uid = uuid7()
    pw_hash = hash_password(body.password)
    rec_pairs = generate_recovery_codes(10)
    plain_codes = [p for p, _ in rec_pairs]
    sf = pg_runtime.require_sf()

    async with unscoped_session(sf) as session:
        if clean_email:
            dup = (
                await session.execute(
                    text("SELECT id FROM users WHERE lower(username) = :u OR lower(email) = :e"),
                    {"u": uname, "e": clean_email.lower()},
                )
            ).first()
        else:
            dup = (
                await session.execute(
                    text("SELECT id FROM users WHERE lower(username) = :u"),
                    {"u": uname},
                )
            ).first()
        if dup:
            raise HTTPException(status_code=409, detail="Username or email already registered.")
        row = (
            await session.execute(
                text(
                    """INSERT INTO users (id, username, email, display_name, password_hash, is_active, is_guest)
                       VALUES (:id, :u, :e, :d, :ph, true, false) RETURNING *"""
                ),
                {
                    "id": uid,
                    "u": uname,
                    "e": clean_email,
                    "d": (body.display_name or body.username).strip()[:120],
                    "ph": pw_hash,
                },
            )
        ).mappings().one()
        await append_pg_audit(
            session,
            actor_type="user",
            actor_id=str(uid),
            action="user.signup",
            target=uname,
            ip_address=ip,
            success=True,
        )

    async with user_scoped_session(sf, uid) as rls_sess:
        for _plain, chash in rec_pairs:
            await rls_sess.execute(
                text("INSERT INTO recovery_codes (id, user_id, code_hash) VALUES (:id, :uid, :ch)"),
                {"id": uuid7(), "uid": uid, "ch": chash},
            )

    idle_s = IDLE_TIMEOUT_REMEMBER_S if body.remember_me else IDLE_TIMEOUT_STANDARD_S
    abs_s = ABS_TIMEOUT_REMEMBER_S if body.remember_me else ABS_TIMEOUT_STANDARD_S
    raw_tok, sess = await create_pg_session(
        sf,
        principal_type="user",
        principal_id=uid,
        ip_address=ip,
        user_agent=request.headers.get("user-agent", ""),
        idle_timeout_s=idle_s,
        abs_timeout_s=abs_s,
        remember_me=body.remember_me,
    )
    _set_user_cookie(response, raw_tok, request, remember_me=body.remember_me)
    return {
        "user": _public_user(dict(row)),
        "csrf_token": sign_user_csrf(sess["id"], sess["csrf_secret"]),
        "recovery_codes": plain_codes,
    }


@router.post("/login")
async def login(body: LoginReq, request: Request, response: Response) -> dict[str, Any]:
    if not is_same_origin(request):
        raise HTTPException(status_code=403, detail="Cross-origin request blocked.")
    ident = (body.identifier or body.username or "").strip().lower()
    ip = client_ip(request)
    allowed, retry_s = _user_limiter.check_login_allowed(ident, ip)
    if not allowed:
        raise HTTPException(status_code=429, detail=f"Too many failed attempts. Try again in {retry_s} s.", headers={"Retry-After": str(retry_s)})

    sf = pg_runtime.require_sf()
    async with unscoped_session(sf) as session:
        row = (
            await session.execute(
                text(
                    """SELECT * FROM users
                       WHERE (lower(username) = :id OR (email IS NOT NULL AND lower(email) = :id))
                         AND is_guest = false AND deleted_at IS NULL"""
                ),
                {"id": ident},
            )
        ).mappings().first()
        user = dict(row) if row else None

        if not user or not user["is_active"] or not verify_password(body.password, user["password_hash"]):
            if not user:
                dummy_password_verify()
            _user_limiter.record_login_failure(ident, ip)
            raise HTTPException(status_code=401, detail="Invalid credentials.")

        await session.execute(
            text("UPDATE users SET last_seen_at = now(), failed_attempts = 0, locked_until = NULL WHERE id = :uid"),
            {"uid": user["id"]},
        )

    _user_limiter.record_login_success(ident, ip)
    await revoke_pg_session(sf, raw_token=request.cookies.get(SESSION_COOKIE_NAME), principal_type="user")
    idle_s = IDLE_TIMEOUT_REMEMBER_S if body.remember_me else IDLE_TIMEOUT_STANDARD_S
    abs_s = ABS_TIMEOUT_REMEMBER_S if body.remember_me else ABS_TIMEOUT_STANDARD_S
    raw_tok, sess = await create_pg_session(
        sf,
        principal_type="user",
        principal_id=user["id"],
        ip_address=ip,
        user_agent=request.headers.get("user-agent", ""),
        idle_timeout_s=idle_s,
        abs_timeout_s=abs_s,
        remember_me=body.remember_me,
    )
    _set_user_cookie(response, raw_tok, request, remember_me=body.remember_me)
    return {
        "user": _public_user(user),
        "csrf_token": sign_user_csrf(sess["id"], sess["csrf_secret"]),
    }


@router.post("/logout")
async def logout(request: Request, response: Response) -> dict[str, bool]:
    sf = pg_runtime.require_sf()
    await revoke_pg_session(sf, raw_token=request.cookies.get(SESSION_COOKIE_NAME), principal_type="user")
    _clear_user_cookie(response)
    return {"ok": True}


@router.post("/logout-all")
async def logout_all(response: Response, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, bool]:
    sf = pg_runtime.require_sf()
    async with unscoped_session(sf) as session:
        await session.execute(text("SELECT set_config('app.current_user_id', :uid, true)"), {"uid": str(ctx["user"]["id"])})
        await session.execute(
            text("UPDATE sessions SET revoked_at = now() WHERE user_id = :uid AND principal_type = 'user'"),
            {"uid": ctx["user"]["id"]},
        )
    _clear_user_cookie(response)
    return {"ok": True}


@router.post("/recover")
async def recover(body: RecoverReq, request: Request) -> dict[str, bool]:
    if not is_same_origin(request):
        raise HTTPException(status_code=403, detail="Cross-origin request blocked.")
    uname = normalize_username(body.username)
    strength = evaluate_password_strength(body.new_password, username=uname)
    if not strength["ok"]:
        raise HTTPException(status_code=400, detail=" ".join(strength["errors"]))
    chash = hash_recovery_code(body.recovery_code)
    sf = pg_runtime.require_sf()
    async with unscoped_session(sf) as session:
        user = (
            await session.execute(text("SELECT id FROM users WHERE lower(username) = :u AND is_active = true"), {"u": uname})
        ).first()
        if not user:
            dummy_password_verify()
            raise HTTPException(status_code=401, detail="Invalid username or recovery code.")
        uid = user[0]
    async with user_scoped_session(sf, uid) as rls_sess:
        rc = (
            await rls_sess.execute(
                text("SELECT id FROM recovery_codes WHERE code_hash = :ch AND used_at IS NULL"),
                {"ch": chash},
            )
        ).first()
        if not rc:
            raise HTTPException(status_code=401, detail="Invalid username or recovery code.")
        await rls_sess.execute(text("UPDATE recovery_codes SET used_at = now() WHERE id = :id"), {"id": rc[0]})
    async with unscoped_session(sf) as session:
        await session.execute(
            text("UPDATE users SET password_hash = :ph WHERE id = :uid"),
            {"ph": hash_password(body.new_password), "uid": uid},
        )
        await session.execute(text("SELECT set_config('app.current_user_id', :uid, true)"), {"uid": str(uid)})
        await session.execute(text("UPDATE sessions SET revoked_at = now() WHERE user_id = :uid AND principal_type = 'user'"), {"uid": uid})
    return {"ok": True}


@router.get("/me")
async def get_me(ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    sf = pg_runtime.require_sf()
    uid = ctx["user"]["id"]
    async with user_scoped_session(sf, uid) as rls_sess:
        used = int((await rls_sess.execute(text("SELECT COALESCE(SUM(size_bytes), 0) FROM objects"))).scalar_one())
    return {
        "user": _public_user(ctx["user"], disk_bytes_used=used),
        "csrf_token": sign_user_csrf(str(ctx["session"]["id"]), str(ctx["session"]["csrf_token"])),
    }


@router.patch("/me")
async def update_me(body: UpdateMeReq, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    uid = ctx["user"]["id"]
    sets: list[str] = ["updated_at = now()"]
    params: dict[str, Any] = {"uid": uid}
    for col in ("display_name", "avatar", "default_model", "default_theme", "onboarding_done"):
        val = getattr(body, col)
        if val is not None:
            sets.append(f"{col} = :{col}")
            params[col] = val
    sf = pg_runtime.require_sf()
    async with unscoped_session(sf) as session:
        row = (
            await session.execute(text(f"UPDATE users SET {', '.join(sets)} WHERE id = :uid RETURNING *"), params)
        ).mappings().one()
    return {"user": _public_user(dict(row))}


@router.get("/sessions")
async def list_sessions(ctx: dict[str, Any] = Depends(require_pg_user)) -> list[dict[str, Any]]:
    sf = pg_runtime.require_sf()
    cur_sid = str(ctx["session"]["id"])
    async with unscoped_session(sf) as session:
        await session.execute(text("SELECT set_config('app.current_user_id', :uid, true)"), {"uid": str(ctx["user"]["id"])})
        rows = (
            await session.execute(
                text(
                    """SELECT id, ip_address, user_agent, remember_me, created_at, last_seen_at, expires_at
                       FROM sessions WHERE user_id = :uid AND principal_type = 'user' AND revoked_at IS NULL
                       ORDER BY last_seen_at DESC"""
                ),
                {"uid": ctx["user"]["id"]},
            )
        ).mappings().all()
    return [
        {
            "id": str(r["id"]),
            "ip_address": r["ip_address"],
            "user_agent": r["user_agent"],
            "remember_me": bool(r["remember_me"]),
            "created_at": r["created_at"].isoformat(),
            "last_seen_at": r["last_seen_at"].isoformat(),
            "expires_at": r["expires_at"].isoformat(),
            "current": str(r["id"]) == cur_sid,
        }
        for r in rows
    ]


@router.delete("/sessions/{session_id}")
async def delete_session(session_id: str, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, bool]:
    try:
        sid = uuid.UUID(session_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Session not found.")
    sf = pg_runtime.require_sf()
    async with unscoped_session(sf) as session:
        await session.execute(text("SELECT set_config('app.current_user_id', :uid, true)"), {"uid": str(ctx["user"]["id"])})
        res = await session.execute(
            text("UPDATE sessions SET revoked_at = now() WHERE id = :sid AND user_id = :uid AND principal_type = 'user'"),
            {"sid": sid, "uid": ctx["user"]["id"]},
        )
        if res.rowcount == 0:
            raise HTTPException(status_code=404, detail="Session not found.")
    return {"ok": True}


@router.post("/change-password")
async def change_password(body: ChangePwReq, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, bool]:
    if not verify_password(body.current_password, ctx["user"]["password_hash"]):
        raise HTTPException(status_code=401, detail="Current password is incorrect.")
    strength = evaluate_password_strength(body.new_password, username=ctx["user"]["username"])
    if not strength["ok"]:
        raise HTTPException(status_code=400, detail=" ".join(strength["errors"]))
    sf = pg_runtime.require_sf()
    async with unscoped_session(sf) as session:
        await session.execute(
            text("UPDATE users SET password_hash = :ph WHERE id = :uid"),
            {"ph": hash_password(body.new_password), "uid": ctx["user"]["id"]},
        )
    return {"ok": True}


@router.post("/regenerate-recovery-codes")
async def regenerate_recovery_codes(ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, list[str]]:
    pairs = generate_recovery_codes(10)
    sf = pg_runtime.require_sf()
    uid = ctx["user"]["id"]
    async with user_scoped_session(sf, uid) as rls_sess:
        await rls_sess.execute(text("DELETE FROM recovery_codes"))
        for _, ch in pairs:
            await rls_sess.execute(
                text("INSERT INTO recovery_codes (id, user_id, code_hash) VALUES (:id, :uid, :ch)"),
                {"id": uuid7(), "uid": uid, "ch": ch},
            )
    return {"recovery_codes": [p for p, _ in pairs]}


@router.get("/env-check")
async def env_check(ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    return {"ollama_env": get_ollama_env_status(), "recommended": RECOMMENDED_OLLAMA_ENV, "storage_mode": "postgres"}


@router.get("/export-all")
async def export_all(ctx: dict[str, Any] = Depends(require_pg_user)) -> StreamingResponse:
    sf = pg_runtime.require_sf()
    store = pg_runtime.require_minio()
    uid = str(ctx["user"]["id"])
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        async with user_scoped_session(sf, uid) as rls_sess:
            projs = (await rls_sess.execute(text("SELECT id, title, note_mode, theme FROM projects"))).mappings().all()
            docs = (await rls_sess.execute(text("SELECT project_id, markdown FROM documents"))).mappings().all()
            objs = (await rls_sess.execute(text("SELECT id, filename, object_key FROM objects"))).mappings().all()
        zf.writestr("projects.json", json.dumps([dict(p) for p in projs], default=str, indent=2))
        for d in docs:
            zf.writestr(f"documents/{d['project_id']}.md", d["markdown"] or "")
        for o in objs:
            try:
                raw = store.get_user_object(user_id=uid, object_key=o["object_key"])
                zf.writestr(f"objects/{o['id']}_{o['filename']}", raw)
            except Exception:
                continue
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="noteforge_export_{ctx["user"]["username"]}.zip"'},
    )


@router.post("/delete-account")
async def delete_account(body: DeleteAccountReq, response: Response, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    if normalize_username(body.confirm_username) != normalize_username(ctx["user"]["username"]):
        raise HTTPException(status_code=400, detail="Username confirmation does not match.")
    sf = pg_runtime.require_sf()
    store = pg_runtime.require_minio()
    uid = str(ctx["user"]["id"])
    async with user_scoped_session(sf, uid) as rls_sess:
        keys = [r[0] for r in (await rls_sess.execute(text("SELECT object_key FROM objects"))).all()]
    for k in keys:
        try:
            store.delete_user_object(user_id=uid, object_key=k)
        except Exception:
            pass
    async with unscoped_session(sf) as session:
        await session.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": ctx["user"]["id"]})
    _clear_user_cookie(response)
    return {"ok": True, "objects_deleted": len(keys)}


@router.get("/gpu-queue")
async def gpu_queue(ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    return {"position": 0, "estimated_wait_s": 0, "slot": "shared_single_slot"}
