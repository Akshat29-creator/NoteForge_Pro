"""Regression unit tests for Phase 8 fixes:
- code_02: {f3} provenance tags stripped inside Python code fences (never corrupting dicts)
- dsa_04: prematurely split code fence healed + dangling ::: remember auto-closed
- long_02: Markdown table pipes inside $L = \\lambda ||w||^2$ do not inflate column count
- tbl_02: importance-3 fact retention safety net + fabricated image link stripped
- Rules tuning: S2 code/list headings, M1 undefined_symbol warn severity, Y1 acronyms, S3 short prompts, C6 parent H2->H3, C2 HTTP/SQL
"""

from __future__ import annotations

import pytest

from backend.prompt_engine.pipeline import run_staged_pipeline
from backend.prompt_engine.validator import (
    _split_md_table_cells,
    extract_and_strip_fact_tags,
    normalize_markdown_fences_and_callouts,
    validate_section_markdown,
)
from backend.rules.engine import run_rules_engine
from backend.verify.sandbox import run_python_sandbox


def test_code02_strips_leaked_fact_tags_inside_code_fence() -> None:
    md = (
        "## Code\n\n"
        "```python\n"
        "class Trie:\n"
        "    def __init__(self): self.root = {} {f3}\n"
        "    def insert(self, w):\n"
        "        n = self.root\n"
        "        for ch in w: n = n.setdefault(ch, {}) {f3,f4}\n"
        "        n['$'] = True {f3}\n"
        "t = Trie(); t.insert('algo'); print('algo' in t.root or 'a' in t.root)\n"
        "```\n"
    )
    cleaned, _ = extract_and_strip_fact_tags(md)
    assert "{f3}" not in cleaned
    assert "{f3,f4}" not in cleaned
    assert "self.root = {}" in cleaned
    code_body = cleaned.split("```python\n", 1)[1].split("```", 1)[0]
    res = run_python_sandbox(code_body)
    assert res["verified"] is True, res


def test_dsa04_heals_split_fence_and_autocloses_callout() -> None:
    md = (
        "## Algorithm\n"
        "```python\n"
        "from collections import deque\n"
        "# mark on enqueue\n"
        "```\n\n"
        "def bfs(graph, start):\n"
        "    q = deque([start])\n"
        "    visited = {start}\n"
        "    while q:\n"
        "        u = q.popleft()\n"
        "        for v in graph.get(u, []):\n"
        "            if v not in visited:\n"
        "                visited.add(v)\n"
        "                q.append(v)\n"
        "    return visited\n"
        "```\n\n"
        "::: remember\n"
        "Mark nodes visited on enqueue.\n\n"
        "## Complexity\n"
        "O(V + E) time and O(V) space.\n"
    )
    healed, fixes = normalize_markdown_fences_and_callouts(md)
    assert fixes
    val = validate_section_markdown(healed)
    assert val["valid"] is True, val["errors"]
    assert "::: remember\nMark nodes visited on enqueue.\n\n:::" in healed or "\n:::\n" in healed


def test_long02_table_column_counter_ignores_math_norm_pipes() -> None:
    row = r"| Regularization Coefficient | Adds penalty term $L = \lambda ||w||^2$ to loss function. | Higher values reduce variance. |"
    cells = _split_md_table_cells(row)
    assert len(cells) == 3

    md = (
        "| Tool | Purpose | Context |\n"
        "|---|---|---|\n"
        f"{row}\n"
    )
    val = validate_section_markdown(md)
    assert val["valid"] is True, val["errors"]


@pytest.mark.asyncio
async def test_tbl02_retains_importance3_fact_and_drops_fabricated_image() -> None:
    async def _fake_json(**kw):
        cls = kw["schema_cls"].__name__
        if cls == "ExtractedChunkFacts":
            return {
                "facts": [
                    {"id": "f1", "text": "Merge Sort guarantees O(n log n) time and O(n) space.", "kind": "comparison", "importance": 2},
                    {"id": "f2", "text": "Timsort blends Merge Sort and Insertion Sort for partially sorted arrays.", "kind": "definition", "importance": 3},
                ],
                "terms": [{"term": "Timsort"}],
            }
        if cls == "OutlinePlan":
            return {"title": "Sorting Comparison", "sections": [{"id": "s1", "title": "Intuition", "goal": "Compare sorts", "fact_ids": ["f1", "f2"], "elements": ["table"], "est_words": 100}]}
        if cls == "CritiqueReport":
            return {"issues": []}
        return {"title": "Sorting Comparison", "tldr": "Merge Sort guarantees O(n log n) worst-case time while Timsort blends Merge Sort and Insertion Sort for real-world partially sorted arrays."}

    async def _fake_stream(**_kw):
        # Deliberately omit Timsort and include a fabricated local image filename
        return "## Intuition\n\nMerge Sort guarantees O(n log n) time and O(n) space. {f1}\n\n![Fake](merge_sort_diagram.png)\n", None

    out = await run_staged_pipeline(
        chunks=[{"id": "c1", "text": "Merge Sort O(n log n). Timsort blends Merge Sort and Insertion Sort."}],
        mode_id="cs_dsa",
        target_pages=1,
        speed_preset="balanced",
        use_embeddings=False,
        json_caller=_fake_json,
        stream_caller=_fake_stream,
    )
    assert "merge_sort_diagram.png" not in out["markdown"]
    assert "timsort" in out["markdown"].lower()


def test_rules_engine_retuned_noise_checks() -> None:
    md = (
        "# URL Shortener Design\n\n"
        "> **TL;DR:** A URL Shortener maps long links to short keys using base62 encoding. "
        "Redis caching keeps hot entries warm with TTL rules. "
        "Stateless servers sit behind a CDN with TLS termination. "
        "Missing keys return HTTP 404. This keeps latency low and predictable at scale.\n\n"
        "## Code: Implementation\n\n"
        "```python\n"
        "print('lru', 'ttl', 'cdn')\n"
        "```\n\n"
        "## Functional and Non-Functional\n\n"
        "### Latency\n\n"
        "LRU caches keep TTL entries warm behind a CDN with TLS termination and HTTP 404 on misses.\n"
    )
    rep = run_rules_engine(
        md,
        stage="validate",
        source_text="URL shortener uses base62 and Redis caching.",
        mode_id="cs_hld",
        run_code_sandbox=False,
        auto_fix=False,
    )
    rids = [f.rule_id for f in rep.findings]
    # Code heading should NOT trigger S2; parent H2->H3 should NOT trigger empty C6;
    # HTTP 404 should NOT trigger C2; LRU/TTL/CDN/TLS should NOT trigger Y1; short source should NOT trigger S3.
    assert "S2" not in rids
    assert "C6" not in [f.rule_id for f in rep.findings if "empty section" in f.message]
    assert "C2" not in rids
    assert "Y1" not in rids
    assert "S3" not in rids
    assert "S1" not in rids
