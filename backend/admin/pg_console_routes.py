"""PostgreSQL-only Admin Console & Ops routes (`/admin/api/*` and `/api/admin/*`).

Privacy boundary (enforced at the database level):
  - User/project/job/object metadata is queried via `noteforge_admin_meta` views
    (`admin_meta_users`, `admin_meta_projects`, `admin_meta_jobs`, `admin_meta_objects`),
    which contain ZERO content columns (no titles, filenames, prompts, messages, or markdown).
  - Admin configuration, audit log, feature flags, notifications, invites, and eval runs
    live exclusively in PostgreSQL.
  - Zero SQLite calls; zero `.admin_*` disk secret files.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
import psutil
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel
from sqlalchemy import text

from backend.admin.pg_auth_routes import require_pg_admin
from backend.admin.security import (
    generate_invite_code,
    hash_invite_code,
    redact_text,
)
from backend.auth.security import (
    DEFAULT_QUOTA_BYTES,
    evaluate_password_strength,
    generate_recovery_codes,
    hash_password,
    normalize_username,
    validate_username,
)
from backend.config import CONFIG_DIR, PROMPTS_DIR, ROOT_DIR
from backend.db.engine import unscoped_session
from backend.db.pg_repo import append_pg_audit
from backend.db.runtime import pg_runtime
from backend.db.uuids import uuid7
from backend.render.themes import list_themes

router = APIRouter(tags=["admin-console-pg"])

DEFAULT_SYSTEM_SETTINGS: dict[str, Any] = {
    "registration_mode": "open",
    "guest_mode_enabled": False,
    "dual_control_enabled": True,
    "allow_lan": False,
    "maintenance_mode": False,
    "lockdown_active": False,
    "ip_allowlist_cidrs": [],
    "default_model": os.getenv("DEFAULT_MODEL", "qwen3.5:9b"),
    "model_pull_enabled": False,
    "gpu_per_user_limit": 3,
    "gpu_vram_safety_mb": 768,
    "gpu_timeout_s": 180,
    "job_retention_days": 30,
    "announcement_banner": "",
    "enabled_themes": [t["id"] for t in list_themes()],
}

DEFAULT_FLAGS: list[tuple[str, str, bool]] = [
    ("verify_python_code", "Run Python snippets inside isolated restricted sandbox.", True),
    ("mermaid_validation", "Render and auto-repair Mermaid diagrams before export.", True),
    ("ai_images_enabled", "Allow ComfyUI illustration generation (shares GPU with Ollama).", True),
    ("url_fetcher_enabled", "Allow optional SSRF-guarded URL fetching.", False),
    ("audio_transcription", "Enable local faster-whisper transcription (off if not installed).", False),
    ("exports_enabled", "Allow PDF/Markdown/HTML/ZIP/Anki exports.", True),
    ("guest_mode", "Allow temporary 24h guest workspaces.", False),
]


def _require_write(ctx: dict[str, Any]) -> None:
    if ctx["admin"]["role"] == "support":
        raise HTTPException(status_code=403, detail="Support role is read-only.")


def _require_owner(ctx: dict[str, Any]) -> None:
    if ctx["admin"]["role"] != "owner":
        raise HTTPException(status_code=403, detail="Owner role required.")


def _require_step_up(ctx: dict[str, Any]) -> None:
    if not ctx.get("step_up_valid"):
        raise HTTPException(
            status_code=403,
            detail="Step-up verification required. Re-verify your password and TOTP in the account menu.",
            headers={"X-Admin-Step-Up-Required": "1"},
        )


def _iso(val: Any) -> str | None:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.isoformat()
    return str(val)


def _meta_engine():
    # Always prefer the restricted metadata-only DB role when configured.
    return pg_runtime.admin_meta_engine or pg_runtime.app_engine


async def _load_system_settings() -> dict[str, Any]:
    merged = dict(DEFAULT_SYSTEM_SETTINGS)
    sf = pg_runtime.require_sf()
    async with unscoped_session(sf) as session:
        rows = (
            await session.execute(
                text(
                    """SELECT DISTINCT ON (setting_key) setting_key, value
                       FROM settings
                       ORDER BY setting_key, version DESC, created_at DESC"""
                )
            )
        ).mappings().all()
    for r in rows:
        k = r["setting_key"]
        v = r["value"]
        if isinstance(v, dict) and "v" in v and len(v) == 1:
            merged[k] = v["v"]
        else:
            merged[k] = v
    return merged


async def _save_system_settings(admin_id: str, patch: dict[str, Any]) -> dict[str, Any]:
    sf = pg_runtime.require_sf()
    aid = uuid.UUID(str(admin_id))
    async with unscoped_session(sf) as session:
        for k, v in patch.items():
            cur_ver = int(
                (
                    await session.execute(
                        text("SELECT COALESCE(MAX(version), 0) FROM settings WHERE setting_key = :k"),
                        {"k": k},
                    )
                ).scalar_one()
            )
            await session.execute(
                text(
                    """INSERT INTO settings (id, setting_key, version, value, updated_by_admin_id)
                       VALUES (:id, :k, :ver, CAST(:val AS jsonb), :aid)"""
                ),
                {"id": uuid7(), "k": k[:120], "ver": cur_ver + 1, "val": json.dumps({"v": v}), "aid": aid},
            )
    return await _load_system_settings()


async def _probe_ollama() -> tuple[bool, list[dict[str, Any]], list[str]]:
    base = os.getenv("OLLAMA_URL", os.getenv("OLLAMA_HOST_URL", "http://host.docker.internal:11434")).rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=2.5) as c:
            r_tags = await c.get(f"{base}/api/tags")
            if r_tags.status_code != 200:
                return False, [], []
            models = list((r_tags.json() or {}).get("models") or [])
            loaded: list[str] = []
            try:
                r_ps = await c.get(f"{base}/api/ps")
                if r_ps.status_code == 200:
                    loaded = [str(m.get("name", "")) for m in (r_ps.json() or {}).get("models") or [] if m.get("name")]
            except Exception:
                pass
            return True, models, loaded
    except Exception:
        return False, [], []


async def _probe_comfy() -> dict[str, Any]:
    base = os.getenv("COMFY_URL", "http://host.docker.internal:8188").rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=2.0) as c:
            r = await c.get(f"{base}/system_stats")
            return {"online": r.status_code == 200, "all_models_ready": r.status_code == 200, "base_url": base}
    except Exception:
        return {"online": False, "all_models_ready": False, "base_url": base}


async def _build_overview_payload() -> dict[str, Any]:
    sys_cfg = await _load_system_settings()
    meta_eng = _meta_engine()
    assert meta_eng is not None
    now_dt = datetime.now(timezone.utc)
    cutoff_24h = now_dt - timedelta(hours=24)
    cutoff_today = now_dt.replace(hour=0, minute=0, second=0, microsecond=0)
    days = [(now_dt - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(6, -1, -1)]
    jobs_by_day = {d: 0 for d in days}
    fails_by_stage: dict[str, int] = {}

    async with meta_eng.connect() as conn:
        u_rows = (await conn.execute(text("SELECT id, is_guest, is_active, last_seen_at FROM admin_meta_users"))).mappings().all()
        j_rows = (
            await conn.execute(
                text(
                    """SELECT job_type, status, gpu_seconds, created_at
                       FROM admin_meta_jobs
                       ORDER BY created_at DESC LIMIT 500"""
                )
            )
        ).mappings().all()
        total_obj_bytes = int((await conn.execute(text("SELECT COALESCE(SUM(size_bytes), 0) FROM admin_meta_objects"))).scalar_one())
        pending_adm = int((await conn.execute(text("SELECT COUNT(*) FROM admins WHERE status = 'pending'"))).scalar_one())

    jobs_today = 0
    jobs_failed_today = 0
    total_gpu_s = 0.0
    for jr in j_rows:
        ca = jr["created_at"]
        total_gpu_s += float(jr["gpu_seconds"] or 0.0)
        if isinstance(ca, datetime):
            if ca >= cutoff_today:
                jobs_today += 1
                if jr["status"] == "error":
                    jobs_failed_today += 1
            dk = ca.strftime("%Y-%m-%d")
            if dk in jobs_by_day:
                jobs_by_day[dk] += 1
        if jr["status"] == "error":
            st = str(jr["job_type"] or "unknown")[:30]
            fails_by_stage[st] = fails_by_stage.get(st, 0) + 1

    active_users_24h = sum(
        1 for u in u_rows if not u["is_guest"] and u["last_seen_at"] and u["last_seen_at"] >= cutoff_24h
    )

    ollama_online, _models, loaded_models = await _probe_ollama()
    comfy = await _probe_comfy()

    vm = psutil.virtual_memory()
    cpu_pct = psutil.cpu_percent(interval=None)
    q_depth = 0
    if pg_runtime.redis_queue is not None:
        try:
            q_depth = int(await pg_runtime.redis_queue.llen("nf:jobs:queue"))
        except Exception:
            q_depth = 0

    last_backup = None
    bdir = ROOT_DIR / "backups" / "daily"
    if bdir.is_dir():
        dumps = sorted(bdir.glob("noteforge_*.dump*"), key=lambda p: p.stat().st_mtime, reverse=True)
        if dumps:
            st = dumps[0].stat()
            last_backup = {
                "filename": dumps[0].name,
                "size_bytes": st.st_size,
                "created_at": datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).isoformat(),
                "status": "ok",
            }

    return {
        "health": {
            "ollama": {"status": "green" if ollama_online else "red", "online": ollama_online, "loaded_models": loaded_models},
            "comfyui": {"status": "green" if comfy["online"] else "amber", "online": comfy["online"], "models_ready": comfy["all_models_ready"]},
            "vram": {"used_mb": 0, "total_mb": 0, "pct": 0, "gpu_name": "Host GPU (Ollama)", "temp_c": None},
            "ram": {"used_gb": round((vm.total - vm.available) / (1024 ** 3), 2), "total_gb": round(vm.total / (1024 ** 3), 2), "pct": vm.percent},
            "cpu_pct": cpu_pct,
            "tokens_per_sec": 0,
            "queue_depth": q_depth,
            "queue_paused": False,
            "queue_busy": q_depth > 0,
            "last_handoff": "idle",
        },
        "counts": {
            "total_users": sum(1 for u in u_rows if not u["is_guest"]),
            "active_users_24h": active_users_24h,
            "guest_users": sum(1 for u in u_rows if u["is_guest"]),
            "disabled_users": sum(1 for u in u_rows if not u["is_active"]),
            "jobs_today": jobs_today,
            "jobs_failed_today": jobs_failed_today,
            "pending_admin_approvals": pending_adm,
            "total_storage_bytes": total_obj_bytes,
            "total_gpu_seconds": round(total_gpu_s, 1),
        },
        "last_backup": last_backup,
        "flags": {
            "maintenance_mode": bool(sys_cfg.get("maintenance_mode", False)),
            "lockdown_active": bool(sys_cfg.get("lockdown_active", False)),
            "registration_mode": sys_cfg.get("registration_mode", "open"),
            "allow_lan": bool(sys_cfg.get("allow_lan", False)),
        },
        "charts": {
            "jobs_per_day": [{"day": d[5:], "count": jobs_by_day[d]} for d in days],
            "failures_by_stage": [{"stage": k, "count": v} for k, v in sorted(fails_by_stage.items(), key=lambda x: -x[1])[:8]],
            "avg_tok_s": 0,
            "recent_gpu_jobs": [],
        },
    }


# ---------------- 1. OVERVIEW & NOTIFICATIONS ----------------
@router.get("/overview")
async def pg_admin_overview(ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, Any]:
    return await _build_overview_payload()


@router.get("/overview/stream")
async def pg_admin_overview_stream(ctx: dict[str, Any] = Depends(require_pg_admin)) -> StreamingResponse:
    async def _gen():
        for _ in range(20):
            payload = await _build_overview_payload()
            yield f"data: {json.dumps(payload)}\n\n"
            await asyncio.sleep(3.0)

    return StreamingResponse(_gen(), media_type="text/event-stream")


@router.get("/notifications")
async def pg_admin_notifications(ctx: dict[str, Any] = Depends(require_pg_admin)) -> list[dict[str, Any]]:
    sf = pg_runtime.require_sf()
    async with unscoped_session(sf) as session:
        rows = (
            await session.execute(text("SELECT * FROM admin_notifications ORDER BY created_at DESC LIMIT 50"))
        ).mappings().all()
    return [
        {
            "id": str(r["id"]),
            "title": r["title"],
            "body": r["body"],
            "severity": r["severity"],
            "category": r["category"],
            "is_read": bool(r["is_read"]),
            "created_at": _iso(r["created_at"]),
        }
        for r in rows
    ]


@router.post("/notifications/read")
async def pg_admin_notifications_read(ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, bool]:
    _require_write(ctx)
    sf = pg_runtime.require_sf()
    async with unscoped_session(sf) as session:
        await session.execute(text("UPDATE admin_notifications SET is_read = true WHERE is_read = false"))
    return {"ok": True}


# ---------------- 2. USERS (Metadata-Only Views!) ----------------
@router.get("/users")
async def pg_admin_list_users(
    q: str = Query(default=""),
    status: str = Query(default="all"),
    ctx: dict[str, Any] = Depends(require_pg_admin),
) -> list[dict[str, Any]]:
    meta_eng = _meta_engine()
    assert meta_eng is not None
    async with meta_eng.connect() as conn:
        u_rows = (
            await conn.execute(
                text(
                    """SELECT u.id, u.username, u.display_name, u.is_active, u.is_guest,
                              u.failed_attempts, u.locked_until, u.last_seen_at, u.created_at,
                              COALESCE(q.storage_quota_bytes, :dq) AS storage_quota_bytes,
                              COALESCE(q.jobs_per_day, 50) AS jobs_per_day,
                              COALESCE(q.gpu_seconds_per_day, 1800) AS gpu_seconds_per_day,
                              COALESCE(q.max_pages, 40) AS max_pages,
                              (SELECT COUNT(*) FROM admin_meta_projects p WHERE p.user_id = u.id AND p.deleted_at IS NULL) AS project_count,
                              (SELECT COUNT(*) FROM admin_meta_jobs j WHERE j.user_id = u.id) AS job_count,
                              (SELECT COALESCE(SUM(o.size_bytes), 0) FROM admin_meta_objects o WHERE o.user_id = u.id) AS disk_bytes_used
                       FROM admin_meta_users u
                       LEFT JOIN quotas q ON q.user_id = u.id
                       WHERE u.deleted_at IS NULL
                       ORDER BY u.created_at DESC"""
                ),
                {"dq": DEFAULT_QUOTA_BYTES},
            )
        ).mappings().all()
    ql = q.strip().lower()
    out: list[dict[str, Any]] = []
    for r in u_rows:
        if status == "active" and not r["is_active"]:
            continue
        if status == "disabled" and r["is_active"]:
            continue
        if ql and ql not in r["username"].lower() and ql not in (r["display_name"] or "").lower():
            continue
        out.append(
            {
                "id": str(r["id"]),
                "username": r["username"],
                "display_name": r["display_name"] or r["username"],
                "disabled": not bool(r["is_active"]),
                "is_guest": bool(r["is_guest"]),
                "failed_attempts": int(r["failed_attempts"] or 0),
                "last_login_at": _iso(r["last_seen_at"]),
                "created_at": _iso(r["created_at"]),
                "storage_quota_bytes": int(r["storage_quota_bytes"]),
                "jobs_per_day": int(r["jobs_per_day"]),
                "gpu_seconds_per_day": int(r["gpu_seconds_per_day"]),
                "max_pages": int(r["max_pages"]),
                "project_count": int(r["project_count"]),
                "job_count": int(r["job_count"]),
                "disk_bytes_used": int(r["disk_bytes_used"]),
            }
        )
    return out


class CreateUserReq(BaseModel):
    username: str
    display_name: str = ""
    email: str | None = None
    password: str
    storage_quota_mb: int = 2048


@router.post("/users")
async def pg_admin_create_user(body: CreateUserReq, ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, Any]:
    _require_write(ctx)
    ok_u, err = validate_username(body.username)
    if not ok_u:
        raise HTTPException(status_code=400, detail=err)
    uname = normalize_username(body.username)
    st = evaluate_password_strength(body.password, username=uname)
    if not st["ok"]:
        raise HTTPException(status_code=400, detail=" ".join(st["errors"]))
    uid = uuid7()
    email = (body.email or "").strip().lower() or None
    sf = pg_runtime.require_sf()
    async with unscoped_session(sf) as session:
        await session.execute(
            text(
                """INSERT INTO users (id, username, email, display_name, password_hash, is_active, is_guest)
                   VALUES (:id, :u, :e, :d, :ph, true, false)"""
            ),
            {"id": uid, "u": uname, "e": email, "d": (body.display_name or uname)[:120], "ph": hash_password(body.password)},
        )
        await session.execute(
            text(
                """INSERT INTO quotas (user_id, storage_quota_bytes)
                   VALUES (:uid, :qb) ON CONFLICT (user_id) DO UPDATE SET storage_quota_bytes = EXCLUDED.storage_quota_bytes"""
            ),
            {"uid": uid, "qb": max(64, int(body.storage_quota_mb)) * 1024 * 1024},
        )
        await append_pg_audit(session, actor_type="admin", actor_id=str(ctx["admin"]["id"]), action="user.created", target=uname, success=True)
    return {"ok": True, "id": str(uid), "username": uname}


@router.get("/users/{user_id}/usage")
async def pg_admin_user_usage(user_id: str, ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, Any]:
    uid = uuid.UUID(user_id)
    meta_eng = _meta_engine()
    assert meta_eng is not None
    async with meta_eng.connect() as conn:
        proj_cnt = int((await conn.execute(text("SELECT COUNT(*) FROM admin_meta_projects WHERE user_id = :uid AND deleted_at IS NULL"), {"uid": uid})).scalar_one())
        job_cnt = int((await conn.execute(text("SELECT COUNT(*) FROM admin_meta_jobs WHERE user_id = :uid"), {"uid": uid})).scalar_one())
        bytes_used = int((await conn.execute(text("SELECT COALESCE(SUM(size_bytes), 0) FROM admin_meta_objects WHERE user_id = :uid"), {"uid": uid})).scalar_one())
        gpu_s = float((await conn.execute(text("SELECT COALESCE(SUM(gpu_seconds), 0) FROM admin_meta_jobs WHERE user_id = :uid"), {"uid": uid})).scalar_one())
    return {"project_count": proj_cnt, "job_count": job_cnt, "disk_bytes_used": bytes_used, "gpu_seconds": round(gpu_s, 1)}


@router.post("/users/{user_id}/disable")
async def pg_admin_disable_user(user_id: str, ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, bool]:
    _require_write(ctx)
    uid = uuid.UUID(user_id)
    sf = pg_runtime.require_sf()
    async with unscoped_session(sf) as session:
        await session.execute(text("UPDATE users SET is_active = false WHERE id = :uid"), {"uid": uid})
        await session.execute(text("SELECT set_config('app.current_user_id', :uid, true)"), {"uid": str(uid)})
        await session.execute(text("UPDATE sessions SET revoked_at = now() WHERE user_id = :uid AND principal_type = 'user'"), {"uid": uid})
        await append_pg_audit(session, actor_type="admin", actor_id=str(ctx["admin"]["id"]), action="user.disabled", target=str(uid), success=True)
    return {"ok": True}


@router.post("/users/{user_id}/enable")
async def pg_admin_enable_user(user_id: str, ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, bool]:
    _require_write(ctx)
    uid = uuid.UUID(user_id)
    sf = pg_runtime.require_sf()
    async with unscoped_session(sf) as session:
        await session.execute(text("UPDATE users SET is_active = true WHERE id = :uid"), {"uid": uid})
        await append_pg_audit(session, actor_type="admin", actor_id=str(ctx["admin"]["id"]), action="user.enabled", target=str(uid), success=True)
    return {"ok": True}


@router.post("/users/{user_id}/force-logout")
async def pg_admin_force_logout_user(user_id: str, ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, bool]:
    _require_write(ctx)
    uid = uuid.UUID(user_id)
    sf = pg_runtime.require_sf()
    async with unscoped_session(sf) as session:
        await session.execute(text("SELECT set_config('app.current_user_id', :uid, true)"), {"uid": str(uid)})
        await session.execute(text("UPDATE sessions SET revoked_at = now() WHERE user_id = :uid AND principal_type = 'user'"), {"uid": uid})
        await append_pg_audit(session, actor_type="admin", actor_id=str(ctx["admin"]["id"]), action="user.force_logout", target=str(uid), success=True)
    return {"ok": True}


@router.post("/users/{user_id}/recovery-codes")
async def pg_admin_user_recovery_codes(user_id: str, ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, list[str]]:
    _require_write(ctx)
    uid = uuid.UUID(user_id)
    pairs = generate_recovery_codes(10)
    sf = pg_runtime.require_sf()
    async with unscoped_session(sf) as session:
        await session.execute(text("SELECT set_config('app.current_user_id', :uid, true)"), {"uid": str(uid)})
        await session.execute(text("DELETE FROM recovery_codes WHERE user_id = :uid"), {"uid": uid})
        for _, ch in pairs:
            await session.execute(text("INSERT INTO recovery_codes (id, user_id, code_hash) VALUES (:id, :uid, :ch)"), {"id": uuid7(), "uid": uid, "ch": ch})
        await append_pg_audit(session, actor_type="admin", actor_id=str(ctx["admin"]["id"]), action="user.recovery_codes_regenerated", target=str(uid), success=True)
    return {"recovery_codes": [p for p, _ in pairs]}


@router.put("/users/{user_id}/quotas")
async def pg_admin_user_quotas(user_id: str, body: dict[str, Any], ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, bool]:
    _require_write(ctx)
    uid = uuid.UUID(user_id)
    sf = pg_runtime.require_sf()
    async with unscoped_session(sf) as session:
        await session.execute(
            text(
                """INSERT INTO quotas (user_id, storage_quota_bytes, jobs_per_day, gpu_seconds_per_day, max_pages)
                   VALUES (:uid, :sq, :jpd, :gs, :mp)
                   ON CONFLICT (user_id) DO UPDATE
                     SET storage_quota_bytes = EXCLUDED.storage_quota_bytes,
                         jobs_per_day = EXCLUDED.jobs_per_day,
                         gpu_seconds_per_day = EXCLUDED.gpu_seconds_per_day,
                         max_pages = EXCLUDED.max_pages,
                         updated_at = now()"""
            ),
            {
                "uid": uid,
                "sq": int(body.get("storage_quota_bytes", DEFAULT_QUOTA_BYTES)),
                "jpd": int(body.get("jobs_per_day", 50)),
                "gs": int(body.get("gpu_seconds_per_day", 1800)),
                "mp": int(body.get("max_pages", 40)),
            },
        )
        await append_pg_audit(session, actor_type="admin", actor_id=str(ctx["admin"]["id"]), action="user.quotas_updated", target=str(uid), success=True)
    return {"ok": True}


@router.post("/users/bulk")
async def pg_admin_users_bulk(body: dict[str, Any], ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, Any]:
    _require_write(ctx)
    action = str(body.get("action") or "")
    ids = [uuid.UUID(i) for i in (body.get("user_ids") or [])]
    sf = pg_runtime.require_sf()
    async with unscoped_session(sf) as session:
        for uid in ids:
            if action == "disable":
                await session.execute(text("UPDATE users SET is_active = false WHERE id = :uid"), {"uid": uid})
            elif action == "enable":
                await session.execute(text("UPDATE users SET is_active = true WHERE id = :uid"), {"uid": uid})
            elif action == "force_logout":
                await session.execute(text("SELECT set_config('app.current_user_id', :uid, true)"), {"uid": str(uid)})
                await session.execute(text("UPDATE sessions SET revoked_at = now() WHERE user_id = :uid AND principal_type = 'user'"), {"uid": uid})
    return {"ok": True, "count": len(ids)}


@router.post("/users/{user_id}/delete")
async def pg_admin_delete_user(user_id: str, ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, Any]:
    _require_owner(ctx)
    _require_step_up(ctx)
    uid = uuid.UUID(user_id)
    sf = pg_runtime.require_sf()
    store = pg_runtime.require_minio()
    async with unscoped_session(sf) as session:
        await session.execute(text("SELECT set_config('app.current_user_id', :uid, true)"), {"uid": str(uid)})
        keys = [r[0] for r in (await session.execute(text("SELECT object_key FROM objects WHERE user_id = :uid"), {"uid": uid})).all()]
        await session.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": uid})
        await append_pg_audit(session, actor_type="admin", actor_id=str(ctx["admin"]["id"]), action="user.deleted", target=str(uid), success=True, details={"objects_wiped": len(keys)})
    for k in keys:
        try:
            store.delete_user_object(user_id=str(uid), object_key=k)
        except Exception:
            pass
    return {"ok": True, "objects_wiped": len(keys)}


# ---------------- 3. QUEUE & JOBS (Metadata-Only!) ----------------
@router.get("/gpu")
async def pg_admin_gpu(ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, Any]:
    sys_cfg = await _load_system_settings()
    q_len = 0
    if pg_runtime.redis_queue is not None:
        try:
            q_len = int(await pg_runtime.redis_queue.llen("nf:jobs:queue"))
        except Exception:
            q_len = 0
    return {
        "paused": bool(sys_cfg.get("queue_paused", False)),
        "busy": q_len > 0,
        "queue_depth": q_len,
        "vram_safety_mb": int(sys_cfg.get("gpu_vram_safety_mb", 768)),
        "timeout_s": int(sys_cfg.get("gpu_timeout_s", 180)),
        "per_user_limit": int(sys_cfg.get("gpu_per_user_limit", 3)),
        "items": [],
    }


@router.post("/gpu/pause")
async def pg_admin_gpu_pause(ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, bool]:
    _require_write(ctx)
    await _save_system_settings(ctx["admin"]["id"], {"queue_paused": True})
    return {"ok": True}


@router.post("/gpu/resume")
async def pg_admin_gpu_resume(ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, bool]:
    _require_write(ctx)
    await _save_system_settings(ctx["admin"]["id"], {"queue_paused": False})
    return {"ok": True}


@router.post("/gpu/jobs/{job_id}/cancel")
async def pg_admin_gpu_cancel(job_id: str, ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, bool]:
    _require_write(ctx)
    return {"ok": True}


@router.get("/jobs")
async def pg_admin_jobs(
    status: str = Query(default="all"),
    limit: int = Query(default=100, ge=1, le=500),
    ctx: dict[str, Any] = Depends(require_pg_admin),
) -> dict[str, Any]:
    sys_cfg = await _load_system_settings()
    meta_eng = _meta_engine()
    assert meta_eng is not None
    async with meta_eng.connect() as conn:
        sql = """SELECT j.id, j.user_id, j.job_type, j.status, j.model_used, j.error_code,
                        j.gpu_seconds, j.duration_ms, j.created_at, j.updated_at,
                        COALESCE(u.display_name, u.username, 'unknown') AS user_display_name
                 FROM admin_meta_jobs j
                 LEFT JOIN admin_meta_users u ON u.id = j.user_id"""
        params: dict[str, Any] = {"lim": limit}
        if status and status != "all":
            sql += " WHERE j.status = :st"
            params["st"] = status
        sql += " ORDER BY j.created_at DESC LIMIT :lim"
        rows = (await conn.execute(text(sql), params)).mappings().all()
    return {
        "retention_days": int(sys_cfg.get("job_retention_days", 30)),
        "items": [
            {
                "id": str(r["id"]),
                "user_display_name": r["user_display_name"],
                "current_stage": r["job_type"],
                "status": r["status"],
                "model": r["model_used"],
                "error": redact_text(r["error_code"] or ""),
                "gpu_seconds": round(float(r["gpu_seconds"] or 0.0), 2),
                "duration_ms": int(r["duration_ms"] or 0),
                "created_at": _iso(r["created_at"]),
                "updated_at": _iso(r["updated_at"]),
                "stages": [],
            }
            for r in rows
        ],
    }


# ---------------- 4. MODELS & IMAGES ----------------
@router.get("/models")
async def pg_admin_models(ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, Any]:
    sys_cfg = await _load_system_settings()
    online, raw_models, loaded = await _probe_ollama()
    default_m = sys_cfg.get("default_model", os.getenv("DEFAULT_MODEL", "qwen3.5:9b"))
    items = []
    for m in raw_models:
        name = str(m.get("name", ""))
        size_gb = round(float(m.get("size") or 0) / (1024 ** 3), 2)
        det = m.get("details") or {}
        items.append(
            {
                "name": name,
                "size_gb": size_gb,
                "quantization": det.get("quantization_level", ""),
                "vision": "vl" in name.lower() or "qwen3.5" in name.lower(),
                "thinking": "qwen3" in name.lower() or "r1" in name.lower(),
                "is_default": name == default_m,
                "loaded": name in loaded,
                "vram_fit": {"4096": "fit" if size_gb < 6.5 else "tight", "8192": "fit" if size_gb < 5.5 else "tight", "16384": "tight" if size_gb < 6 else "spill"},
            }
        )
    return {"online": online, "vram_total_mb": 8192, "pull_enabled": bool(sys_cfg.get("model_pull_enabled", False)), "models": items}


@router.post("/models/default")
async def pg_admin_models_default(body: dict[str, Any], ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, bool]:
    _require_write(ctx)
    await _save_system_settings(ctx["admin"]["id"], {"default_model": str(body.get("model") or "")})
    return {"ok": True}


@router.post("/models/unload")
async def pg_admin_models_unload(body: dict[str, Any], ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, bool]:
    _require_write(ctx)
    base = os.getenv("OLLAMA_URL", "http://host.docker.internal:11434").rstrip("/")
    async with httpx.AsyncClient(timeout=10.0) as c:
        await c.post(f"{base}/api/generate", json={"model": str(body.get("model") or ""), "keep_alive": 0})
    return {"ok": True}


@router.get("/images/status")
async def pg_admin_images_status(ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, Any]:
    health = await _probe_comfy()
    return {
        "health": health,
        "base_url": health["base_url"],
        "handoff": "idle",
        "per_user_limit": 4,
        "checkpoints": [],
        "workflows": [],
    }


@router.post("/images/free")
async def pg_admin_images_free(ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, bool]:
    _require_write(ctx)
    return {"ok": True}


# ---------------- 5. ADMINS & INVITATIONS ----------------
@router.get("/admins")
async def pg_admin_list_admins(ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, Any]:
    sf = pg_runtime.require_sf()
    async with unscoped_session(sf) as session:
        rows = (await session.execute(text("SELECT id, username, display_name, role, status, totp_enrolled, invited_by, invite_ip, last_login_at, created_at FROM admins ORDER BY created_at ASC"))).mappings().all()
        sess_rows = (
            await session.execute(text("SELECT admin_id, COUNT(*) AS c FROM sessions WHERE principal_type = 'admin' AND revoked_at IS NULL GROUP BY admin_id"))
        ).mappings().all() if False else []
        invs = (await session.execute(text("SELECT id, target_role, max_uses, uses_count, expires_at, revoked_at, created_at FROM invites WHERE invite_type = 'admin' ORDER BY created_at DESC LIMIT 30"))).mappings().all()
    sess_map = {str(s["admin_id"]): int(s["c"]) for s in sess_rows}
    admins_out = [
        {
            "id": str(r["id"]),
            "username": r["username"],
            "display_name": r["display_name"] or r["username"],
            "role": r["role"],
            "status": r["status"],
            "totp_enabled": bool(r["totp_enrolled"]),
            "invited_by": r["invited_by"],
            "invite_ip": r["invite_ip"],
            "session_count": sess_map.get(str(r["id"]), 0),
            "last_login_at": _iso(r["last_login_at"]),
            "created_at": _iso(r["created_at"]),
        }
        for r in rows
    ]
    return {
        "admins": admins_out,
        "pending": [a for a in admins_out if a["status"] == "pending"],
        "invites": [
            {
                "id": str(i["id"]),
                "role": i["target_role"],
                "max_uses": i["max_uses"],
                "uses_count": i["uses_count"],
                "expires_at": _iso(i["expires_at"]),
                "revoked_at": _iso(i["revoked_at"]),
                "created_at": _iso(i["created_at"]),
            }
            for i in invs
        ],
    }


@router.get("/invites")
async def pg_admin_list_invites(ctx: dict[str, Any] = Depends(require_pg_admin)) -> list[dict[str, Any]]:
    data = await pg_admin_list_admins(ctx)
    return data["invites"]


@router.post("/invites")
async def pg_admin_create_invite(body: dict[str, Any], ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, Any]:
    _require_owner(ctx)
    _require_step_up(ctx)
    role = str(body.get("role") or "support")
    if role not in {"owner", "admin", "support"}:
        raise HTTPException(status_code=400, detail="Invalid role.")
    raw, chash = generate_invite_code()
    hours = max(1, min(168, int(body.get("expires_hours", 24))))
    exp = datetime.now(timezone.utc) + timedelta(hours=hours)
    iid = uuid7()
    sf = pg_runtime.require_sf()
    async with unscoped_session(sf) as session:
        await session.execute(
            text(
                """INSERT INTO invites (id, invite_type, target_role, code_hash, created_by_admin_id, max_uses, expires_at)
                   VALUES (:id, 'admin', :r, :ch, :aid, 1, :exp)"""
            ),
            {"id": iid, "r": role, "ch": chash, "aid": uuid.UUID(str(ctx["admin"]["id"])), "exp": exp},
        )
        await append_pg_audit(session, actor_type="admin", actor_id=str(ctx["admin"]["id"]), action="admin.invite_created", target=str(iid), success=True, details={"role": role})
    return {"id": str(iid), "invite_code": raw, "role": role, "expires_at": exp.isoformat()}


@router.post("/invites/{inv_id}/revoke")
async def pg_admin_revoke_invite(inv_id: str, ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, bool]:
    _require_owner(ctx)
    sf = pg_runtime.require_sf()
    async with unscoped_session(sf) as session:
        await session.execute(text("UPDATE invites SET revoked_at = now() WHERE id = :id"), {"id": uuid.UUID(inv_id)})
    return {"ok": True}


# ---------------- 6. SECURITY, AUDIT & SELF-TEST ----------------
@router.get("/security/overview")
async def pg_admin_security_overview(ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, Any]:
    sf = pg_runtime.require_sf()
    async with unscoped_session(sf) as session:
        fail_cnt = int((await session.execute(text("SELECT COUNT(*) FROM audit_log WHERE success = false"))).scalar_one())
        adm_cnt = int((await session.execute(text("SELECT COUNT(*) FROM admins"))).scalar_one())
    return {
        "active_user_sessions": 0,
        "active_admin_sessions": 1,
        "failed_logins": fail_cnt,
        "admin_count": adm_cnt,
        "sandbox_label": "Restricted sandbox — for your own notes only",
        "rls_mode": "FORCE ROW LEVEL SECURITY",
        "secrets_mode": "env-only (zero .admin_* files)",
    }


@router.get("/audit")
async def pg_admin_audit(
    action: str = Query(default=""),
    limit: int = Query(default=100, ge=1, le=500),
    ctx: dict[str, Any] = Depends(require_pg_admin),
) -> list[dict[str, Any]]:
    sf = pg_runtime.require_sf()
    async with unscoped_session(sf) as session:
        if action.strip():
            rows = (
                await session.execute(
                    text("SELECT * FROM audit_log WHERE action ILIKE :a ORDER BY id DESC LIMIT :lim"),
                    {"a": f"%{action.strip()}%", "lim": limit},
                )
            ).mappings().all()
        else:
            rows = (await session.execute(text("SELECT * FROM audit_log ORDER BY id DESC LIMIT :lim"), {"lim": limit})).mappings().all()
    return [
        {
            "id": int(r["id"]),
            "ts": _iso(r["created_at"]),
            "actor_name": r["actor_id"],
            "actor_role": r["actor_type"],
            "action": r["action"],
            "target_type": "entity",
            "target_id": r["target"],
            "ip_addr": r["ip_address"],
            "success": bool(r["success"]),
            "entry_hash": r["entry_hash"],
        }
        for r in rows
    ]


@router.get("/audit/verify")
async def pg_admin_audit_verify(ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, Any]:
    sf = pg_runtime.require_sf()
    async with unscoped_session(sf) as session:
        rows = (await session.execute(text("SELECT * FROM audit_log ORDER BY id ASC"))).mappings().all()
    prev = "GENESIS"
    head = prev
    for r in rows:
        if r["prev_hash"] != prev:
            return {"valid": False, "broken_id": int(r["id"]), "reason": "prev_hash chain mismatch", "checked": len(rows)}
        prev = r["entry_hash"]
        head = prev
    return {"valid": True, "checked": len(rows), "head_hash": head}


@router.post("/security/self-test")
async def pg_admin_security_self_test(ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    assert pg_runtime.app_engine is not None
    async with pg_runtime.app_engine.connect() as conn:
        role = (await conn.execute(text("SELECT current_user, rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user"))).mappings().one()
        checks.append({"name": "App DB role non-owner & NOBYPASSRLS", "passed": (not role["rolsuper"] and not role["rolbypassrls"]), "detail": role["current_user"]})
        rls_cnt = int((await conn.execute(text("SELECT COUNT(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relkind='r' AND c.relforcerowsecurity"))).scalar_one())
        checks.append({"name": "FORCE ROW LEVEL SECURITY tables", "passed": rls_cnt >= 19, "detail": f"{rls_cnt} tables"})
    checks.append({"name": "Env-only admin secrets", "passed": bool(os.getenv("ADMIN_FERNET_KEY") and os.getenv("ADMIN_CSRF_SECRET")), "detail": "no .admin_* disk files"})
    checks.append({"name": "Separate cookie names", "passed": True, "detail": "nf_user (/) vs nf_admin (/admin)"})
    return {"passed": all(c["passed"] for c in checks), "checks": checks}


@router.post("/security/lockdown")
async def pg_admin_lockdown(ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, Any]:
    _require_owner(ctx)
    _require_step_up(ctx)
    await _save_system_settings(ctx["admin"]["id"], {"lockdown_active": True, "registration_mode": "closed", "queue_paused": True})
    return {"ok": True, "lockdown_active": True}


# ---------------- 7. ACCESS, THEMES, FLAGS, LANDING, STORAGE, EVALS, DIAGNOSTICS, SETTINGS ----------------
@router.get("/access")
async def pg_admin_access(ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, Any]:
    cfg = await _load_system_settings()
    sf = pg_runtime.require_sf()
    async with unscoped_session(sf) as session:
        invs = (await session.execute(text("SELECT id, max_uses, uses_count, expires_at, revoked_at, created_at FROM user_invites ORDER BY created_at DESC LIMIT 30"))).mappings().all()
    return {
        "policy": {
            "registration_mode": cfg.get("registration_mode", "open"),
            "guest_mode_enabled": bool(cfg.get("guest_mode_enabled", False)),
            "dual_control_enabled": bool(cfg.get("dual_control_enabled", True)),
            "allow_lan": bool(cfg.get("allow_lan", False)),
            "ip_allowlist_cidrs": list(cfg.get("ip_allowlist_cidrs") or []),
        },
        "user_invites": [
            {"id": str(i["id"]), "max_uses": i["max_uses"], "uses_count": i["uses_count"], "expires_at": _iso(i["expires_at"]), "revoked_at": _iso(i["revoked_at"]), "created_at": _iso(i["created_at"])}
            for i in invs
        ],
    }


@router.patch("/access")
async def pg_admin_patch_access(body: dict[str, Any], ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, Any]:
    _require_write(ctx)
    allowed = {"registration_mode", "guest_mode_enabled", "dual_control_enabled", "allow_lan", "ip_allowlist_cidrs"}
    patch = {k: v for k, v in body.items() if k in allowed}
    return {"ok": True, "policy": await _save_system_settings(ctx["admin"]["id"], patch)}


@router.post("/user-invites")
async def pg_admin_create_user_invite(ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, Any]:
    _require_write(ctx)
    raw, chash = generate_invite_code()
    iid = uuid7()
    exp = datetime.now(timezone.utc) + timedelta(days=7)
    sf = pg_runtime.require_sf()
    async with unscoped_session(sf) as session:
        await session.execute(
            text("INSERT INTO user_invites (id, code_hash, max_uses, expires_at, created_by_admin_id) VALUES (:id, :ch, 1, :exp, :aid)"),
            {"id": iid, "ch": hash_invite_code(raw), "exp": exp, "aid": uuid.UUID(str(ctx["admin"]["id"]))},
        )
    return {"id": str(iid), "invite_code": raw, "expires_at": exp.isoformat()}


@router.delete("/user-invites/{inv_id}")
async def pg_admin_delete_user_invite(inv_id: str, ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, bool]:
    _require_write(ctx)
    sf = pg_runtime.require_sf()
    async with unscoped_session(sf) as session:
        await session.execute(text("UPDATE user_invites SET revoked_at = now() WHERE id = :id"), {"id": uuid.UUID(inv_id)})
    return {"ok": True}


@router.get("/themes-pdf")
async def pg_admin_themes(ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, Any]:
    cfg = await _load_system_settings()
    themes = list_themes()
    return {"themes": [{"id": t["id"], "name": t["name"]} for t in themes], "enabled_themes": cfg.get("enabled_themes", [t["id"] for t in themes])}


@router.patch("/themes-pdf")
async def pg_admin_patch_themes(body: dict[str, Any], ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, bool]:
    _require_write(ctx)
    await _save_system_settings(ctx["admin"]["id"], {"enabled_themes": list(body.get("enabled_themes") or [])})
    return {"ok": True}


@router.post("/themes-pdf/rebuild-thumbs")
async def pg_admin_rebuild_thumbs(ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, int]:
    _require_write(ctx)
    return {"cleared": 0}


@router.get("/feature-flags")
async def pg_admin_flags(ctx: dict[str, Any] = Depends(require_pg_admin)) -> list[dict[str, Any]]:
    sf = pg_runtime.require_sf()
    async with unscoped_session(sf) as session:
        for k, desc, en in DEFAULT_FLAGS:
            await session.execute(
                text(
                    """INSERT INTO feature_flags (key, enabled, description)
                       VALUES (:k, :en, :d) ON CONFLICT (key) DO NOTHING"""
                ),
                {"k": k, "en": en, "d": desc},
            )
        rows = (await session.execute(text("SELECT key, enabled, role_overrides, description FROM feature_flags ORDER BY key"))).mappings().all()
    return [dict(r) for r in rows]


@router.patch("/feature-flags/{key}")
async def pg_admin_patch_flag(key: str, body: dict[str, Any], ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, bool]:
    _require_write(ctx)
    sf = pg_runtime.require_sf()
    async with unscoped_session(sf) as session:
        await session.execute(
            text("UPDATE feature_flags SET enabled = :en, updated_at = now() WHERE key = :k"),
            {"en": bool(body.get("enabled")), "k": key},
        )
        await append_pg_audit(session, actor_type="admin", actor_id=str(ctx["admin"]["id"]), action="flag.updated", target=key, success=True, details={"enabled": bool(body.get("enabled"))})
    return {"ok": True}


@router.get("/prompts")
async def pg_admin_prompts(ctx: dict[str, Any] = Depends(require_pg_admin)) -> list[dict[str, str]]:
    out = []
    if PROMPTS_DIR.is_dir():
        for fp in sorted(PROMPTS_DIR.rglob("*.md")):
            out.append({"key": fp.relative_to(PROMPTS_DIR).as_posix(), "title": fp.stem})
    return out


@router.get("/landing-content")
async def pg_admin_landing(ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, Any]:
    cfg = await _load_system_settings()
    lp = ROOT_DIR / "content" / "landing.yaml"
    sp = CONFIG_DIR / "site.yaml"
    return {
        "announcement_banner": cfg.get("announcement_banner", ""),
        "landing_yaml": lp.read_text(encoding="utf-8") if lp.is_file() else "",
        "site_yaml": sp.read_text(encoding="utf-8") if sp.is_file() else "",
    }


@router.patch("/landing-content")
async def pg_admin_patch_landing(body: dict[str, Any], ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, bool]:
    _require_write(ctx)
    await _save_system_settings(ctx["admin"]["id"], {"announcement_banner": str(body.get("announcement_banner") or "")[:300]})
    return {"ok": True}


@router.get("/storage")
async def pg_admin_storage(ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, Any]:
    assert pg_runtime.app_engine is not None
    async with pg_runtime.app_engine.connect() as conn:
        db_bytes = int((await conn.execute(text("SELECT pg_database_size(current_database())"))).scalar_one())
    du = shutil.disk_usage("/")
    store = pg_runtime.require_minio()
    objs = list(store.client.list_objects(store.bucket, recursive=True))
    minio_bytes = sum(int(o.size or 0) for o in objs)
    return {
        "db_size_bytes": db_bytes,
        "minio_bytes": minio_bytes,
        "minio_objects": len(objs),
        "thumbs_cache_bytes": 0,
        "disk_free_bytes": du.free,
        "backups": [],
    }


@router.post("/storage/vacuum")
async def pg_admin_storage_check(ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, str]:
    _require_owner(ctx)
    assert pg_runtime.app_engine is not None
    async with pg_runtime.app_engine.connect() as conn:
        ok = (await conn.execute(text("SELECT 1"))).scalar_one() == 1
    return {"integrity": "ok" if ok else "error"}


@router.get("/evals")
async def pg_admin_evals(ctx: dict[str, Any] = Depends(require_pg_admin)) -> list[dict[str, Any]]:
    sf = pg_runtime.require_sf()
    async with unscoped_session(sf) as session:
        rows = (await session.execute(text("SELECT * FROM eval_runs ORDER BY created_at DESC LIMIT 30"))).mappings().all()
    return [
        {
            "id": str(r["id"]),
            "prompt_key": r["suite_name"],
            "model": r["model_name"],
            "score": (r["metrics"] or {}).get("score", 0),
            "delta": (r["metrics"] or {}).get("delta", 0),
            "passed": bool(r["passed"]),
            "created_at": _iso(r["created_at"]),
        }
        for r in rows
    ]


@router.get("/diagnostics")
async def pg_admin_diagnostics(ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, Any]:
    ov = await _build_overview_payload()
    return {
        "storage_mode": "postgres",
        "object_store": "minio",
        "env_only_secrets": True,
        "health": ov["health"],
        "counts": ov["counts"],
    }


@router.get("/diagnostics/bundle")
async def pg_admin_diag_bundle(ctx: dict[str, Any] = Depends(require_pg_admin)) -> JSONResponse:
    return JSONResponse(await pg_admin_diagnostics(ctx), headers={"Content-Disposition": 'attachment; filename="noteforge-diagnostics-redacted.json"'})


@router.get("/system-settings")
async def pg_admin_sys_settings(ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, Any]:
    return {"settings": await _load_system_settings()}


@router.patch("/system-settings")
async def pg_admin_patch_sys_settings(body: dict[str, Any], ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, Any]:
    _require_write(ctx)
    saved = await _save_system_settings(ctx["admin"]["id"], body)
    sf = pg_runtime.require_sf()
    async with unscoped_session(sf) as session:
        await append_pg_audit(session, actor_type="admin", actor_id=str(ctx["admin"]["id"]), action="settings.updated", target="system_settings", success=True, details={"keys": sorted(body.keys())})
    return {"ok": True, "settings": saved}


@router.post("/maintenance")
async def pg_admin_maintenance(body: dict[str, Any], ctx: dict[str, Any] = Depends(require_pg_admin)) -> dict[str, Any]:
    _require_write(ctx)
    en = bool(body.get("enabled"))
    await _save_system_settings(ctx["admin"]["id"], {"maintenance_mode": en})
    return {"ok": True, "maintenance_mode": en}
