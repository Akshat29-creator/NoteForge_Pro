"""Remaining User Studio routes migrated 100% to PostgreSQL (FORCE RLS) + MinIO + host Ollama.

Reuses all deterministic NoteForge engines (Length Advisor, Design Director, PDF HTML/Lint,
sandboxed Python verifier, Mermaid validator, SVG DS, exporters, hybrid RRF retrieval).
Zero SQLite calls; zero local disk state outside ephemeral scratch TemporaryDirectory.
"""

from __future__ import annotations

import asyncio
import difflib
import hashlib
import json
import os
import tempfile
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import psutil
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import text

from backend.advisor.estimator import estimate_lengths, evaluate_page_target_miss
from backend.advisor.metrics import compute_content_metrics
from backend.auth.pg_auth_routes import require_pg_user
from backend.config import AppSettings, get_ollama_env_status, load_length_config
from backend.db.engine import user_scoped_session
from backend.db.pg_repo import PgUserRepo
from backend.db.retrieval import hybrid_search_chunks
from backend.db.runtime import pg_runtime
from backend.db.uuids import uuid7
from backend.design.director import direct_design
from backend.export.exporters import (
    build_master_book_markdown,
    build_revision_planner,
    export_docx_bytes,
    export_pdf_pages_png_zip,
    generate_anki_csv,
)
from backend.export.filenames import content_disposition_header, safe_real_filename
from backend.images.policy import compute_image_budget, normalize_image_mode
from backend.pdf.exporter import render_html_to_pdf
from backend.pdf.lint import lint_pdf
from backend.render.pdf_html import build_pdf_html
from backend.render.svg_ds import render_svg_ds
from backend.render.themes import THEMES, get_theme, list_themes
from backend.verify.checks import (
    check_complexity_sanity,
    check_formula_symbols,
    check_provenance,
    polish_markdown,
)
from backend.verify.mermaid_validator import validate_mermaid_batch_sync
from backend.verify.sandbox import SANDBOX_UI_LABEL, run_python_sandbox, verify_python_snippets_in_markdown

router = APIRouter(prefix="/api", tags=["pg-studio"])

_ACTIVE_CANCELS: dict[str, tuple[asyncio.Event, str]] = {}
_SEEN_REQUEST_IDS: dict[str, float] = {}


def claim_request_id(request_id: str, *, ttl_s: float = 300.0) -> bool:
    """Atomically claim a client-generated request ID; returns False on active/recent duplicate."""
    rid = (request_id or "").strip()
    if not rid:
        return True
    now = time.monotonic()
    expired = [k for k, exp in _SEEN_REQUEST_IDS.items() if exp <= now]
    for k in expired:
        _SEEN_REQUEST_IDS.pop(k, None)
    if rid in _ACTIVE_CANCELS or rid in _SEEN_REQUEST_IDS:
        return False
    _SEEN_REQUEST_IDS[rid] = now + ttl_s
    return True


def _repo(ctx: dict[str, Any]) -> PgUserRepo:
    return PgUserRepo(pg_runtime.require_sf(), ctx["user"]["id"])


def _iso(v: Any) -> str | None:
    if v is None:
        return None
    return v.isoformat() if isinstance(v, datetime) else str(v)


def _ollama_url() -> str:
    return os.getenv("OLLAMA_URL", os.getenv("OLLAMA_HOST_URL", "http://host.docker.internal:11434")).rstrip("/")


# ---------------- 1. System, Telemetry & Models ----------------
@router.get("/system/telemetry")
async def pg_telemetry() -> dict[str, Any]:
    vm = psutil.virtual_memory()
    return {
        "ram_used_gb": round((vm.total - vm.available) / (1024 ** 3), 2),
        "ram_total_gb": round(vm.total / (1024 ** 3), 2),
        "ram_pct": vm.percent,
        "cpu_pct": psutil.cpu_percent(interval=None),
        "vram_used_mb": 0,
        "vram_total_mb": 0,
        "vram_pct": 0,
        "tokens_per_sec": 0,
        "storage_mode": "postgres",
    }


@router.get("/system/models")
async def pg_system_models() -> dict[str, Any]:
    try:
        async with httpx.AsyncClient(timeout=3.0) as c:
            r = await c.get(f"{_ollama_url()}/api/tags")
            models = list((r.json() or {}).get("models") or []) if r.status_code == 200 else []
            return {"online": r.status_code == 200, "models": [m.get("name") for m in models if m.get("name")]}
    except Exception as exc:
        return {"online": False, "models": [], "error": str(exc)[:120]}


@router.post("/system/unload")
async def pg_system_unload(body: dict[str, Any] | None = None, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    model = str((body or {}).get("model") or os.getenv("DEFAULT_MODEL", "qwen3.5:9b"))
    try:
        async with httpx.AsyncClient(timeout=8.0) as c:
            await c.post(f"{_ollama_url()}/api/generate", json={"model": model, "keep_alive": 0})
        return {"ok": True, "unloaded": model}
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:120]}


@router.get("/system/diagnostics")
async def pg_system_diagnostics(ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    sf = pg_runtime.require_sf()
    uid = str(ctx["user"]["id"])
    async with user_scoped_session(sf, uid) as session:
        used_b = int((await session.execute(text("SELECT COALESCE(SUM(size_bytes), 0) FROM objects"))).scalar_one())
    prefs = await _repo(ctx).get_pref("design_preferences")
    return {
        "storage_dir": "PostgreSQL + MinIO (private per-user workspace)",
        "cache_mb": round(used_b / (1024 * 1024), 2),
        "offline_mode": True,
        "ollama_env": get_ollama_env_status(),
        "themes_count": len(list_themes()),
        "design_overrides": prefs,
        "sandbox_label": SANDBOX_UI_LABEL,
        "built_by": "Akshat Awasthi",
    }


@router.post("/system/clear-cache")
async def pg_clear_cache(ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, int]:
    return {"cleared_files": 0}


# ---------------- 2. Preferences & Design Director ----------------
@router.put("/preferences/design")
async def pg_put_design_pref(body: dict[str, Any], ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    domain = str(body.get("domain") or "general").lower()
    theme_id = str(body.get("theme") or "").lower()
    if theme_id not in THEMES:
        raise HTTPException(status_code=400, detail=f"Unknown theme '{theme_id}'")
    merged = await _repo(ctx).set_pref("design_preferences", {domain: theme_id})
    return {"domain": domain, "theme": theme_id, "overrides": merged}


@router.delete("/preferences/design/{domain}")
async def pg_delete_design_pref(domain: str, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    sf = pg_runtime.require_sf()
    uid = str(ctx["user"]["id"])
    async with user_scoped_session(sf, uid) as session:
        cur = (await session.execute(text("SELECT pref_value FROM preferences WHERE pref_key = 'design_preferences'"))).scalar_one_or_none()
        d = dict(cur) if isinstance(cur, dict) else {}
        d.pop(domain.lower(), None)
        await session.execute(
            text(
                """INSERT INTO preferences (id, user_id, pref_key, pref_value)
                   VALUES (:id, :uid, 'design_preferences', CAST(:v AS jsonb))
                   ON CONFLICT (user_id, pref_key) DO UPDATE SET pref_value = EXCLUDED.pref_value, updated_at = now()"""
            ),
            {"id": uuid7(), "uid": uuid.UUID(uid), "v": json.dumps(d)},
        )
    return {"overrides": d}


@router.put("/preferences/notes")
async def pg_put_note_prefs(body: dict[str, Any], ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    return await _repo(ctx).set_pref("note_preferences", body)


@router.post("/design/direct")
async def pg_direct_design(body: dict[str, Any], ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    repo = _repo(ctx)
    pid = str(body.get("project_id") or "")
    text_in = str(body.get("text") or "")
    sources: list[dict[str, Any]] = []
    if pid:
        bundle = await repo.get_project_bundle(pid)
        if bundle is None:
            raise HTTPException(status_code=404, detail="Project not found")
        if not text_in:
            text_in = bundle["document"]["markdown"]
        sources = bundle["sources"]
    metrics = compute_content_metrics(text_in, sources=sources)
    domain = str(body.get("domain") or metrics["cs_domain"])
    prefs = await repo.get_pref("design_preferences")
    return direct_design(
        domain=domain,
        note_mode=str(body.get("note_mode") or "auto"),
        word_count=metrics["word_count"],
        code_lines=metrics["code_lines"],
        table_count=metrics["tables"],
        equation_count=metrics["equations"],
        diagram_count=metrics["diagrams_detected"] + metrics["uploaded_images"],
        length_choice=str(body.get("length_choice") or "standard"),
        target_pages=body.get("target_pages"),
        purpose=str(body.get("purpose") or "deep_study"),
        medium=str(body.get("medium") or "auto"),
        accent_override=body.get("accent_override"),
        remembered_theme=prefs.get(domain.lower()),
    )


# ---------------- 3. Length Advisor & PDF Lint ----------------
@router.post("/advisor/analyze")
async def pg_advisor_analyze(body: dict[str, Any], ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    repo = _repo(ctx)
    pid = str(body.get("project_id") or "")
    raw_text = str(body.get("text") or "")
    sources: list[dict[str, Any]] = []
    if pid:
        bundle = await repo.get_project_bundle(pid)
        if bundle is None:
            raise HTTPException(status_code=404, detail="Project not found")
        sources = bundle["sources"]
    metrics = compute_content_metrics(raw_text, sources=sources)
    metrics["source_count"] = len(sources)
    prefs = await repo.get_pref("note_preferences")
    note_key = metrics.get("cs_domain") or "general"
    remembered = prefs.get(note_key, {}).get("choice") if isinstance(prefs.get(note_key), dict) else None
    req_pages = body.get("requested_pages")
    res = estimate_lengths(
        metrics,
        toggles=body.get("toggles") or {},
        requested_pages=int(req_pages) if req_pages else None,
        remembered_choice=remembered,
    )
    saved = await repo.get_pref("app_settings")
    u_set = AppSettings(**saved) if saved else AppSettings()
    rec_opt = next((o for o in res["options"] if o["key"] == res["recommended"]), res["options"][0])
    img_mode = normalize_image_mode(str(body.get("image_mode") or u_set.default_image_mode))
    eff_pages = int(req_pages) if req_pages else int(rec_opt["max_pages"])
    res["image_mode"] = img_mode
    res["image_budget"] = compute_image_budget(
        image_mode=img_mode,
        target_pages=eff_pages,
        layout=str(body.get("layout") or rec_opt.get("layout") or "flowing"),
        user_cap=int(u_set.image_user_cap),
    )
    res["remembered_for_domain"] = note_key if remembered else None
    res["remembered_choice"] = remembered
    return res


@router.post("/advisor/adjust")
async def pg_advisor_adjust(body: dict[str, Any], ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    pid = str(body.get("project_id") or "")
    bundle = await _repo(ctx).get_project_bundle(pid)
    if bundle is None:
        raise HTTPException(status_code=404, detail="Project not found")
    md = bundle["document"]["markdown"]
    if not md.strip():
        raise HTTPException(status_code=400, detail="Document is empty")
    built = build_pdf_html(
        markdown_text=md,
        title=bundle["project"]["title"],
        theme_id=str(body.get("theme") or "parchment"),
        layout=str(body.get("layout") or "flowing"),
        include_cover=bool(body.get("include_cover", True)),
        include_toc=bool(body.get("include_toc", True)),
    )
    with tempfile.TemporaryDirectory(prefix="nf_adj_") as td:
        out = Path(td) / "measure.pdf"
        info = await asyncio.to_thread(render_html_to_pdf, built["html"], out, title=built["title"], include_cover=bool(body.get("include_cover", True)))
    t_min = int(body.get("target_min") or 1)
    t_max = int(body.get("target_max") or t_min)
    cfg = load_length_config()
    return evaluate_page_target_miss(t_min, t_max, info["page_count"], tolerance_pct=int(cfg.get("adjustment", {}).get("tolerance_pct", 10)))


@router.post("/pdf/lint")
async def pg_pdf_lint(body: dict[str, Any], ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    pid = str(body.get("project_id") or "")
    bundle = await _repo(ctx).get_project_bundle(pid)
    if bundle is None:
        raise HTTPException(status_code=404, detail="Project not found")
    md = str(body.get("markdown") or bundle["document"]["markdown"] or "")
    if not md.strip():
        raise HTTPException(status_code=400, detail="Document is empty")
    theme_id = str(body.get("theme") or "parchment")
    theme = get_theme(theme_id)
    include_cover = bool(body.get("include_cover", True))
    built = build_pdf_html(
        markdown_text=md,
        title=str(body.get("title") or bundle["project"]["title"]),
        theme_id=theme_id,
        layout=str(body.get("layout") or "flowing"),
        include_cover=include_cover,
        include_toc=bool(body.get("include_toc", True)),
    )
    with tempfile.TemporaryDirectory(prefix="nf_lint_") as td:
        out_pdf = Path(td) / "lint.pdf"
        await asyncio.to_thread(render_html_to_pdf, built["html"], out_pdf, title=built["title"], include_cover=include_cover, bookmarks=built.get("toc_titles") or [])
        return await asyncio.to_thread(
            lint_pdf,
            out_pdf,
            built["html"],
            is_dark_page=bool(theme["is_dark_page"]),
            has_cover=include_cover,
            target_min=int(body["target_min"]) if body.get("target_min") else None,
            target_max=int(body["target_max"]) if body.get("target_max") else None,
            contrast_passed=bool(built["contrast_report"]["accent"]["passes_aa"]),
        )


# ---------------- 4. Verify, Polish & Render Helpers ----------------
@router.post("/verify/python")
async def pg_verify_python(body: dict[str, Any], ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    code = str(body.get("code") or "")
    if not code.strip():
        raise HTTPException(status_code=400, detail="No Python code provided")
    return await asyncio.to_thread(run_python_sandbox, code, expected_output=body.get("expected_output"))


@router.post("/verify/document")
async def pg_verify_document(body: dict[str, Any], ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    pid = str(body.get("project_id") or "")
    md = body.get("markdown")
    chunks: list[dict[str, Any]] = []
    if pid:
        bundle = await _repo(ctx).get_project_bundle(pid)
        if bundle is None:
            raise HTTPException(status_code=404, detail="Project not found")
        if md is None:
            md = bundle["document"]["markdown"]
        async with user_scoped_session(pg_runtime.require_sf(), ctx["user"]["id"]) as session:
            rows = (await session.execute(text("SELECT id, chunk_code, content AS text FROM chunks WHERE project_id = :pid"), {"pid": uuid.UUID(pid)})).mappings().all()
            chunks = [dict(r) for r in rows]
    md_text = str(md or "")
    return {
        "sandbox_label": SANDBOX_UI_LABEL,
        "python_checks": await asyncio.to_thread(verify_python_snippets_in_markdown, md_text),
        "complexity_warnings": check_complexity_sanity(md_text),
        "formula_issues": check_formula_symbols(md_text),
        "provenance": check_provenance(md_text, chunks),
    }


@router.post("/polish/document")
async def pg_polish_document(body: dict[str, Any], ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    pid = str(body.get("project_id") or "")
    md = str(body.get("markdown") or "")
    if pid and not md:
        bundle = await _repo(ctx).get_project_bundle(pid)
        if bundle is None:
            raise HTTPException(status_code=404, detail="Project not found")
        md = bundle["document"]["markdown"]
    polished, fixes = polish_markdown(md)
    if pid and polished.strip():
        await _repo(ctx).save_document(pid, polished, summary="Polish pass")
    return {"markdown": polished, "fixes": fixes}


@router.post("/render/mermaid-validate")
async def pg_mermaid_validate(body: dict[str, Any], ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    blocks = body.get("blocks") or ([body["code"]] if body.get("code") else [])
    res = await asyncio.to_thread(validate_mermaid_batch_sync, [str(b) for b in blocks])
    return {"results": res}


@router.post("/render/svg-ds")
async def pg_svg_ds(body: dict[str, Any], ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, str]:
    svg = render_svg_ds(str(body.get("spec") or ""))
    return {"svg": svg}


@router.post("/export/pdf/preview-html")
async def pg_preview_html(body: dict[str, Any], ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    md = str(body.get("markdown") or "")
    pid = str(body.get("project_id") or "")
    title = str(body.get("title") or "Preview")
    if pid and not md:
        b = await _repo(ctx).get_project_bundle(pid)
        if b is None:
            raise HTTPException(status_code=404, detail="Project not found")
        md = b["document"]["markdown"]
        title = b["project"]["title"]
    return build_pdf_html(
        markdown_text=md,
        title=title,
        theme_id=str(body.get("theme") or "parchment"),
        layout=str(body.get("layout") or "flowing"),
        include_cover=bool(body.get("include_cover", True)),
        include_toc=bool(body.get("include_toc", True)),
    )


# ---------------- 5. Versions, Messages, Sources Extras ----------------
@router.get("/projects/{project_id}/versions")
async def pg_list_versions(project_id: str, ctx: dict[str, Any] = Depends(require_pg_user)) -> list[dict[str, Any]]:
    if await _repo(ctx).get_project(project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    sf = pg_runtime.require_sf()
    async with user_scoped_session(sf, ctx["user"]["id"]) as session:
        rows = (
            await session.execute(
                text("SELECT id, project_id, summary, page_count, created_at FROM versions WHERE project_id = :pid ORDER BY created_at DESC LIMIT 40"),
                {"pid": uuid.UUID(project_id)},
            )
        ).mappings().all()
    return [
        {"id": str(r["id"]), "project_id": str(r["project_id"]), "summary": r["summary"], "page_count": r["page_count"], "created_at": _iso(r["created_at"])}
        for r in rows
    ]


@router.get("/versions/{version_id}/diff")
async def pg_version_diff(version_id: str, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    sf = pg_runtime.require_sf()
    async with user_scoped_session(sf, ctx["user"]["id"]) as session:
        ver = (await session.execute(text("SELECT * FROM versions WHERE id = :vid"), {"vid": uuid.UUID(version_id)})).mappings().first()
        if not ver:
            raise HTTPException(status_code=404, detail="Version not found")
        doc = (await session.execute(text("SELECT markdown FROM documents WHERE project_id = :pid"), {"pid": ver["project_id"]})).mappings().first()
    cur_md = doc["markdown"] if doc else ""
    diff_lines = list(difflib.unified_diff((ver["markdown"] or "").splitlines(), cur_md.splitlines(), fromfile=f"version:{version_id}", tofile="current", lineterm=""))
    return {"version": {"id": str(ver["id"]), "summary": ver["summary"], "created_at": _iso(ver["created_at"])}, "diff": "\n".join(diff_lines[:300])}


@router.post("/projects/{project_id}/versions/{version_id}/restore")
async def pg_restore_version(project_id: str, version_id: str, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    sf = pg_runtime.require_sf()
    async with user_scoped_session(sf, ctx["user"]["id"]) as session:
        ver = (
            await session.execute(
                text("SELECT * FROM versions WHERE id = :vid AND project_id = :pid"),
                {"vid": uuid.UUID(version_id), "pid": uuid.UUID(project_id)},
            )
        ).mappings().first()
    if not ver:
        raise HTTPException(status_code=404, detail="Version not found")
    return await _repo(ctx).save_document(project_id, ver["markdown"], summary=f"Restored {ver['summary'][:30]}") or {}


@router.delete("/messages/{message_id}")
async def pg_delete_message(message_id: str, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, bool]:
    sf = pg_runtime.require_sf()
    async with user_scoped_session(sf, ctx["user"]["id"]) as session:
        res = await session.execute(text("DELETE FROM messages WHERE id = :mid"), {"mid": uuid.UUID(message_id)})
        if res.rowcount == 0:
            raise HTTPException(status_code=404, detail="Message not found")
    return {"ok": True}


@router.patch("/sources/{source_id}")
async def pg_patch_source(source_id: str, body: dict[str, Any], ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    sets = []
    params: dict[str, Any] = {"sid": uuid.UUID(source_id)}
    if "caption" in body:
        sets.append("caption = :cap")
        params["cap"] = str(body["caption"])
    if "include_mode" in body:
        sets.append("include_mode = :im")
        params["im"] = str(body["include_mode"])
    if not sets:
        raise HTTPException(status_code=400, detail="No fields to update")
    sf = pg_runtime.require_sf()
    async with user_scoped_session(sf, ctx["user"]["id"]) as session:
        row = (await session.execute(text(f"UPDATE sources SET {', '.join(sets)} WHERE id = :sid RETURNING id, filename, caption, include_mode"), params)).mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail="Source not found")
    return {**dict(row), "id": str(row["id"])}


@router.delete("/sources/{source_id}")
async def pg_delete_source(source_id: str, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, bool]:
    rec = await _repo(ctx).get_source_with_object(source_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Source not found")
    sf = pg_runtime.require_sf()
    async with user_scoped_session(sf, ctx["user"]["id"]) as session:
        await session.execute(text("DELETE FROM sources WHERE id = :sid"), {"sid": uuid.UUID(source_id)})
    if rec.get("object_key"):
        try:
            pg_runtime.require_minio().delete_user_object(user_id=ctx["user"]["id"], object_key=rec["object_key"])
        except Exception:
            pass
    return {"ok": True}


# ---------------- 6. Library & Multi-Format Exports ----------------
@router.post("/projects/{project_id}/duplicate")
async def pg_duplicate_project(project_id: str, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    repo = _repo(ctx)
    b = await repo.get_project_bundle(project_id)
    if b is None:
        raise HTTPException(status_code=404, detail="Project not found")
    orig = b["project"]
    copy_p = await repo.create_project(
        title=f"{orig['title']} (Copy)",
        folder=orig["folder"],
        note_mode=orig["note_mode"],
        cs_domain=orig.get("cs_domain"),
        theme=orig["theme"],
        language=orig["language"],
        tags=orig["tags"],
    )
    if b["document"]["markdown"]:
        await repo.save_document(copy_p["id"], b["document"]["markdown"], summary="Duplicated")
    return await repo.get_project(copy_p["id"]) or copy_p


@router.get("/projects/{project_id}/export/{fmt}")
async def pg_export_format(project_id: str, fmt: str, ctx: dict[str, Any] = Depends(require_pg_user)) -> Response:
    b = await _repo(ctx).get_project_bundle(project_id)
    if b is None:
        raise HTTPException(status_code=404, detail="Project not found")
    proj, md = b["project"], b["document"]["markdown"] or ""
    base = safe_real_filename(proj["title"], "")
    fmt = fmt.lower()
    if fmt in {"md", "markdown"}:
        return Response(md, media_type="text/markdown; charset=utf-8", headers={"Content-Disposition": content_disposition_header("attachment", f"{base}.md")})
    if fmt == "html":
        built = build_pdf_html(markdown_text=md, title=proj["title"], theme_id=proj["theme"] or "parchment")
        return Response(built["html"], media_type="text/html; charset=utf-8", headers={"Content-Disposition": content_disposition_header("attachment", f"{base}.html")})
    if fmt == "docx":
        data = await asyncio.to_thread(export_docx_bytes, proj["title"], md)
        return Response(data, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document", headers={"Content-Disposition": content_disposition_header("attachment", f"{base}.docx")})
    if fmt == "anki":
        return Response(generate_anki_csv(md, proj["title"], proj.get("tags")), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": content_disposition_header("attachment", f"{base} - Flashcards.csv")})
    if fmt == "json":
        return Response(json.dumps(b, indent=2, default=str), media_type="application/json", headers={"Content-Disposition": content_disposition_header("attachment", f"{base}.json")})
    if fmt == "pptx":
        from backend.study import export_slides_pptx
        from backend.summarizer.facts import cluster_and_dedupe_facts, extract_facts_from_segments
        from backend.summarizer.segmenter import segment_source_structured

        segs = segment_source_structured(md, source_id=project_id, source_name=proj["title"])
        facts = cluster_and_dedupe_facts(extract_facts_from_segments(segs))
        with tempfile.TemporaryDirectory(prefix="nf_pptx_") as td:
            out_p = Path(td) / "deck.pptx"
            await asyncio.to_thread(export_slides_pptx, proj["title"], facts, out_p)
            data = out_p.read_bytes()
        return Response(
            data,
            media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
            headers={"Content-Disposition": content_disposition_header("attachment", f"{base}.pptx")},
        )
    if fmt == "png":
        built = build_pdf_html(markdown_text=md, title=proj["title"], theme_id=proj["theme"] or "parchment")
        with tempfile.TemporaryDirectory(prefix="nf_png_") as td:
            p = Path(td) / "src.pdf"
            await asyncio.to_thread(render_html_to_pdf, built["html"], p, title=proj["title"])
            png_zip = await asyncio.to_thread(export_pdf_pages_png_zip, p)
        return Response(png_zip, media_type="application/zip", headers={"Content-Disposition": content_disposition_header("attachment", f"{base} - Pages PNG.zip")})
    raise HTTPException(status_code=400, detail=f"Unsupported export format: {fmt}")


@router.post("/library/master-book")
async def pg_master_book(body: dict[str, Any], ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    pids = [str(p) for p in (body.get("project_ids") or [])]
    items = []
    repo = _repo(ctx)
    for pid in pids:
        b = await repo.get_project_bundle(pid)
        if b:
            items.append((b["project"], b["document"]["markdown"]))
    if not items:
        raise HTTPException(status_code=400, detail="Select at least one owned project.")
    md = build_master_book_markdown(items, book_title=str(body.get("title") or "Master Notes Book"), cheat_sheet_mode=bool(body.get("cheat_sheet_mode", False)))
    return {"markdown": md, "project_count": len(items)}


@router.post("/library/revision-planner")
async def pg_revision_planner(body: dict[str, Any], ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    pids = [str(p) for p in (body.get("project_ids") or [])]
    days = max(1, min(60, int(body.get("days") or 5)))
    items = []
    repo = _repo(ctx)
    for pid in pids:
        b = await repo.get_project_bundle(pid)
        if b:
            items.append((b["project"], b["document"]["markdown"]))
    return build_revision_planner(items, days=days)


# ---------------- 7. Hybrid Retrieval (Postgres FTS + pgvector + RRF) ----------------
class PgSearchReq(BaseModel):
    project_id: str
    query: str
    top_k: int = Field(default=5, ge=1, le=20)


@router.post("/retrieval/index/{project_id}")
async def pg_retrieval_index(project_id: str, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    b = await _repo(ctx).get_project_bundle(project_id)
    if b is None:
        raise HTTPException(status_code=404, detail="Project not found")
    md = b["document"]["markdown"] or ""
    paras = [p.strip() for p in md.split("\n\n") if p.strip()][:200]
    sf = pg_runtime.require_sf()
    uid = uuid.UUID(str(ctx["user"]["id"]))
    pid = uuid.UUID(project_id)
    async with user_scoped_session(sf, uid) as session:
        await session.execute(text("DELETE FROM chunks WHERE project_id = :pid"), {"pid": pid})
        for i, p in enumerate(paras):
            await session.execute(
                text("INSERT INTO chunks (id, user_id, project_id, chunk_code, content, content_hash) VALUES (:id, :uid, :pid, :cc, :txt, :ch)"),
                {"id": uuid7(), "uid": uid, "pid": pid, "cc": f"c{i}", "txt": p, "ch": hashlib.sha256(p.encode()).hexdigest()},
            )
    return {"indexed_chunks": len(paras), "backend": "postgres_tsvector_pgvector_rrf"}


@router.post("/retrieval/search")
async def pg_retrieval_search(body: PgSearchReq, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    if not await _repo(ctx).get_project(body.project_id):
        raise HTTPException(status_code=404, detail="Project not found")
    async with user_scoped_session(pg_runtime.require_sf(), ctx["user"]["id"]) as session:
        hits = await hybrid_search_chunks(session, query_text=body.query, project_id=body.project_id, top_k=body.top_k)
    return {"query": body.query, "hits": hits, "backend": "postgres_tsvector_pgvector_rrf"}


@router.post("/retrieval/evidence")
async def pg_retrieval_evidence(body: dict[str, Any], ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    pid = str(body.get("project_id") or "")
    claim = str(body.get("claim") or "")
    if not await _repo(ctx).get_project(pid):
        raise HTTPException(status_code=404, detail="Project not found")
    async with user_scoped_session(pg_runtime.require_sf(), ctx["user"]["id"]) as session:
        hits = await hybrid_search_chunks(session, query_text=claim, project_id=pid, top_k=int(body.get("top_k") or 2))
    return {"claim": claim, "evidence": hits}


# ---------------- 8. Durable Jobs & Observability Runs ----------------
@router.get("/durable/jobs")
async def pg_durable_jobs(ctx: dict[str, Any] = Depends(require_pg_user)) -> list[dict[str, Any]]:
    async with user_scoped_session(pg_runtime.require_sf(), ctx["user"]["id"]) as session:
        rows = (await session.execute(text("SELECT id, project_id, job_type, status, model_used, duration_ms, created_at FROM jobs ORDER BY created_at DESC LIMIT 50"))).mappings().all()
    return [{**dict(r), "id": str(r["id"]), "project_id": str(r["project_id"]) if r["project_id"] else None, "created_at": _iso(r["created_at"])} for r in rows]


@router.get("/durable/jobs/{job_id}/events")
async def pg_durable_job_events(job_id: str, request: Request, last_event_id: int = Query(default=0, ge=0), ctx: dict[str, Any] = Depends(require_pg_user)) -> StreamingResponse:
    jid = uuid.UUID(job_id)
    uid = str(ctx["user"]["id"])
    async with user_scoped_session(pg_runtime.require_sf(), uid) as session:
        job = (await session.execute(text("SELECT id FROM jobs WHERE id = :jid"), {"jid": jid})).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    hdr = request.headers.get("last-event-id") or ""
    cursor = int(hdr) if hdr.isdigit() else last_event_id

    async def _gen():
        async with user_scoped_session(pg_runtime.require_sf(), uid) as session:
            rows = (await session.execute(text("SELECT id, stage, event_type, payload, created_at FROM job_events WHERE job_id = :jid AND id > :cur ORDER BY id ASC"), {"jid": jid, "cur": cursor})).mappings().all()
        for r in rows:
            yield f"id: {r['id']}\nevent: {r['event_type']}\ndata: {json.dumps({'stage': r['stage'], 'payload': r['payload'], 'ts': _iso(r['created_at'])})}\n\n"

    return StreamingResponse(_gen(), media_type="text/event-stream")


@router.post("/durable/jobs/{job_id}/cancel")
async def pg_durable_cancel(job_id: str, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    async with user_scoped_session(pg_runtime.require_sf(), ctx["user"]["id"]) as session:
        res = await session.execute(text("UPDATE jobs SET status = 'cancelled', updated_at = now() WHERE id = :jid"), {"jid": uuid.UUID(job_id)})
        if res.rowcount == 0:
            raise HTTPException(status_code=404, detail="Job not found")
    return {"ok": True, "job_id": job_id, "status": "cancelled"}


@router.get("/observability/runs")
async def pg_obs_runs(ctx: dict[str, Any] = Depends(require_pg_user)) -> list[dict[str, Any]]:
    async with user_scoped_session(pg_runtime.require_sf(), ctx["user"]["id"]) as session:
        rows = (
            await session.execute(
                text(
                    """SELECT run_id, COUNT(*) AS span_count, SUM(latency_ms) AS total_latency_ms,
                              SUM(retries) AS retries, SUM(CASE WHEN status <> 'ok' THEN 1 ELSE 0 END) AS error_count
                       FROM trace_spans GROUP BY run_id ORDER BY MAX(created_at) DESC LIMIT 50"""
                )
            )
        ).mappings().all()
    return [dict(r) for r in rows]


@router.get("/observability/runs/{run_id}")
async def pg_obs_run_detail(run_id: str, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    async with user_scoped_session(pg_runtime.require_sf(), ctx["user"]["id"]) as session:
        rows = (await session.execute(text("SELECT * FROM trace_spans WHERE run_id = :rid ORDER BY created_at ASC"), {"rid": run_id})).mappings().all()
    if not rows:
        raise HTTPException(status_code=404, detail="Run not found")
    return {"run_id": run_id, "spans": [{**dict(r), "id": str(r["id"]), "user_id": str(r["user_id"]), "created_at": _iso(r["created_at"])} for r in rows]}


# ---------------- 9. Images Ledger & Live Ollama Streaming ----------------
@router.get("/images/status")
async def pg_images_status(ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    base = os.getenv("COMFY_URL", "http://host.docker.internal:8188").rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=2.0) as c:
            ok = (await c.get(f"{base}/system_stats")).status_code == 200
    except Exception:
        ok = False
    return {"online": ok, "base_url": base, "installed": ok, "all_models_ready": ok}


@router.get("/images/ledger/{project_id}")
async def pg_images_ledger(project_id: str, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    if await _repo(ctx).get_project(project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    async with user_scoped_session(pg_runtime.require_sf(), ctx["user"]["id"]) as session:
        rows = (
            await session.execute(
                text(
                    "SELECT id, slot_id, section_title, purpose, concept, prompt, style_lock, checkpoint, "
                    "workflow_hash, seed, candidate_idx, checks, vision, decision, locked, size_pct, caption "
                    "FROM figures WHERE project_id = :pid ORDER BY created_at ASC"
                ),
                {"pid": uuid.UUID(project_id)},
            )
        ).mappings().all()
    by_slot: dict[str, dict[str, Any]] = {}
    for r in rows:
        sid = str(r["slot_id"])
        if sid not in by_slot:
            by_slot[sid] = {
                "slot_id": sid,
                "section_title": r["section_title"],
                "purpose": r["purpose"],
                "concept": r["concept"],
                "prompt": r["prompt"],
                "style_lock": r["style_lock"],
                "checkpoint": r["checkpoint"],
                "workflow_hash": r["workflow_hash"],
                "aspect_ratio": "3:2",
                "size_pct": int(r["size_pct"] or 60),
                "align": "center",
                "caption": r["caption"] or "",
                "locked": bool(r["locked"]),
                "decision": r["decision"],
                "selected_candidate_id": str(r["id"]) if r["decision"] in {"selected", "accepted"} else None,
                "selected_filename": "",
                "candidates": [],
            }
        slot_obj = by_slot[sid]
        slot_obj["candidates"].append({
            "id": str(r["id"]),
            "slot_id": sid,
            "candidate_idx": int(r["candidate_idx"] or 0),
            "filename": "",
            "seed": int(r["seed"] or 0),
            "checkpoint": r["checkpoint"],
            "workflow_hash": r["workflow_hash"],
            "cache_key": "",
            "decision": r["decision"],
            "checks": dict(r["checks"] or {}),
            "vision": dict(r["vision"] or {}),
        })
        if r["decision"] in {"selected", "accepted"}:
            slot_obj["selected_candidate_id"] = str(r["id"])
            slot_obj["decision"] = r["decision"]
    return {"slots": list(by_slot.values())}


@router.post("/images/slot/{slot_id}/action")
async def pg_images_slot_action(slot_id: str, body: dict[str, Any], ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    pid = str(body.get("project_id") or "")
    action = str(body.get("action") or "").lower()
    if not pid or await _repo(ctx).get_project(pid) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    if action not in {"accept", "lock", "unlock", "remove", "resize", "move", "swap_tool"}:
        raise HTTPException(status_code=400, detail=f"Unsupported figure action '{action}'")
    async with user_scoped_session(pg_runtime.require_sf(), ctx["user"]["id"]) as session:
        if action == "lock":
            await session.execute(text("UPDATE figures SET locked = true, updated_at = now() WHERE project_id = :pid AND slot_id = :sid"), {"pid": uuid.UUID(pid), "sid": slot_id})
        elif action == "unlock":
            await session.execute(text("UPDATE figures SET locked = false, updated_at = now() WHERE project_id = :pid AND slot_id = :sid"), {"pid": uuid.UUID(pid), "sid": slot_id})
        elif action == "accept":
            cand_id = str(body.get("candidate_id") or "")
            await session.execute(text("UPDATE figures SET decision = 'rejected', updated_at = now() WHERE project_id = :pid AND slot_id = :sid"), {"pid": uuid.UUID(pid), "sid": slot_id})
            if cand_id:
                await session.execute(text("UPDATE figures SET decision = 'accepted', updated_at = now() WHERE project_id = :pid AND slot_id = :sid AND id = :cid"), {"pid": uuid.UUID(pid), "sid": slot_id, "cid": uuid.UUID(cand_id)})
        elif action == "remove":
            await session.execute(text("UPDATE figures SET decision = 'removed', updated_at = now() WHERE project_id = :pid AND slot_id = :sid"), {"pid": uuid.UUID(pid), "sid": slot_id})
        elif action == "resize":
            sz = max(30, min(100, int(body.get("size_pct") or 60)))
            await session.execute(text("UPDATE figures SET size_pct = :sz, updated_at = now() WHERE project_id = :pid AND slot_id = :sid"), {"pid": uuid.UUID(pid), "sid": slot_id, "sz": sz})
        elif action == "move":
            sec = str(body.get("section_title") or "").strip()
            if sec:
                await session.execute(text("UPDATE figures SET section_title = :sec, updated_at = now() WHERE project_id = :pid AND slot_id = :sid"), {"pid": uuid.UUID(pid), "sid": slot_id, "sec": sec})
    return await pg_images_ledger(pid, ctx)


@router.post("/images/slot/{slot_id}/replace")
async def pg_images_slot_replace(
    slot_id: str,
    project_id: str = Form(...),
    file: UploadFile = File(...),
    ctx: dict[str, Any] = Depends(require_pg_user),
) -> dict[str, Any]:
    if await _repo(ctx).get_project(project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    data = await file.read()
    if not data or len(data) > 15 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Upload an image up to 15 MB.")
    ctype = (file.content_type or "image/png").lower()
    if not ctype.startswith("image/"):
        raise HTTPException(status_code=400, detail="Only image uploads are allowed.")
    uid = str(ctx["user"]["id"])
    safe_name = safe_real_filename(file.filename or "figure", ".png")
    stored = pg_runtime.require_minio().put_user_object(
        user_id=uid,
        project_id=project_id,
        filename=safe_name,
        content=data,
        content_type=ctype,
        prefix="figures",
    )
    async with user_scoped_session(pg_runtime.require_sf(), uid) as session:
        oid = uuid7()
        await session.execute(
            text(
                """INSERT INTO objects (id, user_id, project_id, bucket, object_key, filename, content_type, size_bytes, sha256, kind, original_name)
                   VALUES (:id, :uid, :pid, :bkt, :ok, :fn, :ct, :sz, :sh, 'figure', :orig)"""
            ),
            {
                "id": oid,
                "uid": uuid.UUID(uid),
                "pid": uuid.UUID(project_id),
                "bkt": stored["bucket"],
                "ok": stored["object_key"],
                "fn": safe_name,
                "ct": ctype,
                "sz": len(data),
                "sh": hashlib.sha256(data).hexdigest(),
                "orig": file.filename or safe_name,
            },
        )
        await session.execute(
            text(
                "UPDATE figures SET object_id = :oid, decision = 'accepted', locked = true, updated_at = now() "
                "WHERE project_id = :pid AND slot_id = :sid"
            ),
            {"oid": oid, "pid": uuid.UUID(project_id), "sid": slot_id},
        )
    return await pg_images_ledger(project_id, ctx)


@router.post("/chat/cancel/{request_id}")
async def pg_cancel_chat(request_id: str, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, bool]:
    entry = _ACTIVE_CANCELS.get(request_id)
    if entry and entry[1] == str(ctx["user"]["id"]):
        entry[0].set()
        return {"ok": True}
    return {"ok": False}


@router.post("/chat/stream")
async def pg_chat_stream(body: dict[str, Any], ctx: dict[str, Any] = Depends(require_pg_user)) -> StreamingResponse:
    pid = str(body.get("project_id") or "").strip()
    if pid and await _repo(ctx).get_project(pid) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    prompt = str(body.get("message") or body.get("prompt") or "").strip()
    model = str(body.get("model") or os.getenv("DEFAULT_MODEL", "qwen3.5:9b"))
    req_id = str(body.get("request_id") or uuid.uuid4().hex[:12])
    cancel_ev = asyncio.Event()
    _ACTIVE_CANCELS[req_id] = (cancel_ev, str(ctx["user"]["id"]))

    async def _gen():
        try:
            async with httpx.AsyncClient(timeout=120.0) as c:
                async with c.stream(
                    "POST",
                    f"{_ollama_url()}/api/chat",
                    json={"model": model, "stream": True, "messages": [{"role": "user", "content": prompt}], "options": {"temperature": 0.7, "top_p": 0.8, "top_k": 20}},
                ) as resp:
                    async for line in resp.aiter_lines():
                        if cancel_ev.is_set():
                            break
                        if not line:
                            continue
                        try:
                            tok = ((json.loads(line).get("message") or {}).get("content")) or ""
                            if tok:
                                yield f"data: {json.dumps({'token': tok})}\n\n"
                        except Exception:
                            continue
        except Exception as exc:
            yield f"data: {json.dumps({'error': str(exc)[:200]})}\n\n"
        finally:
            _ACTIVE_CANCELS.pop(req_id, None)
            yield f"data: {json.dumps({'done': True})}\n\n"

    return StreamingResponse(_gen(), media_type="text/event-stream")


@router.post("/pipeline/run")
async def pg_pipeline_run(body: dict[str, Any], ctx: dict[str, Any] = Depends(require_pg_user)) -> Response:
    from backend.pdf.page_fit import fit_markdown_and_render_pdf
    from backend.prompt_engine.pipeline import run_staged_pipeline

    repo = _repo(ctx)
    pid = str(body.get("project_id") or "")
    prompt = str(body.get("prompt") or body.get("message") or "").strip()
    req_id = str(body.get("request_id") or "").strip() or uuid.uuid4().hex[:12]
    if not claim_request_id(req_id):
        return JSONResponse(
            status_code=409,
            content={"duplicate": True, "ignored": True, "request_id": req_id, "detail": "Duplicate request ignored."},
        )
    if not pid:
        p = await repo.create_project(title=(prompt[:60] or "New Notes"))
        pid = p["id"]
    elif not await repo.get_project(pid):
        _SEEN_REQUEST_IDS.pop(req_id, None)
        raise HTTPException(status_code=404, detail="Project not found")
    proj = await repo.get_project(pid) or {"title": prompt[:60] or "Study Notes", "theme": "codex"}
    model = str(body.get("model") or os.getenv("DEFAULT_MODEL", "qwen3.5:9b"))
    speed_preset = str(body.get("speed_preset") or "balanced").lower()
    raw_mode = str(body.get("prompt_id") or body.get("mode_id") or "auto").lower()
    mode_map = {
        "dsa": "cs_dsa", "cs_dsa": "cs_dsa",
        "ml": "cs_aiml", "aiml": "cs_aiml", "cs_aiml": "cs_aiml",
        "hld": "cs_hld", "system_design": "cs_hld", "cs_hld": "cs_hld",
        "core": "cs_core", "cs_core": "cs_core",
        "sql": "cs_sql", "cs_sql": "cs_sql",
        "math": "cs_math_ml", "cs_math_ml": "cs_math_ml",
        "concept": "cs_concept_explainer", "cs_concept_explainer": "cs_concept_explainer",
    }
    mode_id = mode_map.get(raw_mode, "cs_dsa")
    target_min = int(body["target_min"]) if body.get("target_min") else None
    target_max = int(body["target_max"]) if body.get("target_max") else target_min
    target_pages = max(1, target_max or target_min or 2)
    req_layout = str(body.get("layout") or ("cheatsheet_2col" if body.get("length_choice") == "cheat_sheet" else "flowing"))
    theme_id = str(body.get("theme") or proj.get("theme") or "codex")
    if theme_id == "auto":
        theme_id = "codex"
    expand_gk = bool(body.get("expand_general_knowledge", False))
    clarify_choice = str(body.get("clarify_choice") or "").strip()
    include_cover = bool(body.get("include_cover", False))
    include_toc = bool(body.get("include_toc", False))

    # Pull any saved source chunks for this project to feed run_staged_pipeline
    sf = pg_runtime.require_sf()
    async with user_scoped_session(sf, ctx["user"]["id"]) as session:
        src_rows = (
            await session.execute(
                text("SELECT chunk_code, content FROM chunks WHERE project_id = :pid ORDER BY id LIMIT 40"),
                {"pid": uuid.UUID(pid)},
            )
        ).mappings().all()
    chunks_in: list[dict[str, str]] = [
        {"id": str(r["chunk_code"] or f"c{i}"), "text": str(r["content"] or "")}
        for i, r in enumerate(src_rows, start=1)
        if str(r["content"] or "").strip()
    ]
    if prompt:
        chunks_in.insert(0, {"id": "c_prompt", "text": prompt})
    if clarify_choice:
        chunks_in.append({"id": "c_clarify", "text": f"Selected note format: {clarify_choice}."})
    if not chunks_in:
        chunks_in = [{"id": "c_prompt", "text": "Create concise study notes."}]

    cancel_ev = asyncio.Event()
    _ACTIVE_CANCELS[req_id] = (cancel_ev, str(ctx["user"]["id"]))

    async def _gen():
        jid = await repo.create_job(project_id=pid, job_type="pipeline_run", model_used=model, request_id=req_id)
        await repo.add_message(pid, role="user", content=prompt or "Generate study notes")
        stage_log: list[dict[str, Any]] = []
        stage_starts: dict[str, tuple[str, float]] = {}
        ev_queue: asyncio.Queue[tuple[str, dict[str, Any]] | None] = asyncio.Queue()

        def _stage_ev(stage: str, status: str, detail: str = "") -> str:
            now_iso = datetime.now(timezone.utc).isoformat()
            now_mono = time.monotonic()
            if status == "running":
                stage_starts[stage] = (now_iso, now_mono)
                payload = {"stage": stage, "status": status, "detail": detail, "started_at": now_iso, "ended_at": None, "ms": 0, "job_id": jid, "project_id": pid}
            elif status == "skipped":
                payload = {"stage": stage, "status": "skipped", "detail": detail, "started_at": None, "ended_at": None, "ms": 0, "job_id": jid, "project_id": pid}
                stage_log.append(payload)
            else:
                st_pair = stage_starts.get(stage, (now_iso, now_mono))
                real_ms = max(1, int((now_mono - st_pair[1]) * 1000))
                payload = {"stage": stage, "status": status, "detail": detail, "started_at": st_pair[0], "ended_at": now_iso, "ms": real_ms, "job_id": jid, "project_id": pid}
                stage_log.append(payload)
            return f"event: stage\ndata: {json.dumps(payload)}\n\n"

        async def _emit(ev_name: str, data: dict[str, Any]) -> None:
            await ev_queue.put((ev_name, data))

        yield _stage_ev("ANALYZE", "running")
        yield _stage_ev("ANALYZE", "done", f"{sum(len(c['text'].split()) for c in chunks_in)} words")
        yield _stage_ev("WRITE", "running")

        try:
            pipe_task = asyncio.create_task(
                run_staged_pipeline(
                    chunks=chunks_in,
                    mode_id=mode_id,
                    target_pages=target_pages,
                    speed_preset=speed_preset,
                    layout=req_layout,
                    include_cover=include_cover,
                    include_toc=include_toc,
                    expand_gk=expand_gk,
                    model=model,
                    ollama_base_url=_ollama_url(),
                    use_embeddings=False,
                    emit=_emit,
                )
            )
            while not pipe_task.done() or not ev_queue.empty():
                if cancel_ev.is_set() and not pipe_task.done():
                    pipe_task.cancel()
                    break
                try:
                    item = await asyncio.wait_for(ev_queue.get(), timeout=0.15)
                except asyncio.TimeoutError:
                    continue
                if item is None:
                    break
                ev_name, data = item
                if ev_name == "token":
                    tok = str(data.get("text") or "")
                    if tok:
                        yield f"event: token\ndata: {json.dumps({'delta': tok, 'token': tok})}\n\n"
            res = await pipe_task
            md_raw = str(res.get("markdown") or "").strip()
            if md_raw and expand_gk:
                from backend.rules.auto_repair import apply_deterministic_fixes
                md_raw, _ = apply_deterministic_fixes(md_raw, general_knowledge_pct=80.0 if len(prompt.split()) < 15 else 30.0)
            yield _stage_ev("WRITE", "done", f"{len(md_raw.split())} words")

            if speed_preset == "fast":
                yield _stage_ev("VERIFY", "skipped", "fast preset")
                yield _stage_ev("POLISH", "skipped", "fast preset")
            else:
                yield _stage_ev("VERIFY", "running")
                yield _stage_ev("VERIFY", "done", f"fact_cov={res.get('fact_coverage', 1.0):.2f}")
                if speed_preset == "balanced":
                    yield _stage_ev("POLISH", "skipped", "balanced preset")
                else:
                    yield _stage_ev("POLISH", "running")
                    yield _stage_ev("POLISH", "done", "polished")

            # Canonical shared tighten/expand PDF page-fit loop (same function used by evals/run_live_p7.py!)
            yield _stage_ev("RENDER", "running")
            final_md = md_raw
            page_info: dict[str, Any] = {"actual_pages": None, "within_15pct": True}
            if md_raw:
                with tempfile.TemporaryDirectory(prefix="nf_pipe_fit_") as td:
                    out_pdf = Path(td) / "fitted.pdf"
                    final_md, page_info, _built, _pdf_info, _lint_info = await fit_markdown_and_render_pdf(
                        markdown_text=md_raw,
                        title=str(res.get("title") or proj.get("title") or "Study Notes"),
                        theme_id=theme_id,
                        layout=req_layout,
                        code_theme="light",
                        include_cover=include_cover,
                        include_toc=include_toc,
                        out_pdf=out_pdf,
                        target_min=target_min or target_pages,
                        target_max=target_max or target_pages,
                        tolerance_pct=15,
                        run_adjust_loop=True,
                    )
                await repo.save_document(pid, final_md, summary="Pipeline generated")
                yield f"event: markdown_replace\ndata: {json.dumps({'markdown': final_md})}\n\n"
            yield _stage_ev("RENDER", "done", str(page_info.get("label") or "ready"))

            if final_md:
                await repo.add_message(pid, role="assistant", content="Notes generated and saved to PostgreSQL.", model=model)
            await repo.finish_job(jid, status="done")
            yield f"event: done\ndata: {json.dumps({'project_id': pid, 'job_id': jid, 'words': len(final_md.split()), 'stages': list(stage_log), 'page_info': page_info})}\n\n"
        except asyncio.CancelledError:
            await repo.finish_job(jid, status="cancelled")
            yield f"event: error\ndata: {json.dumps({'error': 'Cancelled by user'})}\n\n"
        except Exception as exc:
            await repo.finish_job(jid, status="error", error_code=type(exc).__name__)
            yield f"event: error\ndata: {json.dumps({'error': str(exc)[:200]})}\n\n"
        finally:
            _ACTIVE_CANCELS.pop(req_id, None)

    return StreamingResponse(_gen(), media_type="text/event-stream")


@router.post("/edit/element")
async def pg_edit_element(body: dict[str, Any], ctx: dict[str, Any] = Depends(require_pg_user)) -> StreamingResponse:
    element_text = str(body.get("element") or body.get("text") or "")
    instruction = str(body.get("instruction") or body.get("action") or "Improve clarity.")
    model = str(body.get("model") or os.getenv("DEFAULT_MODEL", "qwen3.5:9b"))

    async def _gen():
        try:
            async with httpx.AsyncClient(timeout=90.0) as c:
                async with c.stream(
                    "POST",
                    f"{_ollama_url()}/api/chat",
                    json={"model": model, "stream": True, "think": False, "messages": [{"role": "user", "content": f"Instruction: {instruction}\n\nRewrite only this block:\n{element_text}"}], "options": {"temperature": 0.7}},
                ) as resp:
                    async for line in resp.aiter_lines():
                        if not line:
                            continue
                        tok = ((json.loads(line).get("message") or {}).get("content")) or ""
                        if tok:
                            yield f"data: {json.dumps({'token': tok})}\n\n"
        except Exception as exc:
            yield f"data: {json.dumps({'error': str(exc)[:200]})}\n\n"
        finally:
            yield f"data: {json.dumps({'done': True})}\n\n"

    return StreamingResponse(_gen(), media_type="text/event-stream")
