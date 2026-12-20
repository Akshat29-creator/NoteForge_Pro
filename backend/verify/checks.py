"""Deterministic CS verification & Polish helpers:
- Complexity sanity check (nested loop / recursion vs stated Big-O)
- Formula symbol definition check (ensure every math symbol is defined in same section)
- Provenance chunk matcher & [check] flag helper
- Markdown Polish pass (unclosed fences, callouts, ragged tables, heading hierarchy)
"""

from __future__ import annotations

import re
from typing import Any


def polish_markdown(md_text: str) -> tuple[str, list[str]]:
    """Deterministically repair broken tables, unclosed fences/callouts, and skipped heading levels."""
    fixes: list[str] = []
    text = (md_text or "").replace("\r\n", "\n")

    # 0. Split accidental single-line `# Title > **TL;DR:** ...` into clean H1 + blockquote
    text_split = re.sub(r"^(#\s+[^\n>]+?)\s+>\s*(\*\*TL;DR:\*\*)", r"\1\n\n> \2", text, flags=re.MULTILINE)
    if text_split != text:
        text = text_split
        fixes.append("Separated inline TL;DR blockquote from H1 title.")

    # 1. Close unclosed fenced code blocks
    fences = len(re.findall(r"^```", text, flags=re.MULTILINE))
    if fences % 2 == 1:
        text = text.rstrip() + "\n```\n"
        fixes.append("Closed unclosed fenced code block.")

    # 2. Close unclosed ::: callouts
    opens = len(re.findall(r"^:::\s*[a-zA-Z0-9_-]+\s*$", text, flags=re.MULTILINE))
    closes = len(re.findall(r"^:::\s*$", text, flags=re.MULTILINE))
    if opens > closes:
        text = text.rstrip() + ("\n:::" * (opens - closes)) + "\n"
        fixes.append(f"Closed {opens - closes} unclosed callout block(s).")

    # 3. Fix ragged Markdown tables (pad missing cells to header column count)
    lines = text.split("\n")
    out_lines: list[str] = []
    i = 0
    table_fixed = 0
    while i < len(lines):
        if (
            i + 1 < len(lines)
            and "|" in lines[i]
            and re.match(r"^\s*\|?[\s:-]+\|[\s|:-]+\s*$", lines[i + 1])
        ):
            cols = len([c for c in lines[i].strip().strip("|").split("|")])
            out_lines.append(lines[i])
            out_lines.append(lines[i + 1])
            i += 2
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if len(cells) != cols:
                    while len(cells) < cols:
                        cells.append("")
                    cells = cells[:cols]
                    table_fixed += 1
                    out_lines.append("| " + " | ".join(cells) + " |")
                else:
                    out_lines.append(lines[i])
                i += 1
            continue
        out_lines.append(lines[i])
        i += 1
    if table_fixed:
        fixes.append(f"Normalized {table_fixed} ragged table row(s).")

    # 4. Prevent skipped heading jumps (# -> ### becomes # -> ##)
    last_level = 0
    hier_fixed = 0
    for idx, ln in enumerate(out_lines):
        hm = re.match(r"^(#{1,6})\s+(.+)$", ln)
        if hm:
            lvl = len(hm.group(1))
            if last_level > 0 and lvl > last_level + 1:
                new_lvl = last_level + 1
                out_lines[idx] = ("#" * new_lvl) + " " + hm.group(2)
                hier_fixed += 1
                lvl = new_lvl
            last_level = lvl
    if hier_fixed:
        fixes.append(f"Fixed {hier_fixed} skipped heading level(s).")

    polished = "\n".join(out_lines)
    polished = re.sub(r"\n{4,}", "\n\n\n", polished).strip() + "\n"
    return polished, fixes


def check_complexity_sanity(md_text: str) -> list[dict[str, str]]:
    """Flag potential mismatches between code loop/recursion structure and stated Big-O (warning only)."""
    warnings: list[dict[str, str]] = []
    sections = re.split(r"(?=^##\s+)", md_text, flags=re.MULTILINE)
    for sec in sections:
        heading = sec.splitlines()[0].lstrip("#").strip()[:50] if sec.strip() else "Document"
        code_blocks = re.findall(r"```(?:python|cpp|java|js|ts)[^\n]*\n([\s\S]*?)```", sec, flags=re.IGNORECASE)
        if not code_blocks:
            continue
        code = "\n".join(code_blocks)
        # Detect nested for/while loops
        nested_loops = bool(re.search(r"for\s+.*:\s*\n(?:\s+.*\n){0,4}?\s{4,}for\s+", code))
        claims_ologn = bool(re.search(r"O\(\s*log\s*n\s*\)", sec, flags=re.IGNORECASE))
        claims_o1 = bool(re.search(r"O\(\s*1\s*\)\s*time", sec, flags=re.IGNORECASE))
        has_any_loop = bool(re.search(r"\b(for|while)\s+", code))
        if nested_loops and claims_ologn:
            warnings.append({
                "section": heading,
                "kind": "complexity_mismatch",
                "message": "Code shows nested loops (typically O(n^2)), yet section mentions O(log n). Please verify.",
            })
        elif has_any_loop and claims_o1 and not nested_loops:
            warnings.append({
                "section": heading,
                "kind": "complexity_check",
                "message": "Code contains a loop, yet section claims O(1) time. Confirm loop is bounded by a constant.",
            })
    return warnings


MATH_STOP_COMMANDS = {
    "frac", "left", "right", "sum", "prod", "int", "sqrt", "log", "ln", "exp",
    "max", "min", "arg", "text", "mathrm", "mathbf", "mathcal", "mathbb", "cdot",
    "times", "quad", "qquad", "to", "in", "le", "ge", "leq", "geq", "neq",
    "approx", "infty", "partial", "lfloor", "rfloor", "lceil", "rceil", "hat",
    "bar", "vec", "tilde", "begin", "end", "matrix", "cases", "align",
}


def check_formula_symbols(md_text: str) -> list[dict[str, Any]]:
    """Scan BOTH $$...$$ display math and inline $...$ formulas (respecting Pandoc currency rule) and verify symbol definitions."""
    from backend.verify.math_and_consistency import INLINE_MATH_RE, is_currency_span

    issues: list[dict[str, Any]] = []
    sections = re.split(r"(?=^##\s+)", md_text or "", flags=re.MULTILINE)
    for sec in sections:
        no_code = re.sub(r"```[\s\S]*?```", "", sec)
        heading = no_code.splitlines()[0].lstrip("#").strip()[:50] if no_code.strip() else "Document"
        display_eqs = re.findall(r"\$\$([\s\S]+?)\$\$", no_code)
        without_display = re.sub(r"\$\$[\s\S]+?\$\$", "", no_code)
        inline_eqs = [m.group(1) for m in INLINE_MATH_RE.finditer(without_display) if not is_currency_span(m.group(1))]
        all_eqs = display_eqs + inline_eqs
        if not all_eqs:
            continue
        prose_low = without_display.lower()
        undefined: list[str] = []
        for eq in all_eqs:
            for cmd in re.findall(r"\\([a-zA-Z]+)", eq):
                if cmd in MATH_STOP_COMMANDS:
                    continue
                if cmd.lower() not in prose_low and f"\\{cmd}" not in without_display:
                    if f"\\{cmd}" not in undefined:
                        undefined.append(f"\\{cmd}")
        if undefined:
            issues.append({
                "section": heading,
                "undefined_symbols": undefined[:8],
                "math_count": len(all_eqs),
                "message": f"Symbols used without definition in section: {', '.join(undefined[:8])}",
            })
    return issues


def check_provenance(md_text: str, chunks: list[dict[str, Any]], *, min_source_facts: int = 3) -> dict[str, Any]:
    """Match markdown paragraphs to source chunks. NEVER claim '100% sourced' when no sources were supplied!"""
    if not chunks or len(chunks) < 1:
        return {
            "document_state": "general_knowledge",
            "coverage_pct": 0,
            "sourced_pct": 0,
            "general_knowledge_pct": 100,
            "linked_claims": 0,
            "flagged_claims": [],
            "summary": "sourced 0%, general knowledge 100%",
            "cover_note": "Generated from a short prompt, no source material supplied",
            "note": "No uploaded source material supplied; content is general knowledge.",
        }

    stop = {"the", "and", "for", "with", "that", "this", "from", "are", "into", "when", "have", "your", "can", "will", "use", "using"}

    def _toks(s: str) -> set[str]:
        return {w for w in re.findall(r"[a-zA-Z0-9]{3,}", s.lower()) if w not in stop}

    chunk_sets = [(c["chunk_code"], _toks(c["text"])) for c in chunks]
    linked = 0
    flagged: list[dict[str, str]] = []
    paras = [p.strip() for p in re.split(r"\n\s*\n", md_text) if len(p.strip()) >= 50]
    for p in paras:
        if p.startswith(("```", ":::", "#", "|")):
            continue
        ptoks = _toks(p)
        if len(ptoks) < 5:
            continue
        best_code, best_score = "", 0.0
        for code, ctoks in chunk_sets:
            if not ctoks:
                continue
            ov = len(ptoks & ctoks) / max(1, len(ptoks))
            if ov > best_score:
                best_code, best_score = code, ov
        if best_score >= 0.22:
            linked += 1
        else:
            flagged.append({"excerpt": p[:110], "best_chunk": best_code, "overlap": f"{best_score:.2f}"})

    total = linked + len(flagged)
    sourced_pct = round((linked / total) * 100) if total else 0
    gk_pct = max(0, 100 - sourced_pct)
    doc_state = "general_knowledge" if linked < min_source_facts else ("mixed" if gk_pct > 15 else "sourced")
    return {
        "document_state": doc_state,
        "coverage_pct": sourced_pct,
        "sourced_pct": sourced_pct,
        "general_knowledge_pct": gk_pct,
        "linked_claims": linked,
        "flagged_claims": flagged[:12],
        "summary": f"sourced {sourced_pct}%, general knowledge {gk_pct}%",
        "cover_note": "Generated from a short prompt, no source material supplied" if doc_state == "general_knowledge" else "",
    }
