"""Pure retrieval utilities (lexical BM25-style ranking, Reciprocal Rank Fusion, Ollama embeddings).

Database-backed storage and hybrid retrieval live in PostgreSQL (`search_tsv` + `pgvector`)
via `backend/api/pg_studio_routes.py`.
"""

from __future__ import annotations

import re
from typing import Any

import httpx
import numpy as np

EMBED_MODEL_DEFAULT = "nomic-embed-text"

_STOP_WORDS = {
    "the", "and", "for", "with", "what", "how", "does", "why", "when", "this", "that", "from", "into",
}


async def embed_texts_ollama(
    texts: list[str],
    *,
    model: str = EMBED_MODEL_DEFAULT,
    base_url: str = "http://127.0.0.1:11434",
    timeout_s: float = 20.0,
) -> list[list[float]]:
    """Fetch dense embeddings from local Ollama `/api/embed` (supports batching)."""
    if not texts:
        return []
    url = f"{base_url.rstrip('/')}/api/embed"
    async with httpx.AsyncClient(timeout=timeout_s) as client:
        r = await client.post(url, json={"model": model, "input": texts})
        r.raise_for_status()
        data = r.json()
    embs = data.get("embeddings")
    if isinstance(embs, list) and len(embs) == len(texts):
        return [[float(x) for x in v] for v in embs]
    raise RuntimeError(f"Unexpected /api/embed response keys: {list(data.keys())}")


def lexical_score_chunks(query: str, chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deterministic BM25-style lexical ranking fallback (also used by evals/run.py)."""
    q_toks = [t for t in re.findall(r"[a-zA-Z0-9_]{2,}", (query or "").lower()) if t not in _STOP_WORDS]
    if not q_toks:
        return list(chunks)
    n_docs = max(1, len(chunks))
    doc_toks = [re.findall(r"[a-zA-Z0-9_]{2,}", str(c.get("text", "")).lower()) for c in chunks]
    avgdl = sum(len(dt) for dt in doc_toks) / n_docs or 1.0
    scored: list[tuple[float, dict[str, Any]]] = []
    for c, dt in zip(chunks, doc_toks):
        if not dt:
            continue
        tf_map: dict[str, int] = {}
        for tok in dt:
            tf_map[tok] = tf_map.get(tok, 0) + 1
        score = 0.0
        dl = len(dt)
        for qt in set(q_toks):
            tf = tf_map.get(qt, 0)
            if tf == 0:
                continue
            df = sum(1 for d in doc_toks if qt in d)
            idf = float(np.log((n_docs - df + 0.5) / (df + 0.5) + 1.0))
            k1, b = 1.2, 0.75
            score += idf * ((tf * (k1 + 1)) / (tf + k1 * (1 - b + b * dl / avgdl)))
        if score > 0:
            item = dict(c)
            item["score"] = round(score, 4)
            scored.append((score, item))
    scored.sort(key=lambda x: -x[0])
    return [it for _, it in scored]


def reciprocal_rank_fusion(
    ranked_lists: list[list[dict[str, Any]]],
    *,
    rrf_k: int = 60,
    top_k: int = 5,
    id_key: str = "id",
) -> list[dict[str, Any]]:
    """Merge multiple ranked result lists using Reciprocal Rank Fusion: sum(1 / (k + rank))."""
    scores: dict[str, float] = {}
    items: dict[str, dict[str, Any]] = {}
    for rlist in ranked_lists:
        for rank, item in enumerate(rlist, start=1):
            cid = str(item.get(id_key) or item.get("chunk_id") or "")
            if not cid:
                continue
            scores[cid] = scores.get(cid, 0.0) + (1.0 / (rrf_k + rank))
            if cid not in items:
                items[cid] = dict(item)
    merged = sorted(scores.items(), key=lambda x: -x[1])[:top_k]
    out: list[dict[str, Any]] = []
    for cid, sc in merged:
        entry = dict(items[cid])
        entry["rrf_score"] = round(sc, 6)
        out.append(entry)
    return out
