"""Layered output builder (TL;DR, takeaways, section notes, glossary, Quick Revision, 1-page digest)
supporting abstractive, extractive, and 'explain simpler' modes plus tiny-prompt clarification.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from backend.summarizer.conflicts import detect_multisource_conflicts, format_conflicts_callout
from backend.summarizer.facts import cluster_and_dedupe_facts, extract_facts_from_segments
from backend.summarizer.faithfulness import check_faithfulness_and_coverage
from backend.summarizer.planner import plan_summary_budget
from backend.summarizer.segmenter import segment_source_structured

SummaryStyle = Literal["abstractive", "extractive", "simpler"]
DEFAULT_LAYERS = ("tldr", "takeaways", "sections", "glossary", "quick_revision", "one_page_digest")

_SIMPLER_MAP: dict[str, str] = {
    "utilize": "use",
    "approximately": "about",
    "subsequently": "next",
    "consequently": "so",
    "demonstrates": "shows",
    "amortized": "averaged over many steps",
    "monotonic": "always moving one way",
    "linearizable": "acting as one immediate copy",
    "idempotent": "safe to repeat without changing the result",
    "cardinality": "number of unique items",
}


def _simplify_text(text: str, reading_level: str = "beginner") -> str:
    if reading_level.lower() in {"advanced", "expert"}:
        return text
    out = text
    for hard, simple in _SIMPLER_MAP.items():
        out = re.sub(rf"\b{hard}\b", simple, out, flags=re.IGNORECASE)
    return out


def _compose_tldr(title: str, selected_facts: list[dict[str, Any]], min_w: int = 40, max_w: int = 70) -> str:
    """Build a title-anchored 40-70 word TL;DR drawn strictly from top canonical facts."""
    bits = [f"{title}:"]
    for f in selected_facts:
        if f["kind"] in {"code", "table"}:
            continue
        clean = re.sub(r"\[Source[^\]]+\]", "", str(f["text"])).strip().rstrip(".")
        if not clean:
            continue
        bits.append(clean + ".")
        cur_w = len(" ".join(bits).split())
        if cur_w >= min_w:
            break
    joined = " ".join(bits)
    words = joined.split()
    if len(words) > max_w:
        joined = " ".join(words[:max_w]).rstrip(",;:") + "."
    return joined


def build_layered_summary(
    *,
    title: str,
    facts: list[dict[str, Any]],
    plan: dict[str, Any],
    conflicts: list[dict[str, Any]] | None = None,
    layers: tuple[str, ...] | list[str] = DEFAULT_LAYERS,
    style: SummaryStyle = "abstractive",
    reading_level: str = "intermediate",
    is_tiny_prompt: bool = False,
) -> dict[str, Any]:
    """Assemble selected output layers from one canonical fact base (zero hallucinated facts)."""
    chosen = set(layers)
    all_selected = [f for sec in plan["outline"] for f in sec["facts"]]
    fmt = (lambda t: _simplify_text(t, reading_level)) if style == "simpler" else (lambda t: t)

    tldr = ""
    if "tldr" in chosen and all_selected:
        tldr = fmt(
            _compose_tldr(
                title,
                all_selected,
                min_w=int(plan.get("tldr_words_min", 40)),
                max_w=int(plan.get("tldr_words_max", 70)),
            )
        )

    takeaways: list[str] = []
    if "takeaways" in chosen:
        for f in all_selected:
            if f["kind"] in {"code", "table"}:
                continue
            line = fmt(str(f["text"]).strip())
            if line and line not in takeaways:
                takeaways.append(f"{line} {{{f['id']}}}")
            if len(takeaways) >= 8:
                break

    glossary: list[dict[str, str]] = []
    if "glossary" in chosen:
        for f in all_selected:
            if f["kind"] == "definition":
                head_m = re.match(r"^\*{0,2}([A-Za-z0-9 ()_-]{2,36}?)\*{0,2}\s*(?::|\bis\b|\bmeans\b|\brefers to\b)\s*(.+)$", f["text"])
                if head_m:
                    glossary.append({"term": head_m.group(1).strip(), "definition": fmt(head_m.group(2).strip()), "fact_id": f["id"]})

    quick_revision: list[str] = []
    if "quick_revision" in chosen:
        for sec in plan["outline"]:
            best = next((x for x in sec["facts"] if x["kind"] not in {"code", "table"}), None)
            if best:
                short = " ".join(fmt(best["text"]).split()[:22]).rstrip(",;:")
                quick_revision.append(f"**{sec['heading']}:** {short} {{{best['id']}}}")

    one_page_items: list[str] = []
    if "one_page_digest" in chosen:
        top = sorted(all_selected, key=lambda x: (-x["importance"], -x["salience"]))[:10]
        for f in top:
            if f["kind"] not in {"code", "table"}:
                one_page_items.append(f"- {fmt(f['text'])} {{{f['id']}}}")

    # Assemble clean Markdown
    md_parts = [f"# {title}"]
    if is_tiny_prompt:
        md_parts.append("\n_Provenance: sourced 0%, general knowledge 100%_\n")
    if tldr:
        md_parts.append(f"\n> **TL;DR:** {tldr}\n")
    if conflicts:
        md_parts.append("\n" + format_conflicts_callout(conflicts) + "\n")
    if takeaways:
        md_parts.append("\n## Key Takeaways\n" + "\n".join(f"- {t}" for t in takeaways) + "\n")
    if "sections" in chosen:
        for sec in plan["outline"]:
            md_parts.append(f"\n## {sec['heading']}")
            prose_first = next((x for x in sec["facts"] if x["kind"] not in {"code", "table", "formula"}), None)
            if prose_first:
                src_badge = f" [{','.join(prose_first['source_ids'])}]" if len(prose_first["source_ids"]) > 1 else ""
                body_txt = f'"{prose_first["text"]}"' if style == "extractive" else fmt(prose_first["text"])
                md_parts.append(f"{body_txt}{src_badge} {{{prose_first['id']}}}")
            for f in sec["facts"]:
                if f is prose_first:
                    continue
                if f["kind"] in {"code", "table", "formula"}:
                    md_parts.append("\n" + f["text"] + "\n")
                else:
                    body_txt = f'"{f["text"]}"' if style == "extractive" else fmt(f["text"])
                    md_parts.append(f"- {body_txt} {{{f['id']}}}")
    if glossary:
        md_parts.append("\n## Glossary\n" + "\n".join(f"- **{g['term']}:** {g['definition']} {{{g['fact_id']}}}" for g in glossary) + "\n")
    if quick_revision:
        md_parts.append("\n## Quick Revision\n" + "\n".join(f"- {q}" for q in quick_revision) + "\n")
    if one_page_items:
        md_parts.append("\n## If You Only Read One Page\n" + "\n".join(one_page_items) + "\n")

    return {
        "markdown": "\n".join(md_parts).strip() + "\n",
        "layers": {
            "tldr": tldr,
            "key_takeaways": takeaways,
            "glossary": glossary,
            "quick_revision": quick_revision,
            "one_page_digest": "\n".join(one_page_items),
        },
        "conflicts": conflicts or [],
    }


def summarize_pipeline(
    sources: list[dict[str, str]],
    *,
    title: str,
    summary_mode: str = "standard",
    target_pages: int = 3,
    style: SummaryStyle = "abstractive",
    reading_level: str = "intermediate",
    layers: tuple[str, ...] | list[str] = DEFAULT_LAYERS,
    must_include_terms: list[str] | None = None,
    preset: str = "balanced",
    has_files: bool = False,
    embeddings: list[list[float]] | None = None,
) -> dict[str, Any]:
    """End-to-end deterministic Phase 2 hierarchical summarization pipeline."""
    combined_words = sum(len((s.get("text") or "").split()) for s in sources)
    is_tiny = combined_words < 15 and not has_files
    if is_tiny:
        return {
            "clarify_required": True,
            "clarify_question": f"Would you like concise concept notes, a deep dive, or a cheat sheet for '{title}'?",
            "document_state": "general_knowledge",
            "provenance_label": "sourced 0%, general knowledge 100%",
            "segments": [],
            "facts": [],
            "plan": {"outline": [], "fact_budget": 0, "summary_mode": summary_mode},
            "conflicts": [],
            "markdown": f"# {title}\n\n_Provenance: sourced 0%, general knowledge 100%_\n",
            "metrics": {"coverage": 0.0, "faithfulness": 0.0, "compression_ratio": 0.0, "redundancy": 0.0},
        }

    all_segments: list[dict[str, Any]] = []
    for i, src in enumerate(sources, start=1):
        sid = str(src.get("id") or f"src{i}")
        sname = str(src.get("name") or sid)
        all_segments.extend(
            segment_source_structured(
                src.get("text") or "",
                source_id=sid,
                source_name=sname,
                must_include_terms=must_include_terms,
            )
        )

    raw_facts = extract_facts_from_segments(all_segments, must_include_terms=must_include_terms)
    conflicts = detect_multisource_conflicts(raw_facts)
    canonical_facts = cluster_and_dedupe_facts(raw_facts, embeddings=embeddings)
    plan = plan_summary_budget(
        canonical_facts,
        summary_mode=summary_mode,
        target_pages=target_pages,
        source_word_count=combined_words,
        preset=preset,
    )
    built = build_layered_summary(
        title=title,
        facts=canonical_facts,
        plan=plan,
        conflicts=conflicts,
        layers=layers,
        style=style,
        reading_level=reading_level,
        is_tiny_prompt=False,
    )
    source_blob = "\n\n".join(s.get("text") or "" for s in sources)
    metrics = check_faithfulness_and_coverage(built["markdown"], canonical_facts, source_blob)
    return {
        "clarify_required": False,
        "document_state": "sourced",
        "provenance_label": "sourced 100%, general knowledge 0%",
        "segments": all_segments,
        "facts": canonical_facts,
        "plan": plan,
        "conflicts": conflicts,
        "markdown": built["markdown"],
        "layers": built["layers"],
        "metrics": metrics,
    }
