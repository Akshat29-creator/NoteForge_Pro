"""P1d & P1e: Incremental note merge (preserving locked/manual blocks) & non-destructive fact-check."""

from __future__ import annotations

import re
from typing import Any

from backend.kb.cs_facts import check_kb_contradictions
from backend.rules.engine import run_rules_engine


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]{4,}", (text or "").lower()))


def merge_new_material(
    existing_md: str,
    new_facts: list[dict[str, Any]],
    *,
    locked_blocks: list[str] | None = None,
) -> dict[str, Any]:
    """Merge new facts into matching H2 sections while strictly preserving existing text & locked blocks."""
    locks = [blk for blk in (locked_blocks or []) if blk and blk in existing_md]
    lines = (existing_md or "").splitlines()

    # Parse into ordered (heading, body_lines) sections
    sections: list[tuple[str, list[str]]] = []
    cur_h = "_preamble"
    buf: list[str] = []
    for ln in lines:
        hm = re.match(r"^##\s+(.+?)\s*$", ln)
        if hm:
            sections.append((cur_h, buf))
            cur_h = hm.group(1).strip()
            buf = []
        else:
            buf.append(ln)
    sections.append((cur_h, buf))

    sec_diffs: dict[str, list[str]] = {}
    existing_low = existing_md.lower()

    for f in new_facts:
        ftxt = str(f.get("text") or "").strip()
        fid = str(f.get("id") or "new")
        if not ftxt or ftxt.lower() in existing_low:
            continue
        f_heading = str(f.get("heading") or "").lower()
        ftoks = _tokens(ftxt)

        # Pick best matching H2 section (skip preamble if real sections exist)
        best_idx = -1
        best_score = 0.0
        for idx, (h, blines) in enumerate(sections):
            if h == "_preamble":
                continue
            sc = 0.0
            if f_heading and (f_heading in h.lower() or h.lower() in f_heading):
                sc += 3.0
            btoks = _tokens(" ".join(blines) + " " + h)
            if ftoks and btoks:
                sc += len(ftoks & btoks) / len(ftoks)
            if sc > best_score:
                best_score = sc
                best_idx = idx

        bullet = f"- {ftxt} {{{fid}}}"
        if best_idx >= 0 and best_score >= 0.35:
            h_name, blines = sections[best_idx]
            # Never mutate locked block contents; append cleanly at end of section
            blines.append(bullet)
            sec_diffs.setdefault(h_name, []).append(f"+ {bullet}")
        else:
            target_h = str(f.get("heading") or "New Material")
            existing_match = next((i for i, (h, _) in enumerate(sections) if h.lower() == target_h.lower()), -1)
            if existing_match >= 0:
                sections[existing_match][1].append(bullet)
            else:
                sections.append((target_h, [bullet]))
            sec_diffs.setdefault(target_h, []).append(f"+ {bullet}")

    # Rebuild Markdown preserving preamble + every locked block untouched
    out_parts: list[str] = []
    for h, blines in sections:
        if h == "_preamble":
            if blines:
                out_parts.append("\n".join(blines))
        else:
            out_parts.append(f"## {h}\n" + "\n".join(blines))
    merged_md = "\n\n".join(part.rstrip() for part in out_parts if part.strip()) + "\n"

    # Guarantee every locked block survived verbatim
    for blk in locks:
        assert blk in merged_md, "Locked block preservation invariant violated."

    return {
        "markdown": merged_md,
        "sections_changed": list(sec_diffs.keys()),
        "diff": sec_diffs,
        "added_count": sum(len(v) for v in sec_diffs.values()),
        "locked_preserved": len(locks),
    }


def fact_check_user_notes(
    user_md: str,
    *,
    reference_outline: list[str] | None = None,
    prerequisites: list[str] | None = None,
) -> dict[str, Any]:
    """Non-destructively audit user notes for KB contradictions, rule errors, missing prereqs & outline gaps."""
    kb_issues = check_kb_contradictions(user_md)
    report = run_rules_engine(user_md, stage="validate", auto_fix=False)
    low = (user_md or "").lower()
    headings_low = " ".join(re.findall(r"^#{1,3}\s+(.+)$", user_md or "", re.MULTILINE)).lower()

    missing_outline = [sec for sec in (reference_outline or []) if sec.lower() not in headings_low]
    missing_prereqs = [pre for pre in (prerequisites or []) if pre.lower() not in low]

    return {
        "rewritten": False,
        "kb_contradictions": kb_issues,
        "rule_findings": [f.model_dump() for f in report.findings],
        "missing_outline_sections": missing_outline,
        "missing_prerequisites": missing_prereqs,
        "summary": (
            f"{len(kb_issues)} KB contradiction(s), {report.error_count} error(s), "
            f"{report.warn_count} warn(s), {len(missing_outline)} outline gap(s), "
            f"{len(missing_prereqs)} missing prerequisite(s)."
        ),
    }
