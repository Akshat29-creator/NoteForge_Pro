"""Phase 7 RLS-scoped Study Features API router (Study Pack, Practice/SM-2, Merge, Fact-Check, Compare, Batch, Presets)."""

from __future__ import annotations

import json
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import text

from backend.auth.pg_auth_routes import require_pg_user
from backend.db.engine import user_scoped_session
from backend.db.pg_repo import PgUserRepo
from backend.db.runtime import pg_runtime
from backend.db.uuids import uuid7
from backend.export.filenames import content_disposition_header
from backend.study import (
    StylePreset,
    build_batch_manifest,
    build_learning_path,
    build_targeted_revision_sheet,
    compare_documents,
    cross_doc_qa,
    due_cards,
    export_anki_csv,
    fact_check_user_notes,
    generate_study_pack,
    grade_quiz_attempt,
    merge_new_material,
    sm2_review,
)
from backend.summarizer.facts import cluster_and_dedupe_facts, extract_facts_from_segments
from backend.summarizer.segmenter import segment_source_structured

router = APIRouter(prefix="/api/study", tags=["study"])


def _repo(ctx: dict[str, Any]) -> PgUserRepo:
    return PgUserRepo(pg_runtime.require_sf(), ctx["user"]["id"])


def _facts_from_markdown(project_id: str, title: str, markdown: str) -> list[dict[str, Any]]:
    segs = segment_source_structured(markdown or "", source_id=project_id, source_name=title)
    return cluster_and_dedupe_facts(extract_facts_from_segments(segs))


# ---------------- P1a: Study Pack ----------------
@router.post("/{project_id}/pack")
async def create_study_pack(
    project_id: str,
    body: dict[str, Any] | None = None,
    ctx: dict[str, Any] = Depends(require_pg_user),
) -> dict[str, Any]:
    bundle = await _repo(ctx).get_project_bundle(project_id)
    if bundle is None:
        raise HTTPException(status_code=404, detail="Project not found")
    proj, md = bundle["project"], bundle["document"]["markdown"] or ""
    if not md.strip():
        raise HTTPException(status_code=400, detail="Document is empty")
    facts = _facts_from_markdown(project_id, proj["title"], md)
    verify_code = bool((body or {}).get("verify_code", False))
    pack = generate_study_pack(title=proj["title"], facts=facts, verify_code_in_sandbox=verify_code)
    pack["fact_count"] = len(facts)

    sf = pg_runtime.require_sf()
    uid = uuid.UUID(str(ctx["user"]["id"]))
    pid = uuid.UUID(project_id)
    async with user_scoped_session(sf, uid) as sess:
        await sess.execute(
            text(
                """INSERT INTO study_packs (id, user_id, project_id, title, payload)
                   VALUES (:id, :uid, :pid, :title, CAST(:pl AS jsonb))
                   ON CONFLICT (user_id, project_id)
                   DO UPDATE SET title = EXCLUDED.title, payload = EXCLUDED.payload, updated_at = now()"""
            ),
            {"id": uuid7(), "uid": uid, "pid": pid, "title": proj["title"], "pl": json.dumps(pack)},
        )
        for c in pack["flashcards"]:
            await sess.execute(
                text(
                    """INSERT INTO flashcards (id, user_id, project_id, card_key, card_type, topic, front, back, fact_id)
                       VALUES (:id, :uid, :pid, :ck, :ct, :tp, :fr, :bk, :fi)
                       ON CONFLICT (user_id, project_id, card_key)
                       DO UPDATE SET front = EXCLUDED.front, back = EXCLUDED.back, topic = EXCLUDED.topic, updated_at = now()"""
                ),
                {
                    "id": uuid7(),
                    "uid": uid,
                    "pid": pid,
                    "ck": str(c["id"]),
                    "ct": str(c.get("card_type") or "basic"),
                    "tp": str(c.get("topic") or "General"),
                    "fr": str(c.get("front") or ""),
                    "bk": str(c.get("back") or ""),
                    "fi": str(c.get("fact_id") or ""),
                },
            )
    return pack


@router.get("/{project_id}/pack")
async def get_study_pack(project_id: str, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    if await _repo(ctx).get_project(project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    async with user_scoped_session(pg_runtime.require_sf(), ctx["user"]["id"]) as sess:
        row = (
            await sess.execute(
                text("SELECT payload, updated_at FROM study_packs WHERE project_id = :pid"),
                {"pid": uuid.UUID(project_id)},
            )
        ).first()
    if not row:
        return {"exists": False, "flashcards": [], "quiz": [], "interview_qa": [], "cheat_sheet_md": ""}
    pl = dict(row[0]) if isinstance(row[0], dict) else json.loads(str(row[0]))
    pl["exists"] = True
    pl["updated_at"] = row[1].isoformat() if row[1] else None
    return pl


# ---------------- P1b: Practice Quiz Grading & Weak-Topic Revision ----------------
class QuizSubmitReq(BaseModel):
    answers: dict[str, str] = Field(default_factory=dict)


@router.post("/{project_id}/quiz/submit")
async def submit_quiz(project_id: str, body: QuizSubmitReq, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    bundle = await _repo(ctx).get_project_bundle(project_id)
    if bundle is None:
        raise HTTPException(status_code=404, detail="Project not found")
    sf = pg_runtime.require_sf()
    uid = uuid.UUID(str(ctx["user"]["id"]))
    pid = uuid.UUID(project_id)
    async with user_scoped_session(sf, uid) as sess:
        row = (await sess.execute(text("SELECT payload FROM study_packs WHERE project_id = :pid"), {"pid": pid})).first()
    if not row:
        raise HTTPException(status_code=404, detail="Generate a Study Pack first.")
    pl = dict(row[0]) if isinstance(row[0], dict) else json.loads(str(row[0]))
    quiz = list(pl.get("quiz") or [])
    graded = grade_quiz_attempt(quiz, body.answers)
    facts = _facts_from_markdown(project_id, bundle["project"]["title"], bundle["document"]["markdown"] or "")
    rev_sheet = build_targeted_revision_sheet(graded["weak_topics"], facts)
    graded["revision_sheet_md"] = rev_sheet

    async with user_scoped_session(sf, uid) as sess:
        await sess.execute(
            text(
                """INSERT INTO quiz_attempts (id, user_id, project_id, score, total, accuracy, weak_topics, details)
                   VALUES (:id, :uid, :pid, :sc, :tot, :acc, CAST(:wt AS jsonb), CAST(:det AS jsonb))"""
            ),
            {
                "id": uuid7(),
                "uid": uid,
                "pid": pid,
                "sc": int(graded["score"]),
                "tot": int(graded["total"]),
                "acc": float(graded["accuracy"]),
                "wt": json.dumps(graded["weak_topics"]),
                "det": json.dumps(graded["details"]),
            },
        )
    return graded


@router.get("/{project_id}/quiz/attempts")
async def list_quiz_attempts(project_id: str, ctx: dict[str, Any] = Depends(require_pg_user)) -> list[dict[str, Any]]:
    if await _repo(ctx).get_project(project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    async with user_scoped_session(pg_runtime.require_sf(), ctx["user"]["id"]) as sess:
        rows = (
            await sess.execute(
                text(
                    "SELECT id, score, total, accuracy, weak_topics, created_at FROM quiz_attempts "
                    "WHERE project_id = :pid ORDER BY created_at DESC LIMIT 20"
                ),
                {"pid": uuid.UUID(project_id)},
            )
        ).mappings().all()
    return [
        {
            "id": str(r["id"]),
            "score": int(r["score"]),
            "total": int(r["total"]),
            "accuracy": float(r["accuracy"]),
            "weak_topics": list(r["weak_topics"] or []),
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        }
        for r in rows
    ]


# ---------------- P1c: SM-2 Flashcards & Anki CSV ----------------
@router.get("/flashcards/due")
async def get_due_flashcards(project_id: str | None = Query(default=None), ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    async with user_scoped_session(pg_runtime.require_sf(), ctx["user"]["id"]) as sess:
        if project_id:
            if await _repo(ctx).get_project(project_id) is None:
                raise HTTPException(status_code=404, detail="Project not found")
            rows = (
                await sess.execute(
                    text("SELECT * FROM flashcards WHERE project_id = :pid ORDER BY created_at ASC"),
                    {"pid": uuid.UUID(project_id)},
                )
            ).mappings().all()
        else:
            rows = (await sess.execute(text("SELECT * FROM flashcards ORDER BY created_at ASC LIMIT 300"))).mappings().all()
    all_cards = [
        {
            "id": str(r["id"]),
            "project_id": str(r["project_id"]),
            "card_key": r["card_key"],
            "card_type": r["card_type"],
            "topic": r["topic"],
            "front": r["front"],
            "back": r["back"],
            "fact_id": r["fact_id"],
            "repetitions": int(r["repetitions"]),
            "interval_days": int(r["interval_days"]),
            "ease_factor": float(r["ease_factor"]),
            "due_date": r["due_date"],
            "last_quality": r["last_quality"],
        }
        for r in rows
    ]
    due = due_cards(all_cards)
    return {"total": len(all_cards), "due_count": len(due), "due": due, "all": all_cards}


class ReviewCardReq(BaseModel):
    quality: int = Field(ge=0, le=5)


@router.post("/flashcards/{card_id}/review")
async def review_flashcard(card_id: str, body: ReviewCardReq, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    cid = uuid.UUID(card_id)
    async with user_scoped_session(pg_runtime.require_sf(), ctx["user"]["id"]) as sess:
        row = (await sess.execute(text("SELECT * FROM flashcards WHERE id = :cid"), {"cid": cid})).mappings().first()
        if not row:
            raise HTTPException(status_code=404, detail="Flashcard not found")
        updated = sm2_review(dict(row), body.quality)
        await sess.execute(
            text(
                """UPDATE flashcards
                   SET repetitions = :reps, interval_days = :iv, ease_factor = :ef,
                       due_date = :due, last_quality = :lq, updated_at = now()
                   WHERE id = :cid"""
            ),
            {
                "cid": cid,
                "reps": int(updated["repetitions"]),
                "iv": int(updated["interval_days"]),
                "ef": float(updated["ease_factor"]),
                "due": updated["due_date"],
                "lq": int(updated["last_quality"]),
            },
        )
    return {
        "id": card_id,
        "repetitions": updated["repetitions"],
        "interval_days": updated["interval_days"],
        "ease_factor": updated["ease_factor"],
        "due_date": updated["due_date"],
        "last_quality": updated["last_quality"],
    }


@router.get("/flashcards/export/anki.csv")
async def export_flashcards_anki(project_id: str | None = Query(default=None), ctx: dict[str, Any] = Depends(require_pg_user)) -> Response:
    data = await get_due_flashcards(project_id=project_id, ctx=ctx)
    csv_txt = export_anki_csv(data["all"], deck_name="NoteForge")
    return Response(
        csv_txt,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": content_disposition_header("attachment", "NoteForge_SM2_Flashcards.csv")},
    )


# ---------------- P1d & P1e: Merge New Material & Non-Destructive Fact-Check ----------------
class MergeNotesReq(BaseModel):
    new_text: str
    locked_blocks: list[str] = Field(default_factory=list)
    apply: bool = False


@router.post("/{project_id}/merge")
async def merge_notes_endpoint(project_id: str, body: MergeNotesReq, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    bundle = await _repo(ctx).get_project_bundle(project_id)
    if bundle is None:
        raise HTTPException(status_code=404, detail="Project not found")
    new_facts = _facts_from_markdown(project_id, "New Material", body.new_text)
    merged = merge_new_material(bundle["document"]["markdown"] or "", new_facts, locked_blocks=body.locked_blocks)
    if body.apply and merged["added_count"] > 0:
        await _repo(ctx).save_document(project_id, merged["markdown"], summary=f"Merged +{merged['added_count']} facts")
        merged["applied"] = True
    else:
        merged["applied"] = False
    return merged


class FactCheckReq(BaseModel):
    reference_outline: list[str] = Field(default_factory=list)
    prerequisites: list[str] = Field(default_factory=list)


@router.post("/{project_id}/fact-check")
async def fact_check_endpoint(project_id: str, body: FactCheckReq | None = None, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    bundle = await _repo(ctx).get_project_bundle(project_id)
    if bundle is None:
        raise HTTPException(status_code=404, detail="Project not found")
    b = body or FactCheckReq()
    return fact_check_user_notes(
        bundle["document"]["markdown"] or "",
        reference_outline=b.reference_outline,
        prerequisites=b.prerequisites,
    )


# ---------------- P2: Compare, Cross-Doc Q&A, Batch, Learning Path, Style Presets ----------------
class CompareReq(BaseModel):
    project_a_id: str
    project_b_id: str


@router.post("/compare")
async def compare_endpoint(body: CompareReq, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    repo = _repo(ctx)
    ba = await repo.get_project_bundle(body.project_a_id)
    bb = await repo.get_project_bundle(body.project_b_id)
    if ba is None or bb is None:
        raise HTTPException(status_code=404, detail="One or both projects not found")
    doc_a = {"title": ba["project"]["title"], "facts": _facts_from_markdown(body.project_a_id, ba["project"]["title"], ba["document"]["markdown"] or "")}
    doc_b = {"title": bb["project"]["title"], "facts": _facts_from_markdown(body.project_b_id, bb["project"]["title"], bb["document"]["markdown"] or "")}
    return compare_documents(doc_a, doc_b)


class CrossQaReq(BaseModel):
    query: str
    project_ids: list[str] = Field(default_factory=list)
    top_k: int = Field(default=5, ge=1, le=20)


@router.post("/qa")
async def cross_qa_endpoint(body: CrossQaReq, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    repo = _repo(ctx)
    docs: list[dict[str, Any]] = []
    if body.project_ids:
        for pid in body.project_ids:
            b = await repo.get_project_bundle(pid)
            if b:
                docs.append({"id": pid, "title": b["project"]["title"], "markdown": b["document"]["markdown"] or ""})
    else:
        for p in await repo.list_projects():
            b = await repo.get_project_bundle(p["id"])
            if b:
                docs.append({"id": p["id"], "title": p["title"], "markdown": b["document"]["markdown"] or ""})
    return {"query": body.query, "hits": cross_doc_qa(body.query, docs, top_k=body.top_k)}


class BatchReq(BaseModel):
    project_ids: list[str] = Field(default_factory=list)
    merge_master: bool = False


@router.post("/batch")
async def batch_endpoint(body: BatchReq, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    repo = _repo(ctx)
    files: list[dict[str, Any]] = []
    for pid in body.project_ids:
        b = await repo.get_project_bundle(pid)
        if b:
            files.append({"name": b["project"]["title"], "text": b["document"]["markdown"] or ""})
    if not files:
        raise HTTPException(status_code=400, detail="Select at least one owned project.")
    return build_batch_manifest(files, merge_master=body.merge_master)


class LearningPathReq(BaseModel):
    modules: list[dict[str, Any]] = Field(default_factory=list)


@router.post("/learning-path")
async def learning_path_endpoint(body: LearningPathReq, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    return {"plan": build_learning_path(body.modules)}


@router.get("/presets")
async def list_presets(ctx: dict[str, Any] = Depends(require_pg_user)) -> list[dict[str, Any]]:
    async with user_scoped_session(pg_runtime.require_sf(), ctx["user"]["id"]) as sess:
        rows = (await sess.execute(text("SELECT id, name, config, created_at FROM style_presets ORDER BY name ASC"))).mappings().all()
    return [
        {"id": str(r["id"]), "name": r["name"], "config": dict(r["config"] or {}), "created_at": r["created_at"].isoformat() if r["created_at"] else None}
        for r in rows
    ]


@router.post("/presets")
async def save_preset(body: StylePreset, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, Any]:
    sf = pg_runtime.require_sf()
    uid = uuid.UUID(str(ctx["user"]["id"]))
    cfg = body.model_dump()
    async with user_scoped_session(sf, uid) as sess:
        row = (
            await sess.execute(
                text(
                    """INSERT INTO style_presets (id, user_id, name, config)
                       VALUES (:id, :uid, :nm, CAST(:cfg AS jsonb))
                       ON CONFLICT (user_id, name) DO UPDATE SET config = EXCLUDED.config, updated_at = now()
                       RETURNING id, name, config"""
                ),
                {"id": uuid7(), "uid": uid, "nm": body.name, "cfg": json.dumps(cfg)},
            )
        ).mappings().first()
    return {"id": str(row["id"]), "name": row["name"], "config": dict(row["config"] or {})}


@router.delete("/presets/{preset_id}")
async def delete_preset(preset_id: str, ctx: dict[str, Any] = Depends(require_pg_user)) -> dict[str, bool]:
    async with user_scoped_session(pg_runtime.require_sf(), ctx["user"]["id"]) as sess:
        res = await sess.execute(text("DELETE FROM style_presets WHERE id = :pid"), {"pid": uuid.UUID(preset_id)})
        if res.rowcount == 0:
            raise HTTPException(status_code=404, detail="Preset not found")
    return {"ok": True}
