"""M3 unit tests: SVG-DS generators, Mermaid local validator & fallback, dry-run diff table, KaTeX/Devanagari PDF HTML."""

from __future__ import annotations

import json

from backend.render.pdf_html import build_pdf_html
from backend.render.svg_ds import render_svg_ds
from backend.verify.mermaid_validator import mermaid_to_bullet_fallback, validate_and_render_mermaid_sync


def test_svg_ds_generators() -> None:
    arr = render_svg_ds(json.dumps({"type": "array", "title": "Search", "values": [2, 5, 8], "highlight": [1], "pointers": {"mid": 1}}))
    assert "<svg" in arr and "Search" in arr and "mid" in arr

    ll = render_svg_ds(json.dumps({"type": "linked_list", "values": [10, 20, 30], "doubly": True}))
    assert "NULL" in ll and "<svg" in ll

    tree = render_svg_ds(json.dumps({"type": "tree", "values": [10, 5, 15, 2, 7], "highlight": [7]}))
    assert "<circle" in tree

    graph = render_svg_ds(json.dumps({"type": "graph", "nodes": ["A", "B", "C"], "edges": [["A", "B", 4], ["B", "C", 2]], "directed": True}))
    assert "marker-end" in graph and ">4<" in graph


def test_mermaid_local_validator_and_fallback() -> None:
    good = validate_and_render_mermaid_sync('flowchart LR\n  A["Start"] --> B["End"]')
    assert good["ok"] is True and "<svg" in good["svg"]

    bad = validate_and_render_mermaid_sync("flowchart LR\n  A[broken (label] --> --> B")
    assert bad["ok"] is False and len(bad["error"]) > 0

    fb = mermaid_to_bullet_fallback("flowchart LR\n  Client --> Gateway\n  Gateway --> Redis", "parse error")
    assert "Client" in fb and "Redis" in fb and "-" in fb


def test_pdf_html_cs_blocks_and_dryrun_diff() -> None:
    md = (
        "# Kitchen Sink\n\n"
        "## Dry Run\n\n"
        "| Step | low | mid | high |\n"
        "| --- | --- | --- | --- |\n"
        "| 1 | 0 | 4 | 8 |\n"
        "| 2 | 5 | 6 | 8 |\n\n"
        "## Math & Hindi\n\n"
        "द्विआधारी खोज की जटिलता $O(\\log n)$ है [check].\n\n"
        "$$T(n) = T(n/2) + O(1)$$\n\n"
        "```prereq\n{\"before\":[\"Arrays\"],\"current\":\"Binary Search\",\"next\":[\"BS on Answer\"]}\n```\n"
    )
    built = build_pdf_html(markdown_text=md, theme_id="modern_gradient", include_cover=False, include_toc=False)
    html_out = built["html"]
    assert "dr-changed" in html_out
    assert "nf-check-flag" in html_out
    assert "nf-prereq" in html_out
    assert "Noto Sans Devanagari" in html_out
    assert "katex.min.css" in html_out
