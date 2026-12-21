"""M5 unit tests: Length Advisor + No-Padding rule, ±10% adjuster, restricted Python sandbox, Big-O/formula checks, polish pass."""

from __future__ import annotations

from backend.advisor.estimator import estimate_lengths, evaluate_page_target_miss
from backend.advisor.metrics import compute_content_metrics
from backend.verify.checks import (
    check_complexity_sanity,
    check_formula_symbols,
    check_provenance,
    polish_markdown,
)
from backend.verify.sandbox import SANDBOX_UI_LABEL, run_python_sandbox


def test_length_advisor_no_padding_on_short_outline() -> None:
    outline = """# Binary Search Outline
- Intuition: split sorted array in half
- Invariant: target inside [low, high]
- Complexity: O(log n) time, O(1) space
- Code template in Python
- Edge cases: empty array, duplicates, overflow
- Variations: lower bound, upper bound, BS on answer
- Practice: classic search, rotated array, koko bananas
"""
    metrics = compute_content_metrics(outline)
    assert metrics["cs_domain"] == "dsa"
    assert metrics["input_type"] == "short_outline"

    res = estimate_lengths(metrics, requested_pages=10)
    assert res["supported_max_pages"] <= 3
    assert res["needs_expansion_opt_in"] is True
    assert "would need to add general knowledge" in (res["no_padding_warning"] or "")


def test_page_target_tolerance() -> None:
    ok = evaluate_page_target_miss(9, 11, 10, tolerance_pct=10)
    assert ok["action"] == "ok" and ok["summary"] == "Target 9-11 pages, actual 10"
    hi = evaluate_page_target_miss(9, 11, 14, tolerance_pct=10)
    assert hi["action"] == "tighten"
    lo = evaluate_page_target_miss(9, 11, 6, tolerance_pct=10)
    assert lo["action"] == "expand"


def test_restricted_python_sandbox() -> None:
    ok = run_python_sandbox("import random\nrandom.seed(1)\nprint(random.randint(1, 10))")
    assert ok["verified"] is True and ok["status"] == "verified"

    ok2 = run_python_sandbox("print(sum([1, 2, 3, 4]))", expected_output="10")
    assert ok2["verified"] is True and ok2["status"] == "verified"
    assert ok2["sandbox_label"] == SANDBOX_UI_LABEL

    mm = run_python_sandbox("print(99)", expected_output="42")
    assert mm["verified"] is False and mm["status"] == "mismatch"

    blk_os = run_python_sandbox("import os\nprint(os.listdir('.'))")
    assert blk_os["status"] == "blocked" and blk_os["verified"] is False

    blk_net = run_python_sandbox("import socket\nprint(socket.gethostname())")
    assert blk_net["status"] == "blocked"

    blk_open = run_python_sandbox("f = open('secret.txt', 'w')")
    assert blk_open["status"] == "blocked" and blk_open["verified"] is False

    tmo = run_python_sandbox("while True:\n    pass", timeout_s=1.0)
    assert tmo["status"] == "timeout" and tmo["verified"] is False


def test_complexity_formula_provenance_and_polish() -> None:
    md_bad_bigo = """## Search
Claims O(log n) worst-case.
```python
for i in range(n):
    for j in range(n):
        pass
```"""
    assert len(check_complexity_sanity(md_bad_bigo)) == 1

    md_math = """## Loss
$$y = \\theta x + \\beta$$
where $\\theta$ is the weight parameter."""
    f_issues = check_formula_symbols(md_math)
    assert len(f_issues) == 1 and "\\beta" in f_issues[0]["undefined_symbols"]

    raw_broken = "# Title\n\n### Skipped\n\n| A | B |\n| --- | --- |\n| 1 |\n\n::: tip\nKeep going\n```python\nx = 1"
    polished, fixes = polish_markdown(raw_broken)
    assert "## Skipped" in polished
    assert "| 1 |  |" in polished
    assert "```" in polished.split("x = 1", 1)[1]
    assert ":::" in polished.split("Keep going", 1)[1]
    assert len(fixes) >= 3

    prov = check_provenance(
        "Binary search divides a sorted array interval in half at every comparison step.",
        [{"chunk_code": "c001", "text": "Binary search divides sorted array interval in half each step"}],
    )
    assert prov["coverage_pct"] == 100
