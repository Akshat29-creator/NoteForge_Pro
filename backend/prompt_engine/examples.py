"""Gold example store (`prompts/examples/<mode>/*.md`) & nearest-example selector via Ollama `nomic-embed-text` (lexical fallback)."""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any

import httpx

from backend.config import PROMPTS_DIR

EXAMPLES_DIR = PROMPTS_DIR / "examples"


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return (dot / (na * nb)) if (na > 0 and nb > 0) else 0.0


def _lexical_overlap(query: str, doc: str) -> float:
    qw = set(re.findall(r"[a-zA-Z0-9]{3,}", query.lower()))
    dw = set(re.findall(r"[a-zA-Z0-9]{3,}", doc.lower()))
    if not qw or not dw:
        return 0.0
    return len(qw & dw) / len(qw | dw)


def list_gold_examples(mode: str | None = None) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if not EXAMPLES_DIR.is_dir():
        return out
    folders = [EXAMPLES_DIR / mode.replace("cs_", "")] if mode else sorted(p for p in EXAMPLES_DIR.iterdir() if p.is_dir())
    for folder in folders:
        if not folder.is_dir():
            continue
        for fp in sorted(folder.glob("*.md")):
            out.append({
                "mode": folder.name,
                "name": fp.stem,
                "path": str(fp),
                "content": fp.read_text(encoding="utf-8", errors="replace"),
            })
    return out


async def select_nearest_example(
    mode: str,
    plan_text: str,
    *,
    ollama_base_url: str = "http://127.0.0.1:11434",
    embed_model: str = "nomic-embed-text",
    use_embeddings: bool = True,
) -> dict[str, Any] | None:
    """Pick the single closest gold example for `mode` using `nomic-embed-text` (or lexical fallback if offline)."""
    cands = list_gold_examples(mode)
    if not cands:
        return None
    if len(cands) == 1:
        return cands[0] | {"score": 1.0, "method": "single"}

    if use_embeddings:
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                q_r = await client.post(f"{ollama_base_url.rstrip('/')}/api/embeddings", json={"model": embed_model, "prompt": plan_text[:1500]})
                if q_r.status_code == 200:
                    q_vec = q_r.json().get("embedding") or []
                    if q_vec:
                        best_item = None
                        best_score = -1.0
                        for item in cands:
                            d_r = await client.post(f"{ollama_base_url.rstrip('/')}/api/embeddings", json={"model": embed_model, "prompt": item["content"][:1500]})
                            if d_r.status_code == 200:
                                sc = _cosine(q_vec, d_r.json().get("embedding") or [])
                                if sc > best_score:
                                    best_score = sc
                                    best_item = item
                        if best_item:
                            return best_item | {"score": round(best_score, 4), "method": "nomic-embed-text"}
        except Exception:
            pass

    scored = sorted(
        ((_lexical_overlap(plan_text, it["content"]), it) for it in cands),
        key=lambda x: x[0],
        reverse=True,
    )
    sc, item = scored[0]
    return item | {"score": round(sc, 4), "method": "lexical_fallback"}
