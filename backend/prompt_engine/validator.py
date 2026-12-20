"""Deterministic Markdown AST/structure validator, {fN} provenance extractor & stripper, and style metrics."""

from __future__ import annotations

import re
from typing import Any

from backend.prompt_engine.language import load_style_rules
from backend.render.mermaid_sanitize import sanitize_mermaid_code

_FACT_TAG_RE = re.compile(r"\{((?:f\d+(?:\s*,\s*f\d+)*))\}")
_ALLOWED_CALLOUTS = frozenset({"definition", "remember", "example", "warning", "tip", "exam-alert", "mnemonic", "ai-added", "fun-fact"})


def extract_and_strip_fact_tags(md_text: str) -> tuple[str, list[dict[str, Any]]]:
    """Strip inline `{f3,f7}` provenance tags from prose (never inside code fences) and return structured claims map."""
    provenance: list[dict[str, Any]] = []
    parts = re.split(r"(```[\s\S]*?```)", md_text or "")
    for pi in range(0, len(parts), 2):
        lines_out: list[str] = []
        for idx, line in enumerate(parts[pi].splitlines()):
            tags = [t.strip() for grp in _FACT_TAG_RE.findall(line) for t in grp.split(",")]
            if tags:
                cleaned = _FACT_TAG_RE.sub("", line).rstrip()
                cleaned = re.sub(r"\s{2,}", " ", cleaned)
                provenance.append({"line_text": cleaned[:160], "fact_ids": tags})
                lines_out.append(cleaned)
            else:
                lines_out.append(line)
        parts[pi] = "\n".join(lines_out)
    return "".join(parts), provenance


def compute_sentence_stats(md_text: str) -> dict[str, Any]:
    # Strip code blocks, tables, headings, callout markers, math blocks
    prose = re.sub(r"```[\s\S]*?```", "", md_text or "")
    prose = re.sub(r"\$\$[\s\S]*?\$\$", "", prose)
    prose = re.sub(r"^#.*$", "", prose, flags=re.MULTILINE)
    prose = re.sub(r"^\|.*\|$", "", prose, flags=re.MULTILINE)
    prose = re.sub(r"^:::.*$", "", prose, flags=re.MULTILINE)
    prose = _FACT_TAG_RE.sub("", prose)
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", prose) if len(s.strip().split()) >= 4]
    if not sents:
        return {"count": 0, "avg_words": 0.0, "max_words": 0, "over_35_count": 0, "passive_hits": 0}
    lengths = [len(s.split()) for s in sents]
    rules = load_style_rules()
    passive_pats = [re.compile(p, flags=re.IGNORECASE) for p in (rules.get("passive_voice_patterns") or [])]
    passive_hits = sum(sum(len(p.findall(s)) for p in passive_pats) for s in sents)
    return {
        "count": len(sents),
        "avg_words": round(sum(lengths) / len(lengths), 2),
        "max_words": max(lengths),
        "over_35_count": sum(1 for ln in lengths if ln > 35),
        "passive_hits": passive_hits,
    }


def validate_section_markdown(
    draft: str,
    *,
    valid_fact_ids: set[str] | None = None,
    allowed_images: set[str] | None = None,
    mode_id: str | None = None,
    check_required_sections: bool = False,
    style_rules: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run all deterministic free checks on a Markdown section or full document."""
    rules = style_rules if style_rules is not None else load_style_rules()
    warnings: list[dict[str, str]] = []
    errors: list[dict[str, str]] = []

    text = (draft or "").replace("\r\n", "\n")

    # 1. Code fences closed
    fence_count = len(re.findall(r"^```", text, flags=re.MULTILINE))
    if fence_count % 2 == 1:
        errors.append({"kind": "unclosed_fence", "message": "Unclosed ``` code fence detected."})

    # 2. Callouts closed & valid type
    callout_stack: list[str] = []
    for ln in text.splitlines():
        st = ln.strip()
        m_open = re.match(r"^:::\s*([a-zA-Z0-9_-]+)\s*$", st)
        if m_open:
            ctype = m_open.group(1).lower()
            callout_stack.append(ctype)
            if ctype not in _ALLOWED_CALLOUTS:
                warnings.append({"kind": "unknown_callout", "message": f"Unknown callout type '{ctype}'."})
        elif st == ":::":
            if callout_stack:
                callout_stack.pop()
            else:
                warnings.append({"kind": "stray_callout_close", "message": "Stray closing ::: without opener."})
    if callout_stack:
        errors.append({"kind": "unclosed_callout", "message": f"{len(callout_stack)} unclosed callout block(s): {callout_stack}."})

    # 3. Uniform table column counts
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        if i + 1 < len(lines) and "|" in lines[i] and re.match(r"^\s*\|?[\s:-]+\|[\s|:-]+\s*$", lines[i + 1]):
            cols = len([c for c in lines[i].strip().strip("|").split("|")])
            i += 2
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                rc = len([c for c in lines[i].strip().strip("|").split("|")])
                if rc != cols:
                    errors.append({"kind": "table_columns", "message": f"Table row has {rc} columns, header expects {cols}."})
                i += 1
            continue
        i += 1

    # 4. Image tags valid
    for m_img in re.finditer(r"!\[\[img:([^\]|]+)", text):
        fname = m_img.group(1).strip()
        if allowed_images is not None and fname not in allowed_images:
            errors.append({"kind": "invalid_image", "message": f"Image '{fname}' is not in supplied IMAGES list."})

    # 5. Mermaid syntax basic validation
    mermaid_blocks = re.findall(r"```mermaid\s*\n([\s\S]*?)```", text, flags=re.IGNORECASE)
    mermaid_ok = 0
    for mb in mermaid_blocks:
        cleaned = sanitize_mermaid_code(mb)
        first = cleaned.strip().splitlines()[0].strip().lower() if cleaned.strip() else ""
        if any(first.startswith(k) for k in ("flowchart", "graph", "sequencediagram", "classdiagram", "erdiagram", "statediagram", "mindmap", "timeline", "gantt", "pie")):
            mermaid_ok += 1
        else:
            errors.append({"kind": "mermaid_header", "message": f"Mermaid block missing valid diagram header: '{first[:40]}'."})

    # 6. KaTeX delimiter balance (outside code fences)
    no_code = re.sub(r"```[\s\S]*?```", "", text)
    block_math = len(re.findall(r"\$\$", no_code))
    katex_ok = block_math % 2 == 0
    if not katex_ok:
        errors.append({"kind": "katex_unbalanced", "message": "Unbalanced $$ block math delimiters."})

    # 7. Banned filler phrases
    low_prose = no_code.lower()
    banned_hits: list[str] = []
    for bp in rules.get("banned_phrases") or []:
        if bp.lower() in low_prose:
            banned_hits.append(bp.strip())
    if banned_hits:
        warnings.append({"kind": "banned_phrase", "message": f"Banned filler phrase(s): {', '.join(banned_hits[:5])}"})

    # 8. Provenance tags check (no fabricated fact IDs, claim groups tagged)
    cited_ids: set[str] = set()
    bad_ids: set[str] = set()
    claim_groups = 0
    tagged_groups = 0
    # Split on blank lines, headings, callout fences, tables, and block math so
    # a paragraph directly under `## Heading` or inside `::: callout` is checked.
    raw_groups: list[str] = []
    cur_lines: list[str] = []
    for ln in no_code.splitlines():
        st = ln.strip()
        if not st or st.startswith(("#", ":::", "|", "$$")):
            if cur_lines:
                raw_groups.append(" ".join(cur_lines))
                cur_lines = []
        else:
            cur_lines.append(st)
    if cur_lines:
        raw_groups.append(" ".join(cur_lines))

    for s in raw_groups:
        tags = [t.strip() for grp in _FACT_TAG_RE.findall(s) for t in grp.split(",")]
        if len(s.split()) >= 6:
            claim_groups += 1
            if tags:
                tagged_groups += 1
        elif not tags:
            continue
        for tid in tags:
            cited_ids.add(tid)
            if valid_fact_ids is not None and tid not in valid_fact_ids:
                bad_ids.add(tid)
    if bad_ids:
        errors.append({"kind": "invalid_fact_id", "message": f"Fabricated/unknown fact id(s): {sorted(bad_ids)}"})
    if valid_fact_ids and claim_groups > 0 and tagged_groups < claim_groups:
        warnings.append({"kind": "missing_fact_tag", "message": f"{claim_groups - tagged_groups}/{claim_groups} claim block(s) missing {{fN}} fact tags."})

    # 9. Symbol defined before use (check math variables in $$...$$)
    eq_blocks = re.findall(r"\$\$([\s\S]*?)\$\$", no_code)
    for eq in eq_blocks:
        syms = {s for s in re.findall(r"\b([a-zA-Z])\b", eq) if s not in {"a", "I", "e", "d"}}
        undefined = [s for s in sorted(syms) if not re.search(rf"\b{s}\s*(=|is|denotes|represents|:)", no_code)]
        if undefined:
            warnings.append({"kind": "undefined_symbol", "message": f"Math symbol(s) possibly undefined in section: {', '.join(undefined[:6])}"})

    # 10. Required sections check (when validating full assembled document)
    req_coverage = 1.0
    if check_required_sections and mode_id:
        reqs = (rules.get("required_sections_by_mode") or {}).get(mode_id) or []
        if reqs:
            headings_low = " ".join(re.findall(r"^#{1,3}\s+(.+)$", no_code, flags=re.MULTILINE)).lower()
            found = sum(1 for req in reqs if req.lower() in headings_low)
            req_coverage = round(found / len(reqs), 3)
            if found < len(reqs):
                missing_s = [req for req in reqs if req.lower() not in headings_low]
                warnings.append({"kind": "missing_required_sections", "message": f"Missing section(s): {', '.join(missing_s)}"})

    sent_stats = compute_sentence_stats(text)
    if sent_stats["over_35_count"] > 0:
        warnings.append({"kind": "long_sentence", "message": f"{sent_stats['over_35_count']} sentence(s) exceed 35 words."})

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "banned_hits": banned_hits,
        "sentence_stats": sent_stats,
        "mermaid_total": len(mermaid_blocks),
        "mermaid_valid": mermaid_ok,
        "katex_valid": katex_ok,
        "cited_fact_ids": sorted(cited_ids),
        "unknown_fact_ids": sorted(bad_ids),
        "claim_groups": claim_groups,
        "tagged_claim_groups": tagged_groups,
        "required_section_coverage": req_coverage,
    }
