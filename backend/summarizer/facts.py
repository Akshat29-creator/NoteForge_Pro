"""Per-segment fact extraction, salience scoring, and cross-segment clustering/deduplication."""

from __future__ import annotations

import re
from typing import Any

import numpy as np

_EXAM_RE = re.compile(r"\b(?:important|exam|interview|pitfall|mistake|edge\s+case|never|always|must|complexity|trade-?off|o\([^)]+\)|warning|risk)\b", re.IGNORECASE)
_DEF_RE = re.compile(r"\b(?:is\s+(?:a|an|the)|means|refers\s+to|defines|satisfies|requires|maps|computes|stores)\b", re.IGNORECASE)
_STEP_RE = re.compile(r"^\s*(?:\d+\.|step\s+\d+|if\s+|maintain\s+|first\b|then\b|finally\b)", re.IGNORECASE)
_STOP = {"the", "and", "for", "with", "that", "this", "from", "into", "when", "what", "are", "was", "were", "have", "has"}


def _norm_tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]{3,}", (text or "").lower()) if t not in _STOP}


def _jaccard(a: str, b: str) -> float:
    sa, sb = _norm_tokens(a), _norm_tokens(b)
    return (len(sa & sb) / len(sa | sb)) if (sa and sb) else 0.0


def _classify_fact_kind(sent: str, block_kinds: list[str]) -> str:
    if "$$" in sent or "math" in block_kinds and "=" in sent:
        return "formula"
    if "code" in block_kinds and "```" in sent:
        return "code"
    if "table" in block_kinds and "|" in sent:
        return "table"
    if _EXAM_RE.search(sent):
        return "exam_note"
    if _DEF_RE.search(sent):
        return "definition"
    if _STEP_RE.search(sent):
        return "step"
    return "fact"


def extract_facts_from_segments(
    segments: list[dict[str, Any]],
    *,
    must_include_terms: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Deterministically extract atomic candidate facts with salience features from structured segments."""
    must_low = [t.lower() for t in (must_include_terms or []) if t.strip()]
    total_segs = max(1, len(segments))
    raw_facts: list[dict[str, Any]] = []
    fid = 1

    for pos_idx, seg in enumerate(segments):
        text = str(seg.get("text") or "")
        bkinds = list(seg.get("block_kinds") or [])
        src_id = str(seg.get("source_id") or "src1")
        heading = str(seg.get("heading") or "Overview")

        # Keep fenced code blocks and tables as single atomic facts
        parts = re.split(r"(```[\s\S]*?```|\$\$[\s\S]*?\$\$)", text)
        for part in parts:
            p = part.strip()
            if not p:
                continue
            if p.startswith("```") or p.startswith("$$"):
                kind = "code" if p.startswith("```") else "formula"
                raw_facts.append(
                    {
                        "raw_id": f"r{fid}",
                        "text": p,
                        "kind": kind,
                        "heading": heading,
                        "source_ids": [src_id],
                        "seg_ids": [seg["seg_id"]],
                        "pos_ratio": pos_idx / total_segs,
                        "emphasis": 1.0,
                        "must_include": bool(seg.get("must_include")),
                        "exam_focus": True,
                    }
                )
                fid += 1
                continue

            # Split prose/table carefully (keep table together if detected)
            if p.startswith("|") and "\n|" in p:
                raw_facts.append(
                    {
                        "raw_id": f"r{fid}",
                        "text": p,
                        "kind": "table",
                        "heading": heading,
                        "source_ids": [src_id],
                        "seg_ids": [seg["seg_id"]],
                        "pos_ratio": pos_idx / total_segs,
                        "emphasis": 0.9,
                        "must_include": bool(seg.get("must_include")),
                        "exam_focus": False,
                    }
                )
                fid += 1
                continue

            units = [u.strip() for u in re.split(r"(?<=[.!?])\s+|\n+", p) if len(u.strip().split()) >= 4]
            for u in units:
                kind = _classify_fact_kind(u, bkinds)
                emph = 1.0 if ("**" in u or "!" in u) else (0.75 if kind in {"definition", "formula"} else 0.4)
                is_must = bool(seg.get("must_include")) or any(mt in u.lower() for mt in must_low)
                is_exam = bool(_EXAM_RE.search(u))
                raw_facts.append(
                    {
                        "raw_id": f"r{fid}",
                        "text": u,
                        "kind": kind,
                        "heading": heading,
                        "source_ids": [src_id],
                        "seg_ids": [seg["seg_id"]],
                        "pos_ratio": pos_idx / total_segs,
                        "emphasis": emph,
                        "must_include": is_must,
                        "exam_focus": is_exam,
                    }
                )
                fid += 1

    return raw_facts


def _score_salience(cluster: dict[str, Any], max_rep: int) -> float:
    pos_score = 1.0 - min(1.0, float(cluster["pos_ratio"])) * 0.4
    rep_score = min(1.0, len(cluster["seg_ids"]) / max(1, max_rep))
    kind_bonus = {"definition": 1.0, "formula": 1.0, "code": 0.9, "table": 0.85, "step": 0.75, "exam_note": 0.95}.get(cluster["kind"], 0.5)
    must_bonus = 1.0 if cluster["must_include"] else 0.0
    exam_bonus = 0.6 if cluster["exam_focus"] else 0.0
    raw = (
        0.20 * pos_score
        + 0.20 * float(cluster["emphasis"])
        + 0.15 * rep_score
        + 0.20 * kind_bonus
        + 0.15 * must_bonus
        + 0.10 * exam_bonus
    )
    return round(min(1.0, raw), 3)


def cluster_and_dedupe_facts(
    raw_facts: list[dict[str, Any]],
    *,
    embeddings: list[list[float]] | None = None,
    sim_threshold: float = 0.72,
) -> list[dict[str, Any]]:
    """Cluster duplicate facts across segments/sources (embedding cosine if supplied, else token Jaccard)."""
    clusters: list[dict[str, Any]] = []
    cluster_vecs: list[np.ndarray | None] = []

    for idx, rf in enumerate(raw_facts):
        vec: np.ndarray | None = None
        if embeddings and idx < len(embeddings) and embeddings[idx]:
            arr = np.asarray(embeddings[idx], dtype=np.float32)
            n = float(np.linalg.norm(arr))
            vec = (arr / n) if n > 0 else None

        matched = -1
        for ci, cl in enumerate(clusters):
            if cl["kind"] in {"code", "table", "formula"} or rf["kind"] in {"code", "table", "formula"}:
                if rf["text"].strip() == cl["text"].strip():
                    matched = ci
                    break
                continue
            # Never merge two prose facts that carry differing numeric values (preserves conflicts!)
            nums_rf = re.findall(r"\b\d[\d,]*(?:\.\d+)?\b", rf["text"])
            nums_cl = re.findall(r"\b\d[\d,]*(?:\.\d+)?\b", cl["text"])
            if nums_rf and nums_cl and nums_rf != nums_cl:
                continue
            sim = 0.0
            cv = cluster_vecs[ci]
            if vec is not None and cv is not None and vec.shape == cv.shape:
                sim = float(np.dot(vec, cv))
            else:
                sim = _jaccard(rf["text"], cl["text"])
            if sim >= sim_threshold:
                matched = ci
                break

        if matched >= 0:
            cl = clusters[matched]
            for sid in rf["source_ids"]:
                if sid not in cl["source_ids"]:
                    cl["source_ids"].append(sid)
            for sg in rf["seg_ids"]:
                if sg not in cl["seg_ids"]:
                    cl["seg_ids"].append(sg)
            cl["must_include"] = cl["must_include"] or rf["must_include"]
            cl["exam_focus"] = cl["exam_focus"] or rf["exam_focus"]
            cl["emphasis"] = max(float(cl["emphasis"]), float(rf["emphasis"]))
            cl["pos_ratio"] = min(float(cl["pos_ratio"]), float(rf["pos_ratio"]))
        else:
            clusters.append(
                {
                    "text": rf["text"],
                    "kind": rf["kind"],
                    "heading": rf["heading"],
                    "source_ids": list(rf["source_ids"]),
                    "seg_ids": list(rf["seg_ids"]),
                    "pos_ratio": rf["pos_ratio"],
                    "emphasis": rf["emphasis"],
                    "must_include": rf["must_include"],
                    "exam_focus": rf["exam_focus"],
                }
            )
            cluster_vecs.append(vec)

    max_rep = max((len(c["seg_ids"]) for c in clusters), default=1)
    canonical: list[dict[str, Any]] = []
    for i, c in enumerate(clusters, start=1):
        sal = _score_salience(c, max_rep)
        imp = 3 if (c["must_include"] or sal >= 0.62 or c["kind"] in {"definition", "formula", "code"}) else (2 if sal >= 0.42 else 1)
        canonical.append(
            {
                "id": f"f{i}",
                "text": c["text"],
                "kind": c["kind"],
                "heading": c["heading"],
                "source_ids": c["source_ids"],
                "seg_ids": c["seg_ids"],
                "salience": sal,
                "importance": imp,
                "must_include": c["must_include"],
                "exam_focus": c["exam_focus"],
            }
        )
    canonical.sort(key=lambda x: (-x["importance"], -x["salience"], x["id"]))
    return canonical
