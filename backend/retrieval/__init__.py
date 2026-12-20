"""Phase B: Pure hybrid retrieval utilities (Ollama nomic-embed-text + BM25 fallback + RRF).

Production retrieval uses PostgreSQL `tsvector` + `pgvector` + RRF in `backend/api/pg_studio_routes.py`.
"""

from backend.retrieval.rrf import (
    EMBED_MODEL_DEFAULT,
    embed_texts_ollama,
    lexical_score_chunks,
    reciprocal_rank_fusion,
)

__all__ = [
    "EMBED_MODEL_DEFAULT",
    "embed_texts_ollama",
    "lexical_score_chunks",
    "reciprocal_rank_fusion",
]
