"""Verified CS ground-truth knowledge base loader, embedding retriever, and contradiction checker."""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import yaml

from backend.config import ROOT_DIR

logger = logging.getLogger("noteforge.kb")

DEFAULT_KB_PATH = ROOT_DIR / "kb" / "cs_facts.yaml"
_EMBED_CACHE: dict[str, np.ndarray] = {}


def load_cs_facts(path: Path | None = None) -> list[dict[str, Any]]:
    kb_path = path or DEFAULT_KB_PATH
    if not kb_path.is_file():
        return []
    data = yaml.safe_load(kb_path.read_text(encoding="utf-8")) or {}
    return list(data.get("facts") or [])


def _lexical_score(query: str, entry: dict[str, Any]) -> float:
    q_low = (query or "").lower()
    q_toks = set(re.findall(r"[a-z0-9_+-]{2,}", q_low))
    if not q_toks:
        return 0.0
    hits = 0.0
    for kw in entry.get("keywords") or []:
        kw_l = str(kw).lower()
        if kw_l in q_low:
            hits += 2.0
    title_toks = set(re.findall(r"[a-z0-9_+-]{2,}", str(entry.get("title") or "").lower()))
    def_toks = set(re.findall(r"[a-z0-9_+-]{3,}", str(entry.get("definition") or "").lower()))
    hits += len(q_toks & title_toks) * 1.5
    hits += len(q_toks & def_toks) * 0.3
    return hits


async def _ollama_embed(text: str, base_url: str, model: str = "nomic-embed-text:latest") -> np.ndarray | None:
    key = f"{model}::{text[:512]}"
    if key in _EMBED_CACHE:
        return _EMBED_CACHE[key]
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            r = await client.post(
                f"{base_url.rstrip('/')}/api/embed",
                json={"model": model, "input": text[:1000]},
            )
            if r.status_code != 200:
                return None
            embs = r.json().get("embeddings") or []
            if not embs:
                return None
            vec = np.asarray(embs[0], dtype=np.float32)
            norm = float(np.linalg.norm(vec))
            if norm > 0:
                vec = vec / norm
            _EMBED_CACHE[key] = vec
            return vec
    except Exception:
        return None


async def retrieve_cs_facts(
    query: str,
    *,
    top_k: int = 5,
    ollama_base_url: str = "http://127.0.0.1:11434",
    use_embeddings: bool = True,
    kb_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Retrieve matching verified CS facts by embedding similarity (lexical fallback if offline)."""
    facts = load_cs_facts(kb_path)
    if not facts or not (query or "").strip():
        return []

    scored: list[tuple[float, dict[str, Any]]] = []
    q_vec = await _ollama_embed(query, ollama_base_url) if use_embeddings else None

    for entry in facts:
        lex = _lexical_score(query, entry)
        sim = 0.0
        if q_vec is not None:
            e_text = f"{entry.get('title', '')}: {entry.get('definition', '')}"
            e_vec = await _ollama_embed(e_text, ollama_base_url)
            if e_vec is not None and e_vec.shape == q_vec.shape:
                sim = float(np.dot(q_vec, e_vec))
        total = sim * 5.0 + lex
        if total >= 1.5 or (q_vec is not None and sim >= 0.45):
            scored.append((total, entry))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [entry for _, entry in scored[:top_k]]


def format_kb_facts_for_prompt(facts: list[dict[str, Any]]) -> str:
    if not facts:
        return ""
    lines = ["VERIFIED CS GROUND TRUTH (never contradict these definitions):"]
    for f in facts:
        lines.append(f"- [{f.get('id')}] {f.get('title')}: {f.get('definition', '').strip()}")
    return "\n".join(lines)


def check_kb_contradictions(md_text: str, facts: list[dict[str, Any]] | None = None) -> list[dict[str, str]]:
    """Deterministically flag prose contradicting curated KB definitions."""
    entries = facts if facts is not None else load_cs_facts()
    clean = re.sub(r"```[\s\S]*?```", "", md_text or "")
    findings: list[dict[str, str]] = []
    for entry in entries:
        for pat in entry.get("contradiction_patterns") or []:
            m = re.search(pat, clean, flags=re.IGNORECASE | re.DOTALL)
            if m:
                findings.append({
                    "fact_id": str(entry.get("id") or ""),
                    "title": str(entry.get("title") or ""),
                    "excerpt": re.sub(r"\s+", " ", m.group(0))[:140],
                    "message": (
                        f"Possible contradiction with verified definition of '{entry.get('title')}': "
                        f"{entry.get('definition', '').strip()}"
                    ),
                })
                break
    return findings
