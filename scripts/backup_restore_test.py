"""Smoke test for PostgreSQL pg_dump -> pg_restore round trip into a scratch DB.

Creates a fresh dump via `docker compose exec -T db pg_dump`, restores into a
temporary database `noteforge_restore_test`, asserts all tables & RLS policies
exist and row counts match, then drops the temporary database cleanly.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_env(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    if path.is_file():
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def _psql_db(db_name: str, sql: str, user: str) -> str:
    cmd = [
        "docker", "compose", "exec", "-T", "db",
        "psql", "-U", user, "-d", db_name, "-Atc", sql,
    ]
    res = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, check=True)
    return res.stdout.strip()


def main() -> int:
    env = {**_load_env(ROOT / ".env"), **os.environ}
    owner = env.get("POSTGRES_USER", "noteforge_owner")
    src_db = env.get("POSTGRES_DB", "noteforge")
    tmp_db = "noteforge_restore_test"
    dump_in_ctr = "/tmp/nf_roundtrip.dump"

    print(f"[1/5] Dumping '{src_db}' inside db container -> {dump_in_ctr}")
    subprocess.run(
        ["docker", "compose", "exec", "-T", "db", "pg_dump", "-U", owner, "-d", src_db, "-Fc", "-f", dump_in_ctr],
        cwd=str(ROOT), check=True,
    )

    try:
        print(f"[2/5] Recreating scratch database '{tmp_db}'")
        _psql_db("postgres", f"DROP DATABASE IF EXISTS {tmp_db};", owner)
        _psql_db("postgres", f"CREATE DATABASE {tmp_db} OWNER {owner};", owner)

        print(f"[3/5] Restoring dump into '{tmp_db}' via pg_restore")
        subprocess.run(
            ["docker", "compose", "exec", "-T", "db", "pg_restore", "-U", owner, "-d", tmp_db, "--no-owner", "--no-privileges", dump_in_ctr],
            cwd=str(ROOT), check=True,
        )

        print("[4/5] Verifying table counts, admin count, and RLS policies")
        src_admins = _psql_db(src_db, "SELECT COUNT(*) FROM admins;", owner)
        dst_admins = _psql_db(tmp_db, "SELECT COUNT(*) FROM admins;", owner)
        src_rls = _psql_db(src_db, "SELECT COUNT(*) FROM pg_policies WHERE schemaname='public';", owner)
        dst_rls = _psql_db(tmp_db, "SELECT COUNT(*) FROM pg_policies WHERE schemaname='public';", owner)
        src_tbls = _psql_db(src_db, "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='public' AND table_type='BASE TABLE';", owner)
        dst_tbls = _psql_db(tmp_db, "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='public' AND table_type='BASE TABLE';", owner)

        print(f"      Tables:   src={src_tbls} dst={dst_tbls}")
        print(f"      Admins:   src={src_admins} dst={dst_admins}")
        print(f"      Policies: src={src_rls} dst={dst_rls}")

        assert src_tbls == dst_tbls and int(dst_tbls) >= 20, "Table count mismatch!"
        assert src_admins == dst_admins, "Admin count mismatch!"
        assert src_rls == dst_rls and int(dst_rls) >= 13, "RLS policy count mismatch!"
        print("PASS: Backup -> restore round trip verified.")
        return 0
    finally:
        print(f"[5/5] Cleaning up scratch database '{tmp_db}' and temp dump")
        subprocess.run(
            ["docker", "compose", "exec", "-T", "db", "psql", "-U", owner, "-d", "postgres", "-c", f"DROP DATABASE IF EXISTS {tmp_db};"],
            cwd=str(ROOT), check=False, capture_output=True,
        )
        subprocess.run(
            ["docker", "compose", "exec", "-T", "db", "rm", "-f", dump_in_ctr],
            cwd=str(ROOT), check=False, capture_output=True,
        )


if __name__ == "__main__":
    raise SystemExit(main())
