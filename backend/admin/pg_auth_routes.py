"""PostgreSQL-only isolated Admin Authentication routes (`/admin/api/auth/*` and `/api/admin/auth/*`).

Strictly separated from user auth:
  - Queries `admins` table ONLY (user credentials ALWAYS fail identically)
  - Cookie `nf_admin` with `Path=/admin`, HttpOnly, SameSite=Lax
  - Separate env-only `ADMIN_CSRF_SECRET` and `ADMIN_FERNET_KEY` (zero `.admin_*` disk files!)
  - Supports env-bootstrapped first-login flow: forced password change + TOTP enrollment + 10 one-time backup codes
"""

from __future__ import annotations

import secrets
import time
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import text

from backend.admin.security import (
    ADMIN_ABS_TIMEOUT_S,
    ADMIN_COOKIE_NAME,
    ADMIN_COOKIE_PATH,
    ADMIN_IDLE_TIMEOUT_S,
    ADMIN_STEP_UP_WINDOW_S,
    build_totp_qr_data_url,
    create_admin_rate_limiter,
    decrypt_secret,
    encrypt_secret,
    generate_admin_backup_codes,
    generate_totp_secret,
    hash_admin_backup_code,
    sign_admin_csrf,
    verify_admin_csrf_token,
    verify_totp_code,
)
from backend.auth.middleware import STATE_CHANGING_METHODS, client_ip, is_https_request, is_same_origin
from backend.auth.security import (
    dummy_password_verify,
    evaluate_password_strength,
    hash_password,
    normalize_username,
    verify_password,
)
from backend.db.engine import unscoped_session
from backend.db.pg_repo import append_pg_audit, create_pg_session, lookup_pg_session, revoke_pg_session, utc_now
from backend.db.runtime import pg_runtime

router = APIRouter(prefix="/auth", tags=["admin-auth-pg"])

_admin_limiter = create_admin_rate_limiter()
_PENDING_ENROLL: dict[str, dict[str, Any]] = {}
_PENDING_TOTP: dict[str, dict[str, Any]] = {}


def _prune(store: dict[str, dict[str, Any]], ttl_s: float = 900.0) -> None:
    now = time.monotonic()
    for k in [k for k, v in store.items() if now - v["ts"] > ttl_s]:
        store.pop(k, None)


def _set_admin_cookie(response: Response, raw_token: str, request: Request) -> None:
    response.set_cookie(
        key=ADMIN_COOKIE_NAME,
        value=raw_token,
        max_age=ADMIN_ABS_TIMEOUT_S,
        path=ADMIN_COOKIE_PATH,
        httponly=True,
        samesite="lax",
        secure=is_https_request(request),
    )


def _clear_admin_cookie(response: Response) -> None:
    response.delete_cookie(key=ADMIN_COOKIE_NAME, path=ADMIN_COOKIE_PATH, httponly=True, samesite="lax")


def _verify_backup_code_and_consume(backup_hashes: list[str], candidate: str) -> tuple[bool, list[str]]:
    bh = hash_admin_backup_code(candidate)
    for idx, stored in enumerate(backup_hashes):
        if isinstance(stored, str) and secrets.compare_digest(stored, bh):
            updated = [h for i, h in enumerate(backup_hashes) if i != idx]
            return True, updated
    return False, backup_hashes


def _public_admin(row: dict[str, Any], *, step_up_valid: bool = False) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "username": row["username"],
        "display_name": row.get("display_name") or row["username"],
        "role": row["role"],
        "status": row["status"],
        "totp_enabled": bool(row.get("totp_enrolled")),
        "must_reset_password": bool(row.get("must_change_password")),
        "step_up_valid": step_up_valid,
    }


async def get_pg_admin_context(request: Request) -> dict[str, Any] | None:
    raw = request.cookies.get(ADMIN_COOKIE_NAME)
    if not raw:
        return None
    sf = pg_runtime.require_sf()
    sess = await lookup_pg_session(sf, raw_token=raw, principal_type="admin", extend_idle_s=ADMIN_IDLE_TIMEOUT_S)
    if not sess or not sess.get("admin_id"):
        return None
    async with unscoped_session(sf) as session:
        admin = (
            await session.execute(
                text("SELECT * FROM admins WHERE id = :aid AND status = 'active'"),
                {"aid": sess["admin_id"]},
            )
        ).mappings().first()
    if not admin:
        return None
    now = utc_now()
    step_up_valid = bool(sess.get("step_up_until") and now < sess["step_up_until"])
    return {"admin": dict(admin), "session": sess, "step_up_valid": step_up_valid}


async def require_pg_admin(request: Request) -> dict[str, Any]:
    ctx = await get_pg_admin_context(request)
    if ctx is None:
        raise HTTPException(status_code=401, detail="Admin authentication required.")
    if request.method in STATE_CHANGING_METHODS:
        if not is_same_origin(request):
            raise HTTPException(status_code=403, detail="Cross-origin admin request blocked.")
        provided = request.headers.get("X-CSRF-Token") or request.headers.get("x-csrf-token")
        if not verify_admin_csrf_token(provided, str(ctx["session"]["id"]), str(ctx["session"]["csrf_token"])):
            raise HTTPException(status_code=403, detail="Invalid admin CSRF token.")
    return ctx


class AdminLoginReq(BaseModel):
    username: str
    password: str
    totp_code: str = ""
    new_password: str | None = None


class EnrollInitReq(BaseModel):
    enroll_token: str


class EnrollCompleteReq(BaseModel):
    enroll_token: str
    new_password: str
    totp_handle: str
    totp_code: str


class StepUpReq(BaseModel):
    password: str
    totp_code: str


class ChangePasswordReq(BaseModel):
    current_password: str
    new_password: str
    totp_code: str


@router.get("/status")
async def admin_auth_status(request: Request) -> dict[str, Any]:
    sf = pg_runtime.require_sf()
    async with unscoped_session(sf) as session:
        count = int((await session.execute(text("SELECT COUNT(*) FROM admins"))).scalar_one())
    ctx = await get_pg_admin_context(request)
    if ctx is None:
        return {"authenticated": False, "has_admin": count > 0, "admin_count": count, "bootstrap_mode": "env"}
    csrf = sign_admin_csrf(str(ctx["session"]["id"]), str(ctx["session"]["csrf_token"]))
    return {
        "authenticated": True,
        "has_admin": count > 0,
        "admin_count": count,
        "admin": _public_admin(ctx["admin"], step_up_valid=ctx["step_up_valid"]),
        "csrf_token": csrf,
        "bootstrap_mode": "env",
    }


@router.post("/login")
async def admin_login(body: AdminLoginReq, request: Request, response: Response) -> dict[str, Any]:
    if not is_same_origin(request):
        raise HTTPException(status_code=403, detail="Cross-origin request blocked.")
    ip = client_ip(request)
    uname = normalize_username(body.username)
    allowed, retry_s = _admin_limiter.check_login_allowed(uname, ip)
    if not allowed:
        raise HTTPException(status_code=429, detail=f"Too many failed admin attempts. Try again in {retry_s} s.", headers={"Retry-After": str(retry_s)})

    sf = pg_runtime.require_sf()
    async with unscoped_session(sf) as session:
        row = (
            await session.execute(text("SELECT * FROM admins WHERE lower(username) = :u"), {"u": uname})
        ).mappings().first()
        admin = dict(row) if row else None

        if not admin or admin["status"] != "active":
            dummy_password_verify()
            _admin_limiter.record_login_failure(uname, ip)
            await append_pg_audit(session, actor_type="admin", actor_id="anonymous", action="admin.login_failed", target=uname, ip_address=ip, success=False)
            raise HTTPException(status_code=401, detail="Invalid credentials.")

        pw_ok = verify_password(body.password, admin["password_hash"])
        if not pw_ok and admin.get("must_change_password") and admin.get("temp_reset_hash"):
            pw_ok = verify_password(body.password, admin["temp_reset_hash"])
        if not pw_ok:
            _admin_limiter.record_login_failure(uname, ip)
            await append_pg_audit(session, actor_type="admin", actor_id=str(admin["id"]), action="admin.login_failed", target=admin["username"], ip_address=ip, success=False, details={"reason": "bad_password"})
            raise HTTPException(status_code=401, detail="Invalid credentials.")

        # First-login env-bootstrap flow: forced password change + TOTP enrollment!
        if not admin.get("totp_enrolled"):
            _prune(_PENDING_ENROLL)
            enroll_token = secrets.token_urlsafe(24)
            _PENDING_ENROLL[enroll_token] = {"admin_id": str(admin["id"]), "username": admin["username"], "ts": time.monotonic()}
            raise HTTPException(
                status_code=403,
                detail="First-time admin setup required: set a new strong password and enroll TOTP.",
                headers={"X-Admin-Password-Reset-Required": "1", "X-Admin-Totp-Enroll-Required": "1", "X-Admin-Enroll-Token": enroll_token},
            )

        # Verify TOTP or one-time backup code
        code = (body.totp_code or "").strip()
        mfa_ok = False
        mfa_method = ""
        if code and admin.get("totp_secret_enc"):
            try:
                sec = decrypt_secret(admin["totp_secret_enc"])
                if verify_totp_code(sec, code):
                    mfa_ok = True
                    mfa_method = "totp"
            except Exception:
                pass
        if not mfa_ok and code:
            bhashes = list(admin.get("backup_codes_hash") or [])
            ok_b, remaining = _verify_backup_code_and_consume(bhashes, code)
            if ok_b:
                mfa_ok = True
                mfa_method = "backup_code"
                import json as _j
                await session.execute(
                    text("UPDATE admins SET backup_codes_hash = CAST(:b AS jsonb) WHERE id = :id"),
                    {"b": _j.dumps(remaining), "id": admin["id"]},
                )
        if not mfa_ok:
            _admin_limiter.record_login_failure(uname, ip)
            await append_pg_audit(session, actor_type="admin", actor_id=str(admin["id"]), action="admin.login_failed", target=admin["username"], ip_address=ip, success=False, details={"reason": "bad_mfa"})
            raise HTTPException(status_code=401, detail="Invalid credentials.")

        if admin.get("must_change_password"):
            if not body.new_password:
                raise HTTPException(
                    status_code=403,
                    detail="Password reset required. Provide a new strong password.",
                    headers={"X-Admin-Password-Reset-Required": "1"},
                )
            strength = evaluate_password_strength(body.new_password, username=admin["username"])
            if not strength["ok"]:
                raise HTTPException(status_code=400, detail=" ".join(strength["errors"]))
            await session.execute(
                text("UPDATE admins SET password_hash = :ph, must_change_password = false, temp_reset_hash = NULL WHERE id = :id"),
                {"ph": hash_password(body.new_password), "id": admin["id"]},
            )
            await session.execute(text("SELECT set_config('app.current_admin_id', :aid, true)"), {"aid": str(admin["id"])})
            await session.execute(text("UPDATE sessions SET revoked_at = now() WHERE admin_id = :id"), {"id": admin["id"]})

        await session.execute(
            text("UPDATE admins SET last_login_at = now(), failed_attempts = 0, locked_until = NULL WHERE id = :id"),
            {"id": admin["id"]},
        )
        await append_pg_audit(
            session,
            actor_type="admin",
            actor_id=str(admin["id"]),
            action="admin.login_success",
            target=admin["username"],
            ip_address=ip,
            success=True,
            details={"mfa_method": mfa_method},
        )

    _admin_limiter.record_login_success(uname, ip)
    await revoke_pg_session(sf, raw_token=request.cookies.get(ADMIN_COOKIE_NAME), principal_type="admin")
    raw_tok, sess = await create_pg_session(
        sf,
        principal_type="admin",
        principal_id=admin["id"],
        ip_address=ip,
        user_agent=request.headers.get("user-agent", ""),
        idle_timeout_s=ADMIN_IDLE_TIMEOUT_S,
        abs_timeout_s=ADMIN_ABS_TIMEOUT_S,
        step_up_s=ADMIN_STEP_UP_WINDOW_S,
    )
    _set_admin_cookie(response, raw_tok, request)
    csrf = sign_admin_csrf(sess["id"], sess["csrf_secret"])
    admin["must_change_password"] = False
    return {
        "admin": _public_admin(admin, step_up_valid=True),
        "csrf_token": csrf,
        "scrub_reminder": bool(admin.get("role") == "owner"),
    }


@router.post("/enroll-totp/init")
async def admin_enroll_totp_init(body: EnrollInitReq, request: Request) -> dict[str, Any]:
    if not is_same_origin(request):
        raise HTTPException(status_code=403, detail="Cross-origin request blocked.")
    _prune(_PENDING_ENROLL)
    rec = _PENDING_ENROLL.get(body.enroll_token)
    if not rec:
        raise HTTPException(status_code=401, detail="Enrollment token expired or invalid. Sign in again.")
    secret = generate_totp_secret()
    _prune(_PENDING_TOTP)
    handle = secrets.token_urlsafe(18)
    _PENDING_TOTP[handle] = {"secret": secret, "admin_id": rec["admin_id"], "ts": time.monotonic()}
    otpauth_uri, qr_url = build_totp_qr_data_url(secret, rec["username"])
    return {"totp_handle": handle, "secret_manual": secret, "qr_data_url": qr_url, "otpauth_uri": otpauth_uri, "username": rec["username"]}


@router.post("/enroll-totp/complete")
async def admin_enroll_totp_complete(body: EnrollCompleteReq, request: Request, response: Response) -> dict[str, Any]:
    if not is_same_origin(request):
        raise HTTPException(status_code=403, detail="Cross-origin request blocked.")
    _prune(_PENDING_ENROLL)
    _prune(_PENDING_TOTP)
    enr = _PENDING_ENROLL.get(body.enroll_token)
    totp_rec = _PENDING_TOTP.get(body.totp_handle)
    if not enr or not totp_rec or totp_rec["admin_id"] != enr["admin_id"]:
        raise HTTPException(status_code=401, detail="Enrollment session expired. Sign in again.")
    if not verify_totp_code(totp_rec["secret"], body.totp_code.strip()):
        raise HTTPException(status_code=400, detail="Invalid 6-digit authenticator code.")
    strength = evaluate_password_strength(body.new_password, username=enr["username"])
    if not strength["ok"]:
        raise HTTPException(status_code=400, detail=" ".join(strength["errors"]))

    import json as _j

    backup_pairs = generate_admin_backup_codes(10)
    plain_codes = [p for p, _ in backup_pairs]
    hashed_codes = [h for _, h in backup_pairs]
    enc_sec = encrypt_secret(totp_rec["secret"])
    new_pw_hash = hash_password(body.new_password)
    aid = uuid.UUID(enr["admin_id"])
    ip = client_ip(request)
    sf = pg_runtime.require_sf()

    async with unscoped_session(sf) as session:
        row = (
            await session.execute(
                text(
                    """UPDATE admins
                       SET password_hash = :ph,
                           must_change_password = false,
                           temp_reset_hash = NULL,
                           totp_secret_enc = :enc,
                           totp_enrolled = true,
                           backup_codes_hash = CAST(:bc AS jsonb),
                           last_login_at = now(),
                           activated_at = COALESCE(activated_at, now())
                       WHERE id = :aid AND status = 'active'
                       RETURNING *"""
                ),
                {"ph": new_pw_hash, "enc": enc_sec, "bc": _j.dumps(hashed_codes), "aid": aid},
            )
        ).mappings().first()
        if not row:
            raise HTTPException(status_code=404, detail="Admin account not found.")
        await session.execute(text("SELECT set_config('app.current_admin_id', :aid, true)"), {"aid": str(aid)})
        await session.execute(text("UPDATE sessions SET revoked_at = now() WHERE admin_id = :aid"), {"aid": aid})
        await append_pg_audit(
            session,
            actor_type="admin",
            actor_id=str(aid),
            action="admin.first_login_enrolled",
            target=row["username"],
            ip_address=ip,
            success=True,
            details={"totp_enrolled": True, "password_changed": True, "backup_codes_issued": 10},
        )

    _PENDING_ENROLL.pop(body.enroll_token, None)
    _PENDING_TOTP.pop(body.totp_handle, None)

    raw_tok, sess = await create_pg_session(
        sf,
        principal_type="admin",
        principal_id=aid,
        ip_address=ip,
        user_agent=request.headers.get("user-agent", ""),
        idle_timeout_s=ADMIN_IDLE_TIMEOUT_S,
        abs_timeout_s=ADMIN_ABS_TIMEOUT_S,
        step_up_s=ADMIN_STEP_UP_WINDOW_S,
    )
    _set_admin_cookie(response, raw_tok, request)
    csrf = sign_admin_csrf(sess["id"], sess["csrf_secret"])
    return {
        "ok": True,
        "admin": _public_admin(dict(row), step_up_valid=True),
        "csrf_token": csrf,
        "backup_codes": plain_codes,
        "scrub_reminder": "Run `make scrub-admin-password` to remove ADMIN_BOOTSTRAP_PASSWORD from .env.",
    }


@router.get("/me")
async def admin_me(ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, Any]:
    csrf = sign_admin_csrf(str(ctx["session"]["id"]), str(ctx["session"]["csrf_token"]))
    return {"admin": _public_admin(ctx["admin"], step_up_valid=ctx["step_up_valid"]), "csrf_token": csrf}


@router.get("/sessions")
async def admin_sessions(ctx: dict[str, Any] = Depends(require_pg_admin)) -> list[dict[str, Any]]:
    sf = pg_runtime.require_sf()
    cur_sid = str(ctx["session"]["id"])
    async with unscoped_session(sf) as session:
        await session.execute(text("SELECT set_config('app.current_admin_id', :aid, true)"), {"aid": str(ctx["admin"]["id"])})
        rows = (
            await session.execute(
                text(
                    """SELECT id, ip_address, user_agent, created_at, last_seen_at, expires_at
                       FROM sessions WHERE admin_id = :aid AND principal_type = 'admin' AND revoked_at IS NULL
                       ORDER BY last_seen_at DESC"""
                ),
                {"aid": ctx["admin"]["id"]},
            )
        ).mappings().all()
    return [
        {
            "id": str(r["id"]),
            "ip_address": r["ip_address"],
            "user_agent": r["user_agent"],
            "created_at": r["created_at"].isoformat(),
            "last_seen_at": r["last_seen_at"].isoformat(),
            "expires_at": r["expires_at"].isoformat(),
            "current": str(r["id"]) == cur_sid,
        }
        for r in rows
    ]


@router.post("/logout")
async def admin_logout(request: Request, response: Response) -> dict[str, bool]:
    sf = pg_runtime.require_sf()
    await revoke_pg_session(sf, raw_token=request.cookies.get(ADMIN_COOKIE_NAME), principal_type="admin")
    _clear_admin_cookie(response)
    return {"ok": True}


@router.post("/logout-all")
async def admin_logout_all(response: Response, ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, bool]:
    sf = pg_runtime.require_sf()
    async with unscoped_session(sf) as session:
        await session.execute(text("SELECT set_config('app.current_admin_id', :aid, true)"), {"aid": str(ctx["admin"]["id"])})
        await session.execute(
            text("UPDATE sessions SET revoked_at = now() WHERE admin_id = :aid AND principal_type = 'admin'"),
            {"aid": ctx["admin"]["id"]},
        )
    _clear_admin_cookie(response)
    return {"ok": True}


@router.post("/step-up")
async def admin_step_up(body: StepUpReq, ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, Any]:
    admin = ctx["admin"]
    if not verify_password(body.password, admin["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid credentials.")
    sec = decrypt_secret(admin["totp_secret_enc"]) if admin.get("totp_secret_enc") else ""
    if not sec or not verify_totp_code(sec, body.totp_code.strip()):
        raise HTTPException(status_code=401, detail="Invalid credentials.")
    sf = pg_runtime.require_sf()
    async with unscoped_session(sf) as session:
        await session.execute(text("SELECT set_config('app.current_admin_id', :aid, true)"), {"aid": str(ctx["admin"]["id"])})
        await session.execute(
            text("UPDATE sessions SET step_up_until = now() + interval '5 minutes' WHERE id = :sid"),
            {"sid": ctx["session"]["id"]},
        )
    return {"ok": True, "step_up_valid": True}
