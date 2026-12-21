"""Deterministic Markdown AST/structure validator, {fN} provenance extractor & stripper, and style metrics."""

from __future__ import annotations

import re
from typing import Any

from backend.prompt_engine.language import load_style_rules
from backend.render.mermaid_sanitize import sanitize_mermaid_code

_FACT_TAG_RE = re.compile(r"\{((?:f\d+(?:\s*,\s*f\d+)*))\}")
_ALLOWED_CALLOUTS = frozenset({"definition", "remember", "example", "warning", "tip", "exam-alert", "mnemonic", "ai-added", "fun-fact"})


def _split_md_table_cells(row: str) -> list[str]:
    """Split a Markdown table row on pipe delimiters outside math ($...$, $$...$$), code (`...`), and escaped pipes."""
    s = row.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith(r"\|"):
        s = s[:-1]
    cells: list[str] = []
    cur: list[str] = []
    in_code = False
    in_math = False
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch == "\\" and i + 1 < n and s[i + 1] in {"|", "$", "`"}:
            cur.append(s[i : i + 2])
            i += 2
            continue
        if ch == "`":
            in_code = not in_code
            cur.append(ch)
        elif ch == "$" and not in_code:
            # Toggle inline/block math delimiter (skip $$ as a single toggle)
            if i + 1 < n and s[i + 1] == "$":
                in_math = not in_math
                cur.append("$$")
                i += 2
                continue
            in_math = not in_math
            cur.append(ch)
        elif ch == "|" and not in_code and not in_math:
            cells.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
        i += 1
    cells.append("".join(cur).strip())
    return cells


def _looks_like_code_continuation(line: str) -> bool:
    st = line.strip()
    if not st:
        return False
    return bool(
        line.startswith(("    ", "\t"))
        or re.match(r"^(?:def|class|for|while|if|elif|else|return|try|except|finally|with|from|import|print|yield|raise|assert)\b", st)
        or re.match(r"^[a-zA-Z_][a-zA-Z0-9_]*\s*(?:=|\+=|-=|\()", st)
    )


def normalize_markdown_fences_and_callouts(md_text: str) -> tuple[str, list[str]]:
    """Deterministically unglue inline ``` fences/callouts, heal split/stray fences, and auto-close ::: blocks."""
    fixes: list[str] = []
    text = (md_text or "").replace("\r\n", "\n")

    # 1. Split opening code/mermaid fences glued onto headings, prose, or ::: callout markers
    unglued, n_glued = re.subn(r"([^\n`])(```[a-zA-Z0-9_+-]*)", r"\1\n\n\2", text)
    if n_glued:
        text = unglued
        fixes.append(f"Split {n_glued} inline-glued code fence(s) onto new line(s).")

    # 2. Split ::: callout openers glued directly onto prior text on the same line
    unglued_c, n_c = re.subn(r"([^\n:])(:::[\t ]*[a-zA-Z][a-zA-Z0-9_-]*)", r"\1\n\n\2", text)
    if n_c:
        text = unglued_c
        fixes.append(f"Split {n_c} inline-glued callout opener(s).")

    # 2b. Heal prematurely closed code fences (e.g. ```python ... ``` \n def foo(): ... ```) and stray bare closers
    raw_lines = text.splitlines()
    healed_lines: list[str] = []
    in_f = False
    open_lang = ""
    i = 0
    while i < len(raw_lines):
        ln = raw_lines[i]
        st = ln.strip()
        if st.startswith("```"):
            lang = st[3:].strip()
            if not in_f:
                in_f = True
                open_lang = lang.lower()
                healed_lines.append(ln)
            elif not lang:
                # Look ahead: if we have a code continuation followed before any heading/callout by another bare ```,
                # drop this premature middle closer so the function stays inside the fence (dsa_04 pattern).
                j = i + 1
                while j < len(raw_lines) and not raw_lines[j].strip():
                    j += 1
                is_split_mid = False
                if j < len(raw_lines) and open_lang in {"python", "py", "javascript", "js", "java", "cpp", "c", "go", "rust", "ts"}:
                    if _looks_like_code_continuation(raw_lines[j]):
                        k = j
                        while k < len(raw_lines) and k - j < 60:
                            sk = raw_lines[k].strip()
                            if sk == "```":
                                is_split_mid = True
                                break
                            if re.match(r"^(?:#{1,6}\s+|:::\s*[a-zA-Z])", sk):
                                break
                            k += 1
                if is_split_mid:
                    fixes.append("Merged prematurely split code fence around continuation block.")
                    i += 1
                    continue
                in_f = False
                open_lang = ""
                healed_lines.append(ln)
            else:
                # Opening a new tagged fence while previous fence wasn't closed -> close previous first
                healed_lines.append("```")
                fixes.append("Auto-closed unclosed code fence before next tagged fence.")
                open_lang = lang.lower()
                healed_lines.append(ln)
        else:
            healed_lines.append(ln)
        i += 1
    if in_f:
        # Remove trailing unmatched bare fence if nothing code-like sits inside; else append closer
        healed_lines.append("```")
        fixes.append("Auto-closed unclosed code fence at end of block.")
    text = "\n".join(healed_lines)

    # 3. Auto-close unclosed ::: callout blocks before the next heading, code fence, new callout opener, or EOF
    out_lines: list[str] = []
    stack: list[str] = []
    in_code = False
    for ln in text.splitlines():
        st = ln.strip()
        if st.startswith("```"):
            if not in_code and stack:
                while stack:
                    out_lines.append(":::")
                    stack.pop()
                    fixes.append("Auto-closed unclosed ::: callout before code fence.")
            in_code = not in_code
            out_lines.append(ln)
            continue
        if in_code:
            out_lines.append(ln)
            continue
        m_open = re.match(r"^:::\s*([a-zA-Z0-9_-]+)\s*$", st)
        if m_open:
            if stack:
                out_lines.append(":::")
                stack.pop()
                fixes.append("Auto-closed unclosed ::: callout before next callout opener.")
            stack.append(m_open.group(1).lower())
            out_lines.append(ln)
        elif st == ":::":
            if stack:
                stack.pop()
            out_lines.append(ln)
        elif re.match(r"^#{1,6}\s+", st) and stack:
            while stack:
                out_lines.append(":::")
                stack.pop()
                fixes.append("Auto-closed unclosed ::: callout before heading.")
            out_lines.append(ln)
        else:
            out_lines.append(ln)
    while stack:
        out_lines.append(":::")
        stack.pop()
        fixes.append("Auto-closed unclosed ::: callout at end of block.")

    return "\n".join(out_lines), fixes


_CODE_FACT_TAG_RE = re.compile(r"(?<=[^\s#])[ \t]+\{f\d+(?:\s*,\s*f\d+)*\}[ \t]*$")


def _strip_code_fence_fact_tags(fence_block: str) -> str:
    """Strip leaked `{fN}` tags placed after Python statements (never touching `# comment` text or dicts)."""
    out: list[str] = []
    for ln in fence_block.splitlines(keepends=True):
        nl = "\n" if ln.endswith("\n") else ""
        body = ln[:-1] if nl else ln
        # Only strip when line has no `#` before the trailing `{fN}` (preserves `# {f3}` comments)
        if "#" not in body:
            body = _CODE_FACT_TAG_RE.sub("", body)
        out.append(body + nl)
    return "".join(out)


def extract_and_strip_fact_tags(md_text: str) -> tuple[str, list[dict[str, Any]]]:
    """Strip inline `{f3,f7}` provenance tags from prose AND non-comment EOL tags leaked inside code fences."""
    provenance: list[dict[str, Any]] = []
    parts = re.split(r"(```[\s\S]*?```)", md_text or "")
    for pi, seg in enumerate(parts):
        if not seg:
            continue
        if pi % 2 == 1:
            parts[pi] = _strip_code_fence_fact_tags(seg)
            continue
        trailing_nl = "\n" if seg.endswith("\n") else ""
        # Preserve exact count of trailing newlines (e.g., blank line before ```python)
        if trailing_nl:
            m_tr = re.search(r"(\n+)$", seg)
            trailing_nl = m_tr.group(1) if m_tr else "\n"
            body = seg[: -len(trailing_nl)]
        else:
            body = seg
        lines_out: list[str] = []
        for line in body.split("\n"):
            tags = [t.strip() for grp in _FACT_TAG_RE.findall(line) for t in grp.split(",")]
            if tags:
                cleaned = _FACT_TAG_RE.sub("", line).rstrip()
                cleaned = re.sub(r"\s{2,}", " ", cleaned)
                cleaned = re.sub(r"\s+([.,;!?])", r"\1", cleaned)
                provenance.append({"line_text": cleaned[:160], "fact_ids": tags})
                lines_out.append(cleaned)
            else:
                lines_out.append(line)
        parts[pi] = "\n".join(lines_out) + trailing_nl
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

    # 1. Code fences closed & never glued inline onto headings/prose
    fence_count = len(re.findall(r"^```", text, flags=re.MULTILINE))
    glued_fences = [
        ln.strip()[:60]
        for ln in text.splitlines()
        if "```" in ln and not ln.lstrip().startswith("```")
    ]
    if glued_fences:
        errors.append({"kind": "glued_fence", "message": f"{len(glued_fences)} inline-glued code fence(s) detected: {glued_fences[0]}"})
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

    # 3. Uniform table column counts (ignore | inside $...$, $$...$$, `...`, and escaped \|)
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        if i + 1 < len(lines) and "|" in lines[i] and re.match(r"^\s*\|?[\s:-]+\|[\s|:-]+\s*$", lines[i + 1]):
            cols = len(_split_md_table_cells(lines[i]))
            i += 2
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                rc = len(_split_md_table_cells(lines[i]))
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

    # 7. Banned filler phrases (word-boundary matched so 'very' never hits 'every')
    low_prose = no_code.lower()
    banned_hits: list[str] = []
    for bp in rules.get("banned_phrases") or []:
        phrase = bp.strip().lower()
        if not phrase:
            continue
        pat = rf"\b{re.escape(phrase)}" + (r"\b" if phrase[-1].isalnum() else "")
        if re.search(pat, low_prose):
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

    # 9. Symbol defined before use (strip LaTeX commands & \text{...}; ignore standard math/Big-O letters)
    eq_blocks = re.findall(r"\$\$([\s\S]*?)\$\$", no_code)
    _ignored_syms = {"a", "I", "e", "d", "O", "T", "P", "E"}
    for eq in eq_blocks:
        eq_clean = re.sub(r"\\text\{[^}]*\}", " ", eq)
        eq_clean = re.sub(r"\\(?:mathrm|mathbf|mathcal|operatorname)\{[^}]*\}", " ", eq_clean)
        eq_clean = re.sub(r"\\[a-zA-Z]+", " ", eq_clean)
        syms = {s for s in re.findall(r"\b([a-zA-Z])\b", eq_clean) if s not in _ignored_syms}
        undefined = [
            s
            for s in sorted(syms)
            if not re.search(rf"(?:\${re.escape(s)}(?:_[a-zA-Z0-9]+)?\$|\b{re.escape(s)}\b)\s*(?:=|:|-|is|denotes|represents|measures|controls|scalar|number|vector|matrix)", no_code, flags=re.IGNORECASE)
        ]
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
