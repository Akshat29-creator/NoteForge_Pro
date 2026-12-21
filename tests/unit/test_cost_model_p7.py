"""Unit tests for Phase 7 layout cost model and sqlglot SQL-dialect rule."""

from __future__ import annotations

from backend.advisor.cost_model import (
    PROSE_WORDS_PER_PAGE,
    apply_word_budget_to_sections,
    compute_layout_word_budget,
    estimate_pages_from_markdown,
)
from backend.rules.engine import run_rules_engine


def test_cost_model_scales_by_layout_and_element_costs() -> None:
    flowing = compute_layout_word_budget(target_pages=3, layout="flowing", code_blocks=2, diagram_count=1)
    two_col = compute_layout_word_budget(target_pages=3, layout="cheatsheet_2col", code_blocks=2, diagram_count=1)
    no_el = compute_layout_word_budget(target_pages=3, layout="flowing")

    assert flowing["words_per_page_prose"] == PROSE_WORDS_PER_PAGE["flowing"]
    assert two_col["total_word_budget"] > flowing["total_word_budget"]
    assert no_el["total_word_budget"] > flowing["total_word_budget"]

    secs = [
        {"id": "s1", "title": "Intuition", "fact_ids": ["f1", "f2"], "elements": ["callout"]},
        {"id": "s2", "title": "Code", "fact_ids": ["f3"], "elements": ["code", "diagram"]},
    ]
    updated, plan = apply_word_budget_to_sections(secs, target_pages=2, layout="flowing")
    assert all(s["est_words"] >= 45 for s in updated)
    assert sum(s["est_words"] for s in updated) >= plan["total_word_budget"] * 0.9

    md_tiny = "# T\n\nShort summary sentence."
    md_big = "# T\n\n" + ("word " * 700) + "\n```python\n" + ("x = 1\n" * 40) + "```\n"
    assert estimate_pages_from_markdown(md_big, layout="flowing") > estimate_pages_from_markdown(md_tiny, layout="flowing")


def test_sqlglot_rule_runs_without_import_skip() -> None:
    import sqlglot  # noqa: F401 — fails loudly if sqlglot is missing from container image!

    bad_sql = (
        "# Postgres Schema\n\n"
        "> **TL;DR:** PostgreSQL table example checking inline ENUM syntax and SQL parsing rules "
        "using sqlglot so schema mistakes are surfaced immediately during validation before export.\n\n"
        "## Schema\n"
        "```sql\n"
        "CREATE TABLE orders (id INT PRIMARY KEY, status ENUM('open', 'closed'));\n"
        "SELECT * FROM missing_tbl WHERE ;\n"
        "```\n"
    )
    rep = run_rules_engine(bad_sql, stage="validate", auto_fix=False)
    m2 = [f.message for f in rep.findings if f.rule_id == "M2"]
    assert m2, f"Expected M2 SQL finding, got: {rep.findings}"
    assert any("enum" in m.lower() or "sql syntax" in m.lower() for m in m2)
