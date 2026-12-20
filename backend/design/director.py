"""Deterministic-first Auto Design Director reading config/design_rules.yaml."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from backend.config import CONFIG_DIR
from backend.render.themes import THEMES, get_theme

DESIGN_RULES_PATH = CONFIG_DIR / "design_rules.yaml"


def load_design_rules(path: Path | None = None) -> dict[str, Any]:
    p = path or DESIGN_RULES_PATH
    with p.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def direct_design(
    *,
    domain: str = "general",
    note_mode: str = "auto",
    word_count: int = 0,
    code_lines: int = 0,
    table_count: int = 0,
    equation_count: int = 0,
    diagram_count: int = 0,
    length_choice: str = "standard",
    target_pages: int | None = None,
    purpose: str = "deep_study",
    medium: str = "auto",  # "auto" | "screen" | "screen_dark" | "print" | "print_low_ink"
    accent_override: str | None = None,
    remembered_theme: str | None = None,
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Select optimal PDF theme, layout, code theme, density, cover style, reason & 2 alternatives."""
    rules_cfg = cfg or load_design_rules()
    th = rules_cfg.get("thresholds", {})
    code_heavy = code_lines >= int(th.get("code_heavy_lines", 25))
    diag_heavy = diagram_count >= int(th.get("diagram_heavy_count", 2))
    eq_heavy = equation_count >= int(th.get("equation_heavy_count", 4))

    chosen = "parchment"
    reason = "Parchment: warm book-like styling suits mixed study notes."
    alts = ["minimal_notion", "academic_ink"]

    if remembered_theme and remembered_theme in THEMES:
        chosen = remembered_theme
        reason = f"{THEMES[chosen]['name']}: using your saved preference for {domain.upper()}."
        alts = [t for t in ("parchment", "blueprint", "neural", "terminal") if t != chosen][:2]
    else:
        for rule in rules_cfg.get("rules", []):
            when = rule.get("when", {})
            matched = False
            if when.get("default"):
                matched = True
            elif when.get("medium") and when["medium"] == medium:
                matched = True
            elif when.get("domains") and domain.lower() in {d.lower() for d in when["domains"]}:
                matched = True
            elif when.get("or_code_heavy") and code_heavy:
                matched = True
            elif when.get("modes") and note_mode.lower() in {m.lower() for m in when["modes"]}:
                matched = True

            if matched:
                chosen = rule["theme"]
                alts = list(rule.get("alternatives") or [])[:2]
                # Craft concrete context-aware one-line reason
                if chosen == "codex" and diag_heavy:
                    reason = f"Codex: {domain.upper()} monograph with {diagram_count} architecture/technical diagrams."
                elif chosen == "codex" and equation_count > 0:
                    reason = f"Codex: {domain.upper()} notes with {equation_count} equations & waveform cover."
                elif chosen == "codex" and code_lines > 0:
                    reason = f"Codex: {domain.upper()} with {code_lines} lines of code, Big-O chips & dry-run traces."
                elif chosen == "blueprint" and diag_heavy:
                    reason = f"Blueprint: {domain.upper()} with {diagram_count} architecture/technical diagrams."
                elif chosen == "neural" and equation_count > 0:
                    reason = f"Neural: {domain.upper()} notes with {equation_count} equations & ML framing."
                elif chosen == "terminal" and code_lines > 0:
                    reason = f"Terminal: {domain.upper()} with {code_lines} lines of code & debugger traces."
                elif eq_heavy and chosen == "parchment":
                    chosen = "neural"
                    reason = f"Neural: math-heavy content ({equation_count} equations) benefits from clean formula boxes."
                    alts = ["academic_ink", "parchment"]
                elif word_count >= int(th.get("long_form_words", 2200)) and not code_heavy and not diag_heavy and chosen == "pastel_notebook":
                    chosen = "parchment"
                    reason = f"Parchment: long-form reading ({word_count:,} words) is calmer in warm serif."
                    alts = ["academic_ink", "minimal_notion"]
                else:
                    reason = str(rule.get("reason") or f"{THEMES[chosen]['name']}: best match for {domain}.")
                break

    # Decide layout & density (default is always single-flow "flowing" unless user explicitly asks for multi-col/cornell/interview)
    layout = "flowing"
    density = "comfortable"
    if note_mode == "cs_interview_card" or purpose == "interview":
        layout = "interview_card"
        density = "compact"
    elif note_mode == "cornell_notes":
        layout = "cornell"
    elif length_choice == "cheat_sheet" or note_mode in {"one_page_cheatsheet", "cs_cheat_sheet_merged"}:
        layout = "cheatsheet_3col" if (target_pages and target_pages <= 2) else "cheatsheet_2col"
        density = "dense"

    # Decide code block theme (light variant automatically when printing!)
    is_print = medium in {"print", "print_low_ink"}
    if chosen == "mono_press" or is_print:
        code_theme = "light"
    elif chosen in {"terminal", "midnight", "neural", "blueprint"}:
        code_theme = "dark"
    else:
        code_theme = "light" if chosen in {"parchment", "academic_ink", "minimal_notion"} else "dark"

    theme_meta = get_theme(chosen)
    alt_metas = [get_theme(a) for a in alts if a != chosen][:2]

    return {
        "theme": chosen,
        "theme_name": theme_meta["name"],
        "accent": accent_override or theme_meta["accent"],
        "layout": layout,
        "density": density,
        "code_theme": code_theme,
        "cover_style": theme_meta["cover_style"],
        "reason": reason,
        "alternatives": [
            {
                "id": a["id"],
                "name": a["name"],
                "swatch": a["swatch"],
                "tagline": a["tagline"],
                "print_warning": a.get("print_warning", False),
            }
            for a in alt_metas
        ],
        "chosen_meta": {
            "id": theme_meta["id"],
            "name": theme_meta["name"],
            "swatch": theme_meta["swatch"],
            "tagline": theme_meta["tagline"],
            "print_warning": theme_meta.get("print_warning", False),
        },
        "inputs_summary": {
            "domain": domain,
            "note_mode": note_mode,
            "word_count": word_count,
            "code_lines": code_lines,
            "table_count": table_count,
            "equation_count": equation_count,
            "diagram_count": diagram_count,
            "length_choice": length_choice,
            "purpose": purpose,
            "medium": medium,
        },
    }
