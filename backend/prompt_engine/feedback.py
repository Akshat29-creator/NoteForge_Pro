"""Local private per-user Gold Documents, Thumbs Up/Down Feedback, Manual Edit Diffs, and Fine-Tune Export."""

from __future__ import annotations

import difflib
import json
import re
from collections import Counter
from datetime import datetime, timezone
from typing import Any

from backend.auth.security import new_unguessable_id

FEEDBACK_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS user_gold_documents (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    mode TEXT NOT NULL DEFAULT 'general',
    title TEXT NOT NULL DEFAULT '',
    markdown TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS user_document_feedback (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    rating INTEGER NOT NULL CHECK(rating IN (-1, 1)),
    comment TEXT NOT NULL DEFAULT '',
    prompt_trace_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS user_edit_diffs (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    original_md TEXT NOT NULL,
    edited_md TEXT NOT NULL,
    removed_phrases_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);
"""


def ensure_feedback_schema(db: Any) -> None:
    with db.connect() as conn:
        conn.executescript(FEEDBACK_SCHEMA_SQL)


def mark_document_gold(db: Any, *, user_id: str, project_id: str, mode: str, title: str, markdown: str) -> dict[str, Any]:
    ensure_feedback_schema(db)
    gid = new_unguessable_id("gold")
    now = datetime.now(timezone.utc).isoformat()
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO user_gold_documents (id, user_id, project_id, mode, title, markdown, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (gid, user_id, project_id, mode, title[:120], markdown, now),
        )
    return {"id": gid, "mode": mode, "created_at": now}


def record_feedback(db: Any, *, user_id: str, project_id: str, rating: int, comment: str = "", prompt_trace: list[dict[str, str]] | None = None) -> dict[str, Any]:
    ensure_feedback_schema(db)
    fid = new_unguessable_id("fbk")
    now = datetime.now(timezone.utc).isoformat()
    r = 1 if rating >= 1 else -1
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO user_document_feedback (id, user_id, project_id, rating, comment, prompt_trace_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (fid, user_id, project_id, r, comment[:400], json.dumps(prompt_trace or []), now),
        )
    return {"id": fid, "rating": r, "created_at": now}


def record_edit_diff(db: Any, *, user_id: str, project_id: str, original_md: str, edited_md: str) -> dict[str, Any]:
    ensure_feedback_schema(db)
    did = new_unguessable_id("ediff")
    now = datetime.now(timezone.utc).isoformat()
    # Extract removed bigrams/trigrams that look like filler phrases user dislikes
    diff_lines = list(difflib.ndiff(original_md.splitlines(), edited_md.splitlines()))
    removed_text = " ".join(ln[2:] for ln in diff_lines if ln.startswith("- "))
    removed_words = re.findall(r"[a-z]{3,}", removed_text.lower())
    removed_phrases = [f"{removed_words[i]} {removed_words[i+1]}" for i in range(max(0, len(removed_words) - 1))][:40]
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO user_edit_diffs (id, user_id, project_id, original_md, edited_md, removed_phrases_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (did, user_id, project_id, original_md, edited_md, json.dumps(removed_phrases), now),
        )
    return {"id": did, "removed_sample": removed_phrases[:8]}


def suggest_style_rules(db: Any, *, user_id: str) -> list[dict[str, Any]]:
    """Aggregate phrases repeatedly deleted by this user across manual edits (100% local, private)."""
    ensure_feedback_schema(db)
    with db.connect() as conn:
        rows = conn.execute("SELECT removed_phrases_json FROM user_edit_diffs WHERE user_id = ? ORDER BY created_at DESC LIMIT 50", (user_id,)).fetchall()
    ctr: Counter[str] = Counter()
    for r in rows:
        try:
            for p in json.loads(r["removed_phrases_json"] or "[]"):
                ctr[p] += 1
        except Exception:
            pass
    return [{"phrase": ph, "removed_count": cnt} for ph, cnt in ctr.most_common(12) if cnt >= 2]


def export_local_finetune_jsonl(db: Any, *, user_id: str) -> str:
    """Export user's private preference pairs (original vs edited / gold) as local JSONL for optional fine-tuning."""
    ensure_feedback_schema(db)
    lines: list[str] = []
    with db.connect() as conn:
        diffs = conn.execute("SELECT original_md, edited_md, created_at FROM user_edit_diffs WHERE user_id = ? ORDER BY created_at ASC", (user_id,)).fetchall()
        golds = conn.execute("SELECT mode, title, markdown, created_at FROM user_gold_documents WHERE user_id = ? ORDER BY created_at ASC", (user_id,)).fetchall()
    for d in diffs:
        lines.append(json.dumps({"kind": "preference_pair", "rejected": d["original_md"], "chosen": d["edited_md"], "ts": d["created_at"]}, ensure_ascii=False))
    for g in golds:
        lines.append(json.dumps({"kind": "gold_sft", "mode": g["mode"], "title": g["title"], "response": g["markdown"], "ts": g["created_at"]}, ensure_ascii=False))
    return "\n".join(lines) + ("\n" if lines else "")
