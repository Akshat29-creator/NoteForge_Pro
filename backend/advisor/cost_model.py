"""Layout-aware page-cost model computing honest per-section word budgets from element mixes.

Replaces hardcoded template guesses ("420 words/page") with element-weighted A4 capacity
measured against NoteForge Pro's Playwright Chromium PDF renderer (`flowing`, `cheatsheet_2col`,
`cheatsheet_3col`, `cornell`, `interview_card`).
"""

from __future__ import annotations

import math
import re
from typing import Any

# Effective prose words per A4 content page (recalibrated from real post-fix Codex A4 PDF renders)
PROSE_WORDS_PER_PAGE: dict[str, int] = {
    "flowing": 365,
    "cornell": 280,
    "cheatsheet_2col": 500,
    "cheatsheet_3col": 620,
    "interview_card": 390,
}

# Page fraction consumed by each non-prose element (calibrated against live Codex A4 PDFs)
ELEMENT_PAGE_COSTS: dict[str, float] = {
    "code": 0.23,       # typical 12-18 line syntax-highlighted block with chrome
    "diagram": 0.28,    # Mermaid SVG / recursion tree / flowchart
    "table": 0.16,      # 4-6 row comparison/complexity table
    "formula": 0.06,    # display KaTeX block with symbol definitions
    "callout": 0.10,    # boxed callout (margin + padding)
    "image": 0.30,      # centered illustration at 55-65% width + caption
    "heading": 0.05,    # H2 heading + section spacing
}


def compute_layout_word_budget(
    *,
    target_pages: int,
    layout: str = "flowing",
    include_cover: bool = False,
    include_toc: bool = False,
    sections: list[dict[str, Any]] | None = None,
    code_blocks: int = 0,
    table_count: int = 0,
    diagram_count: int = 0,
    equation_count: int = 0,
    image_count: int = 0,
) -> dict[str, Any]:
    """Compute realistic total and per-section prose word budgets from element page costs."""
    lay = layout if layout in PROSE_WORDS_PER_PAGE else "flowing"
    wpp = PROSE_WORDS_PER_PAGE[lay]
    overhead_pages = (1.0 if include_cover and target_pages >= 2 else 0.0) + (0.45 if include_toc and target_pages >= 3 else 0.0)
    content_pages = max(0.65, float(target_pages) - overhead_pages)

    # Subtract estimated non-prose page real estate from section elements or explicit counts
    sec_list = list(sections or [])
    el_pages = 0.0
    if sec_list:
        for sec in sec_list:
            els = {str(e).strip().lower() for e in (sec.get("elements") or [])}
            el_pages += ELEMENT_PAGE_COSTS["heading"]
            for e in els:
                el_pages += ELEMENT_PAGE_COSTS.get(e, 0.0)
    else:
        el_pages += (
            code_blocks * ELEMENT_PAGE_COSTS["code"]
            + table_count * ELEMENT_PAGE_COSTS["table"]
            + diagram_count * ELEMENT_PAGE_COSTS["diagram"]
            + equation_count * ELEMENT_PAGE_COSTS["formula"]
            + image_count * ELEMENT_PAGE_COSTS["image"]
        )

    # Guarantee at least 35% of content pages remain for explanatory prose
    prose_pages = max(content_pages * 0.35, content_pages - el_pages)
    total_prose_words = max(120, int(round(prose_pages * wpp)))

    per_section: list[int] = []
    if sec_list:
        # Weight sections by fact density + prose role (at least 45 words/section)
        weights = [max(1.0, float(len(s.get("fact_ids") or [])) + 0.5) for s in sec_list]
        wsum = sum(weights) or 1.0
        for w in weights:
            per_section.append(max(45, int(round(total_prose_words * (w / wsum)))))

    return {
        "layout": lay,
        "target_pages": target_pages,
        "words_per_page_prose": wpp,
        "overhead_pages": round(overhead_pages, 2),
        "element_pages": round(el_pages, 2),
        "prose_pages": round(prose_pages, 2),
        "total_word_budget": total_prose_words,
        "per_section_words": per_section,
    }


def apply_word_budget_to_sections(
    sections: list[dict[str, Any]],
    *,
    target_pages: int,
    layout: str = "flowing",
    include_cover: bool = False,
    include_toc: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Override LLM-guessed est_words on every planned section using the deterministic layout cost model."""
    plan = compute_layout_word_budget(
        target_pages=target_pages,
        layout=layout,
        include_cover=include_cover,
        include_toc=include_toc,
        sections=sections,
    )
    updated: list[dict[str, Any]] = []
    for sec, budget in zip(sections, plan["per_section_words"]):
        sc = dict(sec)
        sc["est_words"] = budget
        updated.append(sc)
    return updated, plan


def estimate_pages_from_markdown(
    markdown: str,
    *,
    layout: str = "flowing",
    include_cover: bool = False,
    include_toc: bool = False,
) -> int:
    """Fast pre-PDF page estimate using the exact same element-cost table."""
    txt = markdown or ""
    lay = layout if layout in PROSE_WORDS_PER_PAGE else "flowing"
    wpp = PROSE_WORDS_PER_PAGE[lay]

    code_blocks = re.findall(r"```(?!mermaid|svg-ds|chart)[^\n]*\n([\s\S]*?)```", txt, flags=re.IGNORECASE)
    code_lines = sum(len([ln for ln in b.splitlines() if ln.strip()]) for b in code_blocks)
    diagrams = len(re.findall(r"```(?:mermaid|svg-ds|chart)", txt, flags=re.IGNORECASE))
    tables = len(re.findall(r"^\s*\|?[\s:-]+\|[\s|:-]+\s*$", txt, flags=re.MULTILINE))
    equations = len(re.findall(r"\$\$[\s\S]+?\$\$", txt))
    images = len(re.findall(r"!\[\[img:", txt))
    headings = len(re.findall(r"^##\s+", txt, flags=re.MULTILINE))

    prose = re.sub(r"```[\s\S]*?```|\$\$[\s\S]*?\$\$", "", txt)
    prose_words = len(prose.split())
    overhead = (1.0 if include_cover else 0.0) + (0.45 if include_toc else 0.0)
    el_pages = (
        code_lines / 42.0
        + diagrams * ELEMENT_PAGE_COSTS["diagram"]
        + tables * ELEMENT_PAGE_COSTS["table"]
        + equations * ELEMENT_PAGE_COSTS["formula"]
        + images * ELEMENT_PAGE_COSTS["image"]
        + headings * ELEMENT_PAGE_COSTS["heading"]
    )
    return max(1, int(math.ceil(overhead + el_pages + prose_words / wpp)))
