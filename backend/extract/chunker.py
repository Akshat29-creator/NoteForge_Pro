"""Structure-aware chunker with overlap and stable provenance chunk IDs."""

from __future__ import annotations

import re
from typing import Any

from backend.extract.detect import estimate_tokens


def chunk_source_text(
    text: str,
    *,
    source_prefix: str = "c",
    start_idx: int = 1,
    max_chunk_chars: int = 2400,
    overlap_chars: int = 240,
) -> list[dict[str, Any]]:
    """Split text along headings/paragraphs with overlap into provenance chunks."""
    if not text or not text.strip():
        return []

    sections = re.split(r"\n(?=#{1,3}\s+|---\s*Page\s+\d+|##\s*Slide\s+\d+)", text.strip())
    chunks: list[dict[str, Any]] = []
    idx = start_idx

    for sec in sections:
        sec = sec.strip()
        if not sec:
            continue
        first_line = sec.splitlines()[0].strip()
        heading = first_line.lstrip("#").strip()[:90] if first_line.startswith("#") else None

        if len(sec) <= max_chunk_chars:
            chunks.append(
                {
                    "chunk_code": f"{source_prefix}{idx:03d}",
                    "idx": idx,
                    "heading": heading,
                    "text": sec,
                    "est_tokens": estimate_tokens(sec),
                }
            )
            idx += 1
        else:
            pos = 0
            while pos < len(sec):
                end = min(len(sec), pos + max_chunk_chars)
                if end < len(sec):
                    # Try to break on paragraph or newline boundary
                    nl = sec.rfind("\n\n", pos + int(max_chunk_chars * 0.6), end)
                    if nl == -1:
                        nl = sec.rfind("\n", pos + int(max_chunk_chars * 0.7), end)
                    if nl != -1:
                        end = nl
                piece = sec[pos:end].strip()
                if piece:
                    chunks.append(
                        {
                            "chunk_code": f"{source_prefix}{idx:03d}",
                            "idx": idx,
                            "heading": heading,
                            "text": piece,
                            "est_tokens": estimate_tokens(piece),
                        }
                    )
                    idx += 1
                if end >= len(sec):
                    break
                pos = max(pos + 1, end - overlap_chars)

    return chunks
