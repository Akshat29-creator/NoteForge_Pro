"""WCAG AA contrast ratio checker, auto-fixer, and Okabe-Ito colorblind-safe palette."""

from __future__ import annotations

import colorsys
import re
from typing import Any

# Okabe-Ito colorblind-safe palette (distinguishable under protanopia, deuteranopia, tritanopia)
COLORBLIND_BIGO = {
    "green": ("#e0f2fe", "#075985", "#0284c7", "✓ "),   # Blue for fast O(1)
    "amber": ("#fef3c7", "#92400e", "#e69f00", "~ "),   # Orange/Amber for moderate
    "red": ("#fee2e2", "#7f1d1d", "#d55e00", "! "),     # Vermilion + ! for slow
}
COLORBLIND_CHART_PALETTE = [
    "#0072B2", "#E69F00", "#009E73", "#D55E00", "#56B4E9", "#CC79A7", "#F0E442",
]


def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if not re.fullmatch(r"[0-9a-fA-F]{6}", h):
        return (79, 70, 229)
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def rgb_to_hex(r: int, g: int, b: int) -> str:
    return f"#{max(0, min(255, r)):02x}{max(0, min(255, g)):02x}{max(0, min(255, b)):02x}"


def relative_luminance(hex_color: str) -> float:
    r, g, b = hex_to_rgb(hex_color)
    def _lin(c: int) -> float:
        s = c / 255.0
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def contrast_ratio(fg_hex: str, bg_hex: str) -> float:
    l1 = relative_luminance(fg_hex)
    l2 = relative_luminance(bg_hex)
    lighter, darker = (l1, l2) if l1 >= l2 else (l2, l1)
    return round((lighter + 0.05) / (darker + 0.05), 2)


def auto_fix_contrast(fg_hex: str, bg_hex: str, min_ratio: float = 4.5) -> dict[str, Any]:
    """Adjust foreground lightness deterministically until it meets WCAG AA min_ratio."""
    original = fg_hex
    ratio = contrast_ratio(fg_hex, bg_hex)
    if ratio >= min_ratio:
        return {
            "original": original,
            "fixed": fg_hex,
            "background": bg_hex,
            "ratio_before": ratio,
            "ratio_after": ratio,
            "was_fixed": False,
            "passes_aa": True,
        }

    bg_lum = relative_luminance(bg_hex)
    darken = bg_lum > 0.35  # Light bg -> darken fg; Dark bg -> lighten fg
    r, g, b = hex_to_rgb(fg_hex)
    h, lum, s = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
    best = fg_hex
    best_ratio = ratio
    for _ in range(40):
        lum = max(0.0, lum - 0.025) if darken else min(1.0, lum + 0.025)
        nr, ng, nb = colorsys.hls_to_rgb(h, lum, s)
        cand = rgb_to_hex(int(round(nr * 255)), int(round(ng * 255)), int(round(nb * 255)))
        cr = contrast_ratio(cand, bg_hex)
        if cr > best_ratio:
            best = cand
            best_ratio = cr
        if cr >= min_ratio:
            break

    return {
        "original": original,
        "fixed": best,
        "background": bg_hex,
        "ratio_before": ratio,
        "ratio_after": best_ratio,
        "was_fixed": best.lower() != original.lower(),
        "passes_aa": best_ratio >= min_ratio,
    }
