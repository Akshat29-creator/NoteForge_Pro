"""One-shot migration container entrypoint:
1. Run Alembic migrations to head
2. Ensure private MinIO bucket + tmp/ lifecycle rule
3. Idempotently create single bootstrap owner admin from .env (if zero admins exist)
"""

from __future__ import annotations

import asyncio
import logging
import subprocess
import sys

from backend.db.bootstrap import bootstrap_admin_from_env
from backend.db.engine import create_migration_engine
from backend.storage.minio_store import MinioObjectStore

logging.basicConfig(level="INFO", format="%(asctime)s | %(levelname)s | migrate | %(message)s")
logger = logging.getLogger("noteforge.migrate")


async def _init_services() -> None:
    eng = create_migration_engine()
    try:
        res = await bootstrap_admin_from_env(eng)
        if res.get("created"):
            logger.info("Created single bootstrap owner admin: username=%s (password stored only in .env)", res["username"])
        else:
            logger.info("Admin bootstrap skipped: reason=%s", res.get("reason"))
    finally:
        await eng.dispose()

    # Wait briefly for MinIO bucket readiness and enforce private + lifecycle rule
    for attempt in range(1, 6):
        try:
            store = MinioObjectStore()
            store.ensure_private_bucket()
            logger.info("Verified private MinIO bucket '%s' with tmp/ expiry rule", store.bucket)
            return
        except Exception as exc:
            logger.warning("MinIO init attempt %d failed: %s", attempt, exc)
            await asyncio.sleep(2.0)
    raise RuntimeError("Could not initialize private MinIO bucket after 5 attempts")


def main() -> int:
    logger.info("Running Alembic migrations to head...")
    subprocess.run(["alembic", "upgrade", "head"], check=True)
    asyncio.run(_init_services())
    logger.info("Migrate job complete.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
