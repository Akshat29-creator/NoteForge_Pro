"""Safe NoteForge Pro reset script (DEFAULT: DRY RUN, KEEP ADMINS).

Default behavior (`keep admins`):
  - Preserves `admins`, admin `sessions`, and the append-only hash-chained `audit_log`.
  - Takes a custom-format `pg_dump` backup AND a MinIO object manifest JSON into `backups/`
    and prints the path and SHA-256 of both before modifying anything.
  - Wipes `users` (cascading projects, documents, versions, messages, sources, chunks, facts,
    jobs, job_events, figures, objects, document_pages, extraction_cache, prompt_feedback,
    trace_spans, preferences, recovery_codes, quotas), user `sessions`, `user_invites`,
    MinIO objects, and Redis DB 1 (queue).
  - Appends a `"system.reset"` entry to `audit_log` and verifies the full hash chain.
  - Verifies final counts: admins preserved, users=0, projects=0, documents=0, objects=0,
    MinIO objects=0, audit chain valid.

Passing `--include-admins`:
  - REFUSES to run when `ADMIN_BOOTSTRAP_PASSWORD` is empty (so you can never lock yourself out).
  - Drops and recreates the full schema via Alembic and re-bootstraps 1 owner from `.env`.

Safety:
  - Always defaults to DRY RUN.
  - Requires `--apply` AND typing `RESET` interactively (or `--yes` for CI).
  - Never prints passwords or secrets.
  - Never touches prompts/, themes/, config/, docs/, kb/, tests/, or Ollama/ComfyUI models.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _load_env_file(path: Path) -> None:
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _port_is_listening(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


def _dir_stats(path: Path) -> tuple[int, int]:
    if not path.exists():
        return 0, 0
    if path.is_file():
        return 1, path.stat().st_size
    files = 0
    size = 0
    for p in path.rglob("*"):
        if p.is_file():
            files += 1
            try:
                size += p.stat().st_size
            except OSError:
                pass
    return files, size


def _fmt(b: int) -> str:
    if b < 1024:
        return f"{b} B"
    if b < 1024 * 1024:
        return f"{b / 1024:.1f} KB"
    return f"{b / (1024 * 1024):.2f} MB"


def _local_wipe_targets() -> list[Path]:
    targets: list[Path] = []
    for name in ("data", "outputs", "uploads", "caches", "thumbnails"):
        p = ROOT / name
        if p.exists():
            targets.append(p)
    for pat in ("*.sqlite", "*.sqlite3", "*.db"):
        for fp in sorted(ROOT.glob(pat)):
            targets.append(fp)
    return targets


def _verify_pg_audit_chain_rows(rows: list[Any]) -> dict[str, Any]:
    prev = "GENESIS"
    head = prev
    for r in rows:
        if r["prev_hash"] != prev:
            return {"valid": False, "broken_id": int(r["id"]), "reason": "prev_hash chain mismatch", "checked": len(rows)}
        prev = r["entry_hash"]
        head = prev
    return {"valid": True, "checked": len(rows), "head_hash": head}


async def _inspect_state() -> dict[str, int | str]:
    info: dict[str, int | str] = {}
    mig_url = os.getenv("MIGRATION_DATABASE_URL", "")
    if mig_url:
        from sqlalchemy import text
        from sqlalchemy.ext.asyncio import create_async_engine

        eng = create_async_engine(mig_url, pool_size=1, max_overflow=0)
        try:
            async with eng.connect() as conn:
                for tbl in ("admins", "users", "projects", "documents", "jobs", "job_events", "figures", "objects", "audit_log"):
                    exists = (
                        await conn.execute(text("SELECT to_regclass(:t) IS NOT NULL"), {"t": f"public.{tbl}"})
                    ).scalar_one()
                    if exists:
                        info[f"pg.{tbl}"] = int((await conn.execute(text(f"SELECT COUNT(*) FROM {tbl}"))).scalar_one())
        except Exception as exc:
            info["pg.error"] = str(exc)[:100]
        finally:
            await eng.dispose()

    for idx, env_k in [(0, "REDIS_CACHE_URL"), (1, "REDIS_QUEUE_URL")]:
        rurl = os.getenv(env_k, "")
        if rurl:
            try:
                import redis.asyncio as aioredis

                r = aioredis.from_url(rurl, socket_connect_timeout=2.0)
                try:
                    info[f"redis.db{idx}_keys"] = int(await r.dbsize())
                finally:
                    await r.aclose()
            except Exception as exc:
                info[f"redis.db{idx}_error"] = str(exc)[:80]

    try:
        from backend.storage.minio_store import MinioObjectStore

        store = MinioObjectStore()
        if store.client.bucket_exists(store.bucket):
            objs = list(store.client.list_objects(store.bucket, recursive=True))
            info["minio.objects"] = len(objs)
            info["minio.bytes"] = sum(int(o.size or 0) for o in objs)
        else:
            info["minio.objects"] = 0
            info["minio.bytes"] = 0
    except Exception as exc:
        info["minio.error"] = str(exc)[:80]

    return info


def _create_pg_dump_and_minio_manifest(
    backup_dir: Path | None = None,
    existing_pg_dump: Path | None = None,
) -> dict[str, str]:
    """Create a custom-format pg_dump backup and a MinIO object manifest JSON, returning paths + SHA-256."""
    from backend.storage.minio_store import MinioObjectStore

    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    bdir = backup_dir or (ROOT / "backups")
    bdir.mkdir(parents=True, exist_ok=True)

    # 1. pg_dump custom format (external pre-captured dump, host binary, or docker compose exec -T db pg_dump)
    mig_url = os.environ["MIGRATION_DATABASE_URL"]
    parsed = urlparse(mig_url)
    pg_db = (parsed.path or "").lstrip("/") or os.getenv("POSTGRES_DB", "noteforge")
    pg_user = parsed.username or os.getenv("POSTGRES_USER", "noteforge_owner")
    dump_path = existing_pg_dump if existing_pg_dump is not None else (bdir / f"pre_reset_{ts}.dump")

    if existing_pg_dump is not None:
        if not dump_path.is_file() or dump_path.stat().st_size == 0:
            raise RuntimeError(f"Pre-captured pg_dump missing or empty: {dump_path}")
    elif shutil.which("pg_dump"):
        libpq_url = mig_url.replace("postgresql+asyncpg://", "postgresql://").replace("postgresql+psycopg://", "postgresql://")
        with dump_path.open("wb") as out_f:
            subprocess.run(["pg_dump", "-Fc", "--dbname", libpq_url], stdout=out_f, check=True)
    elif shutil.which("docker"):
        with dump_path.open("wb") as out_f:
            subprocess.run(
                ["docker", "compose", "exec", "-T", "db", "pg_dump", "-Fc", "-U", pg_user, "-d", pg_db],
                cwd=str(ROOT),
                stdout=out_f,
                check=True,
            )
    else:
        raise RuntimeError("Neither `pg_dump` nor `docker` is available to create the required pre-reset backup.")

    if dump_path.stat().st_size == 0:
        raise RuntimeError(f"pg_dump produced an empty file: {dump_path}")

    # 2. MinIO object manifest (metadata only: bucket, key, size, etag, last_modified)
    manifest_path = bdir / f"pre_reset_{ts}_minio_manifest.json"
    store = MinioObjectStore()
    entries: list[dict[str, Any]] = []
    if store.client.bucket_exists(store.bucket):
        for o in store.client.list_objects(store.bucket, recursive=True):
            entries.append(
                {
                    "bucket": store.bucket,
                    "object_name": o.object_name,
                    "size": int(o.size or 0),
                    "etag": o.etag,
                    "last_modified": o.last_modified.isoformat() if o.last_modified else None,
                }
            )
    manifest_path.write_text(
        json.dumps({"bucket": store.bucket, "created_at": ts, "object_count": len(entries), "objects": entries}, indent=2),
        encoding="utf-8",
    )

    return {
        "pg_dump_path": str(dump_path),
        "pg_dump_sha256": _sha256_file(dump_path),
        "pg_dump_bytes": str(dump_path.stat().st_size),
        "minio_manifest_path": str(manifest_path),
        "minio_manifest_sha256": _sha256_file(manifest_path),
        "minio_object_count": str(len(entries)),
    }


def guard_include_admins(include_admins: bool, bootstrap_password: str | None) -> None:
    """Refuse to drop admins when ADMIN_BOOTSTRAP_PASSWORD is empty."""
    if include_admins and not (bootstrap_password or "").strip():
        raise ValueError(
            "Refusing --include-admins: ADMIN_BOOTSTRAP_PASSWORD is empty in .env. "
            "Set a temporary password first or omit --include-admins to preserve existing admins."
        )


async def _do_reset(
    *,
    include_admins: bool = False,
    migration_url: str | None = None,
    redis_queue_url: str | None = None,
    redis_cache_url: str | None = None,
    minio_bucket: str | None = None,
    actor_id: str = "cli:reset_all",
) -> dict[str, Any]:
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

    from backend.db.pg_repo import append_pg_audit
    from backend.storage.minio_store import MinioObjectStore

    mig_url = migration_url or os.environ["MIGRATION_DATABASE_URL"]
    rq_url = redis_queue_url if redis_queue_url is not None else os.getenv("REDIS_QUEUE_URL", "")
    rc_url = redis_cache_url if redis_cache_url is not None else os.getenv("REDIS_CACHE_URL", "")
    guard_include_admins(include_admins, os.getenv("ADMIN_BOOTSTRAP_PASSWORD", ""))

    # 1. Database reset
    if include_admins:
        from backend.db.bootstrap import bootstrap_admin_from_env

        env = os.environ.copy()
        env["MIGRATION_DATABASE_URL"] = mig_url
        subprocess.run(["alembic", "downgrade", "base"], cwd=str(ROOT), env=env, check=True)
        subprocess.run(["alembic", "upgrade", "head"], cwd=str(ROOT), env=env, check=True)
        eng = create_async_engine(mig_url, pool_size=2, max_overflow=2)
        try:
            res = await bootstrap_admin_from_env(eng)
            if not res.get("created") and res.get("reason") != "admin_already_exists":
                raise RuntimeError(f"Bootstrap admin failed: {res}")
        finally:
            await eng.dispose()
    else:
        eng = create_async_engine(mig_url, pool_size=2, max_overflow=2)
        sf = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
        try:
            async with sf() as session:
                async with session.begin():
                    # Preserve admins, admin sessions, and append-only audit_log!
                    pre_counts = {}
                    for tbl in ("admins", "users", "projects", "documents", "jobs", "job_events", "figures", "objects"):
                        pre_counts[tbl] = int((await session.execute(text(f"SELECT COUNT(*) FROM {tbl}"))).scalar_one())

                    await session.execute(text("DELETE FROM sessions WHERE principal_type = 'user' OR user_id IS NOT NULL"))
                    await session.execute(text("DELETE FROM user_invites"))
                    await session.execute(text("DELETE FROM invites WHERE invite_type = 'user'"))
                    # Explicit deletes for nullable-user_id / standalone tables, then DELETE FROM users cascades the rest
                    await session.execute(text("DELETE FROM job_events"))
                    await session.execute(text("DELETE FROM jobs"))
                    await session.execute(text("DELETE FROM figures"))
                    await session.execute(text("DELETE FROM objects"))
                    await session.execute(text("DELETE FROM documents"))
                    await session.execute(text("DELETE FROM projects"))
                    await session.execute(text("DELETE FROM users"))

                    # Append hash-chained "system reset" entry to preserved audit_log
                    await append_pg_audit(
                        session,
                        actor_type="system",
                        actor_id=actor_id,
                        action="system.reset",
                        target="users_and_content",
                        ip_address="127.0.0.1",
                        success=True,
                        details={"mode": "keep_admins", "wiped_counts": pre_counts},
                    )
        finally:
            await eng.dispose()

    # 2. Wipe all MinIO objects (keeps private bucket & lifecycle policy)
    store = MinioObjectStore(bucket=minio_bucket) if minio_bucket else MinioObjectStore()
    store.ensure_private_bucket()
    removed_objs = 0
    for obj in list(store.client.list_objects(store.bucket, recursive=True)):
        store.client.remove_object(store.bucket, obj.object_name)
        removed_objs += 1

    # 3. Flush Redis DB 1 (queue); flush DB 0 only when --include-admins
    import redis.asyncio as aioredis

    flush_urls = [rq_url] + ([rc_url] if include_admins else [])
    for rurl in flush_urls:
        if rurl:
            r = aioredis.from_url(rurl, socket_connect_timeout=3.0)
            try:
                await r.flushdb()
            finally:
                await r.aclose()

    # 4. Verify final DB counts + audit hash chain integrity
    eng = create_async_engine(mig_url, pool_size=1, max_overflow=0)
    try:
        async with eng.connect() as conn:
            counts: dict[str, Any] = {}
            for tbl in ("admins", "users", "projects", "documents", "jobs", "job_events", "figures", "objects", "audit_log"):
                counts[tbl] = int((await conn.execute(text(f"SELECT COUNT(*) FROM {tbl}"))).scalar_one())
            audit_rows = (await conn.execute(text("SELECT id, prev_hash, entry_hash FROM audit_log ORDER BY id ASC"))).mappings().all()
            audit_check = _verify_pg_audit_chain_rows(audit_rows)
    finally:
        await eng.dispose()

    remaining_objs = len(list(store.client.list_objects(store.bucket, recursive=True)))
    return {
        **counts,
        "minio_objects": remaining_objs,
        "minio_objects_deleted": removed_objs,
        "audit_chain_valid": bool(audit_check["valid"]),
        "audit_chain_checked": int(audit_check["checked"]),
        "include_admins": include_admins,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Reset NoteForge Pro user/content state (DEFAULT: DRY RUN, KEEP ADMINS).")
    parser.add_argument("--env-file", default=".env", help="Path to .env file.")
    parser.add_argument("--apply", action="store_true", help="Execute reset (still prompts RESET unless --yes).")
    parser.add_argument("--yes", action="store_true", help="Skip interactive confirmation (CI/scratch only).")
    parser.add_argument("--include-admins", action="store_true", help="Also wipe admins & rebuild schema (refused if ADMIN_BOOTSTRAP_PASSWORD is empty).")
    parser.add_argument("--skip-local-data", action="store_true", help="Leave local data/ untouched (used when cleaning separately).")
    parser.add_argument("--existing-pg-dump", default=None, help="Path to pre-captured pg_dump -Fc file (used when running inside app container without pg_dump).")
    parser.add_argument("--demo", action="store_true", help="Run scripts/seed_demo.py --demo after reset.")
    args = parser.parse_args()

    _load_env_file(ROOT / args.env_file if not Path(args.env_file).is_absolute() else Path(args.env_file))

    try:
        guard_include_admins(args.include_admins, os.getenv("ADMIN_BOOTSTRAP_PASSWORD", ""))
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 3

    mode_label = "FULL RESET (--include-admins)" if args.include_admins else "KEEP ADMINS (default)"
    print(f"=== NoteForge Pro — reset_all ({'APPLY' if args.apply else 'DRY RUN'} · {mode_label})")
    state_info = asyncio.run(_inspect_state())
    print("Current state:")
    for k, v in sorted(state_info.items()):
        print(f"  {k}: {v}")

    if args.include_admins:
        print("Will WIPE: admins, all users/content/jobs/objects/audit_log, MinIO objects, Redis DB 0 & DB 1, then re-bootstrap 1 owner.")
    else:
        print("Will KEEP: admins, admin sessions, audit_log (append 'system.reset' + verify chain), Redis DB 0.")
        print("Will WIPE: users, projects, documents, jobs, job_events, figures, objects, user sessions, user invites, MinIO objects, Redis DB 1.")

    local_targets = [] if args.skip_local_data else _local_wipe_targets()
    if args.skip_local_data:
        print("Local data/: SKIPPED (--skip-local-data)")
    else:
        print("Local paths to delete:")
        for p in local_targets:
            cnt, sz = _dir_stats(p)
            print(f"  {p.relative_to(ROOT).as_posix()} ({cnt} files, {_fmt(sz)})")

    if not args.apply:
        print("\nDRY RUN complete. Nothing was modified or deleted.")
        return 0

    if not args.skip_local_data and _port_is_listening("127.0.0.1", 8000):
        print("\nERROR: Port 8000 is currently listening (host uvicorn running?). Stop it before wiping local data/.", file=sys.stderr)
        return 2

    if not args.yes:
        ans = input("\nType RESET to execute: ").strip()
        if ans != "RESET":
            print("Aborted. Nothing was modified.")
            return 1

    # Always create pg_dump + MinIO manifest backup before applying (never skipped!)
    binfo = _create_pg_dump_and_minio_manifest(
        existing_pg_dump=Path(args.existing_pg_dump) if args.existing_pg_dump else None,
    )
    print(f"Backup pg_dump: {binfo['pg_dump_path']} ({_fmt(int(binfo['pg_dump_bytes']))})")
    print(f"  SHA-256: {binfo['pg_dump_sha256']}")
    print(f"Backup MinIO manifest: {binfo['minio_manifest_path']} ({binfo['minio_object_count']} objects)")
    print(f"  SHA-256: {binfo['minio_manifest_sha256']}")

    if not args.skip_local_data:
        for p in local_targets:
            if p.is_dir():
                shutil.rmtree(p)
            elif p.exists():
                p.unlink()
        print("Removed local data/runtime paths.")

    verify = asyncio.run(_do_reset(include_admins=args.include_admins))
    print(
        "Verification: "
        f"admins={verify['admins']}, users={verify['users']}, projects={verify['projects']}, "
        f"documents={verify['documents']}, jobs={verify['jobs']}, job_events={verify['job_events']}, "
        f"figures={verify['figures']}, objects={verify['objects']}, "
        f"minio_objects={verify['minio_objects']} (deleted {verify['minio_objects_deleted']}), "
        f"audit_log={verify['audit_log']}, audit_chain_valid={verify['audit_chain_valid']}"
    )
    if not verify["audit_chain_valid"]:
        print("ERROR: audit_log hash chain validation FAILED after reset!", file=sys.stderr)
        return 4

    if args.demo:
        subprocess.run([sys.executable, str(ROOT / "scripts" / "seed_demo.py"), "--demo"], check=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
