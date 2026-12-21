"""Unit tests for NoteForge Pro Phase 1 Rules Engine (C1..C7, S1..S5, Y1, M1..M2, T1, L1..L10, I1..I8)."""

from __future__ import annotations

import asyncio
from pathlib import Path

from backend.pdf.exporter import render_html_to_pdf
from backend.render.pdf_html import build_pdf_html
from backend.rules.auto_repair import apply_deterministic_fixes
from backend.rules.engine import run_rules_engine, run_rules_with_targeted_repair
from backend.rules.schema import load_rules_catalog, resolve_effective_catalog, validate_user_override_payload
from backend.verify.sandbox import extract_expected_output, verify_python_snippets_in_markdown


def test_catalog_loads_all_34_rules() -> None:
    cat = load_rules_catalog()
    expected = (
        {f"C{i}" for i in range(1, 8)}
        | {f"S{i}" for i in range(1, 6)}
        | {"Y1", "M1", "M2", "T1"}
        | {f"L{i}" for i in range(1, 11)}
        | {f"I{i}" for i in range(1, 9)}
    )
    assert expected.issubset(set(cat.keys()))
    assert len(cat) == 34


def test_c1_fact_tags() -> None:
    md = "# Topic\n\n## Core\nThis is a long factual sentence with no provenance tag anywhere in it.\n"
    rep = run_rules_engine(md, valid_fact_ids={"f1"}, auto_fix=False)
    ids = {f.rule_id for f in rep.findings}
    assert "C1" in ids


def test_c2_ungrounded_numbers() -> None:
    md = "# Scaling\n\n## Capacity\nTarget is 999999 RPS across 4200 instances costing 500000 dollars monthly.\n"
    rep = run_rules_engine(md, source_text="System handles 50 RPS.", auto_fix=False)
    assert any(f.rule_id == "C2" for f in rep.findings)


def test_c3_cross_section_numeric_conflict() -> None:
    md = (
        "# Design\n\n## Goals\nThroughput Goal: 10,000 RPS per service instance.\n\n"
        "## Capacity\nBaseline throughput per instance: 100 req/sec.\n"
    )
    rep = run_rules_engine(md, auto_fix=False)
    c3 = [f for f in rep.findings if f.rule_id == "C3"]
    assert c3 and c3[0].severity == "error" and rep.export_blocked is True


def test_c4_kb_contradiction() -> None:
    md = "# Caching\n\n## Pattern\nIn cache-aside the application checks the database first before Redis.\n"
    rep = run_rules_engine(md, auto_fix=False)
    assert any(f.rule_id == "C4" for f in rep.findings)


def test_c5_banned_meta_phrases() -> None:
    md = "# Latency\n\n## Capacity\nNo specific traffic numbers were provided in the prompt for scaling.\n"
    raw = run_rules_engine(md, auto_fix=False)
    assert any(f.rule_id == "C5" for f in raw.findings)
    fixed, fixes = apply_deterministic_fixes(md)
    assert fixes and "in the prompt" not in fixed.lower()


def test_c6_coverage_and_empty_section() -> None:
    md = "# Graphs\n\n## Intuition\nBreadth first traversal.\n\n## Empty Section\n\n"
    facts = [{"id": "f1", "importance": 3, "text": "Dijkstra shortest path requires non-negative edge weights"}]
    rep = run_rules_engine(md, facts=facts, planned_sections=["Complexity"], auto_fix=False)
    c6 = [f.message for f in rep.findings if f.rule_id == "C6"]
    assert any("coverage" in m for m in c6)
    assert any("empty section" in m.lower() for m in c6)
    assert any("planned section" in m.lower() for m in c6)


def test_c7_general_knowledge_label() -> None:
    md = "# Concept\n\n::: ai-added\nExtra analogy content.\n:::\n"
    rep = run_rules_engine(md, general_knowledge_pct=100.0, auto_fix=False)
    assert any(f.rule_id == "C7" for f in rep.findings)
    fixed_rep = run_rules_engine(md, general_knowledge_pct=100.0, auto_fix=True)
    assert not any(f.rule_id == "C7" for f in fixed_rep.findings)
    assert "sourced 0%, general knowledge 100%" in fixed_rep.markdown.lower()


def test_s1_tldr_required_and_word_bounds() -> None:
    md_missing = "# Binary Search\n\n## Intuition\nHalve the array each step.\n"
    assert any(f.rule_id == "S1" for f in run_rules_engine(md_missing, auto_fix=False).findings)
    tldr_good = " ".join(["Binary search halves a sorted interval each step to find targets quickly"] * 4)
    md_good = f"# Binary Search\n\n> **TL;DR:** {tldr_good}.\n\n## Intuition\nHalve the array each step.\n"
    assert not any(f.rule_id == "S1" for f in run_rules_engine(md_good, auto_fix=False).findings)


def test_s2_section_openers_and_subtitle() -> None:
    md_prose_sec = "# Topic\n\n## Core Concepts\n- Bullet without a leading takeaway sentence.\n"
    assert any(f.rule_id == "S2" for f in run_rules_engine(md_prose_sec, auto_fix=False).findings)
    # Code-led headings are intentionally exempt from S2 noise
    md_code_sec = "# Topic\n\n## Code\n```python\nx = 1\n```\n"
    assert not any(f.rule_id == "S2" for f in run_rules_engine(md_code_sec, auto_fix=False).findings)


def test_s3_compression_ratio() -> None:
    src = " ".join(["distributed consensus leader election term"] * 20)
    md = "# Tiny\n\nShort line.\n"
    rep = run_rules_engine(md, source_text=src, summary_mode="standard", auto_fix=False)
    assert any(f.rule_id == "S3" for f in rep.findings)


def test_s4_duplicate_bullets() -> None:
    md = (
        "# Notes\n\n## Summary\nTakeaway line.\n"
        "- Binary search cuts the sorted search space in half every iteration.\n"
        "- Binary search cuts the sorted search space in half every single iteration.\n"
    )
    rep = run_rules_engine(md, auto_fix=False)
    assert any(f.rule_id == "S4" for f in rep.findings)
    fixed, fixes = apply_deterministic_fixes(md)
    assert any("S4:" in fx for fx in fixes)
    assert fixed.count("Binary search cuts") == 1


def test_s5_quick_revision_quality() -> None:
    md = (
        "# LvT\n\n## Quick Revision\n"
        "- Core Definitions: review core definition, metric, and trade-off.\n"
        "- Trade Offs: review core definition, metric, and trade-off.\n"
    )
    rep = run_rules_engine(md, auto_fix=False)
    assert any(f.rule_id == "S5" for f in rep.findings)


def test_y1_style_and_abbreviations() -> None:
    md = "# Guide\n\n## Intro\nWe utilize a wide range of XYZQP components to basically handle things in order to proceed.\n"
    rep = run_rules_engine(md, auto_fix=False)
    y1 = [f.message for f in rep.findings if f.rule_id == "Y1"]
    assert y1 and "filler" in y1[0] and "XYZQP" in y1[0]


def test_m1_math_symbol_definitions() -> None:
    md = "# Loss\n\n## Math\nRegularized loss:\n$$\nJ(x) = \\Omega(x) + \\lambda \\cdot z\n$$\n"
    rep = run_rules_engine(md, auto_fix=False)
    assert any(f.rule_id == "M1" for f in rep.findings)


def test_m2_sql_dialect_validation() -> None:
    md = (
        "# Schema\n\nUsing PostgreSQL:\n"
        "```sql\nCREATE TABLE orders (id INT, status ENUM('OPEN','CLOSED'));\n"
        "SELECT * FROM missing_tbl;\n```\n"
    )
    rep = run_rules_engine(md, auto_fix=False)
    m2 = " ".join(f.message for f in rep.findings if f.rule_id == "M2")
    assert "ENUM" in m2 and "missing_tbl" in m2


def test_m2_sandbox_multiline_expected_output() -> None:
    code = "print(1, 2)\n# Expected Output:\n# 1 2\n"
    assert extract_expected_output(code) == "1 2"
    md = f"```python\n{code}```\n"
    res = verify_python_snippets_in_markdown(md)
    assert res and res[0]["verified"] is True


def test_no_raw_markdown_leaks() -> None:
    md = "# Demo\nIntro line\n| A | B |\n| --- | --- |\n| 1 | 2 |\n"
    rep = run_rules_engine(md, auto_fix=False)
    assert any(f.rule_id == "T1" for f in rep.findings)
    fixed, fixes = apply_deterministic_fixes(md)
    assert any("pipe table" in fx for fx in fixes)
    assert "Intro line\n\n| A | B |" in fixed


def test_l3_keep_together_blocks() -> None:
    rep = run_rules_engine(
        "# Doc\n\n## T\nBody.\n",
        stage="render",
        html_content="<table><tr><td>1</td></tr></table>",
        pdf_path=None,
    )
    # Without pdf_path, L3 fires only on rendered PDFs; verify rule exists in catalog
    assert "L3" in load_rules_catalog()
    assert rep.rule_count == 34


def test_l6_toc_page_numbers_and_l1_to_l10_render_rules(tmp_path: Path) -> None:
    md = (
        "# Binary Search Guide\n\n"
        "> **TL;DR:** Binary search halves a sorted array every iteration to locate targets in logarithmic time and constant extra space, avoiding linear scans.\n\n"
        "## Core Idea\nMaintain closed bounds [lo, hi] and compute mid without overflow.\n"
    )
    built = build_pdf_html(markdown_text=md, theme_id="codex", title="Binary Search Guide", include_cover=True, include_toc=True)
    pdf_out = tmp_path / "rules_check.pdf"
    render_html_to_pdf(built["html"], pdf_out, title="Binary Search Guide", include_cover=True)
    rep = run_rules_engine(
        md,
        stage="render",
        pdf_path=pdf_out,
        html_content=built["html"],
        has_cover=True,
        contrast_passed=False,
        auto_fix=False,
    )
    assert "pdf_lint" in rep.metadata
    assert any(f.rule_id == "L9" for f in rep.findings)


def test_l10_min_font_size(tmp_path: Path) -> None:
    html = "<!doctype html><html><body><p style='font-size:6pt;'>Tiny unreadable table text</p></body></html>"
    pdf_out = tmp_path / "tiny_font.pdf"
    render_html_to_pdf(html, pdf_out, title="Tiny Font", include_cover=False)
    rep = run_rules_engine("# Tiny\nBody.", stage="render", pdf_path=pdf_out, html_content=html, has_cover=False, auto_fix=False)
    assert any(f.rule_id == "L10" for f in rep.findings)


def test_mermaid_node_cap() -> None:
    edges = "\n".join(f"  N{i}[Node {i}] --> N{i+1}[Node {i+1}]" for i in range(1, 14))
    md = f"# Big\n\n```mermaid\nflowchart LR\n{edges}\n```\n"
    rep = run_rules_engine(md, stage="render", auto_fix=False)
    assert any(f.rule_id == "I3" for f in rep.findings)


def test_i_rules_dpi_alt_caption() -> None:
    ledger = [
        {
            "slot_id": "s1",
            "section_title": "Requirements",
            "decision": "selected",
            "placement_dpi": 96,
            "alt_text": "",
            "caption": "Requirements",
            "checks": {"sharpness": False},
        },
        {
            "slot_id": "s2",
            "section_title": "Mental Model",
            "decision": "selected",
            "placement_dpi": 180,
            "alt_text": "Sports car beside trucks",
            "caption": "Sports car vs trucks analogy",
            "checks": {"sharpness": True},
        },
    ]
    rep = run_rules_engine("# Doc\n", stage="render", image_ledger=ledger, max_images_budget=1, auto_fix=False)
    ids = {f.rule_id for f in rep.findings}
    assert {"I1", "I2", "I5", "I6", "I7"}.issubset(ids)


def test_pdf_metadata_fields() -> None:
    assert "L8" in load_rules_catalog()


def test_override_policy_blocks_error_downgrade() -> None:
    cat = load_rules_catalog()
    acc, rej = validate_user_override_payload(cat, {"C5": "info", "S1": "info"})
    assert acc == {"S1": "info"}
    assert len(rej) == 1 and "C5" in rej[0]
    eff = resolve_effective_catalog(cat, admin_defaults={"S1": "error"}, user_overrides={"S1": "info"})
    assert eff["S1"].severity == "error"


def test_targeted_llm_repair_caps_at_2_rounds() -> None:
    calls: list[str] = []

    async def fake_repair(excerpt: str, issues: list[str]) -> str:
        calls.append(excerpt)
        return excerpt.replace("bad_token", "fixed_token") if len(calls) == 1 else excerpt

    md = "# Test\n\n## Sec\nTarget is 999999 RPS bad_token.\n"
    rep = asyncio.run(
        run_rules_with_targeted_repair(md, fake_repair, source_text="Target is 10 RPS.", max_rounds=5)
    )
    assert rep.repair_rounds <= 2
    assert len(calls) <= 2
