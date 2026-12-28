"""Pure deterministic optional-layer dropper & PDF page-fit loop (zero database dependency)."""

from __future__ import annotations

import asyncio
import re
from pathlib import Path
from typing import Any

from backend.advisor.estimator import evaluate_page_target_miss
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


def _gap_from_range(pages: int, t_min: int | None, t_max: int | None) -> int:
    if t_min is None or t_max is None:
        return 0
    if pages < t_min:
        return t_min - pages
    if pages > t_max:
        return pages - t_max
    return 0


async def fit_markdown_and_render_pdf(
    *,
    markdown_text: str,
    title: str,
    theme_id: str = "codex",
    layout: str = "flowing",
    code_theme: str = "light",
    include_cover: bool = True,
    include_toc: bool = False,
    toc_explicit: bool = False,
    include_glossary: bool = False,
    project_id: str = "",
    available_images: dict[str, Path] | None = None,
    image_captions: dict[str, str] | None = None,
    out_pdf: Path,
    is_dark_page: bool = False,
    target_min: int | None = None,
    target_max: int | None = None,
    tolerance_pct: int = 15,
    contrast_passed: bool = True,
    provenance_state: str = "",
    cover_note: str = "",
    locked_slot_ids: set[str] | None = None,
    run_adjust_loop: bool = True,
    quality: str = "screen",
) -> tuple[str, dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Canonical tighten/expand loop shared by BOTH POST /api/pipeline/run AND evals/run_live_p7.py.

    Returns: (final_markdown, page_info, built_html_dict, pdf_info, lint_info)
    """
    eff_toc = include_toc
    eff_cover = include_cover if (target_max is None or target_max >= 2) else False
    working_md = markdown_text
    cur_layout = layout
    cur_density = 0
    dropped_layers: list[str] = []
    actions_taken: list[str] = []

    async def _render_once(
        md: str, lay: str, density: int, use_toc: bool, enforce_warn: bool = False
    ) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
        built0 = build_pdf_html(
            markdown_text=md,
            title=title,
            theme_id=theme_id,
            layout=lay,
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
            quality=quality,
            bookmarks=built0.get("toc_titles") or [],
        )
        if use_toc and built0.get("toc_titles"):
            pg_nums = await asyncio.to_thread(extract_toc_page_numbers, out_pdf, built0["toc_titles"])
            if pg_nums:
                built0 = build_pdf_html(
                    markdown_text=md,
                    title=title,
                    theme_id=theme_id,
                    layout=lay,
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
                    quality=quality,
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
        lint0["layout_used"] = lay
        lint0["toc_included"] = use_toc
        lint0["dropped_layers"] = list(dropped_layers)
        return built0, pdf0, lint0

    t_min = target_min
    t_max = target_max

    def _score(pc: int, lay: str, dens: int, md_len: int) -> tuple[int, int, int, int]:
        if t_min is None or t_max is None:
            return (0, 0, abs(dens), 0)
        m = evaluate_page_target_miss(t_min, t_max, pc, tolerance_pct=tolerance_pct)
        gap = _gap_from_range(pc, t_min, t_max)
        # Prefer within tolerance -> smallest page gap -> preserve layout/content -> minimal density tweak
        lay_pen = 0 if lay == layout else (1 if lay == "cheatsheet_2col" else 2)
        return (0 if m["within_tolerance"] else 1, gap, lay_pen + abs(dens), -md_len)

    built, pdf_info, lint_info = await _render_once(working_md, cur_layout, cur_density, eff_toc)
    best_state = (working_md, cur_layout, cur_density, eff_toc, built, pdf_info, lint_info)
    best_key = _score(int(pdf_info["page_count"]), cur_layout, cur_density, len(working_md))

    def _consider(md: str, lay: str, dens: int, use_toc: bool, b: dict[str, Any], p: dict[str, Any], lint_r: dict[str, Any]) -> None:
        nonlocal best_state, best_key
        k = _score(int(p["page_count"]), lay, dens, len(md))
        if k < best_key:
            best_key = k
            best_state = (md, lay, dens, use_toc, b, p, lint_r)

    if run_adjust_loop and t_min is not None and t_max is not None:
        miss = evaluate_page_target_miss(t_min, t_max, int(pdf_info["page_count"]), tolerance_pct=tolerance_pct)
        if not miss["within_tolerance"]:
            if miss["action"] == "tighten":
                # Step 1: tighten vertical spacing while keeping L10 >= 8.0pt (preserves all sourced text!)
                for dens in (1, 2):
                    if dens >= 2 and eff_toc and not toc_explicit:
                        eff_toc = False
                    cur_density = dens
                    actions_taken.append(f"density:->{dens}")
                    b, p, lint_r = await _render_once(working_md, cur_layout, cur_density, eff_toc)
                    _consider(working_md, cur_layout, cur_density, eff_toc, b, p, lint_r)
                    miss = evaluate_page_target_miss(t_min, t_max, int(p["page_count"]), tolerance_pct=tolerance_pct)
                    if miss["within_tolerance"] or miss["action"] != "tighten":
                        break
                # Step 2: multi-column compact layout, then drop optional fluff layers if still over
                if not miss["within_tolerance"] and miss["action"] == "tighten":
                    for layer in DROP_ORDER:
                        if layer == "tighten_spacing":
                            if cur_layout == "flowing":
                                cur_layout = "cheatsheet_2col"
                                actions_taken.append("layout:flowing->cheatsheet_2col")
                                b, p, lint_r = await _render_once(working_md, cur_layout, cur_density, eff_toc)
                                _consider(working_md, cur_layout, cur_density, eff_toc, b, p, lint_r)
                                miss = evaluate_page_target_miss(t_min, t_max, int(p["page_count"]), tolerance_pct=tolerance_pct)
                            if not miss["within_tolerance"] and miss["action"] == "tighten" and cur_layout == "cheatsheet_2col":
                                cur_layout = "cheatsheet_3col"
                                actions_taken.append("layout:cheatsheet_2col->cheatsheet_3col")
                                b, p, lint_r = await _render_once(working_md, cur_layout, cur_density, eff_toc)
                                _consider(working_md, cur_layout, cur_density, eff_toc, b, p, lint_r)
                                miss = evaluate_page_target_miss(t_min, t_max, int(p["page_count"]), tolerance_pct=tolerance_pct)
                        else:
                            nxt, changed = drop_one_optional_layer(working_md, layer, locked_slot_ids=locked_slot_ids)
                            if changed:
                                working_md = nxt
                                dropped_layers.append(layer)
                                actions_taken.append(f"drop:{layer}")
                                b, p, lint_r = await _render_once(working_md, cur_layout, cur_density, eff_toc)
                                _consider(working_md, cur_layout, cur_density, eff_toc, b, p, lint_r)
                                miss = evaluate_page_target_miss(t_min, t_max, int(p["page_count"]), tolerance_pct=tolerance_pct)
                        if miss["within_tolerance"] or miss["action"] != "tighten":
                            break
                # Step 3: last-resort density 3..4 (still >= 8.0pt!)
                if not miss["within_tolerance"] and miss["action"] == "tighten":
                    for dens in (3, 4):
                        cur_density = dens
                        actions_taken.append(f"density:->{dens}")
                        b, p, lint_r = await _render_once(working_md, cur_layout, cur_density, False)
                        _consider(working_md, cur_layout, cur_density, False, b, p, lint_r)
                        miss = evaluate_page_target_miss(t_min, t_max, int(p["page_count"]), tolerance_pct=tolerance_pct)
                        if miss["within_tolerance"] or miss["action"] != "tighten":
                            break
            elif miss["action"] == "expand":
                if cur_layout != "flowing":
                    cur_layout = "flowing"
                    actions_taken.append("layout:compact->flowing")
                    b, p, lint_r = await _render_once(working_md, cur_layout, cur_density, eff_toc)
                    _consider(working_md, cur_layout, cur_density, eff_toc, b, p, lint_r)
                    miss = evaluate_page_target_miss(t_min, t_max, int(p["page_count"]), tolerance_pct=tolerance_pct)
                if not miss["within_tolerance"] and miss["action"] == "expand":
                    cur_density = -1
                    actions_taken.append("density:->-1(spacious)")
                    b, p, lint_r = await _render_once(working_md, cur_layout, cur_density, eff_toc)
                    _consider(working_md, cur_layout, cur_density, eff_toc, b, p, lint_r)

    win_md, win_lay, win_dens, win_toc, _, _, _ = best_state
    built_f, pdf_f, lint_f = await _render_once(
        win_md, win_lay, win_dens, win_toc, enforce_warn=bool(t_min is not None and t_max is not None)
    )
    pages_f = int(pdf_f["page_count"])
    if t_min is not None and t_max is not None:
        m_f = evaluate_page_target_miss(t_min, t_max, pages_f, tolerance_pct=tolerance_pct)
        page_info = {
            "target_min": t_min,
            "target_max": t_max,
            "target_pages": t_max if t_min == t_max else t_max,
            "actual_pages": pages_f,
            "layout_used": win_lay,
            "density_used": win_dens,
            "within_15pct": bool(m_f["within_tolerance"]),
            "delta_pages": pages_f - t_max if pages_f > t_max else (pages_f - t_min if pages_f < t_min else 0),
            "label": m_f["summary"],
            "adjust_actions": actions_taken,
        }
    else:
        page_info = {
            "target_min": None,
            "target_max": None,
            "actual_pages": pages_f,
            "layout_used": win_lay,
            "density_used": win_dens,
            "within_15pct": True,
            "delta_pages": 0,
            "label": f"{pages_f} page(s)",
            "adjust_actions": actions_taken,
        }
    lint_f["page_info"] = page_info
    lint_f["final_markdown"] = win_md
    return win_md, page_info, built_f, pdf_f, lint_f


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
    """Backward-compatible wrapper around fit_markdown_and_render_pdf()."""
    _, _, built_f, pdf_f, lint_f = await fit_markdown_and_render_pdf(
        markdown_text=markdown_text,
        title=title,
        theme_id=theme_id,
        layout=layout,
        code_theme=code_theme,
        include_cover=include_cover,
        include_toc=include_toc,
        toc_explicit=toc_explicit,
        include_glossary=include_glossary,
        project_id=project_id,
        available_images=available_images,
        image_captions=image_captions,
        out_pdf=out_pdf,
        is_dark_page=is_dark_page,
        target_min=target_min,
        target_max=target_max,
        contrast_passed=contrast_passed,
        provenance_state=provenance_state,
        cover_note=cover_note,
        locked_slot_ids=locked_slot_ids,
        run_adjust_loop=run_adjust_loop,
    )
    return built_f, pdf_f, lint_f
