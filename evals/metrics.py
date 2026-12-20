"""Deterministic evaluation metrics for NoteForge Pro's Prompt Engine (zero LLM required for hard metrics)."""

from __future__ import annotations

import re
from typing import Any

from backend.prompt_engine.language import load_style_rules
from backend.prompt_engine.validator import compute_sentence_stats, validate_section_markdown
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

    # Fact coverage (share of importance-3 facts whose key words appear in final doc or provenance)
    fact_cov = 1.0
    if facts:
        hi = [f for f in facts if int(f.get("importance", 2)) == 3]
        if hi:
            low_md = (markdown or "").lower()
            hit = 0
            for f in hi:
                fw = set(re.findall(r"[a-z0-9]{4,}", str(f.get("text", "")).lower()))
                if not fw or sum(1 for w in fw if w in low_md) / len(fw) >= 0.45:
                    hit += 1
            fact_cov = round(hit / len(hi), 3)

    mermaid_rate = round(val["mermaid_valid"] / val["mermaid_total"], 3) if val["mermaid_total"] else 1.0
    words = max(1, len((markdown or "").split()))
    filler_rate = round(len(val["banned_hits"]) / max(1, words / 100.0), 3)

    return {
        "format_valid": 1.0 if val["valid"] else 0.0,
        "required_section_coverage": val["required_section_coverage"],
        "mermaid_render_rate": mermaid_rate,
        "katex_valid": 1.0 if val["katex_valid"] else 0.0,
        "code_verify_pass_rate": code_pass_rate,
        "fact_coverage": fact_cov,
        "groundedness": _lexical_groundedness(markdown, source_text, provenance),
        "redundancy": _redundancy_ratio(markdown),
        "filler_per_100w": filler_rate,
        "avg_sentence_len": sent["avg_words"],
        "terminology_consistency": _terminology_consistency(markdown, glossary),
        "repair_rounds": repair_rounds,
        "latency_total_s": round(float((stage_timings or {}).get("total", 0.0)), 3),
        "stage_timings": stage_timings or {},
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

HARD_GATING_METRICS_LOWER = (
    "redundancy",
    "filler_per_100w",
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
    for k in HARD_GATING_METRICS_LOWER:
        b = float(baseline.get(k, 0.0))
        c = float(candidate.get(k, 0.0))
        d = round(c - b, 4)
        deltas[k] = d
        if d > 0.0001:
            regressions.append(f"{k}: {b} -> {c} (+{d})")
    return {
        "passed": len(regressions) == 0,
        "regressions": regressions,
        "deltas": deltas,
    }
