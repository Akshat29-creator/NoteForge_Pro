"""Explicit demo-data seeder for NoteForge Pro (PostgreSQL 17 + pgvector).

NEVER run automatically. Requires explicit --demo flag.
Creates 2 fake users with isolated projects, documents, and chunks via RLS.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from argon2 import PasswordHasher  # noqa: E402
from sqlalchemy import text  # noqa: E402

from backend.db.engine import create_app_engine, create_migration_engine, make_session_factory, user_scoped_session  # noqa: E402
from backend.db.uuids import uuid7  # noqa: E402

_HASHER = PasswordHasher()

DEMO_USERS = [
    ("demo_alice", "Alice Demo (DSA)", "binary-search-notes", "dsa", "parchment"),
    ("demo_bob", "Bob Demo (HLD)", "url-shortener-hld", "hld", "blueprint"),
]


async def seed_demo() -> dict[str, int]:
    owner_eng = create_migration_engine()
    app_eng = create_app_engine()
    app_sf = make_session_factory(app_eng)
    created_users = 0
    created_projects = 0
    created_docs = 0
    created_chunks = 0

    try:
        user_ids: list[tuple[str, str, str, str, str]] = []
        async with owner_eng.begin() as conn:
            for uname, dname, slug, domain, theme in DEMO_USERS:
                row = (await conn.execute(text("SELECT id FROM users WHERE username = :u"), {"u": uname})).first()
                if row:
                    uid = str(row[0])
                else:
                    uid = str(uuid7())
                    pw_hash = _HASHER.hash(f"DemoOnly!{hashlib.sha256(uname.encode()).hexdigest()[:16]}")
                    await conn.execute(
                        text(
                            "INSERT INTO users (id, username, display_name, password_hash, is_active, is_guest) "
                            "VALUES (:id, :u, :d, :ph, true, false)"
                        ),
                        {"id": uid, "u": uname, "d": dname, "ph": pw_hash},
                    )
                    created_users += 1
                user_ids.append((uid, dname, slug, domain, theme))

        for uid, dname, slug, domain, theme in user_ids:
            async with user_scoped_session(app_sf, uid) as session:
                pid = uuid7()
                title = "Binary Search & Lower Bound (Demo)" if domain == "dsa" else "Distributed URL Shortener (Demo)"
                await session.execute(
                    text(
                        "INSERT INTO projects (id, user_id, title, note_mode, cs_domain, theme, language) "
                        "VALUES (:id, :uid, :title, :mode, :domain, :theme, 'en')"
                    ),
                    {"id": pid, "uid": uid, "title": title, "mode": domain, "domain": domain, "theme": theme},
                )
                created_projects += 1

                md = (
                    f"# {title}\n\n> **TL;DR:** Demo note owned strictly by {dname}.\n\n"
                    "## Core Concept\nDeterministic demo fixture proving PostgreSQL RLS isolation.\n"
                )
                did = uuid7()
                await session.execute(
                    text(
                        "INSERT INTO documents (id, user_id, project_id, markdown, word_count, page_count, provenance_state) "
                        "VALUES (:id, :uid, :pid, :md, :wc, 1, 'demo_fixture')"
                    ),
                    {"id": did, "uid": uid, "pid": pid, "md": md, "wc": len(md.split())},
                )
                created_docs += 1

                cid = uuid7()
                body = f"Demo chunk for {slug}: isolated under RLS for {dname}."
                chash = hashlib.sha256(body.encode("utf-8")).hexdigest()
                await session.execute(
                    text(
                        "INSERT INTO chunks (id, user_id, project_id, chunk_code, content, content_hash, meta) "
                        "VALUES (:id, :uid, :pid, 'c0', :content, :chash, '{\"demo\": true}'::jsonb)"
                    ),
                    {"id": cid, "uid": uid, "pid": pid, "content": body, "chash": chash},
                )
                created_chunks += 1
    finally:
        await app_eng.dispose()
        await owner_eng.dispose()

    return {
        "users_created": created_users,
        "projects_created": created_projects,
        "documents_created": created_docs,
        "chunks_created": created_chunks,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed optional DEMO records into PostgreSQL (requires --demo).")
    parser.add_argument("--demo", action="store_true", help="Explicit confirmation flag required to load demo data.")
    args = parser.parse_args()
    if not args.demo:
        print("Refusing to seed demo data without explicit --demo flag.", file=sys.stderr)
        return 2
    if not os.getenv("MIGRATION_DATABASE_URL") or not os.getenv("DATABASE_URL"):
        print("MIGRATION_DATABASE_URL and DATABASE_URL must be set.", file=sys.stderr)
        return 2
    stats = asyncio.run(seed_demo())
    print(f"Demo seed complete: {stats}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
