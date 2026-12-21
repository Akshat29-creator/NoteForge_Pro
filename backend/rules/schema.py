"""Rule schema, YAML catalog loader, and severity override resolver."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field

from backend.config import ROOT_DIR

Severity = Literal["error", "warn", "info"]
Scope = Literal["document", "section", "paragraph", "table", "code", "image", "page"]
CheckType = Literal["deterministic", "embedding", "llm"]
AutoFix = Literal["none", "deterministic", "targeted-llm-repair", "drop-element"]

RULES_DIR = ROOT_DIR / "config" / "rules"
SUMMARY_CFG_PATH = ROOT_DIR / "config" / "summary.yaml"


class RuleDef(BaseModel):
    id: str
    category: str
    severity: Severity
    scope: Scope
    check_type: CheckType
    auto_fix: AutoFix = "none"
    message_template: str
    tests: list[str] = Field(default_factory=list)


class RuleFinding(BaseModel):
    rule_id: str
    category: str
    severity: Severity
    scope: Scope
    location: str = "document"
    message: str
    excerpt: str = ""
    auto_fix: AutoFix = "none"
    fix_applied: str = ""
    suggested_fix: str = ""
    status: Literal["open", "fixed", "accepted", "ignored"] = "open"


class QualityReport(BaseModel):
    stage: Literal["validate", "render"] = "validate"
    markdown: str = ""
    findings: list[RuleFinding] = Field(default_factory=list)
    applied_fixes: list[str] = Field(default_factory=list)
    repair_rounds: int = 0
    error_count: int = 0
    warn_count: int = 0
    info_count: int = 0
    export_blocked: bool = False
    summary_by_category: dict[str, int] = Field(default_factory=dict)
    rule_count: int = 0
    metadata: dict[str, Any] = Field(default_factory=dict)


def load_rules_catalog(rules_dir: Path | None = None) -> dict[str, RuleDef]:
    target = rules_dir or RULES_DIR
    catalog: dict[str, RuleDef] = {}
    if not target.is_dir():
        return catalog
    for fp in sorted(target.glob("*.yaml")):
        raw = yaml.safe_load(fp.read_text(encoding="utf-8")) or {}
        for entry in raw.get("rules") or []:
            r = RuleDef.model_validate(entry)
            catalog[r.id] = r
    return catalog


def load_summary_config(path: Path | None = None) -> dict[str, Any]:
    fp = path or SUMMARY_CFG_PATH
    if not fp.is_file():
        return {"modes": {"default": {"compression_ratio_min": 0.15, "compression_ratio_max": 3.0, "tldr_words_min": 40, "tldr_words_max": 70}}}
    return yaml.safe_load(fp.read_text(encoding="utf-8")) or {}


def resolve_effective_catalog(
    catalog: dict[str, RuleDef],
    *,
    admin_defaults: dict[str, str] | None = None,
    user_overrides: dict[str, str] | None = None,
) -> dict[str, RuleDef]:
    """Apply admin global severity defaults first, then user overrides ONLY for warn/info rules."""
    effective: dict[str, RuleDef] = {}
    adm = admin_defaults or {}
    usr = user_overrides or {}
    valid_sev = {"error", "warn", "info"}
    for rid, rule in catalog.items():
        sev: str = rule.severity
        if rid in adm and adm[rid] in valid_sev:
            sev = adm[rid]
        # Users cannot override error-severity rules (only warn/info)
        if rid in usr and sev != "error" and usr[rid] in {"warn", "info"}:
            sev = usr[rid]
        effective[rid] = rule.model_copy(update={"severity": sev})
    return effective


def validate_user_override_payload(
    catalog: dict[str, RuleDef],
    overrides: dict[str, str],
    *,
    admin_defaults: dict[str, str] | None = None,
) -> tuple[dict[str, str], list[str]]:
    """Reject attempts to override unknown or error-severity rules or set invalid severities."""
    adm = admin_defaults or {}
    accepted: dict[str, str] = {}
    rejected: list[str] = []
    for rid, target_sev in overrides.items():
        rule = catalog.get(rid)
        if not rule:
            rejected.append(f"Unknown rule '{rid}'")
            continue
        base_sev = adm.get(rid, rule.severity)
        if base_sev == "error":
            rejected.append(f"Rule '{rid}' is severity 'error' and cannot be overridden by user.")
            continue
        if target_sev not in {"warn", "info"}:
            rejected.append(f"Rule '{rid}' override must be 'warn' or 'info', got '{target_sev}'.")
            continue
        accepted[rid] = target_sev
    return accepted, rejected
