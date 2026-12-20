"""Hybrid retrieval on PostgreSQL 17: FTS tsvector (GIN) + pgvector cosine (HNSW) + RRF (strictly RLS-scoped)."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def hybrid_search_chunks(
    session: AsyncSession,
    *,
    query_text: str,
    query_embedding: list[float] | None = None,
    project_id: uuid.UUID | str | None = None,
    top_k: int = 8,
    rrf_k: int = 60,
) -> list[dict[str, Any]]:
    """Run tenant-scoped hybrid search inside a user_scoped_session (RLS already enforced by Postgres)."""
    proj_filter = "AND project_id = :pid" if project_id else ""
    params: dict[str, Any] = {"q": query_text, "lim": max(top_k * 3, 20)}
    if project_id:
        params["pid"] = str(uuid.UUID(str(project_id)))

    fts_rows = (
        await session.execute(
            text(
                f"""SELECT id, project_id, chunk_code, content,
                           ts_rank_cd(search_tsv, plainto_tsquery('english', :q)) AS score
                    FROM chunks
                    WHERE search_tsv @@ plainto_tsquery('english', :q) {proj_filter}
                    ORDER BY score DESC
                    LIMIT :lim"""
            ),
            params,
        )
    ).mappings().all()

    vec_rows: list[Any] = []
    if query_embedding is not None:
        vec_str = "[" + ",".join(f"{float(v):.6f}" for v in query_embedding) + "]"
        v_params = {**params, "emb": vec_str}
        vec_rows = (
            await session.execute(
                text(
                    f"""SELECT id, project_id, chunk_code, content,
                               1 - (embedding <=> CAST(:emb AS vector)) AS score
                        FROM chunks
                        WHERE embedding IS NOT NULL {proj_filter}
                        ORDER BY embedding <=> CAST(:emb AS vector)
                        LIMIT :lim"""
                ),
                v_params,
            )
        ).mappings().all()

    # Reciprocal Rank Fusion
    scores: dict[str, float] = {}
    items: dict[str, dict[str, Any]] = {}
    for rank, row in enumerate(fts_rows, start=1):
        rid = str(row["id"])
        scores[rid] = scores.get(rid, 0.0) + 1.0 / (rrf_k + rank)
        items[rid] = {"id": rid, "project_id": str(row["project_id"]), "chunk_code": row["chunk_code"], "content": row["content"]}
    for rank, row in enumerate(vec_rows, start=1):
        rid = str(row["id"])
        scores[rid] = scores.get(rid, 0.0) + 1.0 / (rrf_k + rank)
        items.setdefault(rid, {"id": rid, "project_id": str(row["project_id"]), "chunk_code": row["chunk_code"], "content": row["content"]})

    ranked = sorted(scores.items(), key=lambda pair: pair[1], reverse=True)[:top_k]
    return [{**items[rid], "rrf_score": round(sc, 6)} for rid, sc in ranked]
