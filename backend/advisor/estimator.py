"""Config-driven Length Advisor estimator (reads config/length.yaml) + No-Padding rule."""

from __future__ import annotations

import math
from typing import Any

from backend.config import load_length_config


def _fmt_range(lo: float, hi: float, *, min_cap: int = 1, max_cap: int = 120) -> tuple[int, int, str]:
    r_lo = max(min_cap, min(max_cap, int(math.floor(lo))))
    r_hi = max(r_lo, min(max_cap, int(math.ceil(hi))))
    if r_lo == r_hi:
        return r_lo, r_hi, f"{r_lo} {'page' if r_lo == 1 else 'pages'}"
    return r_lo, r_hi, f"{r_lo}-{r_hi} pages"


def compute_supported_range(metrics: dict[str, Any], cfg: dict[str, Any]) -> tuple[int, int]:
    """Estimate honest maximum pages supported purely by the source without padding."""
    ss = cfg["source_support"]
    words = max(0, int(metrics.get("word_count", 0)))
    code_lines = int(metrics.get("code_lines", 0))
    images = int(metrics.get("uploaded_images", 0)) + int(metrics.get("diagrams_detected", 0))
    tables = int(metrics.get("tables", 0))
    topics = int(metrics.get("distinct_topics", 1))
    add = cfg["additives"]

    # Base honest text support + visual/code/table real estate
    element_pages = (
        images * float(add["per_image_or_diagram"])
        + (code_lines / float(add["code_lines_per_page"]))
        + tables * float(add["per_table"])
    )
    outline_credit = (
        topics * float(ss["outline_bonus_per_bullet_topic"])
        if metrics.get("input_type") == "short_outline"
        else 0.0
    )
    lo = (words / float(ss["words_per_page_max"])) + element_pages + outline_credit * 0.5
    hi = (words / float(ss["words_per_page_min"])) + element_pages + outline_credit
    # For short ~300-word outlines, honestly cap around 2-3 pages unless user opts in to expand!
    lo_i = max(1, int(math.floor(lo)))
    hi_i = max(lo_i, int(math.ceil(hi)))
    if metrics.get("input_type") == "short_outline" and words <= 450 and hi_i > 3:
        hi_i = 3
        lo_i = min(lo_i, 2)
    return lo_i, hi_i


def estimate_lengths(
    metrics: dict[str, Any],
    *,
    toggles: dict[str, bool] | None = None,
    requested_pages: int | None = None,
    remembered_choice: str | None = None,
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Produce all 3 selectable Length Advisor options, recommendation, and No-Padding evaluation."""
    config = cfg or load_length_config()
    opts_cfg = config["options"]
    add = config["additives"]
    rec_cfg = config["recommendation"]
    cs_heavy = metrics.get("cs_domain") in set(config.get("cs_heavy_domains", []))

    topics = max(1, int(metrics.get("distinct_topics", 1)))
    words = int(metrics.get("word_count", 0))
    code_lines = int(metrics.get("code_lines", 0))
    images = int(metrics.get("uploaded_images", 0)) + int(metrics.get("diagrams_detected", 0))
    tables = int(metrics.get("tables", 0))
    equations = int(metrics.get("equations", 0))

    # Element additives shared across options
    tog = toggles or {}
    def _calc_additives(defaults: dict[str, bool], option_key: str) -> float:
        inc_code = tog.get("code", defaults.get("code", True))
        inc_diag = tog.get("diagrams", defaults.get("diagrams", True))
        inc_iq = tog.get("interview_questions", defaults.get("interview_questions", False))
        inc_prac = tog.get("practice_problems", defaults.get("practice_problems", False))
        inc_gloss = tog.get("glossary", defaults.get("glossary", False))
        inc_cover = tog.get("cover_page", defaults.get("cover_page", False))
        extra = 0.0
        if inc_code:
            extra += code_lines / float(add["code_lines_per_page"])
        if inc_diag:
            extra += images * float(add["per_image_or_diagram"])
        extra += tables * float(add["per_table"])
        extra += equations * float(add.get("per_equation_dense", 0.04))
        if option_key != "cheat_sheet":
            if inc_cover:
                extra += float(add["cover_page"]) + float(add["toc_page"])
            if inc_gloss:
                extra += float(add["glossary_base"]) + topics * float(add["glossary_per_topic"])
            if inc_iq:
                extra += topics * float(add["interview_questions_per_topic"])
            if inc_prac:
                extra += topics * float(add["practice_problems_per_topic"])
        return extra

    # Cheat Sheet (0.3-0.5/topic, clamped 1..6)
    cs_c = opts_cfg["cheat_sheet"]
    cs_extra = _calc_additives(cs_c["include_defaults"], "cheat_sheet") * 0.45
    cs_lo, cs_hi, cs_label = _fmt_range(
        topics * cs_c["pages_per_topic_min"] + cs_extra,
        topics * cs_c["pages_per_topic_max"] + cs_extra,
        min_cap=int(cs_c["min_pages"]),
        max_cap=int(cs_c["max_pages"]),
    )

    # Standard (0.8-1.2/topic)
    st_c = opts_cfg["standard"]
    st_extra = _calc_additives(st_c["include_defaults"], "standard")
    st_lo, st_hi, st_label = _fmt_range(
        topics * st_c["pages_per_topic_min"] + st_extra,
        topics * st_c["pages_per_topic_max"] + st_extra,
        min_cap=int(st_c["min_pages"]),
        max_cap=int(st_c["max_pages"]),
    )

    # Deep Dive (1.8-2.5 CS-heavy, 1.2-1.8 theory)
    dd_c = opts_cfg["deep_dive"]
    dd_min_pt = dd_c["pages_per_topic_min_cs_heavy"] if cs_heavy else dd_c["pages_per_topic_min_theory"]
    dd_max_pt = dd_c["pages_per_topic_max_cs_heavy"] if cs_heavy else dd_c["pages_per_topic_max_theory"]
    dd_extra = _calc_additives(dd_c["include_defaults"], "deep_dive")
    dd_lo, dd_hi, dd_label = _fmt_range(
        topics * dd_min_pt + dd_extra,
        topics * dd_max_pt + dd_extra,
        min_cap=int(dd_c["min_pages"]),
        max_cap=int(dd_c["max_pages"]),
    )

    # Determine recommendation + honest reason
    if remembered_choice in {"cheat_sheet", "standard", "deep_dive"}:
        recommended = remembered_choice
        rec_reason = f"Matches your saved default for {metrics.get('cs_domain', 'this note type').upper()}."
    elif metrics.get("input_type") == "short_outline" or words <= int(rec_cfg["cheat_sheet_max_words"]):
        recommended = "cheat_sheet" if words < 320 else "standard"
        rec_reason = (
            f"The source is a compact {metrics['input_type'].replace('_', ' ')} (~{words} words) — "
            "keeping it tight avoids filler."
            if recommended == "cheat_sheet"
            else f"Standard fits because the outline supports crisp examples (~{words} words) without padding."
        )
    elif words >= int(rec_cfg["deep_dive_min_words"]) or code_lines >= int(rec_cfg["deep_dive_min_code_lines"]):
        recommended = "deep_dive"
        rec_reason = (
            f"Deep Dive fits because the source is rich ({words:,} words, {code_lines} code lines) "
            "and supports full walkthroughs, traces, and edge cases."
        )
    else:
        recommended = "standard"
        rec_reason = (
            "Standard fits because the source has enough detail for clean examples and diagrams, "
            "but not for full textbook derivations."
        )

    sup_lo, sup_hi = compute_supported_range(metrics, config)
    threshold = float(config["source_support"].get("no_padding_ratio_threshold", 1.25))
    no_padding_warning = None
    needs_expansion_opt_in = False
    if requested_pages is not None and requested_pages > sup_hi * threshold and requested_pages > sup_hi + 1:
        sup_label = f"{sup_lo}-{sup_hi}" if sup_lo != sup_hi else f"{sup_hi}"
        no_padding_warning = (
            f"Your input supports about {sup_label} pages. "
            f"For {requested_pages} pages I would need to add general knowledge."
        )
        needs_expansion_opt_in = True

    summary_parts = [f"{topics} {'topic' if topics == 1 else 'topics'}", f"~{words:,} words"]
    if code_blocks := int(metrics.get("code_blocks", 0)):
        summary_parts.append(f"{code_blocks} code {'block' if code_blocks == 1 else 'blocks'}")
    if int(metrics.get("uploaded_images", 0)):
        ni = int(metrics["uploaded_images"])
        summary_parts.append(f"{ni} {'image' if ni == 1 else 'images'}")
    if tables:
        summary_parts.append(f"{tables} {'table' if tables == 1 else 'tables'}")
    if equations:
        summary_parts.append(f"{equations} {'equation' if equations == 1 else 'equations'}")

    options = [
        {
            "key": "cheat_sheet",
            "label": cs_c["label"],
            "description": cs_c["description"],
            "min_pages": cs_lo,
            "max_pages": cs_hi,
            "range_label": cs_label,
            "layout": cs_c["layout"],
            "recommended": recommended == "cheat_sheet",
            "reason": rec_reason if recommended == "cheat_sheet" else None,
        },
        {
            "key": "standard",
            "label": st_c["label"],
            "description": st_c["description"],
            "min_pages": st_lo,
            "max_pages": st_hi,
            "range_label": st_label,
            "layout": st_c["layout"],
            "recommended": recommended == "standard",
            "reason": rec_reason if recommended == "standard" else None,
        },
        {
            "key": "deep_dive",
            "label": dd_c["label"],
            "description": dd_c["description"],
            "min_pages": dd_lo,
            "max_pages": dd_hi,
            "range_label": dd_label,
            "layout": dd_c["layout"],
            "recommended": recommended == "deep_dive",
            "reason": rec_reason if recommended == "deep_dive" else None,
        },
    ]

    # Tiny-input CLARIFY trigger (<15 words and no attached sources/images)
    no_files = int(metrics.get("uploaded_images", 0)) == 0 and int(metrics.get("code_blocks", 0)) == 0 and int(metrics.get("tables", 0)) == 0 and int(metrics.get("source_count", 0)) == 0
    clarify_required = words < 15 and no_files
    clarify_payload = (
        {
            "question": "Your prompt is brief. Which style of notes would you like?",
            "options": [
                {"id": "concept", "label": "Concept notes (recommended)", "mode": "cs_concept_explainer", "length_choice": "standard"},
                {"id": "hld", "label": "Full system design", "mode": "cs_hld", "length_choice": "standard"},
                {"id": "interview", "label": "Interview cheat sheet", "mode": "cs_interview_card", "length_choice": "cheat_sheet"},
            ],
        }
        if clarify_required
        else None
    )

    return {
        "summary_sentence": f"I found {', '.join(summary_parts)}.",
        "metrics": metrics,
        "options": options,
        "recommended": recommended,
        "recommended_reason": rec_reason,
        "supported_min_pages": sup_lo,
        "supported_max_pages": sup_hi,
        "no_padding_warning": no_padding_warning,
        "needs_expansion_opt_in": needs_expansion_opt_in,
        "tolerance_pct": int(config["adjustment"]["tolerance_pct"]),
        "cs_heavy": cs_heavy,
        "clarify_required": clarify_required,
        "clarify": clarify_payload,
    }


def evaluate_page_target_miss(
    target_min: int,
    target_max: int,
    actual_pages: int,
    *,
    tolerance_pct: int = 10,
) -> dict[str, Any]:
    """Compare authoritative pypdf actual page count against target range with ±10% tolerance."""
    lo_bound = target_min * (1 - tolerance_pct / 100.0)
    hi_bound = target_max * (1 + tolerance_pct / 100.0)
    label = f"{target_min}-{target_max} pages" if target_min != target_max else f"{target_min} pages"
    if actual_pages > hi_bound:
        action = "tighten"
    elif actual_pages < lo_bound:
        action = "expand"
    else:
        action = "ok"
    return {
        "target_min": target_min,
        "target_max": target_max,
        "actual_pages": actual_pages,
        "action": action,
        "summary": f"Target {label}, actual {actual_pages}",
        "within_tolerance": action == "ok",
    }
