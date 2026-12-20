"""Per-project Terminology Memory: enforce preferred spellings, abbreviations, and notation."""

from __future__ import annotations

import re
from typing import Any


def build_glossary_text(glossary: list[dict[str, str]] | dict[str, str] | None, *, max_entries: int = 24) -> str:
    if not glossary:
        return "(none)"
    lines: list[str] = []
    if isinstance(glossary, dict):
        for term, defn in list(glossary.items())[:max_entries]:
            lines.append(f"- {term}: {defn}")
    else:
        for item in glossary[:max_entries]:
            term = str(item.get("preferred") or item.get("term") or "").strip()
            defn = str(item.get("definition") or item.get("notation") or "").strip()
            aliases: list[str] = list(item.get("aliases") or [])
            if not term:
                continue
            extra = f" (avoid: {', '.join(aliases)})" if aliases else ""
            lines.append(f"- {term}{(': ' + defn) if defn else ''}{extra}")
    return "\n".join(lines) if lines else "(none)"


def check_and_normalize_terminology(
    md_text: str,
    glossary: list[dict[str, Any]] | None,
    *,
    auto_normalize: bool = True,
) -> tuple[str, list[dict[str, str]]]:
    """Flag terms appearing under alternate aliases and normalize prose outside code fences/inline code."""
    if not glossary:
        return md_text, []
    flags: list[dict[str, str]] = []
    text = md_text
    # Split out fenced code blocks so identifiers/code are NEVER mutated
    parts = re.split(r"(```[\s\S]*?```)", text)
    for pi in range(0, len(parts), 2):
        seg = parts[pi]
        # Protect inline code spans
        inline_parts = re.split(r"(`[^`\n]+`)", seg)
        for ii in range(0, len(inline_parts), 2):
            prose = inline_parts[ii]
            for entry in glossary:
                preferred = str(entry.get("preferred") or entry.get("term") or "").strip()
                aliases = [str(a).strip() for a in (entry.get("aliases") or []) if str(a).strip()]
                if not preferred or not aliases:
                    continue
                for alias in aliases:
                    if alias.lower() == preferred.lower():
                        continue
                    pat = re.compile(rf"\b{re.escape(alias)}\b", flags=re.IGNORECASE)
                    hits = pat.findall(prose)
                    if hits:
                        flags.append({
                            "kind": "terminology_inconsistent",
                            "found": alias,
                            "preferred": preferred,
                            "count": str(len(hits)),
                        })
                        if auto_normalize:
                            prose = pat.sub(preferred, prose)
            inline_parts[ii] = prose
        parts[pi] = "".join(inline_parts)
    return "".join(parts), flags
