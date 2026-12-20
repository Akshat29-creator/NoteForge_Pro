"""Idempotent single-owner admin bootstrap from .env (argon2id + must_change_password + mandatory TOTP)."""

from __future__ import annotations

import hashlib
import json
import os
from typing import Any

from argon2 import PasswordHasher
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from backend.db.uuids import uuid7

_HASHER = PasswordHasher()


def _chain_hash(prev_hash: str, actor_type: str, actor_id: str, action: str, target: str, details: dict[str, Any]) -> str:
    payload = f"{prev_hash}|{actor_type}|{actor_id}|{action}|{target}|{json.dumps(details, sort_keys=True)}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


async def bootstrap_admin_from_env(engine: AsyncEngine) -> dict[str, Any]:
    """Create exactly ONE owner admin if admins table is empty and env vars are set.

    NEVER prints, logs, or stores the plaintext password.
    """
    username = (os.getenv("ADMIN_BOOTSTRAP_USERNAME") or "").strip()
    password = os.getenv("ADMIN_BOOTSTRAP_PASSWORD") or ""
    if not username or not password:
        return {"created": False, "reason": "bootstrap_env_not_set"}
    if len(password) < 20:
        raise ValueError("ADMIN_BOOTSTRAP_PASSWORD must be at least 20 characters.")

    pw_hash = _HASHER.hash(password)
    async with engine.begin() as conn:
        # Serialize concurrent startups (app + worker) using a PostgreSQL advisory transaction lock.
        await conn.execute(text("SELECT pg_advisory_xact_lock(782341901)"))
        count = int((await conn.execute(text("SELECT COUNT(*) FROM admins"))).scalar_one())
        if count > 0:
            return {"created": False, "reason": "admin_already_exists", "admin_count": count}

        admin_id = uuid7()
        await conn.execute(
            text(
                """INSERT INTO admins
                   (id, username, display_name, password_hash, role, status,
                    must_change_password, totp_enrolled, backup_codes_hash)
                   VALUES (:id, :u, :d, :ph, 'owner', 'active', true, false, '[]'::jsonb)"""
            ),
            {"id": admin_id, "u": username, "d": username, "ph": pw_hash},
        )
        prev = (
            await conn.execute(text("SELECT entry_hash FROM audit_log ORDER BY id DESC LIMIT 1"))
        ).scalar_one_or_none() or "GENESIS"
        details = {
            "username": username,
            "role": "owner",
            "must_change_password": True,
            "totp_enrolled": False,
            "source": "env_bootstrap",
        }
        entry_hash = _chain_hash(prev, "system", "bootstrap", "admin.bootstrap_created", str(admin_id), details)
        await conn.execute(
            text(
                """INSERT INTO audit_log
                   (actor_type, actor_id, action, target, ip_address, success, details, prev_hash, entry_hash)
                   VALUES ('system', 'bootstrap', 'admin.bootstrap_created', :t, '127.0.0.1', true,
                           CAST(:det AS jsonb), :ph, :eh)"""
            ),
            {"t": str(admin_id), "det": json.dumps(details), "ph": prev, "eh": entry_hash},
        )
        return {"created": True, "admin_id": str(admin_id), "username": username}
