"""Structure-aware atomic segmenter for NoteForge Pro Phase 2 Summarization Engine.

Splits sources by headings, slides, page breaks, speaker turns, and paragraphs while keeping
tables, fenced code blocks, and $$...$$ display math blocks strictly atomic.
"""

from __future__ import annotations

import re
from typing import Any

from backend.extract.detect import estimate_tokens

_BOUNDARY_RE = re.compile(
    r"^(?:#{1,3}\s+|---\s*Page\s+\d+|##\s*Slide\s+\d+|Slide\s+\d+:|Page\s+\d+:|[A-Z][a-zA-Z ]{1,24}:\s)",
    re.MULTILINE,
)


def _split_atomic_blocks(text: str) -> list[tuple[str, str]]:
    """Split text into atomic typed blocks: ('code'|'math'|'table'|'prose', content)."""
    blocks: list[tuple[str, str]] = []
    lines = (text or "").replace("\r\n", "\n").splitlines()
    i = 0
    prose_buf: list[str] = []

    def _flush_prose() -> None:
        if prose_buf:
            chunk = "\n".join(prose_buf).strip()
            if chunk:
                blocks.append(("prose", chunk))
            prose_buf.clear()

    while i < len(lines):
        ln = lines[i]
        st = ln.strip()

        # Atomic fenced code block
        if st.startswith("```"):
            _flush_prose()
            code_lines = [ln]
            i += 1
            while i < len(lines):
                code_lines.append(lines[i])
                if lines[i].strip().startswith("```"):
                    i += 1
                    break
                i += 1
            blocks.append(("code", "\n".join(code_lines)))
            continue

        # Atomic $$...$$ block math
        if st.startswith("$$"):
            _flush_prose()
            math_lines = [ln]
            if not (st.endswith("$$") and len(st) > 4):
                i += 1
                while i < len(lines):
                    math_lines.append(lines[i])
                    if lines[i].strip().endswith("$$"):
                        i += 1
                        break
                    i += 1
            else:
                i += 1
            blocks.append(("math", "\n".join(math_lines)))
            continue

        # Atomic Markdown pipe table (header + separator + all contiguous rows)
        if (
            st.startswith("|")
            and i + 1 < len(lines)
            and re.match(r"^\s*\|?[\s:-]+\|[\s|:-]+\s*$", lines[i + 1])
        ):
            _flush_prose()
            tbl_lines = [ln, lines[i + 1]]
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                tbl_lines.append(lines[i])
                i += 1
            blocks.append(("table", "\n".join(tbl_lines)))
            continue

        # Blank line flushes prose paragraph when heading/boundary follows
        if not st:
            _flush_prose()
            i += 1
            continue

        # New heading starts a fresh prose unit
        if re.match(r"^#{1,3}\s+", st) or re.match(r"^(?:---\s*Page\s+\d+|Slide\s+\d+:)", st, re.IGNORECASE):
            _flush_prose()
            prose_buf.append(ln)
            _flush_prose()
            i += 1
            continue

        prose_buf.append(ln)
        i += 1

    _flush_prose()
    return blocks


def segment_source_structured(
    text: str,
    *,
    source_id: str = "src1",
    source_name: str = "source",
    max_segment_chars: int = 2400,
    must_include_terms: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Segment one source into structure-aware, provenance-tagged segments preserving atomic blocks."""
    raw = (text or "").strip()
    if not raw:
        return []
    blocks = _split_atomic_blocks(raw)
    must_low = [t.lower() for t in (must_include_terms or []) if t.strip()]

    segments: list[dict[str, Any]] = []
    cur_heading = source_name
    cur_speaker: str | None = None
    cur_parts: list[str] = []
    cur_kinds: list[str] = []
    cur_len = 0
    idx = 1

    def _flush() -> None:
        nonlocal idx, cur_len
        if not cur_parts:
            return
        body = "\n\n".join(cur_parts).strip()
        if not body:
            cur_parts.clear()
            cur_kinds.clear()
            cur_len = 0
            return
        has_must = any(mt in body.lower() for mt in must_low)
        segments.append(
            {
                "seg_id": f"{source_id}_s{idx:03d}",
                "source_id": source_id,
                "source_name": source_name,
                "order": idx,
                "heading": cur_heading,
                "speaker": cur_speaker,
                "block_kinds": sorted(set(cur_kinds)),
                "text": body,
                "est_tokens": estimate_tokens(body),
                "must_include": has_must,
            }
        )
        idx += 1
        cur_parts.clear()
        cur_kinds.clear()
        cur_len = 0

    for bkind, btxt in blocks:
        if bkind == "prose" and re.match(r"^#{1,3}\s+", btxt):
            _flush()
            cur_heading = re.sub(r"^#{1,3}\s+", "", btxt).strip()[:90]
            continue
        if bkind == "prose" and re.match(r"^(?:---\s*Page\s+\d+|Slide\s+\d+:)", btxt, re.IGNORECASE):
            _flush()
            cur_heading = btxt.strip()[:90]
            continue
        if bkind == "prose":
            sp_m = re.match(r"^([A-Z][a-zA-Z0-9 ]{1,20}):\s+", btxt)
            if sp_m and sp_m.group(1).lower() in {"interviewer", "candidate", "speaker", "professor", "student", "host"}:
                cur_speaker = sp_m.group(1)

        # Keep table/code/math atomic even if slightly larger than max_segment_chars
        if cur_parts and cur_len + len(btxt) > max_segment_chars:
            _flush()
        cur_parts.append(btxt)
        cur_kinds.append(bkind)
        cur_len += len(btxt)

    _flush()
    return segments
