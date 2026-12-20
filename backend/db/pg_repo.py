"""RLS-aware PostgreSQL repository layer for NoteForge Pro.

Every per-user method executes inside `user_scoped_session(...)`, which binds
`set_config('app.current_user_id', :uid, true)` inside the transaction so
PostgreSQL FORCE ROW LEVEL SECURITY enforces tenant isolation at the database level.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.db.engine import unscoped_session, user_scoped_session
from backend.db.uuids import uuid7


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _pepper() -> bytes:
    val = (os.getenv("SESSION_PEPPER") or os.getenv("SECRET_KEY") or "").strip()
    if not val:
        raise RuntimeError("SESSION_PEPPER or SECRET_KEY environment variable is required.")
    return val.encode("utf-8")


def hash_session_token(raw_token: str) -> str:
    return hmac.new(_pepper(), raw_token.encode("utf-8"), hashlib.sha256).hexdigest()


def sign_user_csrf(session_id: str, session_csrf_secret: str) -> str:
    msg = f"user:{session_id}:{session_csrf_secret}".encode("utf-8")
    key = (os.getenv("SECRET_KEY") or "").encode("utf-8")
    return hmac.new(key, msg, hashlib.sha256).hexdigest()


def _parse_uuid(val: str | uuid.UUID | None) -> uuid.UUID | None:
    if val is None:
        return None
    if isinstance(val, uuid.UUID):
        return val
    try:
        return uuid.UUID(str(val))
    except (ValueError, TypeError):
        return None


def _iso(dt: Any) -> str | None:
    if dt is None:
        return None
    if isinstance(dt, datetime):
        return dt.isoformat()
    return str(dt)


def _chain_hash(
    prev_hash: str,
    actor_type: str,
    actor_id: str,
    action: str,
    target: str,
    details: dict[str, Any],
) -> str:
    payload = f"{prev_hash}|{actor_type}|{actor_id}|{action}|{target}|{json.dumps(details, sort_keys=True)}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


async def append_pg_audit(
    session: AsyncSession,
    *,
    actor_type: str,
    actor_id: str,
    action: str,
    target: str = "",
    ip_address: str = "",
    success: bool = True,
    details: dict[str, Any] | None = None,
) -> None:
    det = details or {}
    prev = (
        await session.execute(text("SELECT entry_hash FROM audit_log ORDER BY id DESC LIMIT 1"))
    ).scalar_one_or_none() or "GENESIS"
    entry_hash = _chain_hash(prev, actor_type, actor_id, action, target, det)
    await session.execute(
        text(
            """INSERT INTO audit_log
               (actor_type, actor_id, action, target, ip_address, success, details, prev_hash, entry_hash)
               VALUES (:atype, :aid, :act, :tgt, :ip, :ok, CAST(:det AS jsonb), :ph, :eh)"""
        ),
        {
            "atype": actor_type,
            "aid": str(actor_id)[:64],
            "act": action[:120],
            "tgt": str(target)[:120],
            "ip": str(ip_address)[:64],
            "ok": bool(success),
            "det": json.dumps(det),
            "ph": prev,
            "eh": entry_hash,
        },
    )


async def create_pg_session(
    sf: async_sessionmaker[AsyncSession],
    *,
    principal_type: str,
    principal_id: str | uuid.UUID,
    ip_address: str,
    user_agent: str,
    idle_timeout_s: int,
    abs_timeout_s: int,
    remember_me: bool = False,
    step_up_s: int = 0,
) -> tuple[str, dict[str, Any]]:
    raw_token = secrets.token_urlsafe(32)
    th = hash_session_token(raw_token)
    sid = uuid7()
    csrf_secret = secrets.token_hex(24)
    now = utc_now()
    idle_exp = now + timedelta(seconds=idle_timeout_s)
    abs_exp = now + timedelta(seconds=abs_timeout_s)
    step_up_until = now + timedelta(seconds=step_up_s) if step_up_s > 0 else None
    pid = uuid.UUID(str(principal_id))
    user_id = pid if principal_type == "user" else None
    admin_id = pid if principal_type == "admin" else None

    async with unscoped_session(sf) as session:
        if principal_type == "admin":
            await session.execute(text("SELECT set_config('app.current_admin_id', :pid, true)"), {"pid": str(pid)})
        else:
            await session.execute(text("SELECT set_config('app.current_user_id', :pid, true)"), {"pid": str(pid)})
        await session.execute(
            text(
                """INSERT INTO sessions
                   (id, user_id, admin_id, principal_type, token_hash, ip_address, user_agent,
                    csrf_token, remember_me, step_up_until, idle_expires_at, expires_at, last_seen_at)
                   VALUES (:id, :uid, :aid, :pt, :th, :ip, :ua, :csrf, :rem, :su, :idle, :exp, :now)"""
            ),
            {
                "id": sid,
                "uid": user_id,
                "aid": admin_id,
                "pt": principal_type,
                "th": th,
                "ip": ip_address[:64],
                "ua": (user_agent or "")[:256],
                "csrf": csrf_secret,
                "rem": bool(remember_me),
                "su": step_up_until,
                "idle": idle_exp,
                "exp": abs_exp,
                "now": now,
            },
        )
    return raw_token, {
        "id": str(sid),
        "principal_type": principal_type,
        "principal_id": str(pid),
        "csrf_secret": csrf_secret,
        "idle_expires_at": idle_exp.isoformat(),
        "expires_at": abs_exp.isoformat(),
        "step_up_until": step_up_until.isoformat() if step_up_until else None,
    }


async def lookup_pg_session(
    sf: async_sessionmaker[AsyncSession],
    *,
    raw_token: str | None,
    principal_type: str,
    extend_idle_s: int,
) -> dict[str, Any] | None:
    if not raw_token:
        return None
    th = hash_session_token(raw_token)
    now = utc_now()
    async with unscoped_session(sf) as session:
        # Scoped strictly to this single hashed cookie token under FORCE RLS
        await session.execute(text("SELECT set_config('app.current_session_token_hash', :th, true)"), {"th": th})
        row = (
            await session.execute(
                text(
                    """SELECT * FROM sessions
                       WHERE token_hash = :th AND principal_type = :pt AND revoked_at IS NULL"""
                ),
                {"th": th, "pt": principal_type},
            )
        ).mappings().first()
        if not row:
            return None
        if principal_type == "admin" and row.get("admin_id"):
            await session.execute(text("SELECT set_config('app.current_admin_id', :pid, true)"), {"pid": str(row["admin_id"])})
        elif principal_type == "user" and row.get("user_id"):
            await session.execute(text("SELECT set_config('app.current_user_id', :pid, true)"), {"pid": str(row["user_id"])})
        if now >= row["expires_at"] or now >= row["idle_expires_at"]:
            await session.execute(
                text("UPDATE sessions SET revoked_at = :now WHERE id = :id"),
                {"now": now, "id": row["id"]},
            )
            return None
        new_idle = min(row["expires_at"], now + timedelta(seconds=extend_idle_s))
        await session.execute(
            text("UPDATE sessions SET last_seen_at = :now, idle_expires_at = :idle WHERE id = :id"),
            {"now": now, "idle": new_idle, "id": row["id"]},
        )
        return dict(row)


async def revoke_pg_session(
    sf: async_sessionmaker[AsyncSession],
    *,
    raw_token: str | None,
    principal_type: str,
) -> None:
    if not raw_token:
        return
    th = hash_session_token(raw_token)
    async with unscoped_session(sf) as session:
        await session.execute(text("SELECT set_config('app.current_session_token_hash', :th, true)"), {"th": th})
        row = (
            await session.execute(
                text("SELECT id, user_id, admin_id FROM sessions WHERE token_hash = :th AND principal_type = :pt"),
                {"th": th, "pt": principal_type},
            )
        ).mappings().first()
        if not row:
            return
        if principal_type == "admin" and row.get("admin_id"):
            await session.execute(text("SELECT set_config('app.current_admin_id', :pid, true)"), {"pid": str(row["admin_id"])})
        elif principal_type == "user" and row.get("user_id"):
            await session.execute(text("SELECT set_config('app.current_user_id', :pid, true)"), {"pid": str(row["user_id"])})
        await session.execute(
            text("UPDATE sessions SET revoked_at = now() WHERE id = :id"),
            {"id": row["id"]},
        )


class PgUserRepo:
    """Strictly user-scoped PostgreSQL repository (every query runs under FORCE RLS)."""

    def __init__(self, sf: async_sessionmaker[AsyncSession], user_id: str | uuid.UUID) -> None:
        self.sf = sf
        self.user_id = str(uuid.UUID(str(user_id)))
        self.user_uuid = uuid.UUID(self.user_id)

    def _project_dict(self, r: Any) -> dict[str, Any]:
        return {
            "id": str(r["id"]),
            "user_id": str(r["user_id"]),
            "customer_id": str(r["user_id"]),
            "title": r["title"],
            "folder": r["folder"],
            "tags": list(r["tags"]) if isinstance(r["tags"], list) else [],
            "note_mode": r["note_mode"],
            "cs_domain": r["cs_domain"],
            "theme": r["theme"],
            "language": r["language"],
            "word_count": int(r.get("word_count") or 0),
            "page_count": r.get("page_count"),
            "created_at": _iso(r["created_at"]),
            "updated_at": _iso(r["updated_at"]),
        }

    async def list_projects(self, search: str | None = None) -> list[dict[str, Any]]:
        async with user_scoped_session(self.sf, self.user_id) as session:
            if search and search.strip():
                rows = (
                    await session.execute(
                        text(
                            """SELECT p.*, COALESCE(d.word_count, 0) AS word_count, d.page_count
                               FROM projects p
                               LEFT JOIN documents d ON d.project_id = p.id
                               WHERE p.deleted_at IS NULL
                                 AND (p.title ILIKE :q OR d.search_tsv @@ plainto_tsquery('english', :raw))
                               ORDER BY p.updated_at DESC"""
                        ),
                        {"q": f"%{search.strip()}%", "raw": search.strip()},
                    )
                ).mappings().all()
            else:
                rows = (
                    await session.execute(
                        text(
                            """SELECT p.*, COALESCE(d.word_count, 0) AS word_count, d.page_count
                               FROM projects p
                               LEFT JOIN documents d ON d.project_id = p.id
                               WHERE p.deleted_at IS NULL
                               ORDER BY p.updated_at DESC"""
                        )
                    )
                ).mappings().all()
            return [self._project_dict(r) for r in rows]

    async def _unique_title(
        self,
        session: AsyncSession,
        desired: str,
        *,
        exclude_project_id: uuid.UUID | None = None,
    ) -> str:
        base = (desired or "Untitled Notes").strip()[:220] or "Untitled Notes"
        params: dict[str, Any] = {}
        extra = ""
        if exclude_project_id is not None:
            extra = "AND id <> :excl"
            params["excl"] = exclude_project_id
        rows = (
            await session.execute(
                text(f"SELECT title FROM projects WHERE deleted_at IS NULL {extra}"),
                params,
            )
        ).scalars().all()
        existing = {str(t).strip().lower() for t in rows}
        if base.lower() not in existing:
            return base
        n = 2
        while f"{base} ({n})".lower() in existing:
            n += 1
        return f"{base} ({n})"[:240]

    async def create_project(
        self,
        *,
        title: str,
        folder: str = "General",
        note_mode: str = "auto",
        cs_domain: str | None = None,
        theme: str = "auto",
        language: str = "auto",
        tags: list[str] | None = None,
    ) -> dict[str, Any]:
        pid = uuid7()
        did = uuid7()
        async with user_scoped_session(self.sf, self.user_id) as session:
            clean_title = await self._unique_title(session, title)
            row = (
                await session.execute(
                    text(
                        """INSERT INTO projects
                           (id, user_id, title, folder, tags, note_mode, cs_domain, theme, language)
                           VALUES (:id, :uid, :title, :folder, CAST(:tags AS jsonb), :mode, :domain, :theme, :lang)
                           RETURNING *"""
                    ),
                    {
                        "id": pid,
                        "uid": self.user_uuid,
                        "title": clean_title,
                        "folder": folder[:120],
                        "tags": json.dumps(tags or []),
                        "mode": note_mode[:64],
                        "domain": cs_domain[:64] if cs_domain else None,
                        "theme": theme[:64],
                        "lang": language[:32],
                    },
                )
            ).mappings().one()
            await session.execute(
                text(
                    """INSERT INTO documents (id, user_id, project_id, markdown, word_count, provenance_state)
                       VALUES (:id, :uid, :pid, '', 0, 'empty')"""
                ),
                {"id": did, "uid": self.user_uuid, "pid": pid},
            )
            d = dict(row)
            d["word_count"] = 0
            d["page_count"] = None
            return self._project_dict(d)

    async def get_project(self, project_id: str) -> dict[str, Any] | None:
        pid = _parse_uuid(project_id)
        if not pid:
            return None
        async with user_scoped_session(self.sf, self.user_id) as session:
            row = (
                await session.execute(
                    text(
                        """SELECT p.*, COALESCE(d.word_count, 0) AS word_count, d.page_count
                           FROM projects p
                           LEFT JOIN documents d ON d.project_id = p.id
                           WHERE p.id = :pid AND p.deleted_at IS NULL"""
                    ),
                    {"pid": pid},
                )
            ).mappings().first()
            if not row:
                return None
            return self._project_dict(row)

    async def get_project_bundle(self, project_id: str) -> dict[str, Any] | None:
        pid = _parse_uuid(project_id)
        if not pid:
            return None
        async with user_scoped_session(self.sf, self.user_id) as session:
            proj = (
                await session.execute(
                    text("SELECT * FROM projects WHERE id = :pid AND deleted_at IS NULL"),
                    {"pid": pid},
                )
            ).mappings().first()
            if not proj:
                return None
            doc = (
                await session.execute(
                    text("SELECT * FROM documents WHERE project_id = :pid"),
                    {"pid": pid},
                )
            ).mappings().first()
            msgs = (
                await session.execute(
                    text("SELECT * FROM messages WHERE project_id = :pid ORDER BY created_at ASC"),
                    {"pid": pid},
                )
            ).mappings().all()
            srcs = (
                await session.execute(
                    text("SELECT * FROM sources WHERE project_id = :pid ORDER BY created_at ASC"),
                    {"pid": pid},
                )
            ).mappings().all()
            pdict = dict(proj)
            pdict["word_count"] = int(doc["word_count"]) if doc else 0
            pdict["page_count"] = doc["page_count"] if doc else None
            return {
                "project": self._project_dict(pdict),
                "document": {
                    "project_id": str(pid),
                    "markdown": doc["markdown"] if doc else "",
                    "word_count": int(doc["word_count"]) if doc else 0,
                    "page_count": doc["page_count"] if doc else None,
                    "provenance_state": doc["provenance_state"] if doc else "empty",
                    "updated_at": _iso(doc["updated_at"]) if doc else None,
                },
                "messages": [
                    {
                        "id": str(m["id"]),
                        "project_id": str(m["project_id"]),
                        "role": m["role"],
                        "content": m["content"],
                        "model": m["model"],
                        "stats": m["stats"] or {},
                        "created_at": _iso(m["created_at"]),
                    }
                    for m in msgs
                ],
                "sources": [
                    {
                        "id": str(s["id"]),
                        "project_id": str(s["project_id"]),
                        "object_id": str(s["object_id"]) if s["object_id"] else None,
                        "filename": s["filename"],
                        "source_type": s["source_type"],
                        "mime_type": s["mime_type"],
                        "size_bytes": int(s["size_bytes"] or 0),
                        "include_mode": s["include_mode"],
                        "caption": s["caption"],
                        "created_at": _iso(s["created_at"]),
                    }
                    for s in srcs
                ],
            }

    async def update_project(self, project_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
        pid = _parse_uuid(project_id)
        if not pid:
            return None
        allowed = {"title", "folder", "note_mode", "cs_domain", "theme", "language", "tags"}
        sets: list[str] = ["updated_at = now()"]
        params: dict[str, Any] = {"pid": pid}
        for k, v in patch.items():
            if k not in allowed or v is None:
                continue
            if k == "tags":
                sets.append("tags = CAST(:tags AS jsonb)")
                params["tags"] = json.dumps(v)
            else:
                sets.append(f"{k} = :{k}")
                params[k] = str(v)
        async with user_scoped_session(self.sf, self.user_id) as session:
            if "title" in patch and patch["title"] is not None:
                params["title"] = await self._unique_title(
                    session, str(patch["title"]), exclude_project_id=pid
                )
            row = (
                await session.execute(
                    text(f"UPDATE projects SET {', '.join(sets)} WHERE id = :pid AND deleted_at IS NULL RETURNING *"),
                    params,
                )
            ).mappings().first()
            if not row:
                return None
            doc = (
                await session.execute(text("SELECT word_count, page_count FROM documents WHERE project_id = :pid"), {"pid": pid})
            ).mappings().first()
            d = dict(row)
            d["word_count"] = int(doc["word_count"]) if doc else 0
            d["page_count"] = doc["page_count"] if doc else None
            return self._project_dict(d)

    async def delete_project(self, project_id: str) -> list[str] | None:
        """Delete project + return owned MinIO object keys to remove."""
        pid = _parse_uuid(project_id)
        if not pid:
            return None
        async with user_scoped_session(self.sf, self.user_id) as session:
            exists = (
                await session.execute(text("SELECT id FROM projects WHERE id = :pid"), {"pid": pid})
            ).first()
            if not exists:
                return None
            keys = [
                r[0]
                for r in (
                    await session.execute(text("SELECT object_key FROM objects WHERE project_id = :pid"), {"pid": pid})
                ).all()
            ]
            await session.execute(text("DELETE FROM projects WHERE id = :pid"), {"pid": pid})
            return keys

    async def save_document(
        self,
        project_id: str,
        markdown: str,
        *,
        summary: str = "Saved edit",
        page_count: int | None = None,
        provenance_state: str = "general_knowledge",
    ) -> dict[str, Any] | None:
        pid = _parse_uuid(project_id)
        if not pid:
            return None
        wc = len((markdown or "").split())
        async with user_scoped_session(self.sf, self.user_id) as session:
            exists = (
                await session.execute(text("SELECT id FROM projects WHERE id = :pid AND deleted_at IS NULL"), {"pid": pid})
            ).first()
            if not exists:
                return None
            doc = (
                await session.execute(
                    text(
                        """INSERT INTO documents (id, user_id, project_id, markdown, word_count, page_count, provenance_state)
                           VALUES (:did, :uid, :pid, :md, :wc, :pc, :prov)
                           ON CONFLICT (project_id) DO UPDATE
                             SET markdown = EXCLUDED.markdown,
                                 word_count = EXCLUDED.word_count,
                                 page_count = COALESCE(EXCLUDED.page_count, documents.page_count),
                                 provenance_state = EXCLUDED.provenance_state,
                                 updated_at = now()
                           RETURNING *"""
                    ),
                    {
                        "did": uuid7(),
                        "uid": self.user_uuid,
                        "pid": pid,
                        "md": markdown,
                        "wc": wc,
                        "pc": page_count,
                        "prov": provenance_state[:32],
                    },
                )
            ).mappings().one()
            await session.execute(
                text(
                    """INSERT INTO versions (id, user_id, project_id, markdown, summary, page_count)
                       VALUES (:vid, :uid, :pid, :md, :sum, :pc)"""
                ),
                {"vid": uuid7(), "uid": self.user_uuid, "pid": pid, "md": markdown, "sum": summary[:240], "pc": page_count},
            )
            await session.execute(text("UPDATE projects SET updated_at = now() WHERE id = :pid"), {"pid": pid})
            return {
                "project_id": str(pid),
                "markdown": doc["markdown"],
                "word_count": int(doc["word_count"]),
                "page_count": doc["page_count"],
                "provenance_state": doc["provenance_state"],
                "updated_at": _iso(doc["updated_at"]),
            }

    async def add_message(
        self,
        project_id: str,
        *,
        role: str,
        content: str,
        model: str | None = None,
        stats: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        pid = _parse_uuid(project_id)
        if not pid:
            return None
        mid = uuid7()
        async with user_scoped_session(self.sf, self.user_id) as session:
            exists = (
                await session.execute(text("SELECT id FROM projects WHERE id = :pid"), {"pid": pid})
            ).first()
            if not exists:
                return None
            row = (
                await session.execute(
                    text(
                        """INSERT INTO messages (id, user_id, project_id, role, content, model, stats)
                           VALUES (:id, :uid, :pid, :role, :content, :model, CAST(:stats AS jsonb))
                           RETURNING *"""
                    ),
                    {
                        "id": mid,
                        "uid": self.user_uuid,
                        "pid": pid,
                        "role": role,
                        "content": content,
                        "model": model,
                        "stats": json.dumps(stats or {}),
                    },
                )
            ).mappings().one()
            return {
                "id": str(row["id"]),
                "project_id": str(row["project_id"]),
                "role": row["role"],
                "content": row["content"],
                "model": row["model"],
                "stats": row["stats"] or {},
                "created_at": _iso(row["created_at"]),
            }

    async def list_messages(self, project_id: str) -> list[dict[str, Any]] | None:
        pid = _parse_uuid(project_id)
        if not pid:
            return None
        async with user_scoped_session(self.sf, self.user_id) as session:
            exists = (await session.execute(text("SELECT id FROM projects WHERE id = :pid"), {"pid": pid})).first()
            if not exists:
                return None
            rows = (
                await session.execute(
                    text("SELECT * FROM messages WHERE project_id = :pid ORDER BY created_at ASC"),
                    {"pid": pid},
                )
            ).mappings().all()
            return [
                {
                    "id": str(r["id"]),
                    "project_id": str(r["project_id"]),
                    "role": r["role"],
                    "content": r["content"],
                    "model": r["model"],
                    "stats": r["stats"] or {},
                    "created_at": _iso(r["created_at"]),
                }
                for r in rows
            ]

    async def record_object(
        self,
        *,
        project_id: str,
        bucket: str,
        object_key: str,
        filename: str,
        content_type: str,
        size_bytes: int,
        sha256: str,
        kind: str = "upload",
        is_temp: bool = False,
    ) -> dict[str, Any]:
        pid = uuid.UUID(str(project_id))
        oid = uuid7()
        async with user_scoped_session(self.sf, self.user_id) as session:
            row = (
                await session.execute(
                    text(
                        """INSERT INTO objects
                           (id, user_id, project_id, bucket, object_key, filename, original_name, content_type, size_bytes, sha256, kind, is_temp)
                           VALUES (:id, :uid, :pid, :bucket, :key, :fn, :orig, :ct, :sz, :sha, :kind, :tmp)
                           RETURNING *"""
                    ),
                    {
                        "id": oid,
                        "uid": self.user_uuid,
                        "pid": pid,
                        "bucket": bucket,
                        "key": object_key,
                        "fn": filename[:255],
                        "orig": filename[:255],
                        "ct": content_type[:120],
                        "sz": int(size_bytes),
                        "sha": sha256[:64],
                        "kind": kind[:32],
                        "tmp": bool(is_temp),
                    },
                )
            ).mappings().one()
            return {
                "id": str(row["id"]),
                "project_id": str(row["project_id"]),
                "object_key": row["object_key"],
                "filename": row["filename"],
                "content_type": row["content_type"],
                "size_bytes": int(row["size_bytes"]),
                "sha256": row["sha256"],
                "kind": row["kind"],
            }

    async def get_object(self, object_id_or_name: str) -> dict[str, Any] | None:
        oid = _parse_uuid(object_id_or_name)
        async with user_scoped_session(self.sf, self.user_id) as session:
            if oid:
                row = (
                    await session.execute(text("SELECT * FROM objects WHERE id = :oid"), {"oid": oid})
                ).mappings().first()
            else:
                row = (
                    await session.execute(
                        text("SELECT * FROM objects WHERE filename = :fn ORDER BY created_at DESC LIMIT 1"),
                        {"fn": object_id_or_name},
                    )
                ).mappings().first()
            return dict(row) if row else None

    async def add_source(
        self,
        *,
        project_id: str,
        object_id: str | None,
        filename: str,
        source_type: str,
        mime_type: str,
        size_bytes: int,
        extracted_text: str,
        content_hash: str,
    ) -> dict[str, Any]:
        sid = uuid7()
        pid = uuid.UUID(str(project_id))
        oid = _parse_uuid(object_id)
        est_tokens = max(1, len(extracted_text) // 4) if extracted_text else 0
        async with user_scoped_session(self.sf, self.user_id) as session:
            row = (
                await session.execute(
                    text(
                        """INSERT INTO sources
                           (id, user_id, project_id, object_id, filename, source_type, mime_type,
                            size_bytes, est_tokens, extracted_text, content_hash)
                           VALUES (:id, :uid, :pid, :oid, :fn, :st, :mt, :sz, :tok, :txt, :ch)
                           RETURNING *"""
                    ),
                    {
                        "id": sid,
                        "uid": self.user_uuid,
                        "pid": pid,
                        "oid": oid,
                        "fn": filename[:255],
                        "st": source_type[:48],
                        "mt": mime_type[:120],
                        "sz": int(size_bytes),
                        "tok": est_tokens,
                        "txt": extracted_text,
                        "ch": content_hash[:64],
                    },
                )
            ).mappings().one()
            return {
                "id": str(row["id"]),
                "project_id": str(row["project_id"]),
                "object_id": str(row["object_id"]) if row["object_id"] else None,
                "filename": row["filename"],
                "source_type": row["source_type"],
                "mime_type": row["mime_type"],
                "size_bytes": int(row["size_bytes"]),
                "est_tokens": int(row["est_tokens"]),
                "include_mode": row["include_mode"],
                "created_at": _iso(row["created_at"]),
            }

    async def get_source_with_object(self, source_id: str) -> dict[str, Any] | None:
        sid = _parse_uuid(source_id)
        if not sid:
            return None
        async with user_scoped_session(self.sf, self.user_id) as session:
            row = (
                await session.execute(
                    text(
                        """SELECT s.*, o.object_key, o.bucket, o.content_type AS obj_content_type
                           FROM sources s
                           LEFT JOIN objects o ON o.id = s.object_id
                           WHERE s.id = :sid"""
                    ),
                    {"sid": sid},
                )
            ).mappings().first()
            return dict(row) if row else None

    async def create_job(
        self,
        *,
        project_id: str | None,
        job_type: str,
        model_used: str = "",
        request_id: str | None = None,
    ) -> str:
        jid = uuid7()
        pid = _parse_uuid(project_id)
        async with user_scoped_session(self.sf, self.user_id) as session:
            await session.execute(
                text(
                    """INSERT INTO jobs (id, user_id, project_id, job_type, status, model_used, request_id)
                       VALUES (:id, :uid, :pid, :jt, 'running', :m, :rid)"""
                ),
                {"id": jid, "uid": self.user_uuid, "pid": pid, "jt": job_type[:48], "m": model_used[:120], "rid": request_id},
            )
            await session.execute(
                text(
                    """INSERT INTO job_events (user_id, job_id, stage, event_type, payload)
                       VALUES (:uid, :jid, 'START', 'started', '{}'::jsonb)"""
                ),
                {"uid": self.user_uuid, "jid": jid},
            )
        return str(jid)

    async def finish_job(self, job_id: str, *, status: str = "done", duration_ms: int = 0, error_code: str | None = None) -> None:
        jid = _parse_uuid(job_id)
        if not jid:
            return
        async with user_scoped_session(self.sf, self.user_id) as session:
            await session.execute(
                text(
                    """UPDATE jobs SET status = :st, duration_ms = :dur, error_code = :err, updated_at = now()
                       WHERE id = :jid"""
                ),
                {"st": status, "dur": int(duration_ms), "err": error_code, "jid": jid},
            )
            await session.execute(
                text(
                    """INSERT INTO job_events (user_id, job_id, stage, event_type, payload)
                       VALUES (:uid, :jid, 'DONE', :et, CAST(:pl AS jsonb))"""
                ),
                {"uid": self.user_uuid, "jid": jid, "et": status, "pl": json.dumps({"duration_ms": int(duration_ms)})},
            )

    async def get_pref(self, pref_key: str) -> dict[str, Any]:
        async with user_scoped_session(self.sf, self.user_id) as session:
            row = (
                await session.execute(
                    text("SELECT pref_value FROM preferences WHERE pref_key = :k"),
                    {"k": pref_key},
                )
            ).scalar_one_or_none()
            return dict(row) if isinstance(row, dict) else {}

    async def set_pref(self, pref_key: str, patch: dict[str, Any]) -> dict[str, Any]:
        async with user_scoped_session(self.sf, self.user_id) as session:
            existing = (
                await session.execute(
                    text("SELECT pref_value FROM preferences WHERE pref_key = :k"),
                    {"k": pref_key},
                )
            ).scalar_one_or_none()
            merged = dict(existing) if isinstance(existing, dict) else {}
            merged.update({k: v for k, v in patch.items() if v is not None})
            await session.execute(
                text(
                    """INSERT INTO preferences (id, user_id, pref_key, pref_value)
                       VALUES (:id, :uid, :k, CAST(:v AS jsonb))
                       ON CONFLICT (user_id, pref_key) DO UPDATE
                         SET pref_value = EXCLUDED.pref_value, updated_at = now()"""
                ),
                {"id": uuid7(), "uid": self.user_uuid, "k": pref_key, "v": json.dumps(merged)},
            )
            return merged
