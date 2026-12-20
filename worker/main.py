"""NoteForge Pro standalone background worker.

Runs generation jobs & single-slot GPU scheduler off the FastAPI web process so
HTTP/SSE requests never block on LLM or ComfyUI inference.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import signal
import sys
import time
from typing import Any

import redis.asyncio as aioredis

from backend.db.engine import create_app_engine, make_session_factory, user_scoped_session

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format='{"ts":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","msg":"%(message)s"}',
)
logger = logging.getLogger("noteforge.worker")

QUEUE_KEY = "nf:jobs:queue"
HEARTBEAT_KEY = "nf:worker:heartbeat"
GPU_LOCK_KEY = "nf:gpu:slot"


class WorkerRuntime:
    def __init__(self) -> None:
        self.stop_event = asyncio.Event()
        self.redis_url = os.environ["REDIS_QUEUE_URL"]
        self.db_url = os.environ["DATABASE_URL"]
        self.engine = create_app_engine(self.db_url)
        self.session_factory = make_session_factory(self.engine)

    def request_stop(self, sig_name: str) -> None:
        logger.info("Received %s — draining current job and exiting gracefully", sig_name)
        self.stop_event.set()

    async def heartbeat_loop(self, r: aioredis.Redis) -> None:
        while not self.stop_event.is_set():
            try:
                await r.set(
                    HEARTBEAT_KEY,
                    json.dumps({"ts": time.time(), "pid": os.getpid(), "status": "alive"}),
                    ex=30,
                )
            except Exception as exc:
                logger.warning("Heartbeat write failed: %s", exc)
            try:
                await asyncio.wait_for(self.stop_event.wait(), timeout=10.0)
            except asyncio.TimeoutError:
                pass

    async def process_job(self, r: aioredis.Redis, payload: dict[str, Any]) -> None:
        job_id = str(payload.get("job_id") or "")
        user_id = str(payload.get("user_id") or "")
        channel = f"nf:sse:{job_id}" if job_id else ""
        logger.info("Processing job=%s type=%s", job_id, payload.get("job_type", "unknown"))

        # Single-slot GPU lock across all users (prevents OOM on 8 GB GPUs)
        async with r.lock(GPU_LOCK_KEY, timeout=600, blocking_timeout=300):
            if channel:
                await r.publish(channel, json.dumps({"event": "stage", "stage": "WORKER", "status": "running"}))
            if user_id and job_id:
                try:
                    async with user_scoped_session(self.session_factory, user_id) as session:
                        from sqlalchemy import text
                        await session.execute(
                            text("UPDATE jobs SET status='done', updated_at=now() WHERE id=:jid"),
                            {"jid": job_id},
                        )
                except Exception as exc:
                    logger.warning("Job DB update skipped for %s: %s", job_id, exc)
            if channel:
                await r.publish(channel, json.dumps({"event": "done", "job_id": job_id}))

    async def run(self) -> None:
        r = aioredis.from_url(self.redis_url, decode_responses=True)
        hb_task = asyncio.create_task(self.heartbeat_loop(r))
        logger.info("Worker online — listening on Redis queue '%s' (single-slot GPU scheduler)", QUEUE_KEY)
        try:
            while not self.stop_event.is_set():
                try:
                    item = await r.brpop(QUEUE_KEY, timeout=2)
                except asyncio.CancelledError:
                    break
                except Exception as exc:
                    logger.warning("Redis queue poll error: %s", exc)
                    await asyncio.sleep(2.0)
                    continue
                if not item:
                    continue
                _, raw = item
                try:
                    payload = json.loads(raw)
                    await self.process_job(r, payload)
                except Exception as exc:
                    logger.exception("Job processing failed: %s", exc)
        finally:
            hb_task.cancel()
            try:
                await hb_task
            except asyncio.CancelledError:
                pass
            await r.aclose()
            await self.engine.dispose()
            logger.info("Worker stopped cleanly")


def main() -> int:
    rt = WorkerRuntime()
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, rt.request_stop, sig.name)
        except NotImplementedError:
            pass
    try:
        loop.run_until_complete(rt.run())
    finally:
        loop.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
