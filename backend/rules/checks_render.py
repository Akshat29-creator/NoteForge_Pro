"""Post-render layout (L1..L10) and image/diagram (I1..I8) rule checks."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from backend.pdf.lint import extract_toc_page_numbers, lint_pdf
from backend.rules.schema import RuleDef, RuleFinding


def _mk(catalog: dict[str, RuleDef], rid: str, detail: str, *, location: str = "pdf", excerpt: str = "", suggested_fix: str = "") -> RuleFinding:
    rule = catalog[rid]
    return RuleFinding(
        rule_id=rid,
        category=rule.category,
        severity=rule.severity,
        scope=rule.scope,
        location=location,
        message=rule.message_template.format(detail=detail),
        excerpt=excerpt[:160],
        auto_fix=rule.auto_fix,
        suggested_fix=suggested_fix,
    )


def _count_mermaid_nodes(code: str) -> tuple[int, int]:
    """Return (approx_node_count, max_label_len) for a Mermaid diagram."""
    node_ids: set[str] = set()
    max_lbl = 0
    for m in re.finditer(r'([A-Za-z][A-Za-z0-9_]*)\s*[\[\(\{"]+([^\]\)\}"]+)[\]\)\}"]+', code):
        node_ids.add(m.group(1))
        max_lbl = max(max_lbl, len(m.group(2).strip()))
    for m in re.finditer(r"^\s*([A-Za-z][A-Za-z0-9_]*)\s*(?:-->|-.->|==>)", code, flags=re.MULTILINE):
        node_ids.add(m.group(1))
    return len(node_ids), max_lbl


def run_render_rules(
    *,
    catalog: dict[str, RuleDef],
    markdown: str = "",
    pdf_path: Path | None = None,
    html_content: str = "",
    is_dark_page: bool = False,
    has_cover: bool = True,
    target_pages: tuple[int, int] | None = None,
    contrast_passed: bool = True,
    image_ledger: list[dict[str, Any]] | None = None,
    max_images_budget: int | None = None,
    forbidden_section_titles: set[str] | None = None,
) -> tuple[list[RuleFinding], dict[str, Any]]:
    """Run L1..L10 (via backend.pdf.lint.lint_pdf) and I1..I8 checks."""
    findings: list[RuleFinding] = []
    meta: dict[str, Any] = {}

    # --- L1..L10 via lint_pdf when PDF file exists ---
    if pdf_path and pdf_path.is_file():
        lint = lint_pdf(
            pdf_path,
            html_content=html_content,
            is_dark_page=is_dark_page,
            has_cover=has_cover,
            target_min=target_pages[0] if target_pages else None,
            target_max=target_pages[1] if target_pages else None,
            contrast_passed=contrast_passed,
            enforce_target_warning=bool(target_pages),
        )
        meta["pdf_lint"] = lint
        code_to_rule = {
            "blank_page": "L1",
            "orphan_heading": "L2",
            "overflow": "L4",
            "outside_content_box": "L4",
            "fonts": "L7",
            "bookmarks": "L8",
            "min_font_size": "L10",
            "oversize_image": "I4",
            "image_only_page": "I4",
            "missing_caption_or_alt": "I7",
            "image_far_from_section": "I8",
        }
        for w in lint.get("warnings") or []:
            rid = code_to_rule.get(w.get("code", ""))
            if rid and rid in catalog:
                findings.append(_mk(catalog, rid, w.get("message", "")))

        if not contrast_passed:
            findings.append(_mk(catalog, "L9", "WCAG AA contrast check failed for active theme"))

        # L6: TOC page numbers check when HTML has TOC links
        toc_titles = [
            re.sub(r"<[^>]+>", "", m.group(1)).strip()
            for m in re.finditer(r'class="[^"]*toc-title[^"]*"[^>]*>([\s\S]*?)</span>', html_content)
        ]
        if toc_titles:
            pages_map = extract_toc_page_numbers(pdf_path, toc_titles)
            missing_toc = [t for t in toc_titles if t not in pages_map]
            if missing_toc:
                findings.append(_mk(catalog, "L6", f"could not verify TOC page number(s) for: {', '.join(missing_toc[:4])}"))

        # L3: check split-avoidance on callouts/code/tables in HTML
        if html_content:
            unprotected = re.findall(r'<table\b(?![^>]*data-allow-split)', html_content)
            if unprotected and "break-inside: avoid" not in html_content and "page-break-inside: avoid" not in html_content:
                findings.append(_mk(catalog, "L3", "tables lack break-inside: avoid / repeat header styling"))

        # L5: verify figure + figcaption kept together
        for fm in re.finditer(r'<figure\b[^>]*class="[^"]*nf-fig[^"]*"[^>]*>([\s\S]*?)</figure>', html_content):
            if "break-inside" not in html_content and "page-break-inside" not in html_content:
                findings.append(_mk(catalog, "L5", "figure lacks break-inside: avoid keeping image and caption on same page"))
                break

        # Raw leaked callout markers in rendered PDF text
        if html_content:
            plain_html = re.sub(r"<pre[\s\S]*?</pre>|<code[\s\S]*?</code>|<[^>]+>", " ", html_content)
            if re.search(r":::\s*(?:definition|remember|example|warning|tip|exam-alert|mnemonic|ai-added)\b", plain_html, flags=re.IGNORECASE):
                findings.append(_mk(catalog, "T1", "raw ::: callout marker leaked into rendered HTML", suggested_fix="Normalize callout blank lines before Markdown parse."))

    # --- I3: Mermaid node count (max 12) & label length cap ---
    for idx, mb in enumerate(re.findall(r"```mermaid\s*\n([\s\S]*?)```", markdown or "", flags=re.IGNORECASE), start=1):
        nodes, max_lbl = _count_mermaid_nodes(mb)
        if nodes > 12:
            findings.append(_mk(catalog, "I3", f"Mermaid diagram #{idx} has {nodes} nodes (max 12)", location=f"mermaid #{idx}"))
        if max_lbl > 48:
            findings.append(_mk(catalog, "I3", f"Mermaid diagram #{idx} label length {max_lbl} > 48 chars", location=f"mermaid #{idx}"))

    # --- I1, I2, I5, I6, I7, I8 from image_ledger / HTML figures ---
    ledger = image_ledger or []
    forbidden = {s.lower() for s in (forbidden_section_titles or {"requirements", "scope", "assumptions", "data model", "api design", "capacity", "trade-offs", "interview", "practice", "glossary", "quick revision"})}
    accepted = [e for e in ledger if e.get("decision") in {"selected", "accepted", "locked"}]
    if max_images_budget is not None and len(accepted) > max_images_budget:
        findings.append(_mk(catalog, "I2", f"{len(accepted)} images accepted vs budget {max_images_budget}"))
    for e in accepted:
        sec_t = str(e.get("section_title") or "").strip()
        if sec_t and any(fk in sec_t.lower() for fk in forbidden):
            findings.append(_mk(catalog, "I1", f"image placed in forbidden section '{sec_t}'", location=sec_t))
        checks = e.get("checks") or {}
        failed_qc = [k for k, v in checks.items() if v is False]
        if failed_qc:
            findings.append(_mk(catalog, "I5", f"image QC failed ({', '.join(failed_qc)})", location=sec_t or str(e.get("slot_id", ""))))
        dpi = e.get("placement_dpi")
        if dpi is not None and float(dpi) < 150.0:
            findings.append(_mk(catalog, "I6", f"placement resolution {float(dpi):.0f} DPI < 150 DPI", location=sec_t or str(e.get("slot_id", ""))))
        alt = str(e.get("alt_text") or "").strip()
        cap = str(e.get("caption") or "").strip()
        if not alt:
            findings.append(_mk(catalog, "I7", "missing alt text", location=sec_t or str(e.get("slot_id", ""))))
        if cap and sec_t and cap.lower() == sec_t.lower():
            findings.append(_mk(catalog, "I7", f"caption repeats section title verbatim ('{sec_t}')", location=sec_t))

    # Also check inline <figure class="nf-fig"> caption != data-section
    for fm in re.finditer(r'<figure\b[^>]*data-section="([^"]+)"[^>]*>([\s\S]*?)</figure>', html_content or ""):
        sec_t = fm.group(1).strip()
        cap_m = re.search(r"<figcaption[^>]*>([\s\S]*?)</figcaption>", fm.group(2))
        cap_txt = re.sub(r"<[^>]+>", "", cap_m.group(1)).strip() if cap_m else ""
        if cap_txt and cap_txt.lower() == sec_t.lower():
            findings.append(_mk(catalog, "I7", f"caption repeats section title verbatim ('{sec_t}')", location=sec_t))

    return findings, meta
