"""Unified Rules Engine runner used at VALIDATE and post-RENDER stages."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from backend.rules.auto_repair import RepairFn, apply_deterministic_fixes, repair_failing_paragraphs
from backend.rules.checks_render import run_render_rules
from backend.rules.checks_text import run_text_rules
from backend.rules.schema import (
    QualityReport,
    RuleDef,
    RuleFinding,
    load_rules_catalog,
    resolve_effective_catalog,
)


def _summarize(findings: list[RuleFinding]) -> tuple[int, int, int, dict[str, int]]:
    err = sum(1 for f in findings if f.severity == "error" and f.status != "ignored")
    wrn = sum(1 for f in findings if f.severity == "warn" and f.status != "ignored")
    inf = sum(1 for f in findings if f.severity == "info" and f.status != "ignored")
    by_cat: dict[str, int] = {}
    for f in findings:
        by_cat[f.category] = by_cat.get(f.category, 0) + 1
    return err, wrn, inf, by_cat


def run_rules_engine(
    markdown: str,
    *,
    stage: Literal["validate", "render"] = "validate",
    source_text: str = "",
    facts: list[dict[str, Any]] | None = None,
    valid_fact_ids: set[str] | None = None,
    glossary: list[dict[str, Any]] | None = None,
    mode_id: str | None = None,
    summary_mode: str = "standard",
    target_pages: tuple[int, int] | None = None,
    actual_pages: int | None = None,
    planned_sections: list[str] | None = None,
    general_knowledge_pct: float = 0.0,
    run_code_sandbox: bool = False,
    auto_fix: bool = True,
    pdf_path: Path | None = None,
    html_content: str = "",
    is_dark_page: bool = False,
    has_cover: bool = True,
    contrast_passed: bool = True,
    image_ledger: list[dict[str, Any]] | None = None,
    max_images_budget: int | None = None,
    admin_defaults: dict[str, str] | None = None,
    user_overrides: dict[str, str] | None = None,
    finding_statuses: dict[str, str] | None = None,
    catalog: dict[str, RuleDef] | None = None,
) -> QualityReport:
    """Evaluate all applicable rules deterministically and return a structured QualityReport."""
    base_cat = catalog if catalog is not None else load_rules_catalog()
    eff_cat = resolve_effective_catalog(base_cat, admin_defaults=admin_defaults, user_overrides=user_overrides)

    doc_md = markdown or ""
    applied_fixes: list[str] = []
    if auto_fix and stage == "validate":
        doc_md, applied_fixes = apply_deterministic_fixes(doc_md, general_knowledge_pct=general_knowledge_pct)

    findings = run_text_rules(
        doc_md,
        eff_cat,
        source_text=source_text,
        facts=facts,
        valid_fact_ids=valid_fact_ids,
        glossary=glossary,
        mode_id=mode_id,
        summary_mode=summary_mode,
        target_pages=target_pages,
        actual_pages=actual_pages,
        planned_sections=planned_sections,
        general_knowledge_pct=general_knowledge_pct,
        run_code_sandbox=run_code_sandbox,
    )

    meta: dict[str, Any] = {}
    if stage == "render" or pdf_path is not None or image_ledger is not None:
        r_findings, meta = run_render_rules(
            catalog=eff_cat,
            markdown=doc_md,
            pdf_path=pdf_path,
            html_content=html_content,
            is_dark_page=is_dark_page,
            has_cover=has_cover,
            target_pages=target_pages,
            contrast_passed=contrast_passed,
            image_ledger=image_ledger,
            max_images_budget=max_images_budget,
        )
        findings.extend(r_findings)

    # Apply persisted Accept/Ignore decisions
    if finding_statuses:
        for f in findings:
            key = f"{f.rule_id}:{f.location}"
            st = finding_statuses.get(key) or finding_statuses.get(f.rule_id)
            if st in {"accepted", "ignored"} and f.severity != "error":
                f.status = st  # type: ignore[assignment]

    err, wrn, inf, by_cat = _summarize(findings)
    return QualityReport(
        stage=stage,
        markdown=doc_md,
        findings=findings,
        applied_fixes=applied_fixes,
        repair_rounds=0,
        error_count=err,
        warn_count=wrn,
        info_count=inf,
        export_blocked=err > 0,
        summary_by_category=by_cat,
        rule_count=len(eff_cat),
        metadata=meta,
    )


async def run_rules_with_targeted_repair(
    markdown: str,
    repair_fn: RepairFn,
    *,
    max_rounds: int = 2,
    **kwargs: Any,
) -> QualityReport:
    """Run deterministic rules + fixes first, then targeted paragraph-only LLM repair (max 2 rounds)."""
    report = run_rules_engine(markdown, auto_fix=True, **kwargs)
    targets = [
        (f.excerpt, [f"{f.rule_id}: {f.message}"])
        for f in report.findings
        if f.auto_fix == "targeted-llm-repair" and f.excerpt and f.excerpt in report.markdown
    ]
    if not targets:
        return report
    repaired_md, rounds_used, llm_fixes = await repair_failing_paragraphs(
        report.markdown,
        targets,
        repair_fn,
        max_rounds=max_rounds,
    )
    final_rep = run_rules_engine(repaired_md, auto_fix=False, **kwargs)
    final_rep.applied_fixes = [*report.applied_fixes, *llm_fixes]
    final_rep.repair_rounds = rounds_used
    return final_rep
