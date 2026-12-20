"""Kubernetes/Docker-grade /healthz (liveness) and /readyz (readiness) endpoints."""

from __future__ import annotations

import asyncio
import os
from typing import Any

import httpx
from fastapi import APIRouter
from fastapi.responses import JSONResponse

router = APIRouter()


async def _check_postgres(url: str) -> dict[str, Any]:
    try:
        from sqlalchemy import text
        from sqlalchemy.ext.asyncio import create_async_engine

        eng = create_async_engine(url, pool_size=1, max_overflow=0, pool_pre_ping=True)
        try:
            async with eng.connect() as conn:
                val = (await conn.execute(text("SELECT 1"))).scalar_one()
                return {"ok": val == 1, "status": "up"}
        finally:
            await eng.dispose()
    except Exception as exc:
        return {"ok": False, "status": "down", "error": str(exc)[:120]}


async def _check_redis(url: str) -> dict[str, Any]:
    try:
        import redis.asyncio as aioredis

        r = aioredis.from_url(url, socket_connect_timeout=2.0, socket_timeout=2.0)
        try:
            pong = await r.ping()
            return {"ok": bool(pong), "status": "up" if pong else "down"}
        finally:
            await r.aclose()
    except Exception as exc:
        return {"ok": False, "status": "down", "error": str(exc)[:120]}


async def _check_minio(endpoint: str) -> dict[str, Any]:
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            resp = await client.get(f"{endpoint.rstrip('/')}/minio/health/live")
            return {"ok": resp.status_code == 200, "status": "up" if resp.status_code == 200 else f"http_{resp.status_code}"}
    except Exception as exc:
        return {"ok": False, "status": "down", "error": str(exc)[:120]}


async def _check_optional_http(url: str, path: str) -> dict[str, Any]:
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            resp = await client.get(f"{url.rstrip('/')}{path}")
            return {"reachable": resp.status_code == 200, "status": "up" if resp.status_code == 200 else f"http_{resp.status_code}"}
    except Exception:
        return {"reachable": False, "status": "offline"}


@router.get("/healthz")
async def healthz() -> dict[str, str]:
    """Fast process liveness probe (never checks external dependencies)."""
    return {"status": "ok"}


@router.get("/readyz")
async def readyz() -> JSONResponse:
    """Readiness probe: requires Postgres + Redis + MinIO. Reports Ollama/ComfyUI separately without failing."""
    db_url = os.getenv("DATABASE_URL", "")
    redis_url = os.getenv("REDIS_QUEUE_URL", "")
    minio_ep = os.getenv("MINIO_ENDPOINT", "http://minio:9000")
    ollama_url = os.getenv("OLLAMA_URL", os.getenv("OLLAMA_HOST_URL", "http://127.0.0.1:11434"))
    comfy_url = os.getenv("COMFY_URL", "http://127.0.0.1:8188")

    # In non-Docker legacy SQLite dev mode, report clearly without crashing
    if not db_url:
        ollama_st, comfy_st = await asyncio.gather(
            _check_optional_http(ollama_url, "/api/tags"),
            _check_optional_http(comfy_url, "/system_stats"),
        )
        return JSONResponse(
            {
                "ready": True,
                "mode": "legacy_local",
                "dependencies": {"postgres": {"ok": False, "status": "not_configured"}},
                "optional_ai": {"ollama": ollama_st, "comfyui": comfy_st},
            },
            status_code=200,
        )

    db_st, rd_st, mn_st, ollama_st, comfy_st = await asyncio.gather(
        _check_postgres(db_url),
        _check_redis(redis_url),
        _check_minio(minio_ep),
        _check_optional_http(ollama_url, "/api/tags"),
        _check_optional_http(comfy_url, "/system_stats"),
    )
    all_ok = db_st["ok"] and rd_st["ok"] and mn_st["ok"]
    return JSONResponse(
        {
            "ready": all_ok,
            "dependencies": {"postgres": db_st, "redis": rd_st, "minio": mn_st},
            "optional_ai": {"ollama": ollama_st, "comfyui": comfy_st},
        },
        status_code=200 if all_ok else 503,
    )
