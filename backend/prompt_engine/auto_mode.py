"""Pure deterministic auto note-mode resolver (zero database dependency)."""

from __future__ import annotations

from typing import Any

from backend.extract.detect import detect_domain, detect_mode_intent

DOMAIN_TO_PROMPT_ID: dict[str, str] = {
    "dsa": "cs_dsa",
    "aiml": "cs_aiml",
    "hld": "cs_hld",
    "lld": "cs_lld",
    "core_cs": "cs_core",
    "sql": "cs_sql",
    "web_backend": "cs_web_backend",
    "devops_cloud": "cs_devops_cloud",
    "cybersecurity": "cs_cybersecurity",
    "math_ml": "cs_math_ml",
    "prog_lang": "cs_prog_lang",
}


def resolve_auto_prompt_id(
    text: str,
    sources: list[dict[str, Any]] | None = None,
    requested_id: str | None = None,
) -> tuple[str, str]:
    """Resolve 'auto' note mode silently behind the scenes via deterministic domain detection."""
    blob_parts = [text or ""]
    fname = ""
    for s in sources or []:
        if s.get("include_mode") == "ignore":
            continue
        if not fname and s.get("filename"):
            fname = str(s["filename"])
        if s.get("extracted_text"):
            blob_parts.append(str(s["extracted_text"])[:3000])
    _, cs_domain = detect_domain("\n".join(blob_parts), filename=fname)
    if requested_id and requested_id.lower() not in {"auto", "none", ""}:
        return requested_id, cs_domain
    intent_mode = detect_mode_intent(text)
    if intent_mode == "cs_concept_explainer":
        return "cs_concept_explainer", cs_domain if cs_domain != "general" else "concept"
    if intent_mode == "cs_hld":
        return "cs_hld", "hld"
    if cs_domain in DOMAIN_TO_PROMPT_ID:
        return DOMAIN_TO_PROMPT_ID[cs_domain], cs_domain
    return "detailed_study_notes", cs_domain
