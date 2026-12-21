"""Phase A Evaluation Runner: runs evals/golden/*.yaml, checks deterministic properties,
optional pypdf page-target accuracy, optional Mermaid & code sandbox, optional retrieval hit@k,
optional LLM judge, persists to SQLite, and outputs a cross-run Markdown report.

Usage:
  python evals/run.py --mode mock --report evals/results/eval_report.md
  python evals/run.py --mode live --model qwen3.5:9b --limit 3
"""

from __future__ import annotations

import argparse
import asyncio
import io
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable

import httpx
import yaml
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.prompt_engine.validator import validate_section_markdown  # noqa: E402
from backend.rules.engine import run_rules_engine  # noqa: E402
from backend.study.study_pack import generate_study_pack  # noqa: E402
from backend.summarizer.facts import cluster_and_dedupe_facts, extract_facts_from_segments  # noqa: E402
from backend.summarizer.faithfulness import check_faithfulness_and_coverage  # noqa: E402
from backend.summarizer.segmenter import segment_source_structured  # noqa: E402
from backend.verify.sandbox import verify_python_snippets_in_markdown  # noqa: E402
from evals.store import DEFAULT_EVAL_DB, render_comparison_markdown, save_eval_run  # noqa: E402

GOLDEN_DIR = Path(__file__).resolve().parent / "golden"
RESULTS_DIR = Path(__file__).resolve().parent / "results"


def load_golden_cases(golden_dir: Path = GOLDEN_DIR, limit: int | None = None) -> list[dict[str, Any]]:
    files = sorted(golden_dir.glob("*.yaml"))
    cases = [yaml.safe_load(fp.read_text(encoding="utf-8")) for fp in files]
    cases = [c for c in cases if isinstance(c, dict) and c.get("id")]
    return cases[:limit] if limit else cases


def estimate_pdf_pages_from_bytes(pdf_bytes: bytes) -> int:
    reader = PdfReader(io.BytesIO(pdf_bytes))
    return len(reader.pages)


def deterministic_groundedness(markdown: str, source_text: str) -> float:
    src_tokens = set(re.findall(r"[a-zA-Z0-9]{3,}", (source_text or "").lower()))
    if not src_tokens:
        return 0.0
    prose = re.sub(r"```[\s\S]*?```", "", markdown or "")
    lines = [
        ln.strip()
        for ln in prose.splitlines()
        if len(ln.strip().split()) >= 5 and not ln.strip().startswith(("#", "|", ":::", "$$"))
    ]
    if not lines:
        return 1.0
    grounded = 0
    for ln in lines:
        toks = set(re.findall(r"[a-zA-Z0-9]{3,}", ln.lower()))
        if not toks or (len(toks & src_tokens) / len(toks)) >= 0.30:
            grounded += 1
    return round(grounded / len(lines), 3)


def mock_generate_for_case(case: dict[str, Any]) -> tuple[str, float, float]:
    """Deterministic zero-GPU generator used by unit tests and CI."""
    t0 = time.perf_counter()
    parts = [f"# {case['title']}", "", f"> **TL;DR:** Summary of {case['title']} grounded directly in source notes.", ""]
    for sec in case.get("expected_sections") or ["Intuition"]:
        parts.append(f"## {sec}")
        if sec.lower() == "code" and "```python" in case["source_text"]:
            m = re.search(r"```python[\s\S]*?```", case["source_text"])
            if m:
                parts.append(m.group(0))
        else:
            # Ground cleanly in source sentences + expected terms
            snippet = " ".join(case["source_text"].replace("```", "").split()[:60])
            terms = ", ".join(case.get("expected_terms") or [])
            parts.append(f"{snippet} Key concepts: {terms}." if terms else snippet)
        parts.append("")
    if case.get("expect_mermaid"):
        parts.extend(["```mermaid", "flowchart LR", "  Start --> Step --> End", "```", ""])
    if case.get("expect_katex"):
        m_eq = re.search(r"\$\$[\s\S]*?\$\$", case["source_text"])
        parts.append(m_eq.group(0) if m_eq else "$$x = y$$")
        parts.append("")
    md = "\n".join(parts)
    lat = max(0.001, time.perf_counter() - t0)
    tok_est = max(1, len(md) // 4)
    return md, round(lat, 4), round(tok_est / max(lat, 0.01), 1)


async def live_ollama_generate(case: dict[str, Any], model: str, base_url: str) -> tuple[str, float, float]:
    sys_p = (
        f"Produce clean Markdown study notes in mode {case.get('mode_id', 'general')} strictly using "
        "the supplied source notes. Include headings: "
        + ", ".join(case.get("expected_sections") or ["Summary"])
        + ". Never invent numbers or links. Keep code blocks runnable."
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
                    {"role": "user", "content": f"<source_notes>\n{case['source_text']}\n</source_notes>"},
                ],
            },
        )
        r.raise_for_status()
        data = r.json()
    lat = max(0.001, time.perf_counter() - t0)
    md = (data.get("message") or {}).get("content") or ""
    eval_cnt = int(data.get("eval_count") or max(1, len(md) // 4))
    eval_dur_ns = int(data.get("eval_duration") or 0)
    tps = (eval_cnt / (eval_dur_ns / 1e9)) if eval_dur_ns > 0 else (eval_cnt / lat)
    return md, round(lat, 3), round(tps, 1)


def score_case(
    case: dict[str, Any],
    markdown: str,
    *,
    latency_s: float,
    tokens_per_sec: float,
    actual_pages: int | None = None,
    run_code_sandbox: bool = True,
    retrieval_hit_at_3: float | None = None,
) -> dict[str, Any]:
    val = validate_section_markdown(markdown, mode_id=case.get("mode_id"))
    low_md = (markdown or "").lower()

    # Required expected sections from golden case
    exp_secs = case.get("expected_sections") or []
    headings = " ".join(re.findall(r"^#{1,3}\s+(.+)$", markdown or "", flags=re.MULTILINE)).lower()
    sec_cov = round(sum(1 for s in exp_secs if s.lower() in headings) / len(exp_secs), 3) if exp_secs else 1.0

    # Expected terms coverage
    exp_terms = case.get("expected_terms") or []
    term_cov = round(sum(1 for t in exp_terms if t.lower() in low_md) / len(exp_terms), 3) if exp_terms else 1.0

    # Mermaid rate
    mermaid_rate = round(val["mermaid_valid"] / val["mermaid_total"], 3) if val["mermaid_total"] else (0.0 if case.get("expect_mermaid") else 1.0)

    # Code verify pass rate via sandbox
    code_rate = 1.0
    if run_code_sandbox and "```python" in low_md:
        reports = verify_python_snippets_in_markdown(markdown)
        if reports:
            ok = sum(1 for r in reports if r.get("verified") is True)
            code_rate = round(ok / len(reports), 3)

    # Page-target accuracy (uses real pypdf count when provided, else word-budget estimate)
    target = max(1, int(case.get("target_pages", 2)))
    est_pages = actual_pages if actual_pages is not None else max(1, round(len((markdown or "").split()) / 260) or 1)
    page_acc = round(max(0.0, 1.0 - abs(est_pages - target) / target), 3)

    grounded = deterministic_groundedness(markdown, case["source_text"])
    hit3 = retrieval_hit_at_3 if retrieval_hit_at_3 is not None else 1.0

    # Phase 6 extended deterministic metrics (rules/page, C3 numeric consistency, compression, faithfulness, quiz validity)
    segs = segment_source_structured(case["source_text"], source_id=case["id"], source_name=case["title"])
    facts = cluster_and_dedupe_facts(extract_facts_from_segments(segs))
    fc = check_faithfulness_and_coverage(markdown, facts, case["source_text"])
    rule_rep = run_rules_engine(
        markdown,
        stage="validate",
        source_text=case["source_text"],
        facts=facts,
        mode_id=case.get("mode_id"),
        run_code_sandbox=False,
        auto_fix=False,
    )
    numeric_consistency = 0.0 if any(f.rule_id == "C3" and f.severity == "error" for f in rule_rep.findings) else 1.0
    rules_per_page = round((rule_rep.error_count + rule_rep.warn_count) / max(1, est_pages), 3)

    pack = generate_study_pack(title=case["title"], facts=facts, verify_code_in_sandbox=False)
    valid_ids = {str(f["id"]) for f in facts if f.get("id")}
    q_items = pack.get("quiz") or []
    quiz_validity = (
        round(sum(1 for q in q_items if q.get("fact_id") in valid_ids and q.get("prompt") and q.get("answer")) / len(q_items), 3)
        if q_items
        else 1.0
    )

    passed = bool(val["valid"] and sec_cov >= 0.7 and term_cov >= 0.6 and mermaid_rate >= 1.0 and code_rate >= 1.0)
    return {
        "case_id": case["id"],
        "category": case.get("category", "general"),
        "passed": passed,
        "metrics": {
            "format_valid": 1.0 if val["valid"] else 0.0,
            "section_coverage": sec_cov,
            "term_coverage": term_cov,
            "mermaid_render_rate": mermaid_rate,
            "diagram_render_success": mermaid_rate,
            "katex_valid": 1.0 if val["katex_valid"] else 0.0,
            "code_verify_pass_rate": code_rate,
            "page_target_accuracy": page_acc,
            "groundedness": grounded,
            "faithfulness": fc["faithfulness"],
            "fact_coverage": fc["coverage"],
            "numeric_consistency": numeric_consistency,
            "redundancy": fc["redundancy"],
            "compression_ratio": fc["compression_ratio"],
            "rule_violations_per_page": rules_per_page,
            "quiz_validity": quiz_validity,
            "retrieval_hit_at_3": round(hit3, 3),
            "latency_total_s": latency_s,
            "tokens_per_sec": tokens_per_sec,
        },
    }


def compute_retrieval_hit_at_k(case: dict[str, Any], k: int = 3) -> float:
    """Measure hybrid retrieval hit@k using structure-aware atomic chunks (tables/code/math intact)."""
    queries = case.get("retrieval_queries") or []
    if not queries:
        return 1.0
    from backend.retrieval.rrf import lexical_score_chunks, reciprocal_rank_fusion
    from backend.summarizer.segmenter import segment_source_structured

    text = case["source_text"]
    # Keep tables, fenced code blocks, and math atomic; split long prose softly
    segs = segment_source_structured(text, source_id=case.get("id", "src"), source_name=case.get("title", "source"), max_segment_chars=600)
    chunks: list[dict[str, Any]] = []
    cid = 1
    for seg in segs:
        if any(bk in seg["block_kinds"] for bk in ("table", "code", "math")) or len(seg["text"]) <= 360:
            chunks.append({"id": f"c{cid}", "text": f"{seg['heading']}\n{seg['text']}"})
            cid += 1
        else:
            for ln in re.split(r"\n+|(?<=[.!?])\s+", seg["text"]):
                if len(ln.strip()) >= 10:
                    chunks.append({"id": f"c{cid}", "text": f"{seg['heading']}: {ln.strip()}"})
                    cid += 1
    if not chunks:
        return 1.0
    hits = 0
    for q in queries:
        lex_ranked = lexical_score_chunks(q["query"], chunks)
        fused = reciprocal_rank_fusion([lex_ranked], top_k=k)
        must = str(q.get("must_contain") or "").lower()
        if any(must in item["text"].lower() for item in fused):
            hits += 1
    return round(hits / len(queries), 3)


def _aggregate(results: list[dict[str, Any]]) -> dict[str, float]:
    if not results:
        return {}
    keys = list(results[0]["metrics"].keys())
    return {k: round(sum(float(r["metrics"][k]) for r in results) / len(results), 3) for k in keys}


async def run_eval_suite(
    *,
    mode: str = "mock",
    prompt_version: str = "v2.0.0",
    model: str = "qwen3.5:9b",
    speed_preset: str = "balanced",
    ollama_base_url: str = "http://127.0.0.1:11434",
    limit: int | None = None,
    db_path: Path = DEFAULT_EVAL_DB,
    report_path: Path | None = None,
    run_id: str | None = None,
    generator: Callable[[dict[str, Any]], Awaitable[tuple[str, float, float]]] | None = None,
    check_retrieval: bool = True,
) -> dict[str, Any]:
    cases = load_golden_cases(limit=limit)
    case_results: list[dict[str, Any]] = []
    for case in cases:
        if generator is not None:
            md, lat, tps = await generator(case)
        elif mode == "live":
            md, lat, tps = await live_ollama_generate(case, model=model, base_url=ollama_base_url)
        else:
            md, lat, tps = mock_generate_for_case(case)
        hit3 = compute_retrieval_hit_at_k(case, k=3) if check_retrieval else None
        case_results.append(
            score_case(
                case,
                md,
                latency_s=lat,
                tokens_per_sec=tps,
                run_code_sandbox=True,
                retrieval_hit_at_3=hit3,
            )
        )
    summary = _aggregate(case_results)
    rid = run_id or f"{mode}_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"
    save_eval_run(
        run_id=rid,
        prompt_version=prompt_version,
        model=model if mode == "live" else f"{model} ({mode})",
        mode=mode,
        speed_preset=speed_preset,
        summary=summary,
        case_results=case_results,
        db_path=db_path,
    )
    md_report = render_comparison_markdown(db_path=db_path)
    out_p = report_path or (RESULTS_DIR / "eval_report.md")
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(md_report, encoding="utf-8")
    return {"run_id": rid, "case_count": len(case_results), "summary": summary, "report_path": str(out_p), "report_md": md_report}


def main() -> None:
    ap = argparse.ArgumentParser(description="NoteForge Pro Evaluation Runner")
    ap.add_argument("--mode", choices=["mock", "live"], default="mock")
    ap.add_argument("--model", default="qwen3.5:9b")
    ap.add_argument("--prompt-version", default="v2.0.0")
    ap.add_argument("--preset", default="balanced")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--report", default=str(RESULTS_DIR / "eval_report.md"))
    args = ap.parse_args()
    res = asyncio.run(
        run_eval_suite(
            mode=args.mode,
            model=args.model,
            prompt_version=args.prompt_version,
            speed_preset=args.preset,
            limit=args.limit,
            report_path=Path(args.report),
        )
    )
    print(f"RUN_ID: {res['run_id']} ({res['case_count']} cases)")
    print(res["report_md"])


if __name__ == "__main__":
    main()
