"""Unit tests for Phase 2 Hierarchical Summarization Engine and stemmed atomic retrieval."""

from __future__ import annotations

from backend.summarizer import (
    cluster_and_dedupe_facts,
    detect_multisource_conflicts,
    extract_facts_from_segments,
    plan_summary_budget,
    segment_source_structured,
    summarize_pipeline,
)


def test_atomic_segmentation_keeps_tables_code_and_math_intact() -> None:
    src = (
        "## Overview\nIntro line explaining the concept clearly.\n\n"
        "| Alg | Best | Worst |\n| --- | --- | --- |\n| Merge | O(n log n) | O(n log n) |\n| Quick | O(n log n) | O(n^2) |\n\n"
        "```python\ndef add(a, b):\n    return a + b\n```\n\n"
        "$$\nL = \\lambda \\times W\n$$\n"
    )
    segs = segment_source_structured(src, source_id="s1", source_name="demo", max_segment_chars=40)
    joined_kinds = {k for s in segs for k in s["block_kinds"]}
    assert {"table", "code", "math"}.issubset(joined_kinds)
    table_seg = next(s for s in segs if "table" in s["block_kinds"])
    assert "| Alg | Best | Worst |" in table_seg["text"] and "| Quick |" in table_seg["text"]


def test_fact_dedupe_merges_source_ids_and_scores_salience() -> None:
    s1 = segment_source_structured(
        "## Cache\nRedis cache-aside checks the cache first and populates on a miss with TTL.",
        source_id="srcA",
    )
    s2 = segment_source_structured(
        "## Cache\nRedis cache-aside checks the cache first and populates on a miss with a TTL value.",
        source_id="srcB",
    )
    raw = extract_facts_from_segments(s1 + s2, must_include_terms=["TTL"])
    canon = cluster_and_dedupe_facts(raw)
    assert len(canon) == 1
    assert set(canon[0]["source_ids"]) == {"srcA", "srcB"}
    assert canon[0]["must_include"] is True
    assert canon[0]["importance"] == 3


def test_multisource_conflict_callout() -> None:
    res = summarize_pipeline(
        [
            {"id": "arch_v1", "name": "arch_v1.md", "text": "## Limits\nAPI gateway allows 100 requests/second per tenant with Redis TTL 300 seconds."},
            {"id": "ops_v2", "name": "ops_v2.md", "text": "## Limits\nAPI gateway allows 500 requests/second per tenant with Redis TTL 60 seconds."},
        ],
        title="API Limits",
        summary_mode="standard",
    )
    assert len(res["conflicts"]) >= 2
    assert "Conflicts across sources" in res["markdown"]
    assert "arch_v1" in res["markdown"] and "ops_v2" in res["markdown"]


def test_query_aware_budget_and_30p_fast_extract_only() -> None:
    long_src = "\n\n".join(
        f"## Module {i}\nModule {i} explains consensus quorum W+R>N with replication factor RF=3 and heartbeat timeout {100 + i}ms."
        for i in range(1, 45)
    )
    res_fast = summarize_pipeline(
        [{"id": "book", "name": "lecture.pdf", "text": long_src + (" extra" * 3500)}],
        title="Distributed Systems Digest",
        summary_mode="cheat_sheet",
        target_pages=2,
        preset="fast",
    )
    assert res_fast["plan"]["is_long_source"] is True
    assert res_fast["plan"]["extract_only_first_pass"] is True
    assert res_fast["plan"]["summary_mode"] == "cheat_sheet"
    # Budget respects config/summary.yaml cheat_sheet max 18 facts/page
    assert res_fast["plan"]["facts_selected"] <= 36


def test_layered_outputs_and_styles() -> None:
    src = (
        "## Core\n"
        "Binary search is a divide and conquer algorithm on sorted arrays. "
        "It uses a monotonic condition to halve the interval each iteration. "
        "We utilize binary search to achieve approximately logarithmic runtime. "
        "Edge cases include empty arrays and duplicate boundary targets."
    )
    abs_res = summarize_pipeline([{"id": "n1", "text": src}], title="Binary Search", style="abstractive")
    ext_res = summarize_pipeline([{"id": "n1", "text": src}], title="Binary Search", style="extractive")
    simp_res = summarize_pipeline([{"id": "n1", "text": src}], title="Binary Search", style="simpler", reading_level="beginner")

    for k in ("tldr", "key_takeaways", "glossary", "quick_revision", "one_page_digest"):
        assert k in abs_res["layers"]
    assert "If You Only Read One Page" in abs_res["markdown"]
    assert "Quick Revision" in abs_res["markdown"]
    assert '"' in ext_res["markdown"]
    assert "about" in simp_res["markdown"] and "use" in simp_res["markdown"]
    assert abs_res["metrics"]["coverage"] >= 0.5
    assert abs_res["metrics"]["faithfulness"] >= 0.5


def test_tiny_prompt_triggers_clarify_and_gk_label() -> None:
    res = summarize_pipeline([{"id": "p", "text": "Latency vs Throughput"}], title="Latency vs Throughput", has_files=False)
    assert res["clarify_required"] is True
    assert res["document_state"] == "general_knowledge"
    assert "sourced 0%, general knowledge 100%" in res["markdown"].lower()


def test_planner_preserves_teaching_order() -> None:
    facts = [
        {"id": "f1", "heading": "Intuition", "text": "Idea", "importance": 3, "salience": 0.9, "kind": "definition"},
        {"id": "f2", "heading": "Algorithm", "text": "Steps", "importance": 3, "salience": 0.8, "kind": "step"},
        {"id": "f3", "heading": "Complexity", "text": "O(log n)", "importance": 2, "salience": 0.7, "kind": "fact"},
    ]
    plan = plan_summary_budget(facts, summary_mode="standard", target_pages=2)
    assert [sec["heading"] for sec in plan["outline"]] == ["Intuition", "Algorithm", "Complexity"]
    assert detect_multisource_conflicts(facts) == []
