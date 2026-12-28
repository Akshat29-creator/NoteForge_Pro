"""Generate clean paired Option B live evaluation reports from evals/results/live_p7/.

Produces:
  - summary_full40.md/.json : paired single_shot_baseline vs staged_balanced across ALL 40 identical cases
                              + page-target accuracy breakdown per mode (over / under / within ±15%)
  - summary_subset8.md/.json: paired baseline vs fast vs balanced vs thorough across the EXACT same 8 cases
Never mixes subset means with full-40 means.
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "evals" / "results" / "live_p7"

KEYS = [
    "format_valid", "required_section_coverage", "mermaid_render_rate", "katex_valid",
    "code_verify_pass_rate", "fact_coverage", "groundedness", "faithfulness",
    "numeric_consistency", "redundancy", "compression_ratio", "rule_violations_per_page",
    "layout_lint_score", "filler_per_100w", "terminology_consistency",
    "page_target_accuracy", "within_15pct", "quiz_validity", "latency_total_s", "s_per_page",
]


def _load_cfg(cfg: str, only_ids: set[str] | None = None) -> dict[str, dict[str, Any]]:
    d = OUT / cfg
    out: dict[str, dict[str, Any]] = {}
    if not d.is_dir():
        return out
    for fp in sorted(d.glob("*.json")):
        rec = json.loads(fp.read_text(encoding="utf-8"))
        cid = str(rec.get("case_id") or fp.stem)
        if only_ids is None or cid in only_ids:
            out[cid] = rec
    return out


def _mean_metrics(recs: list[dict[str, Any]]) -> dict[str, float]:
    res: dict[str, float] = {}
    for k in KEYS:
        vals = [float(r["metrics"][k]) for r in recs if r["metrics"].get(k) is not None]
        if vals:
            res[k] = round(sum(vals) / len(vals), 3)
    return res


def _page_breakdown(recs: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    by_mode: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in recs:
        by_mode[str(r.get("mode_id") or "unknown")].append(r)
    out: dict[str, dict[str, Any]] = {}
    for mode, items in sorted(by_mode.items()):
        over = sum(1 for x in items if x["actual_pages"] > x["target_pages"] * 1.15)
        under = sum(1 for x in items if x["actual_pages"] < x["target_pages"] * 0.85)
        ok = len(items) - over - under
        avg_delta = round(sum(x["actual_pages"] - x["target_pages"] for x in items) / len(items), 2)
        out[mode] = {
            "n": len(items),
            "within_15pct": ok,
            "within_15pct_rate": round(ok / len(items), 3),
            "over": over,
            "under": under,
            "avg_page_delta": avg_delta,
        }
    return out


def _table_row(label: str, n: int, m: dict[str, float]) -> str:
    return (
        f"| `{label}` | {n} "
        f"| {m.get('format_valid', 0):.2f} | {m.get('required_section_coverage', 0):.2f} "
        f"| {m.get('mermaid_render_rate', 0):.2f} | {m.get('code_verify_pass_rate', 0):.2f} "
        f"| {m.get('groundedness', 0):.2f} | {m.get('faithfulness', 0):.2f} "
        f"| {m.get('numeric_consistency', 0):.2f} | {m.get('redundancy', 0):.3f} "
        f"| {m.get('filler_per_100w', 0):.3f} | {m.get('rule_violations_per_page', 0):.2f} "
        f"| {m.get('layout_lint_score', 0):.2f} | {m.get('page_target_accuracy', 0):.2f} "
        f"| {m.get('within_15pct', 0)*100:.1f}% | {m.get('latency_total_s', 0):.1f}s "
        f"| {m.get('s_per_page', 0):.1f}s |"
    )


def build_reports() -> dict[str, Any]:
    meta = json.loads((OUT / "run_metadata.json").read_text(encoding="utf-8"))
    subset_ids = list(meta["subset_8_case_ids"])
    subset_set = set(subset_ids)

    from evals.metrics import check_publish_gate

    hdr = [
        "| Config | N | Format | Req Sec | Mermaid | Code | Grounded | Faith | C3 OK | Redund | Filler/100w | Rules/p | Lint | Page Acc | Within ±15% | s/case | s/page |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]

    # 1. FULL-40 PAIRED (single_shot_baseline vs staged_balanced on intersection)
    b40 = _load_cfg("single_shot_baseline")
    s40 = _load_cfg("staged_balanced")
    common_40 = sorted(set(b40) & set(s40))
    b40_recs = [b40[cid] for cid in common_40]
    s40_recs = [s40[cid] for cid in common_40]
    b40_m = _mean_metrics(b40_recs)
    s40_m = _mean_metrics(s40_recs)
    gate_40: dict[str, Any] = check_publish_gate(b40_m, s40_m) if common_40 else {"passed": False, "regressions": ["no common cases"]}
    pb_b = _page_breakdown(b40_recs)
    pb_s = _page_breakdown(s40_recs)

    md40 = [
        f"# Live Evaluation — Full Paired Set (`N = {len(common_40)}` Identical Cases)",
        "",
        f"Model: `{meta['model']}` (`digest: {meta['model_digest'][:16]}...`), `num_ctx={meta['num_ctx']}`",
        "",
        *hdr,
        _table_row("single_shot_baseline", len(common_40), b40_m),
        _table_row("staged_balanced", len(common_40), s40_m),
        "",
        f"**Publish Gate (`staged_balanced` vs `single_shot_baseline`):** {'PASS' if gate_40['passed'] else 'FAIL'}"
        + ("" if gate_40["passed"] else f" — {', '.join(gate_40['regressions'])}"),
        "",
        "## Page-Target Accuracy by Mode (Actual Rendered PDF Pages, ±15% Goal >= 80%)",
        "| Mode | N | Baseline ±15% | Baseline Over/Under (Δp) | Balanced ±15% | Balanced Over/Under (Δp) |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for mode in sorted(set(pb_b) | set(pb_s)):
        rb = pb_b.get(mode, {"n": 0, "within_15pct_rate": 0, "over": 0, "under": 0, "avg_page_delta": 0})
        rs = pb_s.get(mode, {"n": 0, "within_15pct_rate": 0, "over": 0, "under": 0, "avg_page_delta": 0})
        md40.append(
            f"| `{mode}` | {rb['n']} | {rb['within_15pct_rate']*100:.1f}% | {rb['over']}/{rb['under']} ({rb['avg_page_delta']:+.2f}) "
            f"| {rs['within_15pct_rate']*100:.1f}% | {rs['over']}/{rs['under']} ({rs['avg_page_delta']:+.2f}) |"
        )
    (OUT / "summary_full40.md").write_text("\n".join(md40) + "\n", encoding="utf-8")
    (OUT / "summary_full40.json").write_text(
        json.dumps({"common_cases": common_40, "baseline": b40_m, "staged_balanced": s40_m, "gate": gate_40, "page_breakdown_baseline": pb_b, "page_breakdown_balanced": pb_s}, indent=2),
        encoding="utf-8",
    )

    # 2. SUBSET-8 PAIRED (ALL 4 configs on EXACT SAME 8 cases)
    sub_cfgs = ["single_shot_baseline", "staged_fast", "staged_balanced", "staged_thorough"]
    loaded_sub = {c: _load_cfg(c, subset_set) for c in sub_cfgs}
    common_8 = sorted(set.intersection(*(set(v) for v in loaded_sub.values()))) if all(loaded_sub.values()) else []
    sub_means: dict[str, dict[str, float]] = {}
    md8 = [
        f"# Live Evaluation — Stratified 8-Case Subset (`N = {len(common_8)}` Identical Cases)",
        "",
        "Cases: " + ", ".join(f"`{c}`" for c in subset_ids),
        "",
        "> Do NOT compare these subset means directly with the full-40 means above.",
        "",
        *hdr,
    ]
    for c in sub_cfgs:
        recs = [loaded_sub[c][cid] for cid in common_8] if common_8 else list(loaded_sub[c].values())
        m = _mean_metrics(recs)
        sub_means[c] = m
        md8.append(_table_row(c, len(recs), m))
    if common_8 and "single_shot_baseline" in sub_means:
        md8.extend(["", "## Publish Gates on 8-Case Subset (vs `single_shot_baseline`)"])
        for c in sub_cfgs[1:]:
            g = check_publish_gate(sub_means["single_shot_baseline"], sub_means[c])
            md8.append(f"- **`{c}`:** {'PASS' if g['passed'] else 'FAIL'}" + ("" if g["passed"] else f" — {', '.join(g['regressions'])}"))
    (OUT / "summary_subset8.md").write_text("\n".join(md8) + "\n", encoding="utf-8")
    (OUT / "summary_subset8.json").write_text(json.dumps({"common_cases": common_8, "means": sub_means}, indent=2), encoding="utf-8")
    return {"full40_n": len(common_40), "subset8_n": len(common_8)}


if __name__ == "__main__":
    print(json.dumps(build_reports(), indent=2))
