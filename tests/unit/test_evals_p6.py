"""Unit tests for Phase 6 evaluation metrics, publish gate, and blind rating sheet script."""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

from evals.metrics import check_publish_gate, evaluate_document_metrics
from evals.run import load_golden_cases, score_case
from scripts.make_rating_sheet import generate_rating_sheet, ingest_ratings


def test_extended_metrics_capture_rules_faithfulness_quiz_and_images() -> None:
    facts = [
        {
            "id": "f1",
            "heading": "Throughput",
            "kind": "definition",
            "importance": 3,
            "salience": 0.9,
            "text": "Throughput: measures requests processed per second across the cluster.",
        },
        {
            "id": "f2",
            "heading": "Latency",
            "kind": "definition",
            "importance": 3,
            "salience": 0.85,
            "text": "Latency: measures elapsed milliseconds for one request to finish.",
        },
    ]
    clean_md = (
        "# Performance\n\n"
        "> **TL;DR:** Performance compares throughput and latency using consistent capacity targets "
        "measured across the cluster so engineers understand requests processed per second and "
        "elapsed milliseconds for each request without conflicting metrics or unsupported assumptions.\n\n"
        "## Throughput\n"
        "Throughput measures requests processed per second across the cluster {f1}.\n\n"
        "## Latency\n"
        "Latency measures elapsed milliseconds for one request to finish {f2}.\n"
    )
    ledger = [
        {"slot_id": "s1", "seed": 1, "decision": "selected"},
        {"slot_id": "s1", "seed": 2, "decision": "rejected"},
        {"slot_id": "s1", "seed": 3, "decision": "rejected"},
    ]
    m = evaluate_document_metrics(
        markdown=clean_md,
        source_text="Throughput measures requests processed per second across the cluster. Latency measures elapsed milliseconds for one request to finish.",
        mode_id="hld",
        facts=facts,
        image_ledger=ledger,
        peak_vram_mib=6804.0,
        run_code_sandbox=False,
        check_quiz=True,
    )
    assert m["numeric_consistency"] == 1.0
    assert m["fact_coverage"] == 1.0
    assert m["faithfulness"] >= 0.9
    assert m["compression_ratio"] > 0.0
    assert m["rule_violations_per_page"] >= 0.0
    assert m["image_acceptance_rate"] == 0.333
    assert m["quiz_validity"] == 1.0
    assert m["diagram_render_success"] == m["mermaid_render_rate"]
    assert m["peak_vram_mib"] == 6804.0

    # Conflicting numbers across sections must trip numeric_consistency == 0.0 (C3)
    conflict_md = (
        "# Design\n\n## Goals\nThroughput goal: 10,000 RPS per service instance.\n\n"
        "## Capacity\nBaseline throughput per instance: 100 req/sec.\n"
    )
    mc = evaluate_document_metrics(
        markdown=conflict_md,
        source_text="Throughput baseline.",
        mode_id="hld",
        run_code_sandbox=False,
    )
    assert mc["numeric_consistency"] == 0.0
    assert mc["rule_violations_per_page"] > 0.0


def test_publish_gate_backward_compat_and_optional_regression() -> None:
    base = {
        "format_valid": 1.0,
        "required_section_coverage": 0.9,
        "mermaid_render_rate": 1.0,
        "katex_valid": 1.0,
        "code_verify_pass_rate": 1.0,
        "fact_coverage": 1.0,
        "groundedness": 0.85,
        "terminology_consistency": 1.0,
        "redundancy": 0.02,
        "filler_per_100w": 0.0,
    }
    assert check_publish_gate(base, dict(base))["passed"] is True

    b2 = {**base, "numeric_consistency": 1.0, "rule_violations_per_page": 1.0}
    c2 = {**base, "numeric_consistency": 0.0, "rule_violations_per_page": 2.5}
    res = check_publish_gate(b2, c2)
    assert res["passed"] is False
    assert any("numeric_consistency" in r for r in res["regressions"])
    assert any("rule_violations_per_page" in r for r in res["regressions"])


def test_score_case_emits_extended_keys() -> None:
    cases = load_golden_cases(limit=1)
    case = cases[0]
    md = f"# {case['title']}\n\n## Core\n{case['source_text']}\n"
    scored = score_case(case, md, latency_s=0.1, tokens_per_sec=100.0, run_code_sandbox=False)
    for k in ("faithfulness", "numeric_consistency", "compression_ratio", "rule_violations_per_page", "quiz_validity", "diagram_render_success"):
        assert k in scored["metrics"], k


def test_make_rating_sheet_blind_export_and_ingest(tmp_path: Path) -> None:
    out_dir = tmp_path / "sheet"
    gen = generate_rating_sheet(out_dir=out_dir, count=12, seed=7)
    assert gen["pair_count"] == 12

    csv_p = Path(gen["csv_path"])
    html_p = Path(gen["html_path"])
    key_p = Path(gen["key_path"])
    assert csv_p.is_file() and html_p.is_file() and key_p.is_file()

    # HTML must be fully offline (no http:// or https:// resource URLs)
    html_txt = html_p.read_text(encoding="utf-8")
    assert not re.search(r'(?:src|href)=["\']https?://', html_txt, re.IGNORECASE)
    assert "Blind Rating Sheet" in html_txt

    key = json.loads(key_p.read_text(encoding="utf-8"))["pairs"]
    assert len(key) == 12

    # Simulate reviewer picking "new" on 7 pairs, "old" on 3, "tie" on 2
    rated_rows: list[dict[str, str]] = []
    with csv_p.open("r", encoding="utf-8", newline="") as fp:
        for i, row in enumerate(csv.DictReader(fp)):
            pid = row["pair_id"]
            if i < 7:
                pick = "A" if key[pid]["A"] == "new" else "B"
            elif i < 10:
                pick = "A" if key[pid]["A"] == "old" else "B"
            else:
                pick = "tie"
            row["winner"] = pick
            row["clarity_note"] = "Clear"
            rated_rows.append(row)

    rated_p = tmp_path / "rated.csv"
    with rated_p.open("w", encoding="utf-8", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=list(rated_rows[0].keys()))
        writer.writeheader()
        writer.writerows(rated_rows)

    summary_p = tmp_path / "summary.md"
    ing = ingest_ratings(rated_csv=rated_p, key_json=key_p, out_md=summary_p)
    assert ing["counts"] == {"new": 7, "old": 3, "tie": 2, "unrated": 0}
    assert summary_p.is_file() and "New wins:** 7" in summary_p.read_text(encoding="utf-8")
