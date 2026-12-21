"""Compute paired statistics (mean Δ, SD, 95% CI, improved/tied/worse) for full-40 live A/B evaluation."""

from __future__ import annotations

import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evals.metrics import check_publish_gate  # noqa: E402

LOWER_IS_BETTER = {"redundancy", "filler_per_100w", "rule_violations_per_page", "latency_total_s", "s_per_page", "compression_ratio"}
METRICS = [
    "format_valid",
    "required_section_coverage",
    "mermaid_render_rate",
    "katex_valid",
    "code_verify_pass_rate",
    "fact_coverage",
    "groundedness",
    "faithfulness",
    "numeric_consistency",
    "redundancy",
    "filler_per_100w",
    "rule_violations_per_page",
    "layout_lint_score",
    "page_target_accuracy",
    "within_15pct",
    "compression_ratio",
    "latency_total_s",
    "s_per_page",
]


def _load(d: Path) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for fp in sorted(d.glob("*.json")):
        rec = json.loads(fp.read_text(encoding="utf-8"))
        out[str(rec["case_id"])] = rec
    return out


def compute_paired_report(base_dir: Path, new_dir: Path, out_prefix: Path) -> dict[str, Any]:
    base = _load(base_dir)
    new = _load(new_dir)
    common = sorted(set(base) & set(new))
    if not common:
        raise RuntimeError("No overlapping cases between baseline and new dirs.")

    stats: dict[str, dict[str, Any]] = {}
    base_means: dict[str, float] = {}
    new_means: dict[str, float] = {}

    for k in METRICS:
        pairs: list[tuple[float, float]] = []
        for cid in common:
            bv = base[cid]["metrics"].get(k)
            nv = new[cid]["metrics"].get(k)
            if bv is not None and nv is not None:
                pairs.append((float(bv), float(nv)))
        if not pairs:
            continue
        n = len(pairs)
        b_vals = [p[0] for p in pairs]
        n_vals = [p[1] for p in pairs]
        deltas = [p[1] - p[0] for p in pairs]
        bm = sum(b_vals) / n
        nm = sum(n_vals) / n
        dm = sum(deltas) / n
        var = sum((d - dm) ** 2 for d in deltas) / (n - 1) if n > 1 else 0.0
        sd = math.sqrt(var)
        se = sd / math.sqrt(n) if n > 0 else 0.0
        ci_lo = dm - 1.96 * se
        ci_hi = dm + 1.96 * se
        low_better = k in LOWER_IS_BETTER
        improved = sum(1 for d in deltas if (d < -1e-6 if low_better else d > 1e-6))
        worse = sum(1 for d in deltas if (d > 1e-6 if low_better else d < -1e-6))
        tied = n - improved - worse

        base_means[k] = round(bm, 3)
        new_means[k] = round(nm, 3)
        stats[k] = {
            "n": n,
            "baseline_mean": round(bm, 3),
            "new_mean": round(nm, 3),
            "delta_mean": round(dm, 3),
            "delta_sd": round(sd, 3),
            "ci95_low": round(ci_lo, 3),
            "ci95_high": round(ci_hi, 3),
            "significant_95": (ci_lo > 0 or ci_hi < 0),
            "improved": improved,
            "tied": tied,
            "worse": worse,
            "lower_is_better": low_better,
        }

    gate = check_publish_gate(base_means, new_means)

    # Needs-library & undefined-name diagnostics on new run
    needs_lib_cases = [cid for cid in common if int(new[cid]["metrics"].get("code_needs_library_count", 0)) > 0]
    undef_cases = [cid for cid in common if int(new[cid]["metrics"].get("code_undefined_name_count", 0)) > 0]

    # Page-target accuracy by mode
    by_mode: dict[str, dict[str, Any]] = {}
    grp_b: dict[str, list[dict[str, Any]]] = defaultdict(list)
    grp_n: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for cid in common:
        grp_b[str(base[cid]["mode_id"])].append(base[cid])
        grp_n[str(new[cid]["mode_id"])].append(new[cid])
    for mode in sorted(grp_n):
        rb_ok = sum(1 for x in grp_b[mode] if x["page_info"]["within_15pct"])
        rn_ok = sum(1 for x in grp_n[mode] if x["page_info"]["within_15pct"])
        over_n = sum(1 for x in grp_n[mode] if x["actual_pages"] > x["target_pages"] * 1.15)
        under_n = sum(1 for x in grp_n[mode] if x["actual_pages"] < x["target_pages"] * 0.85)
        avg_dp = round(sum(x["actual_pages"] - x["target_pages"] for x in grp_n[mode]) / len(grp_n[mode]), 2)
        by_mode[mode] = {
            "n": len(grp_n[mode]),
            "baseline_within_15pct": round(rb_ok / len(grp_b[mode]), 3),
            "new_within_15pct": round(rn_ok / len(grp_n[mode]), 3),
            "new_over": over_n,
            "new_under": under_n,
            "new_avg_delta_pages": avg_dp,
        }

    # Build Markdown table
    lines = [
        f"# Full-40 Paired Live Comparison (`N = {len(common)}` Identical Cases)",
        "",
        "| Metric | Baseline | Balanced (v2) | Δ Mean | SD (Δ) | 95% CI (Δ) | Imp / Tie / Worse |",
        "| --- | ---: | ---: | ---: | ---: | ---: | :---: |",
    ]
    for k, s in stats.items():
        sig = " *" if s["significant_95"] else ""
        lines.append(
            f"| `{k}` | {s['baseline_mean']:.3f} | {s['new_mean']:.3f} | {s['delta_mean']:+.3f}{sig} "
            f"| {s['delta_sd']:.3f} | [{s['ci95_low']:+.3f}, {s['ci95_high']:+.3f}] "
            f"| {s['improved']} / {s['tied']} / {s['worse']} |"
        )
    lines.extend([
        "",
        "> `*` indicates the 95% paired confidence interval excludes 0.",
        "",
        f"**Publish Gate (`staged_balanced v2` vs `single_shot_baseline`):** {'PASS' if gate['passed'] else 'FAIL'}"
        + ("" if gate["passed"] else f" — {', '.join(gate['regressions'])}"),
        "",
        f"**Code Diagnostics (`new`):** `needs_library` cases = {len(needs_lib_cases)} ({', '.join(needs_lib_cases) or 'none'}); "
        f"`undefined_names` cases = {len(undef_cases)} ({', '.join(undef_cases) or 'none'}).",
        "",
        "## Page-Target Accuracy by Mode (Rendered PDF Pages, ±15% Goal ≥ 80%)",
        "| Mode | N | Baseline ±15% | Balanced v2 ±15% | Over / Under (Δp) |",
        "| --- | ---: | ---: | ---: | ---: |",
    ])
    for mode, mb in by_mode.items():
        lines.append(
            f"| `{mode}` | {mb['n']} | {mb['baseline_within_15pct']*100:.1f}% | **{mb['new_within_15pct']*100:.1f}%** "
            f"| {mb['new_over']} / {mb['new_under']} ({mb['new_avg_delta_pages']:+.2f}) |"
        )

    payload = {
        "n_cases": len(common),
        "metrics": stats,
        "gate": gate,
        "by_mode": by_mode,
        "needs_library_cases": needs_lib_cases,
        "undefined_name_cases": undef_cases,
    }
    out_prefix.parent.mkdir(parents=True, exist_ok=True)
    out_prefix.with_suffix(".json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    out_prefix.with_suffix(".md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return payload


if __name__ == "__main__":
    b_d = Path(sys.argv[1])
    n_d = Path(sys.argv[2])
    out_p = Path(sys.argv[3])
    res = compute_paired_report(b_d, n_d, out_p)
    print(out_p.with_suffix(".md").read_text(encoding="utf-8"))
