"""NoteForge Pro FastAPI entrypoint — 100% PostgreSQL 17 + pgvector + Redis + MinIO.
Built by Akshat Awasthi.
"""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.admin.pg_auth_routes import get_pg_admin_context
from backend.admin.pg_auth_routes import router as pg_admin_auth_router
from backend.admin.pg_console_routes import router as pg_admin_console_router
from backend.api.health_routes import router as health_router
from backend.api.pg_slice_routes import router as pg_slice_router
from backend.api.pg_studio_routes import router as pg_studio_router
from backend.api.rules_routes import admin_router as rules_admin_router
from backend.api.rules_routes import user_router as rules_user_router
from backend.api.study_routes import router as study_router
from backend.auth.middleware import SecurityHeadersMiddleware
from backend.auth.pg_auth_routes import router as pg_user_auth_router
from backend.config import ROOT_DIR, ensure_dirs
from backend.db.runtime import pg_runtime
from backend.observability.metrics import prometheus_metrics

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)

ensure_dirs()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Strict fail-fast startup: requires Postgres (non-owner NOBYPASSRLS), Redis, MinIO, and env-only secrets.
    await pg_runtime.startup()
    try:
        yield
    finally:
        await pg_runtime.shutdown()


app = FastAPI(
    title="NoteForge Pro API",
    version="1.0.0",
    description="100% local, offline multi-user AI study-notes studio. Built by Akshat Awasthi.",
    lifespan=lifespan,
)

# Strict security headers (CSP, X-Content-Type-Options, Referrer-Policy, X-Request-ID, frame-ancestors none)
app.add_middleware(SecurityHeadersMiddleware)

_default_origins = [
    "http://127.0.0.1:5173",
    "http://localhost:5173",
    "http://127.0.0.1:8000",
    "http://localhost:8000",
    "http://127.0.0.1:8080",
    "http://localhost:8080",
]
_env_origins = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(dict.fromkeys([*_default_origins, *_env_origins])),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Health, readiness, metrics
app.include_router(health_router)
app.add_api_route("/metrics", prometheus_metrics, methods=["GET"])

# Isolated Admin API stack (nf_admin Path=/admin, env-only ADMIN_CSRF_SECRET, metadata-only DB role)
pg_admin_bundle = APIRouter()
pg_admin_bundle.include_router(pg_admin_auth_router)
pg_admin_bundle.include_router(pg_admin_console_router)
pg_admin_bundle.include_router(rules_admin_router)
app.include_router(pg_admin_bundle, prefix="/admin/api")
app.include_router(pg_admin_bundle, prefix="/api/admin")

# User-facing PostgreSQL (FORCE RLS) + MinIO routers (nf_user Path=/)
app.include_router(pg_user_auth_router)
app.include_router(pg_slice_router)
app.include_router(pg_studio_router)
app.include_router(rules_user_router)
app.include_router(study_router)

# Serve local offline vendor assets (KaTeX, Mermaid, Chart.js, ALL OFL fonts) — zero CDNs!
VENDOR_MOUNTS = {
    "/vendor/katex": ROOT_DIR / "frontend" / "node_modules" / "katex" / "dist",
    "/vendor/mermaid": ROOT_DIR / "frontend" / "node_modules" / "mermaid" / "dist",
    "/vendor/chartjs": ROOT_DIR / "frontend" / "node_modules" / "chart.js" / "dist",
    "/vendor/fonts": ROOT_DIR / "frontend" / "node_modules" / "@fontsource",
    "/vendor/devanagari": ROOT_DIR / "frontend" / "node_modules" / "@fontsource" / "noto-sans-devanagari" / "files",
}
for route_prefix, vdir in VENDOR_MOUNTS.items():
    if vdir.exists():
        app.mount(route_prefix, StaticFiles(directory=str(vdir)), name=route_prefix.strip("/").replace("/", "_"))


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "app": "NoteForge Pro", "author": "Akshat Awasthi", "version": "1.0.0"}


@app.get("/api/public/site-content")
async def public_site_content() -> dict:
    """Public landing/about content from config/site.yaml, content/landing.yaml, and real evals/benchmarks."""
    import json as _json

    import yaml as _yaml

    from backend.render.themes import list_themes

    site_cfg = _yaml.safe_load((ROOT_DIR / "config" / "site.yaml").read_text(encoding="utf-8"))
    landing_cfg = _yaml.safe_load((ROOT_DIR / "content" / "landing.yaml").read_text(encoding="utf-8"))
    real_metrics = []
    for folder_name in ("evals", "benchmarks"):
        folder = ROOT_DIR / folder_name
        if not folder.is_dir():
            continue
        for fp in sorted(folder.rglob("*")):
            if fp.is_file() and fp.suffix.lower() in {".json", ".yaml", ".yml"}:
                try:
                    raw = fp.read_text(encoding="utf-8")
                    data = _json.loads(raw) if fp.suffix.lower() == ".json" else _yaml.safe_load(raw)
                    if isinstance(data, dict):
                        m = data.get("summary") if isinstance(data.get("summary"), dict) else data
                        for k, v in m.items():
                            if isinstance(v, (int, float, str)) and len(str(v)) <= 32:
                                real_metrics.append({"label": str(k).replace("_", " ").title(), "value": str(v), "source": f"{folder_name}/{fp.name}"})
                except Exception:
                    continue
    return {
        "site": site_cfg.get("site", {}),
        "links": site_cfg.get("links", {}),
        "creator_profile": site_cfg.get("creator_profile", {}),
        "landing": landing_cfg,
        "themes": [{"id": t["id"], "name": t["name"], "tagline": t.get("tagline", ""), "swatch": t.get("swatch", []), "print_warning": bool(t.get("print_warning", False))} for t in list_themes()],
        "real_metrics": real_metrics[:8],
    }


FRONTEND_DIST: Path = ROOT_DIR / "frontend" / "dist"
ADMIN_DIST: Path = ROOT_DIR / "frontend" / "dist-admin"

if ADMIN_DIST.exists():
    @app.get("/admin/console-app/{asset_path:path}")
    async def serve_admin_console_asset(asset_path: str, request: Request) -> FileResponse:
        if await get_pg_admin_context(request) is None:
            raise HTTPException(status_code=403, detail="Admin session required.")
        candidate = (ADMIN_DIST / asset_path).resolve()
        if candidate.is_file() and ADMIN_DIST.resolve() in candidate.parents:
            return FileResponse(str(candidate))
        raise HTTPException(status_code=404, detail="Admin asset not found.")

if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str, request: Request) -> FileResponse:
        if full_path.startswith("api/") or full_path.startswith("admin/api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found.")
        if full_path in {"admin", "admin/"} and ADMIN_DIST.exists() and (ADMIN_DIST / "admin.html").is_file():
            if await get_pg_admin_context(request) is not None:
                return FileResponse(str(ADMIN_DIST / "admin.html"))
        candidate = (FRONTEND_DIST / full_path).resolve()
        if full_path and candidate.is_file() and FRONTEND_DIST.resolve() in candidate.parents:
            return FileResponse(str(candidate))
        return FileResponse(str(FRONTEND_DIST / "index.html"))
