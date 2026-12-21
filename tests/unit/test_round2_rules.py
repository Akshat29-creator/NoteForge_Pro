"""Unit tests for Round 2 rules (C8, C9, Y2, M3, M4) and deterministic auto-repairs."""

from __future__ import annotations

from backend.rules.auto_repair import apply_deterministic_fixes
from backend.rules.engine import run_rules_engine


def test_c8_invented_practice_ids() -> None:
    md = (
        "# Topological Sort\n\n"
        "## Practice\n"
        "- Easy: Course Schedule (LeetCode 207)\n"
        "- Medium: Reorder Routes (LeetCode 1466)\n"
        "- Hard: Alien Dictionary (LeetCode 269)\n"
    )
    rep = run_rules_engine(md, source_text="Topological sort works on DAGs in O(V+E).", auto_fix=False)
    c8 = [f for f in rep.findings if f.rule_id == "C8"]
    assert c8
    assert "207" in c8[0].message and "1466" in c8[0].message and "269" in c8[0].message

    # Clean names-only Practice section passes C8
    md_clean = "# Topological Sort\n\n## Practice\n- Course Schedule\n- Alien Dictionary\n"
    assert not any(f.rule_id == "C8" for f in run_rules_engine(md_clean, source_text="DAGs", auto_fix=False).findings)


def test_c9_leaked_tokens_and_broken_image() -> None:
    md = (
        "# Mutex vs Semaphore\n\n"
        "> **TL;DR:** Manage concurrent access to shared resources (comparison, imp=2).\n\n"
        "!(diagram_l1_l2.png)\n\n"
        "A lock keeps data safe {f1}.\n"
    )
    rep = run_rules_engine(md, auto_fix=False)
    c9 = [f for f in rep.findings if f.rule_id == "C9"]
    assert len(c9) == 2

    fixed, actions = apply_deterministic_fixes(md)
    assert "(comparison, imp=2)" not in fixed
    assert "!(diagram_l1_l2.png)" not in fixed
    assert "{f1}" not in fixed
    assert any("C9" in a for a in actions)


def test_y2_duplicated_adjacent_phrases() -> None:
    md = (
        "# News Feed\n\n"
        "Real systems use a hybrid approach: push for normal users, pull for celebrities, and pull for celebrities.\n"
    )
    rep = run_rules_engine(md, auto_fix=False)
    assert any(f.rule_id == "Y2" for f in rep.findings)

    fixed, actions = apply_deterministic_fixes(md)
    assert fixed.lower().count("pull for celebrities") == 1
    assert any("Y2" in a for a in actions)


def test_m3_library_kwarg_signatures() -> None:
    md_bad_sk = (
        "# Regularization\n\n"
        "```python\n"
        "from sklearn.linear_model import Ridge\n"
        "m = Ridge(alpha=1.0, intercept=False)\n"
        "```\n"
    )
    rep_sk = run_rules_engine(md_bad_sk, auto_fix=False)
    m3_sk = [f for f in rep_sk.findings if f.rule_id == "M3"]
    assert m3_sk and "intercept" in m3_sk[0].message

    # Live inspect.signature check on installed numpy
    md_bad_np = (
        "# Math\n\n"
        "```python\n"
        "import numpy as np\n"
        "x = np.linspace(0, 1, 5, nonexistent_kw=True)\n"
        "```\n"
    )
    rep_np = run_rules_engine(md_bad_np, auto_fix=False)
    m3_np = [f for f in rep_np.findings if f.rule_id == "M3"]
    assert m3_np and "nonexistent_kw" in m3_np[0].message

    # Valid call produces zero M3 findings
    md_ok = (
        "# Math\n\n"
        "```python\n"
        "from sklearn.linear_model import Ridge\n"
        "m = Ridge(alpha=1.0, fit_intercept=False)\n"
        "import numpy as np\n"
        "x = np.linspace(0, 1, num=5)\n"
        "```\n"
    )
    assert not any(f.rule_id == "M3" for f in run_rules_engine(md_ok, auto_fix=False).findings)


def test_m4_worked_example_wrong_result() -> None:
    md_wrong = (
        "# Kahn Example\n\n"
        "```python\n"
        "from collections import defaultdict, deque\n"
        "adj = {5: [2, 0], 4: [0, 1], 2: [3], 3: [1], 0: [], 1: []}\n"
        "indegree = defaultdict(int)\n"
        "for u in adj:\n"
        "    for v in adj[u]:\n"
        "        indegree[v] += 1\n"
        "print(sorted([u for u in indegree if indegree[u] == 0]))\n"
        "# Expected Output: [4, 5]\n"
        "```\n"
    )
    rep = run_rules_engine(md_wrong, run_code_sandbox=True, auto_fix=False)
    m4 = [f for f in rep.findings if f.rule_id == "M4"]
    assert m4 and "[]" in m4[0].message and "[4, 5]" in m4[0].message

    # Fixed Kahn initialization passes M4 cleanly!
    md_right = (
        "# Kahn Example\n\n"
        "```python\n"
        "from collections import deque\n"
        "adj = {5: [2, 0], 4: [0, 1], 2: [3], 3: [1], 0: [], 1: []}\n"
        "indegree = {u: 0 for u in adj}\n"
        "for u in adj:\n"
        "    for v in adj[u]:\n"
        "        indegree[v] += 1\n"
        "print(sorted([u for u in indegree if indegree[u] == 0]))\n"
        "# Expected Output: [4, 5]\n"
        "```\n"
    )
    assert not any(f.rule_id == "M4" for f in run_rules_engine(md_right, run_code_sandbox=True, auto_fix=False).findings)
