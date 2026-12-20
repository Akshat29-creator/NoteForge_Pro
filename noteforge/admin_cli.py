"""Local CLI for owner recovery: `python -m noteforge.admin_cli reset-owner`.

PostgreSQL-only: resets the owner admin's `must_change_password = true` and
`totp_enrolled = false` using `ADMIN_BOOTSTRAP_PASSWORD` from `.env` (never
prints the password), revokes active admin sessions, and writes an immutable
audit log entry.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys


async def _cmd_reset_owner_pg(username: str | None) -> int:
    from argon2 import PasswordHasher
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    from backend.db.engine import create_migration_engine
    from backend.db.pg_repo import append_pg_audit

    uname = (username or os.getenv("ADMIN_BOOTSTRAP_USERNAME") or "akshat_owner").strip()
    new_pw = os.getenv("ADMIN_BOOTSTRAP_PASSWORD") or ""
    if len(new_pw) < 20:
        print("ERROR: Set ADMIN_BOOTSTRAP_PASSWORD (>= 20 chars) in .env first.", file=sys.stderr)
        return 2
    eng = create_migration_engine()
    sf = async_sessionmaker(bind=eng, class_=AsyncSession, expire_on_commit=False)
    try:
        async with sf() as session:
            async with session.begin():
                res = await session.execute(
                    text(
                        """UPDATE admins
                           SET password_hash = :ph,
                               must_change_password = true,
                               totp_enrolled = false,
                               totp_secret_enc = NULL,
                               backup_codes_hash = '[]'::jsonb,
                               status = 'active',
                               failed_attempts = 0,
                               locked_until = NULL
                           WHERE lower(username) = lower(:u)"""
                    ),
                    {"ph": PasswordHasher().hash(new_pw), "u": uname},
                )
                if res.rowcount == 0:
                    print(f"ERROR: Admin '{uname}' not found.", file=sys.stderr)
                    return 1
                await session.execute(text("SELECT set_config('app.current_admin_id', '', true)"))
                await session.execute(text("DELETE FROM sessions WHERE principal_type = 'admin'"))
                await append_pg_audit(
                    session,
                    actor_type="system",
                    actor_id="admin_cli",
                    action="admin.owner_reset_cli",
                    target=uname,
                    ip_address="127.0.0.1",
                    success=True,
                )
    finally:
        await eng.dispose()
    print(f"Owner '{uname}' reset for first-login password change + TOTP enrollment at /admin/login.")
    print("Password was read from .env and never printed.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m noteforge.admin_cli", description="NoteForge Pro local Admin CLI")
    sub = parser.add_subparsers(dest="command", required=True)
    p_reset = sub.add_parser("reset-owner", help="Reset an owner account using ADMIN_BOOTSTRAP_PASSWORD from .env")
    p_reset.add_argument("--username", default=None, help="Owner username (default: ADMIN_BOOTSTRAP_USERNAME)")
    args = parser.parse_args(argv)
    if args.command == "reset-owner":
        if not os.getenv("MIGRATION_DATABASE_URL"):
            print("ERROR: MIGRATION_DATABASE_URL is required (PostgreSQL-only).", file=sys.stderr)
            return 2
        return asyncio.run(_cmd_reset_owner_pg(args.username))
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
