"""Phase 7 Live Evaluation Runner: 40 golden cases x 4 configs on host Ollama qwen3.5:9b.

Prints wall-clock time estimates first, saves per-case Markdown + PDF + JSON so every output
can be opened directly, tracks peak VRAM (if nvidia-smi is present) and seconds/page,
and runs the deterministic layout-cost tighten/expand loop when actual PDF pages miss target > 15%.
Resumable: skips any (config, case_id) whose JSON already exists unless --force is passed.

Usage:
  python evals/run_live_p7.py --estimate-only
  python evals/run_live_p7.py --configs single_shot_baseline staged_fast staged_balanced staged_thorough
"""

from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.advisor.estimator import evaluate_page_target_miss  # noqa: E402
from backend.images.pipeline_orchestrator import DROP_ORDER, drop_one_optional_layer  # noqa: E402
from backend.pdf.exporter import render_html_to_pdf  # noqa: E402
from backend.prompt_engine.pipeline import run_staged_pipeline  # noqa: E402
from backend.render.pdf_html import build_pdf_html  # noqa: E402
from evals.harness import _run_single_shot  # noqa: E402
from evals.metrics import check_publish_gate, evaluate_document_metrics  # noqa: E402
from evals.run import load_golden_cases  # noqa: E402

OUT_ROOT = ROOT / "evals" / "results" / "live_p7"
DEFAULT_CONFIGS = ["single_shot_baseline", "staged_fast", "staged_balanced", "staged_thorough"]

# Calibrated from real RTX 5060 measurements (ab_20261220_115421, ab_20261220_115657, p7_dsa_diag)
EST_SECONDS_PER_CASE: dict[str, float] = {
    "single_shot_baseline": 26.0,
    "staged_fast": 52.0,
    "staged_balanced": 60.0,
    "staged_thorough": 95.0,
}


def _read_vram_mib() -> float | None:
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            stderr=subprocess.DEVNULL,
            timeout=3,
        ).decode().strip()
        return float(out.splitlines()[0].strip()) if out else None
    except Exception:
        return None


def _render_and_adjust_pdf(
    markdown: str,
    *,
    title: str,
    target_pages: int,
    pdf_path: Path,
    layout: str = "flowing",
    include_cover: bool = False,
    allow_adjust: bool = True,
) -> tuple[str, int, str, dict[str, Any]]:
    """Render Markdown to A4 PDF (--disable-gpu) and tighten/expand deterministically to hit target ±15%."""
    cur_md = markdown
    cur_layout = layout
    cur_density = 0
    actions_taken: list[str] = []

    def _do_render(md_txt: str, lay: str, dens: int) -> tuple[int, str]:
        built = build_pdf_html(
            markdown_text=md_txt,
            title=title,
            theme_id="codex",
            layout=lay,
            include_cover=include_cover,
            include_toc=False,
            density_level=dens,
        )
        info = render_html_to_pdf(
            built["html"],
            pdf_path,
            title=title,
            include_cover=include_cover,
            quality="screen",
        )
        return int(info["page_count"]), built["html"]

    pages, html_out = _do_render(cur_md, cur_layout, cur_density)
    miss = evaluate_page_target_miss(target_pages, target_pages, pages, tolerance_pct=15)

    if allow_adjust and not miss["within_tolerance"]:
        if miss["action"] == "tighten":
            # Step 1: tighten vertical spacing while keeping L10 >=8pt (preserves ALL sourced content!)
            for dens in (1, 2):
                cur_density = dens
                actions_taken.append(f"density:->{dens}")
                pages, html_out = _do_render(cur_md, cur_layout, cur_density)
                miss = evaluate_page_target_miss(target_pages, target_pages, pages, tolerance_pct=15)
                if miss["within_tolerance"] or miss["action"] != "tighten":
                    break
            # Step 2: drop optional fluff layers or shift to multi-column layout if still over target
            if not miss["within_tolerance"] and miss["action"] == "tighten":
                for layer in DROP_ORDER:
                    if layer == "tighten_spacing":
                        if cur_layout == "flowing":
                            cur_layout = "cheatsheet_2col"
                            actions_taken.append("layout:flowing->cheatsheet_2col")
                            pages, html_out = _do_render(cur_md, cur_layout, cur_density)
                            miss = evaluate_page_target_miss(target_pages, target_pages, pages, tolerance_pct=15)
                        if not miss["within_tolerance"] and miss["action"] == "tighten" and cur_layout == "cheatsheet_2col":
                            cur_layout = "cheatsheet_3col"
                            actions_taken.append("layout:cheatsheet_2col->cheatsheet_3col")
                            pages, html_out = _do_render(cur_md, cur_layout, cur_density)
                    else:
                        nxt, changed = drop_one_optional_layer(cur_md, layer)
                        if changed:
                            cur_md = nxt
                            actions_taken.append(f"drop:{layer}")
                            pages, html_out = _do_render(cur_md, cur_layout, cur_density)
                    miss = evaluate_page_target_miss(target_pages, target_pages, pages, tolerance_pct=15)
                    if miss["within_tolerance"] or miss["action"] != "tighten":
                        break
        elif miss["action"] == "expand":
            if cur_layout != "flowing":
                cur_layout = "flowing"
                actions_taken.append("layout:compact->flowing")
                pages, html_out = _do_render(cur_md, cur_layout, cur_density)
                miss = evaluate_page_target_miss(target_pages, target_pages, pages, tolerance_pct=15)
            # Step 2: spacious editorial breathing room (density -1, zero filler words!)
            if not miss["within_tolerance"] and miss["action"] == "expand":
                cur_density = -1
                actions_taken.append("density:->-1(spacious)")
                pages, html_out = _do_render(cur_md, cur_layout, cur_density)
                miss = evaluate_page_target_miss(target_pages, target_pages, pages, tolerance_pct=15)

    return cur_md, pages, html_out, {
        "target_pages": target_pages,
        "actual_pages": pages,
        "layout_used": cur_layout,
        "density_used": cur_density,
        "within_15pct": bool(miss["within_tolerance"]),
        "delta_pages": pages - target_pages,
        "label": miss["summary"],
        "adjust_actions": actions_taken,
    }


def _print_estimates(configs: list[str], n_cases: int) -> None:
    print("=== LIVE EVAL TIME ESTIMATES (qwen3.5:9b on RTX 5060 8 GB) ===")
    total_s = 0.0
    for cfg in configs:
        per_c = EST_SECONDS_PER_CASE.get(cfg, 60.0)
        est_s = per_c * n_cases
        total_s += est_s
        print(f"  - {cfg:22s}: {n_cases:2d} cases x ~{per_c:4.0f}s ≈ {est_s / 60:5.1f} min")
    print(f"  TOTAL ESTIMATED       : {total_s / 60:5.1f} min ({total_s / 3600:.2f} hr)")
    print("===============================================================", flush=True)


async def run_one_case(
    cfg: str,
    case: dict[str, Any],
    *,
    model: str,
    base_url: str,
    out_dir: Path,
    force: bool = False,
) -> dict[str, Any]:
    cid = str(case["id"])
    cfg_dir = out_dir / cfg
    cfg_dir.mkdir(parents=True, exist_ok=True)
    json_p = cfg_dir / f"{cid}.json"
    md_p = cfg_dir / f"{cid}.md"
    pdf_p = cfg_dir / f"{cid}.pdf"

    if json_p.is_file() and not force:
        return json.loads(json_p.read_text(encoding="utf-8"))

    target_pages = max(1, int(case.get("target_pages", 2)))
    layout_default = "cheatsheet_2col" if target_pages == 1 else "flowing"
    vram_before = _read_vram_mib()
    t0 = time.perf_counter()

    facts = None
    prov = None
    glossary = case.get("glossary")
    repair_rounds = 0
    stage_timings: dict[str, float] = {}

    if cfg == "single_shot_baseline":
        md_raw, lat = await _run_single_shot(
            {
                "mode_id": case["mode_id"],
                "source_text": case["source_text"],
            },
            model=model,
            base_url=base_url,
        )
        stage_timings = {"total": lat}
    else:
        preset = cfg.removeprefix("staged_")
        res = await run_staged_pipeline(
            chunks=[{"id": "c1", "text": case["source_text"]}],
            mode_id=case["mode_id"],
            target_pages=target_pages,
            speed_preset=preset,
            glossary=glossary,
            layout=layout_default,
            include_cover=False,
            include_toc=False,
            model=model,
            ollama_base_url=base_url,
            use_embeddings=False,
        )
        md_raw = res["markdown"]
        facts = res["facts"]
        prov = res["provenance"]
        glossary = res["glossary"]
        repair_rounds = int(res["repair_rounds"])
        stage_timings = dict(res["stage_timings"])

    vram_after = _read_vram_mib()
    peak_vram = max(v for v in (vram_before, vram_after) if v is not None) if (vram_before or vram_after) else None

    # Render PDF & run tighten/expand loop ONLY for staged configs (baseline renders as-is)
    md_final, actual_pages, html_out, pg_info = await asyncio.to_thread(
        _render_and_adjust_pdf,
        md_raw,
        title=str(case["title"]),
        target_pages=target_pages,
        pdf_path=pdf_p,
        layout=layout_default,
        include_cover=False,
        allow_adjust=(cfg != "single_shot_baseline"),
    )
    elapsed_total = round(time.perf_counter() - t0, 3)
    md_p.write_text(md_final, encoding="utf-8")

    metrics = evaluate_document_metrics(
        markdown=md_final,
        source_text=case["source_text"],
        mode_id=case["mode_id"],
        facts=facts,
        provenance=prov,
        glossary=glossary,
        repair_rounds=repair_rounds,
        stage_timings=stage_timings,
        actual_pages=actual_pages,
        pdf_path=pdf_p,
        html_content=html_out,
        peak_vram_mib=peak_vram,
        run_code_sandbox=True,
        check_quiz=bool(facts),
    )
    metrics["page_target_accuracy"] = round(max(0.0, 1.0 - abs(actual_pages - target_pages) / target_pages), 3)
    metrics["within_15pct"] = 1.0 if pg_info["within_15pct"] else 0.0
    metrics["s_per_page"] = round(elapsed_total / max(1, actual_pages), 3)
    if "```python" in md_final.lower():
        from backend.verify.sandbox import verify_python_snippets_in_markdown
        py_reps = verify_python_snippets_in_markdown(md_final)
        metrics["code_needs_library_count"] = sum(1 for r in py_reps if r.get("status") == "needs_library")
        metrics["code_undefined_name_count"] = sum(len(r.get("undefined_names") or []) for r in py_reps)
    else:
        metrics["code_needs_library_count"] = 0
        metrics["code_undefined_name_count"] = 0

    rec = {
        "config": cfg,
        "case_id": cid,
        "mode_id": case["mode_id"],
        "category": case.get("category", "general"),
        "target_pages": target_pages,
        "actual_pages": actual_pages,
        "page_info": pg_info,
        "elapsed_total_s": elapsed_total,
        "peak_vram_mib": peak_vram,
        "metrics": metrics,
        "md_path": str(md_p.relative_to(ROOT)),
        "pdf_path": str(pdf_p.relative_to(ROOT)),
    }
    json_p.write_text(json.dumps(rec, indent=2), encoding="utf-8")
    delta_lbl = "OK" if pg_info["within_15pct"] else f"{pg_info['delta_pages']:+d}"
    print(
        f"[{cfg}] {cid}: {actual_pages}/{target_pages}p ({delta_lbl}) "
        f"fmt={metrics['format_valid']:.0f} req={metrics['required_section_coverage']:.2f} "
        f"grd={metrics['groundedness']:.2f} fth={metrics['faithfulness']:.2f} "
        f"fil={metrics['filler_per_100w']:.2f} {elapsed_total:.1f}s",
        flush=True,
    )
    return rec


def summarize_results(all_recs: dict[str, list[dict[str, Any]]], out_dir: Path) -> dict[str, Any]:
    keys = [
        "format_valid", "required_section_coverage", "mermaid_render_rate", "katex_valid",
        "code_verify_pass_rate", "fact_coverage", "groundedness", "faithfulness",
        "numeric_consistency", "redundancy", "compression_ratio", "rule_violations_per_page",
        "layout_lint_score", "filler_per_100w", "terminology_consistency",
        "page_target_accuracy", "within_15pct", "quiz_validity", "latency_total_s", "s_per_page",
    ]
    summary: dict[str, dict[str, float]] = {}
    md_lines = [
        "# Phase 7 Live Evaluation Results (`qwen3.5:9b`, Real Rendered PDFs)",
        "",
        "| Config | Cases | Format | Req Sec | Mermaid | Code | Grounded | Faith | C3 OK | Redund | Filler/100w | Rules/p | Lint | Page Acc | Within ±15% | s/case | s/page |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for cfg, recs in all_recs.items():
        if not recs:
            continue
        agg: dict[str, float] = {}
        for k in keys:
            vals = [float(r["metrics"][k]) for r in recs if r["metrics"].get(k) is not None]
            if vals:
                agg[k] = round(sum(vals) / len(vals), 3)
        summary[cfg] = agg
        md_lines.append(
            f"| `{cfg}` | {len(recs)} "
            f"| {agg.get('format_valid', 0):.2f} | {agg.get('required_section_coverage', 0):.2f} "
            f"| {agg.get('mermaid_render_rate', 0):.2f} | {agg.get('code_verify_pass_rate', 0):.2f} "
            f"| {agg.get('groundedness', 0):.2f} | {agg.get('faithfulness', 0):.2f} "
            f"| {agg.get('numeric_consistency', 0):.2f} | {agg.get('redundancy', 0):.3f} "
            f"| {agg.get('filler_per_100w', 0):.3f} | {agg.get('rule_violations_per_page', 0):.2f} "
            f"| {agg.get('layout_lint_score', 0):.2f} | {agg.get('page_target_accuracy', 0):.2f} "
            f"| {agg.get('within_15pct', 0)*100:.1f}% | {agg.get('latency_total_s', 0):.1f}s "
            f"| {agg.get('s_per_page', 0):.1f}s |"
        )

    gates: dict[str, Any] = {}
    if "single_shot_baseline" in summary:
        for cfg in summary:
            if cfg != "single_shot_baseline":
                gates[cfg] = check_publish_gate(summary["single_shot_baseline"], summary[cfg])
        md_lines.extend(["", "## Publish Gates vs `single_shot_baseline`"])
        for cfg, g in gates.items():
            md_lines.append(f"- **`{cfg}`:** {'PASS' if g['passed'] else 'FAIL'} " + ("" if g["passed"] else f"— {', '.join(g['regressions'])}"))

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "summary.json").write_text(json.dumps({"summary": summary, "gates": gates}, indent=2), encoding="utf-8")
    (out_dir / "summary.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return {"summary": summary, "gates": gates}


async def main_async(args: argparse.Namespace) -> None:
    cases = load_golden_cases(limit=args.limit)
    if args.cases:
        want = set(args.cases)
        cases = [c for c in cases if str(c["id"]) in want]
    _print_estimates(args.configs, len(cases))
    if args.estimate_only:
        return
    all_recs: dict[str, list[dict[str, Any]]] = {}
    for cfg in args.configs:
        all_recs[cfg] = []
        for case in cases:
            try:
                rec = await run_one_case(
                    cfg,
                    case,
                    model=args.model,
                    base_url=args.ollama_url,
                    out_dir=Path(args.out_dir).resolve(),
                    force=args.force,
                )
                all_recs[cfg].append(rec)
            except Exception as exc:
                print(f"[{cfg}] {case['id']} ERROR: {exc}", flush=True)
        summarize_results(all_recs, Path(args.out_dir).resolve())
    print("ALL CONFIGS FINISHED ->", args.out_dir, flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--configs", nargs="+", default=DEFAULT_CONFIGS)
    ap.add_argument("--cases", nargs="*", default=None, help="Optional list of exact golden case IDs to run")
    ap.add_argument("--model", default="qwen3.5:9b")
    ap.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--out-dir", default=str(OUT_ROOT))
    ap.add_argument("--estimate-only", action="store_true")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    asyncio.run(main_async(args))


if __name__ == "__main__":
    main()
