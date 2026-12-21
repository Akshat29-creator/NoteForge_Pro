"""Deterministic evaluation metrics for NoteForge Pro's Prompt Engine (zero LLM required for hard metrics)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from backend.prompt_engine.language import load_style_rules
from backend.prompt_engine.validator import compute_sentence_stats, validate_section_markdown
from backend.rules.engine import run_rules_engine
from backend.study.study_pack import generate_study_pack
from backend.summarizer.faithfulness import check_faithfulness_and_coverage
from backend.verify.sandbox import verify_python_snippets_in_markdown


def _redundancy_ratio(md_text: str) -> float:
    """Share of bullet lines that are near-duplicates (Jaccard >= 0.72) of an earlier bullet."""
    bullets = [re.sub(r"^[-*]\s+", "", ln.strip()).lower() for ln in md_text.splitlines() if re.match(r"^\s*[-*]\s+", ln)]
    if len(bullets) < 2:
        return 0.0
    sets = [set(re.findall(r"[a-z0-9]{3,}", b)) for b in bullets]
    dupes = 0
    for i in range(1, len(sets)):
        if not sets[i]:
            continue
        for j in range(i):
            union = sets[i] | sets[j]
            if union and (len(sets[i] & sets[j]) / len(union)) >= 0.72:
                dupes += 1
                break
    return round(dupes / len(bullets), 3)


def _lexical_groundedness(md_text: str, source_text: str, provenance: list[dict[str, Any]] | None = None) -> float:
    """Approximate share of claim tokens/sentences grounded in source text (and tagged when provenance present)."""
    src_words = set(re.findall(r"[a-zA-Z0-9]{3,}", (source_text or "").lower()))
    if not src_words:
        return 0.0
    prose = re.sub(r"```[\s\S]*?```", "", md_text or "")
    lines = [ln.strip() for ln in prose.splitlines() if len(ln.strip().split()) >= 6 and not ln.strip().startswith(("#", "|", ":::", "$$"))]
    if not lines:
        return 1.0
    grounded = 0
    for ln in lines:
        lw = set(re.findall(r"[a-zA-Z0-9]{3,}", ln.lower()))
        if not lw:
            grounded += 1
            continue
        overlap = len(lw & src_words) / len(lw)
        if overlap >= 0.35:
            grounded += 1
    return round(grounded / len(lines), 3)


def _terminology_consistency(md_text: str, glossary: list[dict[str, Any]] | None) -> float:
    if not glossary:
        return 1.0
    no_code = re.sub(r"```[\s\S]*?```", "", md_text or "")
    total_terms = 0
    clean_terms = 0
    for g in glossary:
        pref = str(g.get("preferred") or "").strip()
        aliases = [str(a).strip() for a in (g.get("aliases") or []) if str(a).strip()]
        if not pref or not aliases:
            continue
        total_terms += 1
        alias_hit = any(re.search(rf"\b{re.escape(a)}\b", no_code, flags=re.IGNORECASE) for a in aliases)
        if not alias_hit:
            clean_terms += 1
    return round(clean_terms / total_terms, 3) if total_terms else 1.0


def evaluate_document_metrics(
    *,
    markdown: str,
    source_text: str,
    mode_id: str,
    facts: list[dict[str, Any]] | None = None,
    provenance: list[dict[str, Any]] | None = None,
    glossary: list[dict[str, Any]] | None = None,
    repair_rounds: int = 0,
    stage_timings: dict[str, float] | None = None,
    run_code_sandbox: bool = True,
    actual_pages: int | None = None,
    pdf_path: Path | None = None,
    html_content: str = "",
    image_ledger: list[dict[str, Any]] | None = None,
    max_images_budget: int | None = None,
    peak_vram_mib: float | None = None,
    run_rules: bool = True,
    check_quiz: bool = False,
) -> dict[str, Any]:
    rules = load_style_rules()
    val = validate_section_markdown(
        markdown,
        mode_id=mode_id,
        check_required_sections=True,
        style_rules=rules,
    )
    sent = compute_sentence_stats(markdown)

    # Code verification pass rate
    code_pass_rate = 1.0
    if run_code_sandbox and "```python" in (markdown or "").lower():
        code_reports = verify_python_snippets_in_markdown(markdown)
        if code_reports:
            passed = sum(1 for r in code_reports if r.get("verified") is True or r.get("status") in {"verified", "ran_ok", "ok"})
            code_pass_rate = round(passed / len(code_reports), 3)

    # Fact coverage, faithfulness, compression ratio
    src_prose = re.sub(r"```[\s\S]*?```", "", source_text or "")
    out_prose = re.sub(r"```[\s\S]*?```", "", markdown or "")
    compression_ratio = round(len(out_prose.split()) / max(1, len(src_prose.split())), 3)

    fact_cov = 1.0
    groundedness = _lexical_groundedness(markdown, source_text, provenance)
    faithfulness = groundedness
    if facts:
        fc = check_faithfulness_and_coverage(markdown, facts, source_text)
        fact_cov = fc["coverage"]
        faithfulness = fc["faithfulness"]
        compression_ratio = fc["compression_ratio"]

    # Rules engine metrics (numeric consistency C3, violations/page, optional layout lint score L1..L10)
    est_pages = actual_pages if actual_pages is not None else max(1, round(len((markdown or "").split()) / 260) or 1)
    numeric_consistency = 1.0
    rule_violations_per_page = 0.0
    layout_lint_score: float | None = None
    if run_rules:
        valid_ids = {str(f["id"]) for f in facts if f.get("id")} if facts else None
        text_rep = run_rules_engine(
            markdown,
            stage="validate",
            source_text=source_text,
            facts=facts,
            valid_fact_ids=valid_ids,
            glossary=glossary,
            mode_id=mode_id,
            run_code_sandbox=False,
            auto_fix=False,
        )
        has_c3 = any(f.rule_id == "C3" and f.severity == "error" for f in text_rep.findings)
        numeric_consistency = 0.0 if has_c3 else 1.0
        rule_violations_per_page = round((text_rep.error_count + text_rep.warn_count) / max(1, est_pages), 3)

        if pdf_path is not None or html_content:
            ren_rep = run_rules_engine(
                markdown,
                stage="render",
                pdf_path=pdf_path,
                html_content=html_content,
                image_ledger=image_ledger,
                max_images_budget=max_images_budget,
                auto_fix=False,
            )
            l_errs = sum(1 for f in ren_rep.findings if f.category == "layout" and f.severity == "error")
            l_warns = sum(1 for f in ren_rep.findings if f.category == "layout" and f.severity == "warn")
            layout_lint_score = round(max(0.0, 1.0 - 0.15 * l_errs - 0.05 * l_warns), 3)

    # Image acceptance rate (when a figures ledger is supplied)
    image_acceptance_rate: float | None = None
    if image_ledger:
        accepted = sum(
            1
            for item in image_ledger
            if str(item.get("decision") or "").lower() in {"selected", "accepted", "kept", "passed"}
        )
        image_acceptance_rate = round(accepted / len(image_ledger), 3)

    # Quiz validity (when requested and canonical facts exist)
    quiz_validity: float | None = None
    if check_quiz and facts:
        valid_ids_q = {str(f["id"]) for f in facts if f.get("id")}
        pack = generate_study_pack(title=mode_id, facts=facts, verify_code_in_sandbox=False)
        q_items = pack.get("quiz") or []
        if q_items:
            q_ok = sum(
                1
                for q in q_items
                if q.get("fact_id") in valid_ids_q and str(q.get("prompt") or "").strip() and str(q.get("answer") or "").strip()
            )
            quiz_validity = round(q_ok / len(q_items), 3)
        else:
            quiz_validity = 1.0

    mermaid_rate = round(val["mermaid_valid"] / val["mermaid_total"], 3) if val["mermaid_total"] else 1.0
    words = max(1, len((markdown or "").split()))
    filler_rate = round(len(val["banned_hits"]) / max(1, words / 100.0), 3)

    return {
        "format_valid": 1.0 if val["valid"] else 0.0,
        "required_section_coverage": val["required_section_coverage"],
        "mermaid_render_rate": mermaid_rate,
        "diagram_render_success": mermaid_rate,
        "katex_valid": 1.0 if val["katex_valid"] else 0.0,
        "code_verify_pass_rate": code_pass_rate,
        "fact_coverage": fact_cov,
        "groundedness": groundedness,
        "faithfulness": faithfulness,
        "numeric_consistency": numeric_consistency,
        "redundancy": _redundancy_ratio(markdown),
        "compression_ratio": compression_ratio,
        "rule_violations_per_page": rule_violations_per_page,
        "layout_lint_score": layout_lint_score,
        "image_acceptance_rate": image_acceptance_rate,
        "quiz_validity": quiz_validity,
        "filler_per_100w": filler_rate,
        "avg_sentence_len": sent["avg_words"],
        "terminology_consistency": _terminology_consistency(markdown, glossary),
        "repair_rounds": repair_rounds,
        "latency_total_s": round(float((stage_timings or {}).get("total", 0.0)), 3),
        "stage_timings": stage_timings or {},
        "peak_vram_mib": peak_vram_mib,
        "validation_errors": val["errors"],
        "validation_warnings": [w["kind"] for w in val["warnings"]],
    }


HARD_GATING_METRICS_HIGHER = (
    "format_valid",
    "required_section_coverage",
    "mermaid_render_rate",
    "katex_valid",
    "code_verify_pass_rate",
    "fact_coverage",
    "groundedness",
    "terminology_consistency",
)

OPTIONAL_GATING_METRICS_HIGHER = (
    "faithfulness",
    "numeric_consistency",
    "layout_lint_score",
    "quiz_validity",
)

HARD_GATING_METRICS_LOWER = (
    "redundancy",
    "filler_per_100w",
)

OPTIONAL_GATING_METRICS_LOWER = (
    "rule_violations_per_page",
)


def check_publish_gate(baseline: dict[str, Any], candidate: dict[str, Any]) -> dict[str, Any]:
    """A prompt/sampling change can ONLY publish if it does not lower any hard metric on the golden set."""
    regressions: list[str] = []
    deltas: dict[str, float] = {}
    for k in HARD_GATING_METRICS_HIGHER:
        b = float(baseline.get(k, 0.0))
        c = float(candidate.get(k, 0.0))
        d = round(c - b, 4)
        deltas[k] = d
        if d < -0.0001:
            regressions.append(f"{k}: {b} -> {c} ({d})")
    for k in OPTIONAL_GATING_METRICS_HIGHER:
        if baseline.get(k) is not None and candidate.get(k) is not None:
            b = float(baseline[k])
            c = float(candidate[k])
            d = round(c - b, 4)
            deltas[k] = d
            if d < -0.0001:
                regressions.append(f"{k}: {b} -> {c} ({d})")
    for k in HARD_GATING_METRICS_LOWER:
        b = float(baseline.get(k, 0.0))
        c = float(candidate.get(k, 0.0))
        d = round(c - b, 4)
        deltas[k] = d
        if d > 0.0001:
            regressions.append(f"{k}: {b} -> {c} (+{d})")
    for k in OPTIONAL_GATING_METRICS_LOWER:
        if baseline.get(k) is not None and candidate.get(k) is not None:
            b = float(baseline[k])
            c = float(candidate[k])
            d = round(c - b, 4)
            deltas[k] = d
            if d > 0.0001:
                regressions.append(f"{k}: {b} -> {c} (+{d})")
    return {
        "passed": len(regressions) == 0,
        "regressions": regressions,
        "deltas": deltas,
    }
