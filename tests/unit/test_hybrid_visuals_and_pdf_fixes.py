"""Tests for dynamic Auto visual budgets (>3), textbook SVG diagrams, inline callout repair, and Mermaid PDF pagination."""

from __future__ import annotations

import json

from backend.images.comfy_client import compute_auto_image_budget
from backend.render.pdf_html import build_pdf_html, normalize_markdown_callouts
from backend.render.svg_ds import render_svg_ds


def test_auto_image_budget_scales_beyond_three() -> None:
    short_md = "# Intro\n\n## Basics\n\nShort summary note.\n"
    assert compute_auto_image_budget(short_md, max_cap=10) <= 3

    long_md = "# Complete DSA Handbook\n\n" + "\n\n".join(
        f"## Section {i}\n\n" + ("Detailed explanation of algorithm pattern and complexity. " * 40)
        for i in range(1, 9)
    )
    budget = compute_auto_image_budget(long_md, max_cap=10)
    assert budget > 3, f"Expected >3 auto visuals on 8-section doc, got {budget}"
    assert budget <= 10


def test_new_textbook_svg_diagrams_render_cleanly() -> None:
    specs = [
        {"type": "comparison", "title": "Linear vs Binary Search", "left": {"title": "Linear Search", "badge": "O(n)", "points": ["Check index 0, 1, 2..."], "summary": "Works unsorted"}, "right": {"title": "Binary Search", "badge": "O(log n)", "points": ["Check mid", "Halve search space"], "summary": "Sorted array only"}},
        {"type": "sliding_window", "title": "Max Subarray k=3", "values": [2, 1, 5, 1, 3, 2], "left": 1, "right": 3, "note": "sum = 7"},
        {"type": "dp_table", "title": "Fibonacci DP", "values": [0, 1, 1, 2, 3, 5], "base": [0, 1], "highlight": 5, "formula": "dp[i] = dp[i-1] + dp[i-2]"},
        {"type": "stack_queue", "title": "DFS vs BFS", "stack": ["C", "B", "A"], "queue": ["A", "B", "C"]},
        {"type": "concept_flow", "title": "Binary Search Steps", "steps": [{"label": "Set L, R", "sub": "0 .. n-1"}, {"label": "Check Mid", "sub": "(L+R)//2"}, {"label": "Halve", "sub": "Discard half"}]},
    ]
    for sp in specs:
        svg = render_svg_ds(json.dumps(sp))
        assert svg.startswith("<svg"), f"Failed for {sp['type']}: {svg[:120]}"
        assert "</svg>" in svg
        assert sp["title"] in svg


def test_inline_backtick_callouts_converted_to_real_boxes() -> None:
    raw = (
        "### 1. Linear Search\n"
        "`::: definition` A linear search iterates sequentially. Time is $O(n)$.`\n"
        "`::: remember` **Prerequisite:** Input MUST be sorted.`\n"
        "`::: definition` First box.` `::: example` Second box.`\n"
    )
    norm = normalize_markdown_callouts(raw)
    assert "::: definition\nA linear search iterates sequentially." in norm
    assert "::: remember\n**Prerequisite:** Input MUST be sorted." in norm
    assert "`::: definition`" not in norm

    built = build_pdf_html(markdown_text=raw, include_cover=False, include_toc=False)
    assert built["html"].count('class="nf-callout ') == 4
    assert "max-height: 138mm !important" in built["html"]
    assert "break-inside: avoid !important" in built["html"]


def test_bigo_colorizer_skips_inline_svg_text() -> None:
    spec = json.dumps({
        "type": "comparison",
        "title": "Linear vs Binary",
        "left": {"title": "Linear", "badge": "O(n)", "points": ["Check each"], "summary": "Slow"},
        "right": {"title": "Binary", "badge": "O(log n)", "points": ["Halve space"], "summary": "Fast"},
    })
    built = build_pdf_html(markdown_text=f"# T\n\n```svg-ds\n{spec}\n```\n", include_cover=False, include_toc=False)
    svg_chunk = built["html"].split("<svg", 1)[1].split("</svg>", 1)[0]
    assert "<span" not in svg_chunk
    assert "O(n)" in svg_chunk and "O(log n)" in svg_chunk


def test_plan_auto_illustrations_recovers_truncated_json() -> None:
    import asyncio

    from backend.images.comfy_client import plan_auto_illustrations

    class _FakeOllama:
        async def stream_chat(self, **kwargs):
            class _Ch:
                kind = "token"
                # Intentionally broken/truncated JSON array after object 1!
                text = '[{"heading":"Sliding Window","kind":"diagram_svg","caption":"Window Demo","svg_spec":{"type":"sliding_window","title":"SW","values":[1,2,3],"left":0,"right":1}}, {"heading":"DP","broken'
            yield _Ch()

    plan = asyncio.run(plan_auto_illustrations(_FakeOllama(), "fake", "DSA", "## Sliding Window\nDetails\n\n## DP\nDetails", requested_count=None, max_images=6))
    assert len(plan) == 1
    assert plan[0]["kind"] == "diagram_svg"
    assert plan[0]["svg_spec"]["type"] == "sliding_window"


def test_plan_auto_illustrations_falls_back_on_garbage_json() -> None:
    import asyncio

    from backend.images.comfy_client import plan_auto_illustrations

    class _BadOllama:
        async def stream_chat(self, **kwargs):
            class _Ch:
                kind = "token"
                text = "not valid json at all {{{"
            yield _Ch()

    plan = asyncio.run(plan_auto_illustrations(_BadOllama(), "fake", "DSA", "## Sliding Window\nDetails\n\n## Dynamic Programming\nDetails", requested_count=None, max_images=6))
    assert len(plan) == 2
    assert plan[0]["svg_spec"]["type"] == "sliding_window"
    assert plan[1]["svg_spec"]["type"] == "dp_table"
