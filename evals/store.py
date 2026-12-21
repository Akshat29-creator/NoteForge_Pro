"""SQLite persistence and cross-run markdown comparison reporting for evals."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_EVAL_DB = Path(__file__).resolve().parent / "evals.db"

EVAL_SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS eval_runs (
    run_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    model TEXT NOT NULL,
    mode TEXT NOT NULL,
    speed_preset TEXT NOT NULL,
    case_count INTEGER NOT NULL,
    summary_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS eval_case_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    case_id TEXT NOT NULL,
    category TEXT NOT NULL,
    metrics_json TEXT NOT NULL,
    passed INTEGER NOT NULL,
    FOREIGN KEY (run_id) REFERENCES eval_runs(run_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_eval_cases_run ON eval_case_results(run_id);
"""


def _connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=20.0)
    conn.row_factory = sqlite3.Row
    conn.executescript(EVAL_SCHEMA_SQL)
    return conn


def save_eval_run(
    *,
    run_id: str,
    prompt_version: str,
    model: str,
    mode: str,
    speed_preset: str,
    summary: dict[str, Any],
    case_results: list[dict[str, Any]],
    db_path: Path = DEFAULT_EVAL_DB,
) -> None:
    now = datetime.now(timezone.utc).isoformat()
    conn = _connect(db_path)
    try:
        conn.execute(
            """
            INSERT OR REPLACE INTO eval_runs
                (run_id, created_at, prompt_version, model, mode, speed_preset, case_count, summary_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (run_id, now, prompt_version, model, mode, speed_preset, len(case_results), json.dumps(summary)),
        )
        conn.execute("DELETE FROM eval_case_results WHERE run_id = ?", (run_id,))
        for cr in case_results:
            conn.execute(
                """
                INSERT INTO eval_case_results (run_id, case_id, category, metrics_json, passed)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    str(cr["case_id"]),
                    str(cr.get("category", "general")),
                    json.dumps(cr["metrics"]),
                    1 if cr.get("passed") else 0,
                ),
            )
        conn.commit()
    finally:
        conn.close()


def list_eval_runs(db_path: Path = DEFAULT_EVAL_DB, limit: int = 30) -> list[dict[str, Any]]:
    if not db_path.exists():
        return []
    conn = _connect(db_path)
    try:
        rows = conn.execute(
            "SELECT * FROM eval_runs ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["summary"] = json.loads(d.pop("summary_json") or "{}")
            out.append(d)
        return out
    finally:
        conn.close()


def render_comparison_markdown(db_path: Path = DEFAULT_EVAL_DB, limit: int = 12) -> str:
    """Generate a Markdown report comparing runs across prompt versions and models."""
    runs = list_eval_runs(db_path=db_path, limit=limit)
    lines = [
        "# NoteForge Pro — Evaluation Report",
        "",
        "Comparing stored runs across prompt versions, models, and speed presets.",
        "",
    ]
    if not runs:
        lines.append("_No evaluation runs stored yet._")
        return "\n".join(lines) + "\n"

    lines.extend([
        "| Run ID | Prompt | Model | Preset | Cases | MD Valid | Mermaid | Code Verify | Page Acc | Grounded | Hit@3 | Rules/p | C3 OK | Comp | Quiz OK | Avg Latency | tok/s |",
        "|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for r in runs:
        s = r["summary"]

        def _fmt(key: str) -> str:
            v = s.get(key)
            return f"{float(v):.2f}" if v is not None else "—"

        lines.append(
            f"| `{r['run_id']}` | `{r['prompt_version']}` | `{r['model']}` | `{r['speed_preset']}` "
            f"| {r['case_count']} "
            f"| {s.get('format_valid', 0.0):.2f} "
            f"| {s.get('mermaid_render_rate', 0.0):.2f} "
            f"| {s.get('code_verify_pass_rate', 0.0):.2f} "
            f"| {s.get('page_target_accuracy', 0.0):.2f} "
            f"| {s.get('groundedness', 0.0):.2f} "
            f"| {s.get('retrieval_hit_at_3', 0.0):.2f} "
            f"| {_fmt('rule_violations_per_page')} "
            f"| {_fmt('numeric_consistency')} "
            f"| {_fmt('compression_ratio')} "
            f"| {_fmt('quiz_validity')} "
            f"| {s.get('latency_total_s', 0.0):.2f}s "
            f"| {s.get('tokens_per_sec', 0.0):.1f} |"
        )
    lines.extend([
        "",
        "> Note: Groundedness uses a deterministic lexical/fact matcher by default. When `--judge` is enabled, the local 9B LLM judge is flagged as weaker evidence than deterministic checks.",
        "",
    ])
    return "\n".join(lines)
