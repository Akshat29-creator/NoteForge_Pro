"""Pure deterministic optional-layer dropper & PDF page-fit loop (zero database dependency)."""

from __future__ import annotations

import asyncio
import re
from pathlib import Path
from typing import Any

from backend.pdf.exporter import render_html_to_pdf
from backend.pdf.lint import extract_toc_page_numbers, lint_pdf
from backend.render.pdf_html import build_pdf_html

DROP_ORDER: list[str] = [
    "images",
    "ai_added",
    "practice",
    "interview",
    "extra_subsections",
    "tighten_spacing",
]


def drop_one_optional_layer(
    md_text: str,
    layer: str,
    *,
    locked_slot_ids: set[str] | None = None,
) -> tuple[str, bool]:
    """Deterministically remove one optional layer for the length adjust loop without touching locked images."""
    locked = locked_slot_ids or set()
    if layer == "images":
        def _keep_locked(m: re.Match[str]) -> str:
            tag = m.group(0)
            sm = re.search(r"slot=([^|\]]+)", tag)
            if sm and sm.group(1).strip() in locked:
                return tag
            return ""
        nxt = re.sub(r"!\[\[img:[^\]]+\]\]", _keep_locked, md_text or "")
        return re.sub(r"\n{3,}", "\n\n", nxt).strip() + "\n", nxt != md_text

    if layer == "ai_added":
        nxt = re.sub(r":::\s*ai-added\s*\n[\s\S]*?\n:::\s*", "", md_text or "", flags=re.IGNORECASE)
        return re.sub(r"\n{3,}", "\n\n", nxt).strip() + "\n", nxt != md_text

    if layer == "practice":
        nxt = re.sub(r"(?m)^#{2,3}\s+Practice[^\n]*\n[\s\S]*?(?=^##\s+|\Z)", "", md_text or "", flags=re.IGNORECASE)
        return re.sub(r"\n{3,}", "\n\n", nxt).strip() + "\n", nxt != md_text

    if layer == "interview":
        nxt = re.sub(r"(?m)^#{2,3}\s+Interview[^\n]*\n[\s\S]*?(?=^##\s+|\Z)", "", md_text or "", flags=re.IGNORECASE)
        return re.sub(r"\n{3,}", "\n\n", nxt).strip() + "\n", nxt != md_text

    if layer == "extra_subsections":
        matches = list(re.finditer(r"(?m)^###\s+([^\n]+)\n[\s\S]*?(?=^#{2,3}\s+|\Z)", md_text or ""))
        if not matches:
            return md_text, False
        last = matches[-1]
        nxt = md_text[: last.start()] + md_text[last.end() :]
        return re.sub(r"\n{3,}", "\n\n", nxt).strip() + "\n", True

    return md_text, False


def compute_page_word_budget(
    target_max: int,
    *,
    include_cover: bool = True,
    include_toc: bool = False,
    planned_ai_images: int = 0,
    uploaded_images: int = 0,
) -> tuple[int, int]:
    """Return (min_words, max_words) so LLM output fits cleanly within target_max A4 pages."""
    reserved = (1.0 if include_cover else 0.0) + (0.55 if include_toc else 0.0)
    img_pages = planned_ai_images * 0.42 + uploaded_images * 0.36
    prose_pages = max(0.55, float(max(1, target_max)) - reserved - img_pages)
    max_words = max(160, int(round(prose_pages * 245)))
    min_words = max(100, int(round(max_words * 0.72)))
    return min_words, max_words


async def render_pdf_with_page_fit(
    *,
    markdown_text: str,
    title: str,
    theme_id: str,
    layout: str,
    code_theme: str,
    include_cover: bool,
    include_toc: bool,
    toc_explicit: bool = False,
    include_glossary: bool = False,
    project_id: str = "",
    available_images: dict[str, Path] | None = None,
    image_captions: dict[str, str] | None = None,
    out_pdf: Path,
    is_dark_page: bool = False,
    target_min: int | None = None,
    target_max: int | None = None,
    contrast_passed: bool = True,
    provenance_state: str = "",
    cover_note: str = "",
    locked_slot_ids: set[str] | None = None,
    run_adjust_loop: bool = True,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Render PDF with 2-round adjust loop (drop optional layers -> tighten density 0..4) + real TOC page numbers."""
    eff_toc = include_toc
    eff_cover = include_cover if (target_max is None or target_max >= 2) else False
    working_md = markdown_text
    dropped_layers: list[str] = []

    async def _render_once(
        md: str, density: int, use_toc: bool, enforce_warn: bool = False
    ) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
        built0 = build_pdf_html(
            markdown_text=md,
            title=title,
            theme_id=theme_id,
            layout=layout,
            code_theme=code_theme,
            include_cover=eff_cover,
            include_toc=use_toc,
            include_glossary=include_glossary,
            project_id=project_id,
            available_images=available_images,
            image_captions=image_captions,
            density_level=density,
            provenance_state=provenance_state,
            cover_note=cover_note,
        )
        pdf0 = await asyncio.to_thread(
            render_html_to_pdf,
            built0["html"],
            out_pdf,
            title=built0["title"],
            running_header=built0["running_header"],
            include_cover=eff_cover,
            bookmarks=built0.get("toc_titles") or [],
        )
        if use_toc and built0.get("toc_titles"):
            pg_nums = await asyncio.to_thread(extract_toc_page_numbers, out_pdf, built0["toc_titles"])
            if pg_nums:
                built0 = build_pdf_html(
                    markdown_text=md,
                    title=title,
                    theme_id=theme_id,
                    layout=layout,
                    code_theme=code_theme,
                    include_cover=eff_cover,
                    include_toc=use_toc,
                    include_glossary=include_glossary,
                    project_id=project_id,
                    available_images=available_images,
                    image_captions=image_captions,
                    density_level=density,
                    toc_page_numbers=pg_nums,
                    provenance_state=provenance_state,
                    cover_note=cover_note,
                )
                pdf0 = await asyncio.to_thread(
                    render_html_to_pdf,
                    built0["html"],
                    out_pdf,
                    title=built0["title"],
                    running_header=built0["running_header"],
                    include_cover=eff_cover,
                    bookmarks=built0.get("toc_titles") or [],
                )
        lint0 = await asyncio.to_thread(
            lint_pdf,
            out_pdf,
            built0["html"],
            is_dark_page=is_dark_page,
            has_cover=eff_cover,
            target_min=target_min,
            target_max=target_max,
            contrast_passed=bool(built0["contrast_report"]["accent"]["passes_aa"]) and contrast_passed,
            enforce_target_warning=enforce_warn,
        )
        lint0["density_level_used"] = density
        lint0["toc_included"] = use_toc
        lint0["dropped_layers"] = list(dropped_layers)
        return built0, pdf0, lint0

    best: tuple[dict[str, Any], dict[str, Any], dict[str, Any]] | None = None
    best_key: tuple[int, int, int, int] | None = None
    best_md = working_md
    max_densities = (0, 1, 2, 3, 4) if target_max is not None else (0, 1, 2)

    for density in max_densities:
        if target_max is not None and density >= 2 and eff_toc and not toc_explicit:
            eff_toc = False
        built, pdf_info, lint_info = await _render_once(working_md, density, eff_toc)
        pc = int(pdf_info["page_count"])
        over = 0 if (target_max is None or pc <= target_max) else 1
        under_gap = max(0, (target_max or pc) - pc) if (target_max is not None and pc <= target_max) else 0
        key = (over, max(0, pc - (target_max or pc)), 0 if lint_info["passed"] else 1, under_gap + density)
        if best_key is None or key < best_key:
            best_key = key
            best = (built, pdf_info, lint_info)
            best_md = working_md
        if target_max is None:
            if lint_info["passed"]:
                break
        elif pc <= target_max and (lint_info["passed"] or density >= 1):
            break

    if run_adjust_loop and best is not None and target_max is not None and best[1]["page_count"] > target_max * 1.15:
        for _rnd in range(2):
            if best[1]["page_count"] <= target_max * 1.15:
                break
            changed_any = False
            for layer in DROP_ORDER:
                if layer == "tighten_spacing":
                    continue
                cand_md, did_drop = drop_one_optional_layer(working_md, layer, locked_slot_ids=locked_slot_ids)
                if did_drop:
                    working_md = cand_md
                    dropped_layers.append(layer)
                    changed_any = True
                    built, pdf_info, lint_info = await _render_once(working_md, 4, False)
                    if pdf_info["page_count"] < best[1]["page_count"]:
                        best = (built, pdf_info, lint_info)
                        best_md = working_md
                    if best[1]["page_count"] <= target_max * 1.15:
                        break
            if not changed_any:
                break

    assert best is not None
    return await _render_once(
        best_md,
        int(best[2].get("density_level_used", 0)),
        bool(best[2].get("toc_included", eff_toc)),
        enforce_warn=bool(target_min is not None and target_max is not None),
    )
