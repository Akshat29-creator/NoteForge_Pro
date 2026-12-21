"""PostgreSQL-backed persistence for rule overrides (per-user warn/info), admin defaults, and finding actions."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.db.engine import user_scoped_session

ADMIN_DEFAULTS_KEY = "rules.global_severity_defaults"
USER_OVERRIDES_KEY = "rules.user_overrides"
USER_ACTIONS_KEY = "rules.finding_actions"


async def get_admin_rule_defaults(session_factory: async_sessionmaker[AsyncSession]) -> dict[str, str]:
    async with session_factory() as sess:
        row = (
            await sess.execute(
                text("SELECT value_json FROM settings WHERE key = :k ORDER BY version DESC LIMIT 1"),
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
    async with session_factory() as sess:
        ver_row = (
            await sess.execute(
                text("SELECT COALESCE(MAX(version), 0) + 1 FROM settings WHERE key = :k"),
                {"k": ADMIN_DEFAULTS_KEY},
            )
        ).scalar_one()
        await sess.execute(
            text(
                "INSERT INTO settings (key, value_json, version, updated_by) "
                "VALUES (:k, CAST(:v AS jsonb), :ver, :by)"
            ),
            {"k": ADMIN_DEFAULTS_KEY, "v": json.dumps(defaults), "ver": int(ver_row), "by": admin_id},
        )
        await sess.commit()
    return defaults


async def get_user_rule_prefs(
    session_factory: async_sessionmaker[AsyncSession],
    user_id: str,
    pref_key: str = USER_OVERRIDES_KEY,
) -> dict[str, Any]:
    async with user_scoped_session(session_factory, user_id) as sess:
        row = (
            await sess.execute(
                text("SELECT value_json FROM preferences WHERE user_id = CAST(:u AS uuid) AND pref_key = :k LIMIT 1"),
                {"u": user_id, "k": pref_key},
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
                "INSERT INTO preferences (user_id, pref_key, value_json) "
                "VALUES (CAST(:u AS uuid), :k, CAST(:v AS jsonb)) "
                "ON CONFLICT (user_id, pref_key) DO UPDATE SET value_json = EXCLUDED.value_json, updated_at = NOW()"
            ),
            {"u": user_id, "k": pref_key, "v": json.dumps(data)},
        )
        await sess.commit()
    return data
