"""Structured AI image prompt builder with theme-derived STYLE LOCK, DPI sizing, caching & captions."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Awaitable, Callable

import yaml
from pydantic import BaseModel, Field

from backend.config import CONFIG_DIR

IMAGE_STYLE_PATH = CONFIG_DIR / "image_style.yaml"


class StructuredImageBrief(BaseModel):
    subject: str = Field(description="Primary physical object(s), max 25 words, zero text/labels")
    metaphor: str = Field(description="Concrete real-world visual metaphor, max 25 words")
    composition: str = Field(description="Framing and negative space, max 25 words")


def load_image_style(path: Path | None = None) -> dict[str, Any]:
    cfg_path = path or IMAGE_STYLE_PATH
    with cfg_path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def _trim_words(text: str, max_words: int = 25) -> str:
    words = re.sub(r"\s+", " ", (text or "").strip()).split()
    return " ".join(words[:max_words])


def _sanitize_prompt_fragment(text: str, banned_words: list[str]) -> str:
    s = re.sub(r'["\'`#]', "", text or "")
    s = re.sub(r"#[0-9a-fA-F]{3,6}", "", s)
    if banned_words:
        pat = r"\b(?:" + "|".join(re.escape(w) for w in banned_words) + r")\b"
        s = re.sub(pat, "", s, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", s).strip(" ,.;:-")


def build_style_lock(theme: dict[str, Any] | None = None, style_cfg: dict[str, Any] | None = None) -> str:
    """Derive a consistent STYLE LOCK string from the active PDF theme tokens (no raw hex codes)."""
    cfg = style_cfg or load_image_style()
    tid = str((theme or {}).get("id") or "codex").lower()
    overrides = cfg.get("theme_style_overrides") or {}
    if tid in overrides:
        ov = overrides[tid]
        bg_name = ov.get("background", "warm off-white")
        accents = ov.get("accents", "muted indigo and copper")
    else:
        is_dark = bool((theme or {}).get("is_dark_page"))
        bg_name = "deep midnight slate" if is_dark else "warm off-white"
        accents = "muted indigo and copper"
    no_text = str(cfg.get("positive_no_text_suffix") or "no text, no letters, no numbers, no logos, no watermark, no interface elements").strip()
    return (
        f"soft matte isometric 3D diorama, {bg_name} background, {accents} accents, "
        f"soft studio lighting, subtle shadow, clean negative space, {no_text}"
    )


def snap_to_multiple(px: float, multiple: int = 64) -> int:
    mult = max(8, int(multiple))
    return max(mult * 4, int(round(px / mult) * mult))


def compute_generation_size(
    aspect_ratio: str = "3:2",
    *,
    printed_width_in: float = 4.3,
    min_dpi: int = 150,
    supersample: float = 2.0,
    multiple: int = 64,
) -> tuple[int, int]:
    """Compute ComfyUI width/height at exact aspect ratio, >= min_dpi at placement, snapped to workflow multiples."""
    parts = aspect_ratio.split(":")
    rw, rh = (float(parts[0]), float(parts[1])) if len(parts) == 2 else (3.0, 2.0)
    raw_w = max(printed_width_in * min_dpi, printed_width_in * min_dpi * (supersample / 1.5))
    raw_w = min(1152.0, raw_w)  # 8 GB VRAM friendly cap
    w = snap_to_multiple(raw_w, multiple)
    h = snap_to_multiple(w * (rh / max(0.1, rw)), multiple)
    return w, h


def cache_key_for_candidate(
    *,
    prompt: str,
    seed: int,
    style_lock: str,
    checkpoint: str,
    workflow_hash: str,
) -> str:
    payload = f"{prompt}|{seed}|{style_lock}|{checkpoint}|{workflow_hash}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]


def assemble_prompt(
    brief: dict[str, str],
    style_lock: str,
    style_cfg: dict[str, Any] | None = None,
) -> str:
    cfg = style_cfg or load_image_style()
    banned = list(cfg.get("banned_prompt_words") or [])
    subj = _sanitize_prompt_fragment(_trim_words(brief.get("subject", ""), 25), banned)
    meta = _sanitize_prompt_fragment(_trim_words(brief.get("metaphor", ""), 25), banned)
    comp = _sanitize_prompt_fragment(
        _trim_words(brief.get("composition", "") or str(cfg.get("composition_clause") or ""), 25),
        banned,
    )
    if not comp:
        comp = "single centered subject, generous empty margins, simple background"
    subject_part = f"{subj}, {meta}".strip(" ,") if meta else subj
    return f"{subject_part}, {comp}, {style_lock}"


async def build_structured_image_prompt(
    *,
    concept: str,
    theme: dict[str, Any] | None = None,
    purpose: str = "analogy",
    json_caller: Callable[..., Awaitable[dict[str, Any]]] | None = None,
    style_cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Use a small JSON-only LLM call for {subject, metaphor, composition}, then assemble deterministically."""
    cfg = style_cfg or load_image_style()
    style_lock = build_style_lock(theme, cfg)
    comp_default = _trim_words(str(cfg.get("composition_clause") or "single centered subject, generous empty margins, simple background"), 25)

    brief: dict[str, str]
    if json_caller is not None:
        sys_msg = (
            "Return ONLY valid JSON with keys subject, metaphor, composition (max 25 words each). "
            "Describe a single concrete physical scene with NO text, NO letters, NO numbers, NO logos, NO diagrams, NO UI."
        )
        user_msg = f"Purpose: {purpose}\nConcept to depict physically: {concept}"
        try:
            res = await json_caller(system=sys_msg, user=user_msg, schema_cls=StructuredImageBrief)
            brief = {
                "subject": _trim_words(str(res.get("subject") or concept), 25),
                "metaphor": _trim_words(str(res.get("metaphor") or ""), 25),
                "composition": _trim_words(str(res.get("composition") or comp_default), 25),
            }
        except Exception:
            brief = {"subject": _trim_words(concept, 25), "metaphor": "", "composition": comp_default}
    else:
        brief = {"subject": _trim_words(concept, 25), "metaphor": "", "composition": comp_default}

    prompt = assemble_prompt(brief, style_lock, cfg)
    return {
        "brief": brief,
        "style_lock": style_lock,
        "prompt": prompt,
        "negative_prompt_honored": bool((cfg.get("workflow_notes") or {}).get("honors_negative_prompt", False)),
    }


def build_real_caption(
    *,
    concept: str,
    purpose: str,
    section_title: str,
    llm_caption: str | None = None,
) -> str:
    """Guarantee a real sentence-case caption describing what the image shows & why, never duplicating section title."""
    sec_clean = re.sub(r"[^a-z0-9 ]", "", (section_title or "").lower()).strip()
    cand = (llm_caption or "").strip().rstrip(".")
    cand_clean = re.sub(r"[^a-z0-9 ]", "", cand.lower()).strip()
    if not cand or cand_clean == sec_clean or cand.lower().endswith((".png", ".jpg", ".webp")):
        base = concept.strip().rstrip(".")
        if not base:
            base = "Physical analogy illustrating the core trade-off discussed in this section"
        cand = base[0].upper() + base[1:]
        if purpose == "analogy" and "illustrat" not in cand.lower() and "contrast" not in cand.lower():
            cand = f"{cand}, illustrating the core concept visually"
    else:
        cand = cand[0].upper() + cand[1:]
    if "ai-generated illustration" not in cand.lower():
        cand = f"{cand}. AI-generated illustration"
    return cand
