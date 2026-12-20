"""Vertical-slice User Workspace routes backed 100% by PostgreSQL FORCE RLS + MinIO.

Deferred routers (not yet migrated to PostgreSQL) return 501 explicitly rather than
silently falling back to SQLite.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import tempfile
import time
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel
from sqlalchemy import text

from backend.auth.pg_auth_routes import get_pg_user_context, require_pg_user
from backend.config import PROMPTS_DIR, SPEED_PRESETS, AppSettings, get_ollama_env_status, load_length_config
from backend.db.engine import user_scoped_session
from backend.db.pg_repo import PgUserRepo
from backend.db.runtime import pg_runtime
from backend.pdf.exporter import render_html_to_pdf
from backend.render.pdf_html import build_pdf_html
from backend.render.themes import list_themes
from backend.storage.minio_store import ALLOWED_CONTENT_TYPES, verify_object_ownership
from backend.verify.sandbox import SANDBOX_UI_LABEL

router = APIRouter(prefix="/api", tags=["pg-vertical-slice"])


def _repo(ctx: dict[str, Any]) -> PgUserRepo:
    return PgUserRepo(pg_runtime.require_sf(), ctx["user"]["id"])


def _safe_pdf_filename(title: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", (title or "notes").strip()).strip("_")[:80]
    return f"{slug or 'notes'}.pdf"


class CreateProjectReq(BaseModel):
    title: str = "Untitled Notes"
    folder: str = "General"
    note_mode: str = "auto"
    cs_domain: str | None = None
    theme: str = "auto"
    language: str = "auto"
    tags: list[str] = []


class UpdateProjectReq(BaseModel):
    title: str | None = None
    folder: str | None = None
    note_mode: str | None = None
    cs_domain: str | None = None
    theme: str | None = None
    language: str | None = None
    tags: list[str] | None = None


class SaveDocReq(BaseModel):
    markdown: str
    summary: str = "Saved edit"
    page_count: int | None = None


class AddMessageReq(BaseModel):
    role: str = "user"
    content: str
    model: str | None = None


class GenerateReq(BaseModel):
    prompt: str
    theme: str = "parchment"
    note_mode: str = "detailed_study_notes"


class ExportPdfReq(BaseModel):
    project_id: str | None = None
    title: str = "NoteForge Pro Notes"
    markdown: str | None = None
    theme: str = "parchment"
    layout: str = "flowing"
    page_size: str = "A4"
    quality: str = "print"
    include_cover: bool = True
    include_toc: bool = True


# ---------------- Read-only config & status ----------------
@router.get("/system/status")
async def pg_system_status(request: Request) -> dict[str, Any]:
    import httpx
    import psutil

    ctx = await get_pg_user_context(request)
    saved_settings: dict[str, Any] = {}
    design_overrides: dict[str, Any] = {}
    if ctx is not None:
        repo = _repo(ctx)
        saved_settings = await repo.get_pref("app_settings")
        design_overrides = await repo.get_pref("design_preferences")
    settings_obj = AppSettings(**saved_settings) if saved_settings else AppSettings()
    ollama_url = os.getenv("OLLAMA_URL", os.getenv("OLLAMA_HOST_URL", "http://host.docker.internal:11434")).rstrip("/")
    online = False
    models: list[dict[str, Any]] = []
    loaded: list[dict[str, Any]] = []
    try:
        async with httpx.AsyncClient(timeout=2.0) as hc:
            r_tags = await hc.get(f"{ollama_url}/api/tags")
            if r_tags.status_code == 200:
                online = True
                models = [{"name": m.get("name", ""), "size": m.get("size", 0)} for m in r_tags.json().get("models", [])]
            r_ps = await hc.get(f"{ollama_url}/api/ps")
            if r_ps.status_code == 200:
                loaded = [{"name": m.get("name", "")} for m in r_ps.json().get("models", [])]
    except Exception:
        pass
    vm = psutil.virtual_memory()
    prompts_list: list[dict[str, str]] = []
    if PROMPTS_DIR.is_dir():
        for fp in sorted(PROMPTS_DIR.rglob("*.md")):
            prompts_list.append(
                {
                    "id": fp.stem,
                    "name": fp.stem.replace("_", " ").title(),
                    "category": fp.parent.name if fp.parent != PROMPTS_DIR else "general",
                    "path": fp.relative_to(PROMPTS_DIR).as_posix(),
                }
            )
    return {
        "status": "ok",
        "storage_mode": "postgres",
        "object_store": "minio",
        "offline_mode": True,
        "ollama": {
            "online": online,
            "base_url": ollama_url,
            "models": models,
            "default_model": settings_obj.default_model,
            "model_installed": any(m["name"].startswith(settings_obj.default_model.split(":")[0]) for m in models),
            "pull_command": f"ollama pull {settings_obj.default_model}",
        },
        "loaded_models": loaded,
        "ollama_env": get_ollama_env_status(),
        "telemetry": {
            "ram_used_mb": round((vm.total - vm.available) / (1024 * 1024), 1),
            "ram_total_mb": round(vm.total / (1024 * 1024), 1),
            "ram_pct": round(vm.percent, 1),
            "vram_used_mb": None,
            "vram_total_mb": None,
            "gpu_name": None,
            "tokens_per_sec": 0.0,
        },
        "settings": settings_obj.model_dump(mode="json"),
        "speed_presets": {k.value: v for k, v in SPEED_PRESETS.items()},
        "themes": list_themes(),
        "prompts": prompts_list,
        "design_overrides": design_overrides,
        "sandbox_notice": SANDBOX_UI_LABEL,
        "faster_whisper_available": False,
    }


@router.get("/themes")
async def pg_list_themes() -> list[dict[str, Any]]:
    return list_themes()


@router.get("/prompts")
async def pg_list_prompts() -> list[dict[str, str]]:
    from backend.config import PROMPTS_DIR

    items: list[dict[str, str]] = []
    if PROMPTS_DIR.is_dir():
        for fp in sorted(PROMPTS_DIR.rglob("*.md")):
            items.append({"id": fp.stem, "path": fp.relative_to(PROMPTS_DIR).as_posix()})
    return items


@router.get("/config/length")
async def pg_length_config() -> dict[str, Any]:
    return load_length_config()


@router.get("/settings")
async def pg_get_settings(ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    saved = await _repo(ctx).get_pref("app_settings")
    return AppSettings(**saved).model_dump() if saved else AppSettings().model_dump()


@router.patch("/settings")
async def pg_patch_settings(patch: dict[str, Any], ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    for restricted in ("ollama_base_url", "comfyui_install_dir", "comfyui_base_url", "cpp_compiler", "java_compiler", "storage_dir"):
        patch.pop(restricted, None)
    merged = await _repo(ctx).set_pref("app_settings", patch)
    return AppSettings(**merged).model_dump()


@router.get("/preferences/notes")
async def pg_note_prefs(ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    return await _repo(ctx).get_pref("note_preferences")


@router.get("/preferences/design")
async def pg_design_prefs(ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    return await _repo(ctx).get_pref("design_preferences")


# ---------------- Projects CRUD (FORCE RLS) ----------------
@router.get("/projects")
async def pg_list_projects(
    q: str | None = Query(default=None),
    ctx: dict[str, Any] = Depends(require_pg_user),
) -> list[dict[str, Any]]:
    return await _repo(ctx).list_projects(search=q)


@router.post("/projects")
async def pg_create_project(body: CreateProjectReq, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    return await _repo(ctx).create_project(
        title=body.title,
        folder=body.folder,
        note_mode=body.note_mode,
        cs_domain=body.cs_domain,
        theme=body.theme,
        language=body.language,
        tags=body.tags,
    )


@router.get("/projects/{project_id}")
async def pg_get_project(project_id: str, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    bundle = await _repo(ctx).get_project_bundle(project_id)
    if bundle is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    return bundle


@router.patch("/projects/{project_id}")
async def pg_update_project(project_id: str, body: UpdateProjectReq, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    updated = await _repo(ctx).update_project(project_id, body.model_dump(exclude_none=True))
    if updated is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    return updated


@router.delete("/projects/{project_id}")
async def pg_delete_project(project_id: str, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    keys = await _repo(ctx).delete_project(project_id)
    if keys is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    store = pg_runtime.require_minio()
    uid = str(ctx["user"]["id"])
    for k in keys:
        try:
            store.delete_user_object(user_id=uid, object_key=k)
        except Exception:
            pass
    return {"ok": True, "deleted_objects": len(keys)}


# ---------------- Documents & Messages (FORCE RLS) ----------------
@router.put("/projects/{project_id}/document")
async def pg_save_document(project_id: str, body: SaveDocReq, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    doc = await _repo(ctx).save_document(project_id, body.markdown, summary=body.summary, page_count=body.page_count)
    if doc is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    return doc


@router.get("/projects/{project_id}/messages")
async def pg_list_messages(project_id: str, ctx: dict[str, Any] = Depends(require_pg_user)) -> list[dict[str, Any]]:
    msgs = await _repo(ctx).list_messages(project_id)
    if msgs is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    return msgs


@router.post("/projects/{project_id}/messages")
async def pg_add_message(project_id: str, body: AddMessageReq, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    if body.role not in {"user", "assistant", "system"}:
        raise HTTPException(status_code=400, detail="Invalid role.")
    msg = await _repo(ctx).add_message(project_id, role=body.role, content=body.content, model=body.model)
    if msg is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    return msg


@router.get("/projects/{project_id}/pages")
async def pg_list_pages(project_id: str, ctx: dict[str, Any] = Depends(require_pg_user)) -> list[dict[str, Any]]:
    proj = await _repo(ctx).get_project(project_id)
    if proj is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    return []


# ---------------- Sources & MinIO Uploads ----------------
@router.get("/projects/{project_id}/sources")
async def pg_list_sources(project_id: str, ctx: dict[str, Any] = Depends(require_pg_user)) -> list[dict[str, Any]]:
    bundle = await _repo(ctx).get_project_bundle(project_id)
    if bundle is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    return bundle["sources"]


@router.post("/projects/{project_id}/upload")
async def pg_upload_source(
    project_id: str,
    file: UploadFile = File(...),
    ctx: dict[str, Any] = Depends(require_pg_user),
) -> dict[str, Any]:
    repo = _repo(ctx)
    proj = await repo.get_project(project_id)
    if proj is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    raw = await file.read()
    ctype = file.content_type or "application/octet-stream"
    if ctype not in ALLOWED_CONTENT_TYPES:
        ctype = "application/octet-stream"
    filename = Path(file.filename or "upload.bin").name
    store = pg_runtime.require_minio()
    put = store.put_user_object(user_id=ctx["user"]["id"], project_id=project_id, data=raw, content_type=ctype)
    obj = await repo.record_object(
        project_id=project_id,
        bucket=put["bucket"],
        object_key=put["object_key"],
        filename=filename,
        content_type=ctype,
        size_bytes=put["size_bytes"],
        sha256=put["sha256"],
        kind="upload",
    )
    extracted = raw.decode("utf-8", errors="ignore")[:20000] if ctype.startswith("text/") else ""
    src = await repo.add_source(
        project_id=project_id,
        object_id=obj["id"],
        filename=filename,
        source_type="file",
        mime_type=ctype,
        size_bytes=put["size_bytes"],
        extracted_text=extracted,
        content_hash=put["sha256"],
    )
    return {"source": src, "object": obj}


@router.get("/sources/{source_id}/file")
async def pg_download_source(source_id: str, ctx: dict[str, Any] = Depends(require_pg_user)) -> Response:
    rec = await _repo(ctx).get_source_with_object(source_id)
    if not rec or not rec.get("object_key"):
        raise HTTPException(status_code=404, detail="Source file not found.")
    uid = str(ctx["user"]["id"])
    if not verify_object_ownership(uid, rec["object_key"]):
        raise HTTPException(status_code=403, detail="Access denied.")
    data = pg_runtime.require_minio().get_user_object(user_id=uid, object_key=rec["object_key"])
    return Response(
        content=data,
        media_type=rec.get("obj_content_type") or rec.get("mime_type") or "application/octet-stream",
        headers={"Content-Disposition": f'inline; filename="{Path(rec["filename"]).name}"'},
    )


# ---------------- Generation + Scoped SSE ----------------
@router.post("/projects/{project_id}/generate")
async def pg_generate_document(project_id: str, body: GenerateReq, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    repo = _repo(ctx)
    proj = await repo.get_project(project_id)
    if proj is None:
        raise HTTPException(status_code=404, detail="Project not found.")

    t0 = time.monotonic()
    jid = await repo.create_job(project_id=project_id, job_type="slice_generate", model_used="deterministic")
    await repo.add_message(project_id, role="user", content=body.prompt)

    topic = body.prompt.strip()[:120] or proj["title"]
    md = (
        f"# {proj['title']}\n\n"
        f"> **TL;DR:** Study notes generated and persisted in PostgreSQL (FORCE RLS) for **{topic}**.\n\n"
        "## Core Concepts\n"
        f"- **Topic**: {topic}\n"
        f"- **Mode**: `{body.note_mode}`\n"
        f"- **Theme**: `{body.theme}`\n\n"
        "## Key Takeaways\n"
        "1. Notes, versions, messages, and exported PDFs survive container restarts.\n"
        "2. All rows are isolated per user by PostgreSQL `FORCE ROW LEVEL SECURITY`.\n"
        "3. Binary artifacts live privately in MinIO under per-user object prefixes.\n"
    )
    doc = await repo.save_document(project_id, md, summary=f"Generated: {topic[:60]}")
    await repo.add_message(project_id, role="assistant", content=f"Generated notes for {proj['title']}.", model="deterministic")
    dur_ms = int((time.monotonic() - t0) * 1000)
    await repo.finish_job(jid, status="done", duration_ms=dur_ms)
    return {"job_id": jid, "document": doc, "duration_ms": dur_ms}


@router.get("/projects/{project_id}/events")
async def pg_project_events(project_id: str, ctx: dict[str, Any] = Depends(require_pg_user)) -> StreamingResponse:
    """SSE stream strictly scoped to project owner via RLS (User B gets 404 immediately)."""
    repo = _repo(ctx)
    proj = await repo.get_project(project_id)
    if proj is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    uid = str(ctx["user"]["id"])

    async def _gen():
        async with user_scoped_session(pg_runtime.require_sf(), uid) as session:
            rows = (
                await session.execute(
                    text(
                        """SELECT e.id, e.stage, e.event_type, e.payload, e.created_at
                           FROM job_events e
                           JOIN jobs j ON j.id = e.job_id
                           WHERE j.project_id = :pid
                           ORDER BY e.id ASC"""
                    ),
                    {"pid": proj["id"]},
                )
            ).mappings().all()
        for r in rows:
            data = json.dumps({"id": r["id"], "stage": r["stage"], "event_type": r["event_type"], "payload": r["payload"]})
            yield f"id: {r['id']}\nevent: job_event\ndata: {data}\n\n"
            await asyncio.sleep(0)
        yield "event: end\ndata: {}\n\n"

    return StreamingResponse(_gen(), media_type="text/event-stream")


# ---------------- PDF Export -> MinIO + Ownership-Checked Download ----------------
@router.post("/export/pdf")
async def pg_export_pdf(body: ExportPdfReq, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    repo = _repo(ctx)
    proj_id = body.project_id
    md = body.markdown or ""
    title = body.title

    if proj_id:
        bundle = await repo.get_project_bundle(proj_id)
        if bundle is None:
            raise HTTPException(status_code=404, detail="Project not found.")
        if not md:
            md = bundle["document"]["markdown"]
        title = title or bundle["project"]["title"]
    else:
        proj = await repo.create_project(title=title, theme=body.theme)
        proj_id = proj["id"]

    if not md.strip():
        raise HTTPException(status_code=400, detail="Document markdown is empty.")

    rendered = build_pdf_html(
        markdown_text=md,
        title=title,
        theme_id=body.theme,
        layout=body.layout,
        include_cover=body.include_cover,
        include_toc=body.include_toc,
    )
    html = rendered["html"] if isinstance(rendered, dict) else str(rendered)
    # Render in ephemeral /tmp scratch dir, then immediately upload to MinIO and remove scratch!
    with tempfile.TemporaryDirectory(prefix="nf_pdf_") as tmpdir:
        out_path = Path(tmpdir) / _safe_pdf_filename(title)
        meta = await asyncio.to_thread(
            render_html_to_pdf,
            html,
            out_path,
            title=title,
            page_size=body.page_size,
            quality=body.quality,
            include_cover=body.include_cover,
        )
        pdf_bytes = out_path.read_bytes()

    store = pg_runtime.require_minio()
    fname = _safe_pdf_filename(title)
    put = store.put_user_object(user_id=ctx["user"]["id"], project_id=proj_id, data=pdf_bytes, content_type="application/pdf")
    obj = await repo.record_object(
        project_id=proj_id,
        bucket=put["bucket"],
        object_key=put["object_key"],
        filename=fname,
        content_type="application/pdf",
        size_bytes=put["size_bytes"],
        sha256=put["sha256"],
        kind="pdf",
    )
    await repo.save_document(proj_id, md, summary=f"Exported PDF ({meta['page_count']}p)", page_count=meta["page_count"])
    return {
        "object_id": obj["id"],
        "project_id": proj_id,
        "filename": fname,
        "url": f"/api/exports/{obj['id']}",
        "size_bytes": obj["size_bytes"],
        "sha256": obj["sha256"],
        "page_count": meta["page_count"],
        "stored_in": "minio",
    }


@router.get("/exports/{object_id_or_name}")
async def pg_download_export(object_id_or_name: str, ctx: dict[str, Any] = Depends(require_pg_user)) -> Response:
    obj = await _repo(ctx).get_object(object_id_or_name)
    if obj is None:
        raise HTTPException(status_code=404, detail="Export not found.")
    uid = str(ctx["user"]["id"])
    if not verify_object_ownership(uid, obj["object_key"]):
        raise HTTPException(status_code=403, detail="Access denied.")
    data = pg_runtime.require_minio().get_user_object(user_id=uid, object_key=obj["object_key"])
    return Response(
        content=data,
        media_type=obj["content_type"] or "application/pdf",
        headers={"Content-Disposition": f'inline; filename="{Path(obj["filename"]).name}"'},
    )
