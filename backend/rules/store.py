"""PostgreSQL-backed persistence for rule overrides (per-user warn/info), admin defaults, and finding actions."""

from __future__ import annotations

import json
import uuid
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.db.engine import unscoped_session, user_scoped_session
from backend.db.uuids import uuid7

ADMIN_DEFAULTS_KEY = "rules.global_severity_defaults"
USER_OVERRIDES_KEY = "rules.user_overrides"
USER_ACTIONS_KEY = "rules.finding_actions"


async def get_admin_rule_defaults(session_factory: async_sessionmaker[AsyncSession]) -> dict[str, str]:
    async with unscoped_session(session_factory) as sess:
        row = (
            await sess.execute(
                text("SELECT value FROM settings WHERE setting_key = :k ORDER BY version DESC LIMIT 1"),
                {"k": ADMIN_DEFAULTS_KEY},
            )
        ).first()
    if not row or not row[0]:
        return {}
    raw = row[0]
    return dict(raw) if isinstance(raw, dict) else dict(json.loads(str(raw)))


async def set_admin_rule_defaults(
    session_factory: async_sessionmaker[AsyncSession],
    defaults: dict[str, str],
    *,
    admin_id: str | None = None,
) -> dict[str, str]:
    adm_uuid = uuid.UUID(str(admin_id)) if admin_id else None
    async with unscoped_session(session_factory) as sess:
        ver_row = (
            await sess.execute(
                text("SELECT COALESCE(MAX(version), 0) + 1 FROM settings WHERE setting_key = :k"),
                {"k": ADMIN_DEFAULTS_KEY},
            )
        ).scalar_one()
        await sess.execute(
            text(
                "INSERT INTO settings (id, setting_key, value, version, updated_by_admin_id) "
                "VALUES (:id, :k, CAST(:v AS jsonb), :ver, :by)"
            ),
            {"id": uuid7(), "k": ADMIN_DEFAULTS_KEY, "v": json.dumps(defaults), "ver": int(ver_row), "by": adm_uuid},
        )
    return defaults


async def get_user_rule_prefs(
    session_factory: async_sessionmaker[AsyncSession],
    user_id: str,
    pref_key: str = USER_OVERRIDES_KEY,
) -> dict[str, Any]:
    async with user_scoped_session(session_factory, user_id) as sess:
        row = (
            await sess.execute(
                text("SELECT pref_value FROM preferences WHERE user_id = CAST(:u AS uuid) AND pref_key = :k LIMIT 1"),
                {"u": str(user_id), "k": pref_key},
            )
        ).first()
    if not row or not row[0]:
        return {}
    raw = row[0]
    return dict(raw) if isinstance(raw, dict) else dict(json.loads(str(raw)))


async def set_user_rule_prefs(
    session_factory: async_sessionmaker[AsyncSession],
    user_id: str,
    data: dict[str, Any],
    pref_key: str = USER_OVERRIDES_KEY,
) -> dict[str, Any]:
    async with user_scoped_session(session_factory, user_id) as sess:
        await sess.execute(
            text(
                "INSERT INTO preferences (id, user_id, pref_key, pref_value) "
                "VALUES (:id, CAST(:u AS uuid), :k, CAST(:v AS jsonb)) "
                "ON CONFLICT (user_id, pref_key) DO UPDATE SET pref_value = EXCLUDED.pref_value, updated_at = NOW()"
            ),
            {"id": uuid7(), "u": str(user_id), "k": pref_key, "v": json.dumps(data)},
        )
    return data
