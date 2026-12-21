"""Embed/read PNG tEXt metadata (prompt, seed, model, slot) and verify per-document visual consistency."""

from __future__ import annotations

import io
from typing import Any

from PIL import Image, PngImagePlugin


def embed_png_metadata(png_bytes: bytes, metadata: dict[str, Any]) -> bytes:
    """Write reproducible generation metadata directly into PNG tEXt chunks."""
    with Image.open(io.BytesIO(png_bytes)) as im:
        info = PngImagePlugin.PngInfo()
        for k, v in metadata.items():
            if v is not None:
                info.add_text(f"noteforge:{k}", str(v))
        out = io.BytesIO()
        im.save(out, format="PNG", pnginfo=info)
        return out.getvalue()


def read_png_metadata(png_bytes: bytes) -> dict[str, str]:
    with Image.open(io.BytesIO(png_bytes)) as im:
        return {
            k.removeprefix("noteforge:"): str(v)
            for k, v in (im.info or {}).items()
            if str(k).startswith("noteforge:")
        }


def check_document_visual_consistency(
    ledger: list[dict[str, Any]],
    *,
    budget: int = 1,
) -> dict[str, Any]:
    """Ensure all accepted figures share one style lock, one aspect-ratio set, and stay within budget."""
    accepted = [e for e in ledger if e.get("decision") in {"selected", "accepted", "locked"}]
    styles = {str(e.get("style_lock") or "") for e in accepted if e.get("style_lock")}
    ratios = {str(e.get("aspect_ratio") or "") for e in accepted if e.get("aspect_ratio")}
    frames = {str(e.get("frame_style") or "") for e in accepted if e.get("frame_style")}
    issues: list[str] = []
    if len(accepted) > budget:
        issues.append(f"Accepted {len(accepted)} images exceeds budget {budget}.")
    if len(styles) > 1:
        issues.append(f"Multiple style locks used in one document: {len(styles)}.")
    if len(ratios) > 2:
        issues.append(f"Too many distinct aspect ratios ({sorted(ratios)}).")
    if len(frames) > 1:
        issues.append(f"Mixed frame styles in one document: {sorted(frames)}.")
    return {
        "consistent": len(issues) == 0,
        "accepted_count": len(accepted),
        "style_locks": sorted(styles),
        "aspect_ratios": sorted(ratios),
        "issues": issues,
    }
