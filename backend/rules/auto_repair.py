"""Auto-repair loop: deterministic fixes FIRST, then targeted paragraph-level LLM repair (max 2 rounds).
Never loops on the whole document.
"""

from __future__ import annotations

import re
from typing import Awaitable, Callable

from backend.prompt_engine.validator import normalize_markdown_fences_and_callouts
from backend.verify.math_and_consistency import clean_meta_phrases_and_group_assumptions, extract_and_validate_math

RepairFn = Callable[[str, list[str]], Awaitable[str]]


def _jaccard(a: str, b: str) -> float:
    sa = set(re.findall(r"[a-z0-9]{3,}", a.lower()))
    sb = set(re.findall(r"[a-z0-9]{3,}", b.lower()))
    return (len(sa & sb) / len(sa | sb)) if (sa and sb) else 0.0


def apply_deterministic_fixes(md_text: str, *, general_knowledge_pct: float = 0.0) -> tuple[str, list[str]]:
    """Apply safe deterministic repairs before any LLM repair call."""
    text = md_text or ""
    fixes: list[str] = []

    # 0. Structural normalization: split inline-glued fences/callouts & auto-close unclosed ::: blocks
    norm_txt, norm_fixes = normalize_markdown_fences_and_callouts(text)
    if norm_fixes:
        text = norm_txt
        fixes.extend(norm_fixes)

    # 0b. C9: Strip leaked internal metadata tokens like '(comparison, imp=2)' and malformed '!(file.png)' syntax
    text_no_code_parts = re.split(r"(```[\s\S]*?```)", text)
    c9_changed = 0
    y2_changed = 0
    for pi in range(0, len(text_no_code_parts), 2):
        seg = text_no_code_parts[pi]
        seg2, n_meta = re.subn(
            r"\s*\((?:definition|comparison|complexity|formula|code|table|example|fact|concept|warning),\s*imp=\d+\)",
            "",
            seg,
            flags=re.IGNORECASE,
        )
        seg2, n_imp = re.subn(r"\s*\bimp=[1-3]\b", "", seg2, flags=re.IGNORECASE)
        seg2, n_img = re.subn(r"(?m)^\s*!\([^)\n]+\)\s*$", "", seg2)
        seg2, n_ftag = re.subn(r"[ \t]*\{f\d+(?:\s*,\s*f\d+)*\}", "", seg2)
        if n_meta or n_imp or n_img or n_ftag:
            c9_changed += n_meta + n_imp + n_img + n_ftag
        # Y2: Collapse exact duplicated adjacent clauses like 'pull for celebrities, and pull for celebrities'
        seg3, n_dup = re.subn(
            r"\b((?:[a-zA-Z0-9-]+[ \t]+){2,6}[a-zA-Z0-9-]+)(?:,[ \t]*(?:and|or)[ \t]+|[ \t]+(?:and|or)[ \t]+)\1\b",
            r"\1",
            seg2,
            flags=re.IGNORECASE,
        )
        if n_dup:
            y2_changed += n_dup
            seg2 = seg3
        text_no_code_parts[pi] = seg2
    if c9_changed or y2_changed:
        text = "".join(text_no_code_parts)
        if c9_changed:
            fixes.append(f"C9: stripped {c9_changed} leaked metadata/image/tag token(s).")
        if y2_changed:
            fixes.append(f"Y2: collapsed {y2_changed} duplicated adjacent phrase(s).")

    # 1. C5: Strip banned meta-phrases & group loose assumptions
    cleaned, meta_actions = clean_meta_phrases_and_group_assumptions(text)
    if meta_actions:
        text = cleaned
        fixes.extend(meta_actions)

    # 2. M1: Sanitize LaTeX (\$ currency inside math, minor brace balance)
    m_res = extract_and_validate_math(text)
    if m_res["repaired"] > 0 or m_res["fallbacks"] > 0:
        text = m_res["markdown"]
        fixes.append(f"M1: repaired {m_res['repaired']} formula(s), fell back {m_res['fallbacks']}.")

    # 3. T1: Ensure blank line before pipe tables & around ::: callout openers/closers
    new_lines: list[str] = []
    lines = text.splitlines()
    in_code = False
    for idx, ln in enumerate(lines):
        st = ln.strip()
        if st.startswith("```"):
            # M2: Opening fence missing language tag -> default to 'text'
            fence_count_so_far = sum(1 for prev in lines[:idx] if prev.strip().startswith("```"))
            if fence_count_so_far % 2 == 0 and st == "```":
                ln = "```text"
                fixes.append("M2: added 'text' language tag to untagged code fence.")
            in_code = not in_code
            new_lines.append(ln)
            continue
        if not in_code:
            # Blank line before pipe table header if preceded by non-empty, non-table line
            if (
                idx + 1 < len(lines)
                and st.startswith("|")
                and re.match(r"^\s*\|?[\s:-]+\|[\s|:-]+\s*$", lines[idx + 1])
                and new_lines
                and new_lines[-1].strip()
                and not new_lines[-1].strip().startswith("|")
            ):
                new_lines.append("")
                fixes.append("T1: inserted blank line before Markdown pipe table.")
            # Blank line before ::: opener if glued to prose
            if re.match(r"^:::\s*[a-z-]+$", st, re.IGNORECASE) and new_lines and new_lines[-1].strip():
                new_lines.append("")
                fixes.append("T1: inserted blank line before ::: callout opener.")
        new_lines.append(ln)
    text = "\n".join(new_lines)

    # 4. S4: Drop exact/near-duplicate bullets (Jaccard >= 0.85) inside the same section
    deduped_lines: list[str] = []
    seen_bullets: list[str] = []
    in_code = False
    for ln in text.splitlines():
        st = ln.strip()
        if st.startswith("```"):
            in_code = not in_code
            deduped_lines.append(ln)
            continue
        if not in_code and re.match(r"^#{1,6}\s+", st):
            seen_bullets = []
            deduped_lines.append(ln)
            continue
        if not in_code and re.match(r"^[-*]\s+", st):
            body = re.sub(r"^[-*]\s+", "", st)
            if len(body.split()) >= 5 and any(_jaccard(body, prev) >= 0.85 for prev in seen_bullets):
                fixes.append(f"S4: removed near-duplicate bullet '{body[:50]}'.")
                continue
            seen_bullets.append(body)
        deduped_lines.append(ln)
    text = "\n".join(deduped_lines)

    # 5. C7: Add provenance label line if general-knowledge callouts present and missing summary
    if (general_knowledge_pct > 0 or re.search(r":::\s*ai-added\b", text, re.IGNORECASE)) and not re.search(
        r"sourced\s+\d+%.*general\s+knowledge\s+\d+%", text, re.IGNORECASE
    ):
        gk = int(round(max(0.0, min(100.0, general_knowledge_pct or 100.0))))
        src = 100 - gk
        badge = f"_Provenance: sourced {src}%, general knowledge {gk}%_"
        if text.startswith("# "):
            head, _, rest = text.partition("\n")
            text = f"{head}\n\n{badge}\n{rest}"
        else:
            text = f"{badge}\n\n{text}"
        fixes.append(f"C7: inserted provenance summary ({src}% sourced, {gk}% general knowledge).")

    return text, fixes


async def repair_failing_paragraphs(
    md_text: str,
    targets: list[tuple[str, list[str]]],
    repair_fn: RepairFn,
    *,
    max_rounds: int = 2,
) -> tuple[str, int, list[str]]:
    """Run targeted LLM repair ONLY on the failing paragraph excerpt(s), capped at max_rounds.
    Never passes the whole document to the repair model.
    """
    text = md_text or ""
    applied: list[str] = []
    rounds_used = 0
    capped = max(1, min(2, max_rounds))
    for _ in range(capped):
        changed_any = False
        rounds_used += 1
        for excerpt, issues in targets:
            if not excerpt or excerpt not in text:
                continue
            replacement = (await repair_fn(excerpt, issues)).strip()
            if replacement and replacement != excerpt:
                text = text.replace(excerpt, replacement, 1)
                applied.append(f"Targeted repair ({', '.join(issues[:2])}) on paragraph '{excerpt[:40]}'.")
                changed_any = True
        if not changed_any:
            break
    return text, rounds_used, applied
