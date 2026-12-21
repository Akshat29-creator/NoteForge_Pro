"""Grounded, colorblind-safe SVG auto-chart generator (refuses any number absent from facts/table)."""

from __future__ import annotations

import html
import re
from typing import Any

# Okabe-Ito colorblind-safe palette
OKABE_ITO = ["#0072B2", "#E69F00", "#009E73", "#CC79A7", "#56B4E9", "#D55E00"]


def extract_numeric_table_series(md_table: str) -> dict[str, Any] | None:
    """Parse a Markdown pipe table and extract label + first numeric column if >= 3 numeric rows exist."""
    lines = [ln.strip() for ln in (md_table or "").strip().splitlines() if ln.strip().startswith("|")]
    if len(lines) < 5:  # header + sep + >=3 data rows
        return None
    headers = [c.strip() for c in lines[0].strip("|").split("|")]
    if len(headers) < 2:
        return None
    rows: list[tuple[str, float]] = []
    unit_hint = ""
    for row in lines[2:]:
        cols = [c.strip() for c in row.strip("|").split("|")]
        if len(cols) < 2:
            continue
        lbl = cols[0]
        m = re.match(r"^\s*\$?([\d,]+(?:\.\d+)?)\s*([a-zA-Z%/]*)\s*$", cols[1])
        if not m:
            continue
        val = float(m.group(1).replace(",", ""))
        if not unit_hint and m.group(2):
            unit_hint = m.group(2)
        rows.append((lbl, val))
    if len(rows) < 3:
        return None
    return {
        "x_label": headers[0],
        "y_label": headers[1] + (f" ({unit_hint})" if unit_hint and unit_hint not in headers[1] else ""),
        "unit": unit_hint,
        "points": rows,
    }


def build_grounded_chart_svg(
    *,
    title: str,
    points: list[tuple[str, float]],
    x_label: str,
    y_label: str,
    source_note: str,
    allowed_numbers: set[float] | None = None,
    palette: list[str] | None = None,
    bg: str = "#FFFFFF",
    ink: str = "#1F1E1D",
    muted: str = "#6B675F",
) -> dict[str, Any]:
    """Render a crisp, labeled, colorblind-safe horizontal/vertical SVG bar chart strictly from verified facts."""
    if len(points) < 3:
        return {"ok": False, "reason": "Requires at least 3 numeric rows to chart.", "svg": ""}
    if allowed_numbers is not None:
        ungrounded = [v for _, v in points if all(abs(v - a) > 1e-6 for a in allowed_numbers)]
        if ungrounded:
            return {"ok": False, "reason": f"Refused ungrounded chart value(s): {ungrounded[:4]}", "svg": ""}

    colors = palette or OKABE_ITO
    w, h = 640, 320
    pad_l, pad_r, pad_t, pad_b = 72, 24, 52, 68
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b
    max_v = max(v for _, v in points) or 1.0
    step = plot_w / len(points)
    bar_w = min(64.0, step * 0.62)

    parts = [
        f'<svg class="nf-chart-svg" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" role="img" aria-label="{html.escape(title)}">',
        f'<rect width="{w}" height="{h}" rx="10" fill="{bg}" stroke="#DDD4C4" stroke-width="1"/>',
        f'<text x="{pad_l}" y="28" font-family="Inter,Segoe UI,sans-serif" font-size="13" font-weight="700" fill="{ink}">{html.escape(title)}</text>',
    ]
    # 4 horizontal grid ticks
    for gi in range(5):
        frac = gi / 4.0
        yv = max_v * frac
        yy = pad_t + plot_h - plot_h * frac
        parts.append(f'<line x1="{pad_l}" y1="{yy:.1f}" x2="{w - pad_r}" y2="{yy:.1f}" stroke="#E5E0D5" stroke-width="1"/>')
        parts.append(f'<text x="{pad_l - 8}" y="{yy + 4:.1f}" text-anchor="end" font-family="Inter,sans-serif" font-size="10" fill="{muted}">{yv:g}</text>')

    for idx, (lbl, val) in enumerate(points):
        bh = (val / max_v) * plot_h
        bx = pad_l + idx * step + (step - bar_w) / 2.0
        by = pad_t + plot_h - bh
        col = colors[idx % len(colors)]
        parts.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" rx="4" fill="{col}"/>')
        parts.append(f'<text x="{bx + bar_w / 2:.1f}" y="{by - 5:.1f}" text-anchor="middle" font-family="Inter,sans-serif" font-size="10" font-weight="600" fill="{ink}">{val:g}</text>')
        parts.append(f'<text x="{bx + bar_w / 2:.1f}" y="{pad_t + plot_h + 18:.1f}" text-anchor="middle" font-family="Inter,sans-serif" font-size="10" fill="{ink}">{html.escape(lbl[:16])}</text>')

    # Axis labels + source note
    parts.append(f'<text x="{pad_l + plot_w / 2:.1f}" y="{h - 28}" text-anchor="middle" font-family="Inter,sans-serif" font-size="10.5" font-weight="600" fill="{muted}">{html.escape(x_label)}</text>')
    parts.append(f'<text x="16" y="{pad_t + plot_h / 2:.1f}" text-anchor="middle" transform="rotate(-90 16 {pad_t + plot_h / 2:.1f})" font-family="Inter,sans-serif" font-size="10.5" font-weight="600" fill="{muted}">{html.escape(y_label)}</text>')
    parts.append(f'<text x="{pad_l}" y="{h - 9}" font-family="Inter,sans-serif" font-size="9" fill="{muted}">Source: {html.escape(source_note)}</text>')
    parts.append("</svg>")
    return {"ok": True, "svg": "".join(parts), "point_count": len(points)}
