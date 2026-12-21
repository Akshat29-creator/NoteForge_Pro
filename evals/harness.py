"""A/B Evaluation Harness: baseline (single-shot) vs staged 7-step pipeline with real measured stats & position-swapped 9B judge."""

from __future__ import annotations

import asyncio
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import yaml

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.prompt_engine.pipeline import run_staged_pipeline  # noqa: E402
from backend.render.prompts_lib import get_prompt_by_id  # noqa: E402
from evals.metrics import check_publish_gate, evaluate_document_metrics  # noqa: E402

GOLDEN_PATH = ROOT / "evals" / "golden_set.yaml"
RESULTS_DIR = ROOT / "evals" / "results"


def _aggregate(rows: list[dict[str, Any]]) -> dict[str, float]:
    if not rows:
        return {}
    keys = [
        "format_valid", "required_section_coverage", "mermaid_render_rate", "katex_valid",
        "code_verify_pass_rate", "fact_coverage", "groundedness", "redundancy",
        "filler_per_100w", "avg_sentence_len", "terminology_consistency",
        "repair_rounds", "latency_total_s",
    ]
    return {k: round(sum(float(r.get(k, 0.0)) for r in rows) / len(rows), 3) for k in keys}


async def _run_single_shot(
    case: dict[str, Any],
    *,
    model: str,
    base_url: str,
    budget_words: int | None = None,
    target_pages: int | None = None,
    layout: str = "flowing",
) -> tuple[str, float]:
    """Single-shot generation; when budget_words is set, injects word budget + layout hygiene rules."""
    p = get_prompt_by_id(case["mode_id"])
    sys_p = p["system_prompt"] if p else "Write clean Markdown study notes grounded strictly in the provided text."
    if budget_words is not None:
        pg = target_pages or max(1, int(case.get("target_pages", 2)))
        lo_w = max(120, int(budget_words * 0.78))
        hi_w = max(lo_w + 40, int(budget_words * 1.12))
        sys_p += (
            f"\n\nSTRICT LENGTH BUDGET: Target {pg} A4 page(s) in '{layout}' layout "
            f"(~{lo_w}-{hi_w} total words, concise and dense — zero filler). "
            "Start with '# Title' and '> **TL;DR:** ...' (40-70 words). "
            "Use fenced code blocks with language tags; keep Python snippets self-contained with valid kwargs."
        )
    t0 = time.perf_counter()
    async with httpx.AsyncClient(timeout=120.0) as client:
        r = await client.post(
            f"{base_url.rstrip('/')}/api/chat",
            json={
                "model": model,
                "stream": False,
                "think": False,
                "options": {"num_ctx": 8192, "temperature": 0.7, "top_p": 0.8, "top_k": 20, "presence_penalty": 1.2},
                "messages": [
                    {"role": "system", "content": sys_p},
                    {"role": "user", "content": case["source_text"]},
                ],
            },
        )
        r.raise_for_status()
        md = (r.json().get("message") or {}).get("content") or ""
    return md, round(time.perf_counter() - t0, 3)


async def pairwise_judge_swapped(
    *,
    source_text: str,
    doc_a: str,
    doc_b: str,
    model: str,
    base_url: str,
) -> dict[str, Any]:
    """Pairwise comparison with AB & BA position swapping to mitigate small-model bias.
    NOTE: A 9B local model judge is WEAK evidence compared to deterministic metrics."""
    async def _ask(first: str, second: str) -> str:
        prompt = (
            "Compare two study notes drafts (Draft 1 vs Draft 2) against the source text. "
            "Pick whichever is more accurate, better structured, and free of filler. "
            "Reply with ONLY '1', '2', or 'tie'.\n\n"
            f"SOURCE:\n{source_text[:1000]}\n\nDRAFT 1:\n{first[:1200]}\n\nDRAFT 2:\n{second[:1200]}"
        )
        async with httpx.AsyncClient(timeout=60.0) as client:
            r = await client.post(
                f"{base_url.rstrip('/')}/api/chat",
                json={
                    "model": model,
                    "stream": False,
                    "think": False,
                    "options": {"num_ctx": 4096, "temperature": 0.4, "top_p": 0.8},
                    "messages": [{"role": "user", "content": prompt}],
                },
            )
            txt = ((r.json().get("message") or {}).get("content") or "").strip().lower()
        if "1" in txt and "2" not in txt:
            return "1"
        if "2" in txt and "1" not in txt:
            return "2"
        return "tie"

    v1 = await _ask(doc_a, doc_b)
    v2 = await _ask(doc_b, doc_a)
    map_v1 = {"1": "A", "2": "B", "tie": "tie"}[v1]
    map_v2 = {"1": "B", "2": "A", "tie": "tie"}[v2]
    consensus = map_v1 if map_v1 == map_v2 else "position_inconsistent"
    return {
        "ab_order": map_v1,
        "ba_order": map_v2,
        "consensus": consensus,
        "caveat": "9B local LLM judge is weak evidence; prioritize deterministic hard metrics.",
    }


def render_ab_markdown(base_agg: dict[str, float], cand_agg: dict[str, float], gate: dict[str, Any]) -> str:
    lines = [
        "| Metric | Baseline (Single-shot) | Staged Pipeline | Delta |",
        "|---|---:|---:|---:|",
    ]
    for k in base_agg:
        b = base_agg[k]
        c = cand_agg.get(k, 0.0)
        d = round(c - b, 3)
        sign = "+" if d > 0 else ""
        lines.append(f"| `{k}` | {b} | {c} | {sign}{d} |")
    lines.append("")
    lines.append(f"**Publish Gate:** {'PASS' if gate['passed'] else 'FAIL'} " + ("" if gate["passed"] else f"— Regressions: {', '.join(gate['regressions'])}"))
    return "\n".join(lines)


async def run_harness(*, model: str = "qwen3.5:9b", base_url: str = "http://127.0.0.1:11434", speed_preset: str = "fast", case_limit: int = 1) -> dict[str, Any]:
    golden = yaml.safe_load(GOLDEN_PATH.read_text(encoding="utf-8"))
    cases = (golden.get("cases") or [])[:case_limit]
    base_rows: list[dict[str, Any]] = []
    staged_rows: list[dict[str, Any]] = []
    judge_notes: list[dict[str, Any]] = []

    for case in cases:
        b_md, b_lat = await _run_single_shot(case, model=model, base_url=base_url)
        b_m = evaluate_document_metrics(
            markdown=b_md,
            source_text=case["source_text"],
            mode_id=case["mode_id"],
            glossary=case.get("glossary"),
            stage_timings={"total": b_lat},
            run_code_sandbox=True,
        )
        base_rows.append(b_m)

        s_res = await run_staged_pipeline(
            chunks=[{"id": "c1", "text": case["source_text"]}],
            mode_id=case["mode_id"],
            target_pages=int(case.get("target_pages", 2)),
            speed_preset=speed_preset,
            glossary=case.get("glossary"),
            model=model,
            ollama_base_url=base_url,
            use_embeddings=False,
        )
        s_m = evaluate_document_metrics(
            markdown=s_res["markdown"],
            source_text=case["source_text"],
            mode_id=case["mode_id"],
            facts=s_res["facts"],
            provenance=s_res["provenance"],
            glossary=s_res["glossary"],
            repair_rounds=s_res["repair_rounds"],
            stage_timings=s_res["stage_timings"],
            run_code_sandbox=True,
        )
        staged_rows.append(s_m)
        judge_notes.append(await pairwise_judge_swapped(source_text=case["source_text"], doc_a=b_md, doc_b=s_res["markdown"], model=model, base_url=base_url))

    b_agg = _aggregate(base_rows)
    s_agg = _aggregate(staged_rows)
    gate = check_publish_gate(b_agg, s_agg)
    table_md = render_ab_markdown(b_agg, s_agg, gate)

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    report = {
        "timestamp": ts,
        "model": model,
        "speed_preset": speed_preset,
        "cases_run": [c["id"] for c in cases],
        "baseline_avg": b_agg,
        "staged_avg": s_agg,
        "baseline_errors": [r.get("validation_errors", []) for r in base_rows],
        "staged_errors": [r.get("validation_errors", []) for r in staged_rows],
        "gate": gate,
        "pairwise_judge_weak_evidence": judge_notes,
        "ab_markdown": table_md,
    }
    (RESULTS_DIR / f"ab_{ts}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (RESULTS_DIR / f"ab_{ts}.md").write_text(table_md + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--preset", default="balanced")
    ap.add_argument("--cases", type=int, default=1)
    args = ap.parse_args()
    out = asyncio.run(run_harness(speed_preset=args.preset, case_limit=args.cases))
    print(out["ab_markdown"])
    print("BASE_ERRORS:", out["baseline_errors"])
    print("STAGED_ERRORS:", out["staged_errors"])
    print("JUDGE:", out["pairwise_judge_weak_evidence"])
