"""Unit tests for Phase A (Evals, comparison report, PG eval_runs) & Phase B (PostgreSQL tsvector + pgvector + RRF + FORCE RLS)."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from sqlalchemy import text

from backend.db.engine import user_scoped_session
from backend.db.retrieval import hybrid_search_chunks
from backend.db.uuids import uuid7
from backend.retrieval.rrf import reciprocal_rank_fusion
from evals.run import load_golden_cases, run_eval_suite
from evals.store import list_eval_runs, render_comparison_markdown
from tests.conftest import (
    create_temp_user_row,
    delete_temp_user_row,
    run_async,
    temp_pg_engines,
)


def test_phase_a_golden_suite_and_eval_store(tmp_path: Path):
    cases = load_golden_cases()
    assert len(cases) >= 24
    cats = {c["category"] for c in cases}
    assert {"dsa", "ml", "system_design", "theory", "ocr", "hinglish"} <= cats

    # Standalone CLI eval store (mock mode) + comparison report
    db_p = tmp_path / "evals.db"
    rep_p = tmp_path / "eval_report.md"
    r1 = asyncio.run(run_eval_suite(mode="mock", prompt_version="v1.9.0", model="qwen3.5:9b", db_path=db_p, report_path=rep_p, run_id="run_v1"))
    r2 = asyncio.run(run_eval_suite(mode="mock", prompt_version="v2.0.0", model="qwen3.5:9b", db_path=db_p, report_path=rep_p, run_id="run_v2"))

    assert r1["case_count"] == len(cases)
    assert r2["summary"]["format_valid"] == 1.0
    assert r2["summary"]["code_verify_pass_rate"] == 1.0
    assert r2["summary"]["retrieval_hit_at_3"] >= 0.85

    stored = list_eval_runs(db_path=db_p)
    assert len(stored) == 2
    md = render_comparison_markdown(db_path=db_p)
    assert "run_v1" in md and "run_v2" in md and "Hit@3" in md

    # Persist eval summary to PostgreSQL eval_runs and clean up test row
    async def _pg_eval():
        async with temp_pg_engines() as (owner_eng, _app_eng, _app_sf):
            eid = uuid7()
            suite = f"pytest_mock_{eid.hex[:8]}"
            async with owner_eng.begin() as conn:
                await conn.execute(
                    text(
                        """INSERT INTO eval_runs (id, suite_name, prompt_version, model_name, metrics, passed)
                           VALUES (:id, :s, 'v2.0.0', 'qwen3.5:9b (mock)', CAST(:m AS jsonb), true)"""
                    ),
                    {"id": eid, "s": suite, "m": json.dumps(r2["summary"])},
                )
            try:
                async with owner_eng.connect() as conn:
                    row = (await conn.execute(text("SELECT suite_name, passed, metrics FROM eval_runs WHERE id = :id"), {"id": eid})).mappings().one()
                    assert row["suite_name"] == suite and row["passed"] is True
                    assert float(row["metrics"]["format_valid"]) == 1.0
            finally:
                async with owner_eng.begin() as conn:
                    await conn.execute(text("DELETE FROM eval_runs WHERE id = :id"), {"id": eid})

    run_async(_pg_eval())


def test_phase_b_hybrid_retrieval_isolation_and_rrf():
    def _vec768(hot: tuple[int, int, int]) -> list[float]:
        v = [0.001] * 768
        v[0], v[1], v[2] = float(hot[0]), float(hot[1]), float(hot[2])
        return v

    async def _run():
        async with temp_pg_engines() as (owner_eng, _app_eng, app_sf):
            uid_a, _ = await create_temp_user_row(owner_eng)
            uid_b, _ = await create_temp_user_row(owner_eng)
            try:
                from backend.db.pg_repo import PgUserRepo
                repo_a = PgUserRepo(app_sf, uid_a)
                pa = await repo_a.create_project(title="Hybrid Search Test")
                pid_a = pa["id"]

                async with user_scoped_session(app_sf, uid_a) as session:
                    for code, txt, emb in [
                        ("S1", "Redis read-through cache lowers latency below 20 ms.", _vec768((1, 0, 0))),
                        ("S2", "Binary search halves sorted intervals in O(log n).", _vec768((0, 1, 0))),
                    ]:
                        emb_s = "[" + ",".join(f"{x:.6f}" for x in emb) + "]"
                        await session.execute(
                            text(
                                """INSERT INTO chunks (id, user_id, project_id, chunk_code, content, content_hash, embedding)
                                   VALUES (:id, CAST(:uid AS uuid), CAST(:pid AS uuid), :code, :txt, :h, CAST(:emb AS vector))"""
                            ),
                            {"id": uuid7(), "uid": uid_a, "pid": pid_a, "code": code, "txt": txt, "h": uuid7().hex, "emb": emb_s},
                        )

                # User A hybrid search (PG tsvector + pgvector + RRF)
                async with user_scoped_session(app_sf, uid_a) as session:
                    hits_a = await hybrid_search_chunks(
                        session,
                        query_text="cache latency redis",
                        query_embedding=_vec768((1, 0, 0)),
                        project_id=pid_a,
                        top_k=2,
                    )
                    assert hits_a and hits_a[0]["chunk_code"] == "S1"

                # Cross-user FORCE RLS isolation: user_b searching proj_a gets ZERO hits!
                async with user_scoped_session(app_sf, uid_b) as session:
                    hits_b = await hybrid_search_chunks(
                        session,
                        query_text="cache latency redis",
                        query_embedding=_vec768((1, 0, 0)),
                        project_id=pid_a,
                        top_k=2,
                    )
                    assert hits_b == []
            finally:
                await delete_temp_user_row(owner_eng, uid_a)
                await delete_temp_user_row(owner_eng, uid_b)

    run_async(_run())

    # Pure RRF merge check
    merged = reciprocal_rank_fusion([[{"id": "a", "text": "A"}, {"id": "b", "text": "B"}], [{"id": "b", "text": "B"}, {"id": "c", "text": "C"}]], top_k=2)
    assert merged[0]["id"] == "b"
