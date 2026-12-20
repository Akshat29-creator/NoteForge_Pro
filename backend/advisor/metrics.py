"""Length Advisor deterministic metrics calculator (no LLM guessing)."""

from __future__ import annotations

import math
import re
from typing import Any

from backend.extract.detect import detect_domain, detect_language, estimate_tokens


def _classify_input_type(
    text: str,
    word_count: int,
    sources: list[dict[str, Any]],
) -> str:
    if any(s.get("source_type") == "image" for s in sources) and word_count < 400:
        return "handwritten_scans"
    if any(s.get("source_type") == "pptx" for s in sources) or len(re.findall(r"##\s*Slide\s+\d+", text)) >= 2:
        return "slides"
    bullet_lines = len(re.findall(r"^\s*[-*•]\s+", text, flags=re.MULTILINE))
    if word_count <= 500 and (bullet_lines >= 3 or len(re.findall(r"^#{1,3}\s+", text, flags=re.MULTILINE)) >= 2):
        return "short_outline"
    if word_count >= 2500 and len(re.findall(r"^#{1,2}\s+", text, flags=re.MULTILINE)) >= 3:
        return "textbook_chapter"
    return "raw_dump"


def extract_heading_topics(text: str) -> list[str]:
    """Deterministically detect distinct section/topic headings or bold outline items."""
    topics: list[str] = []
    seen: set[str] = set()

    for m in re.finditer(r"^(#{1,3})\s+(.+)$", text, flags=re.MULTILINE):
        t = m.group(2).strip().rstrip(":").strip()
        # Strip slide numbers / numbering prefixes
        t = re.sub(r"^(?:Slide\s+\d+:?|Section\s+\d+:?|\d+\.)\s*", "", t, flags=re.IGNORECASE).strip()
        low = t.lower()
        if len(t) >= 2 and low not in seen and low not in {"overview", "summary", "contents", "table of contents"}:
            seen.add(low)
            topics.append(t)

    # Also treat top-level numbered/bulleted short outline headers when headings are sparse
    if len(topics) < 2:
        for m in re.finditer(r"^\s*(?:\d+[.)]|[-*])\s+\*?\*?([A-Z][^:\n]{2,55})", text, flags=re.MULTILINE):
            t = m.group(1).strip().rstrip("*").strip()
            low = t.lower()
            if len(t.split()) <= 7 and low not in seen:
                seen.add(low)
                topics.append(t)

    return topics[:40]


def compute_content_metrics(
    raw_text: str,
    sources: list[dict[str, Any]] | None = None,
    llm_topics: list[str] | None = None,
) -> dict[str, Any]:
    """Compute exact deterministic metrics for the Length Advisor card."""
    srcs = [s for s in (sources or []) if s.get("include_mode") != "ignore"]
    combined_parts = [raw_text.strip()] if raw_text.strip() else []
    uploaded_images = 0
    for s in srcs:
        if s.get("source_type") == "image":
            uploaded_images += 1
            if s.get("extracted_text"):
                combined_parts.append(str(s["extracted_text"]))
        elif s.get("extracted_text"):
            combined_parts.append(str(s["extracted_text"]))

    full_text = "\n\n".join(combined_parts)
    words = full_text.split()
    word_count = len(words)
    est_tok = estimate_tokens(full_text)

    # Code blocks & lines
    code_matches = re.findall(r"```([^\n]*)\n([\s\S]*?)```", full_text)
    diagram_fences = 0
    code_blocks = 0
    code_lines = 0
    for lang_hdr, body in code_matches:
        lang = (lang_hdr.strip().split()[0].lower() if lang_hdr.strip() else "")
        if lang in {"mermaid", "svg-ds", "chart", "prereq"}:
            diagram_fences += 1
        elif lang in {"stat-cards", "timeline", "steps"}:
            continue
        else:
            code_blocks += 1
            code_lines += len([ln for ln in body.splitlines() if ln.strip()])

    # Equations (display $$ + inline $)
    eq_blocks = len(re.findall(r"\$\$[\s\S]+?\$\$", full_text))
    eq_inline = len(re.findall(r"(?<!\$)\$(?!\s)[^\$\n]+?(?<!\s)\$(?!\$)", full_text))
    equations = eq_blocks + eq_inline

    # Markdown tables (count separator rows)
    tables = len(re.findall(r"^\s*\|?[\s:-]+\|[\s|:-]+\s*$", full_text, flags=re.MULTILINE))

    # Merge deterministic heading topics with optional LLM-extracted topics
    det_topics = extract_heading_topics(full_text)
    merged: list[str] = []
    seen: set[str] = set()
    for t in (det_topics + (llm_topics or [])):
        clean = str(t).strip()
        low = clean.lower()
        if clean and low not in seen:
            seen.add(low)
            merged.append(clean)
    # Fallback heuristic topic count when input is unstructured prose
    if not merged:
        est_count = max(1, min(20, int(math.ceil(word_count / 350)))) if word_count else 1
        distinct_topics = est_count
    else:
        distinct_topics = max(1, len(merged))

    subject_category, cs_domain = detect_domain(full_text)
    language = detect_language(full_text)
    input_type = _classify_input_type(full_text, word_count, srcs)

    # Also detect ASCII/image diagram hints inside text
    ascii_diagrams = len(re.findall(r"(-->|->|\+--|\|---|\[\s*[A-Za-z0-9 ]+\s*\]\s*->)", full_text))
    diagrams_detected = diagram_fences + (1 if ascii_diagrams >= 3 else 0)

    return {
        "word_count": word_count,
        "est_tokens": est_tok,
        "distinct_topics": distinct_topics,
        "topics": merged[:20],
        "code_blocks": code_blocks,
        "code_lines": code_lines,
        "equations": equations,
        "tables": tables,
        "uploaded_images": uploaded_images,
        "diagrams_detected": diagrams_detected,
        "input_type": input_type,
        "subject_category": subject_category,
        "cs_domain": cs_domain,
        "language": language,
    }
