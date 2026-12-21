"""P2 features (Compare, Cross-Doc Q&A, Batch Manifest, Learning Path, Style Presets) & P3 Slide Export (PPTX)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from backend.retrieval.rrf import lexical_score_chunks, reciprocal_rank_fusion


def _norm_set(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]{4,}", (text or "").lower()))


def compare_documents(doc_a: dict[str, Any], doc_b: dict[str, Any]) -> dict[str, Any]:
    """Compare two documents side-by-side: shared facts, unique-to-A, unique-to-B, and table Markdown."""
    fa = [str(f.get("text") or "").strip() for f in (doc_a.get("facts") or []) if str(f.get("text") or "").strip()]
    fb = [str(f.get("text") or "").strip() for f in (doc_b.get("facts") or []) if str(f.get("text") or "").strip()]
    shared: list[str] = []
    only_a: list[str] = []
    matched_b: set[int] = set()

    for ta in fa:
        sa = _norm_set(ta)
        hit = -1
        for bi, tb in enumerate(fb):
            sb = _norm_set(tb)
            u = sa | sb
            if u and len(sa & sb) / len(u) >= 0.55:
                hit = bi
                break
        if hit >= 0:
            shared.append(ta)
            matched_b.add(hit)
        else:
            only_a.append(ta)
    only_b = [tb for bi, tb in enumerate(fb) if bi not in matched_b]

    na = doc_a.get("title", "Document A")
    nb = doc_b.get("title", "Document B")
    md_lines = [
        f"## Comparison: {na} vs {nb}",
        "",
        f"| Dimension | {na} | {nb} |",
        "| --- | --- | --- |",
        f"| Shared facts | {len(shared)} | {len(shared)} |",
        f"| Unique facts | {len(only_a)} | {len(only_b)} |",
    ]
    return {
        "shared": shared,
        "only_a": only_a,
        "only_b": only_b,
        "comparison_table_md": "\n".join(md_lines),
    }


def cross_doc_qa(query: str, documents: list[dict[str, Any]], *, top_k: int = 5) -> list[dict[str, Any]]:
    """Retrieve cited chunks across all of a user's projects with 'show_in_source' jumps."""
    chunks: list[dict[str, Any]] = []
    for doc in documents:
        did = str(doc.get("id") or "")
        title = str(doc.get("title") or did)
        for ci, para in enumerate(re.split(r"\n{2,}", str(doc.get("markdown") or "")), start=1):
            p = para.strip()
            if len(p) >= 12:
                chunks.append(
                    {
                        "id": f"{did}_p{ci}",
                        "doc_id": did,
                        "doc_title": title,
                        "chunk_idx": ci,
                        "text": p,
                    }
                )
    if not chunks:
        return []
    ranked = lexical_score_chunks(query, chunks)
    fused = reciprocal_rank_fusion([ranked], top_k=top_k)
    return [
        {
            "doc_id": it["doc_id"],
            "doc_title": it["doc_title"],
            "chunk_id": it["id"],
            "snippet": it["text"][:220],
            "score": it.get("rrf_score", 0.0),
            "show_in_source": {"doc_id": it["doc_id"], "chunk_idx": it["chunk_idx"]},
        }
        for it in fused
    ]


def build_batch_manifest(files: list[dict[str, Any]], *, merge_master: bool = False) -> dict[str, Any]:
    """Produce per-file generation manifest or merged Master Notes book global TOC + index."""
    items = [{"filename": f.get("name", ""), "title": Path(str(f.get("name", "note"))).stem.replace("_", " ").title(), "words": len(str(f.get("text", "")).split())} for f in files]
    if not merge_master:
        return {"mode": "per_file", "documents": items, "total_docs": len(items)}
    toc = [{"order": i + 1, "title": it["title"], "est_pages": max(1, round(it["words"] / 260) or 1)} for i, it in enumerate(items)]
    return {"mode": "master_book", "global_toc": toc, "total_docs": len(items), "total_est_pages": sum(t["est_pages"] for t in toc)}


def build_learning_path(modules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Topologically order modules by prerequisites with time estimates and cumulative page ranges."""
    by_id = {str(m["id"]): m for m in modules}
    visited: set[str] = set()
    active: set[str] = set()
    order: list[str] = []

    def _visit(mid: str) -> None:
        if mid in visited or mid in active or mid not in by_id:
            return
        active.add(mid)
        for dep in by_id[mid].get("prereqs") or []:
            _visit(str(dep))
        active.discard(mid)
        visited.add(mid)
        order.append(mid)

    for m in modules:
        _visit(str(m["id"]))

    cur_pg = 1
    plan: list[dict[str, Any]] = []
    for step, mid in enumerate(order, start=1):
        m = by_id[mid]
        pages = max(1, int(m.get("pages", 2)))
        mins = max(5, int(m.get("est_minutes", pages * 12)))
        plan.append(
            {
                "step": step,
                "id": mid,
                "title": m.get("title", mid),
                "prereqs": list(m.get("prereqs") or []),
                "est_minutes": mins,
                "page_range": f"{cur_pg}-{cur_pg + pages - 1}" if pages > 1 else str(cur_pg),
            }
        )
        cur_pg += pages
    return plan


class StylePreset(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    mode_id: str = "auto"
    summary_mode: str = "standard"
    theme_id: str = "codex"
    print_profile: str = "screen"
    tone: str = "concise"
    sections: list[str] = Field(default_factory=lambda: ["TL;DR", "Core", "Quick Revision"])


def export_slides_pptx(title: str, facts: list[dict[str, Any]], out_path: Path, *, bullets_per_slide: int = 5) -> dict[str, Any]:
    """P3k: Export a clean 16:9 PPTX slide deck from tagged canonical facts using python-pptx (MIT)."""
    from pptx import Presentation
    from pptx.util import Inches, Pt

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    # Title slide
    s0 = prs.slides.add_slide(prs.slide_layouts[0])
    s0.shapes.title.text = title
    if len(s0.placeholders) > 1:
        s0.placeholders[1].text = "Generated locally by NoteForge Pro"

    # Group non-code/table facts by heading
    grouped: dict[str, list[dict[str, Any]]] = {}
    for f in facts:
        if f.get("kind") in {"code", "table"}:
            continue
        grouped.setdefault(str(f.get("heading") or "Overview"), []).append(f)

    slide_count = 1
    for heading, items in grouped.items():
        for start in range(0, len(items), max(1, bullets_per_slide)):
            chunk = items[start : start + bullets_per_slide]
            sl = prs.slides.add_slide(prs.slide_layouts[1])
            sl.shapes.title.text = heading if start == 0 else f"{heading} (cont.)"
            tf = sl.placeholders[1].text_frame
            tf.clear()
            for bi, f in enumerate(chunk):
                p = tf.paragraphs[0] if bi == 0 else tf.add_paragraph()
                p.text = f"{f['text']} [{f['id']}]"
                p.font.size = Pt(18)
            slide_count += 1

    out_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out_path))
    return {"pptx_path": str(out_path), "slide_count": slide_count, "size_kb": round(out_path.stat().st_size / 1024, 1)}
