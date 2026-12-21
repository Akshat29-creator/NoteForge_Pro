"""Pure-Python publication-grade SVG generators for CS data structures (arrays, linked lists, trees, graphs)."""

from __future__ import annotations

import html
import json
import math
from typing import Any

DEFAULT_PALETTE: dict[str, str] = {
    "bg": "#FAF9F5",
    "card": "#FFFFFF",
    "surface": "#F3F0E8",
    "ink": "#1F1E1D",
    "muted": "#6B675F",
    "accent": "#C2532D",
    "accent2": "#2F6F55",
    "border": "#DDD4C4",
    "is_dark": "false",
}


def _pal(palette: dict[str, str] | None) -> dict[str, str]:
    p = dict(DEFAULT_PALETTE)
    if palette:
        for k, v in palette.items():
            if v is not None:
                p[k] = str(v)
    return p


def _svg_header(w: int, h: int, kind_label: str, title: str, p: dict[str, str], uid: str) -> list[str]:
    hdr_h = 34
    shadow_op = "0.28" if p["is_dark"] == "true" else "0.08"
    parts = [
        f'<svg class="nf-svg-ds" viewBox="0 0 {w} {h}" width="{min(w, 720)}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="{title or kind_label}">',
        f'<defs>'
        f'<filter id="dsSh_{uid}" x="-8%" y="-10%" width="116%" height="130%">'
        f'<feDropShadow dx="0" dy="2" stdDeviation="2.5" flood-color="#000000" flood-opacity="{shadow_op}"/>'
        f'</filter>'
        f'<marker id="dsArr_{uid}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">'
        f'<path d="M0 1 L10 5 L0 9 z" fill="{p["accent"]}"/></marker>'
        f'</defs>',
        f'<rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="14" fill="{p["card"]}" stroke="{p["border"]}" stroke-width="1.5"/>',
        f'<path d="M1 {hdr_h} H{w - 1}" stroke="{p["border"]}" stroke-width="1"/>',
        f'<rect x="12" y="8" width="{len(kind_label) * 6.8 + 18:.0f}" height="18" rx="9" fill="{p["accent"]}"/>',
        f'<text x="{12 + (len(kind_label) * 6.8 + 18) / 2:.1f}" y="20.5" text-anchor="middle" font-family="Inter,Segoe UI,sans-serif" font-size="9" font-weight="700" letter-spacing="0.06em" fill="#FFFFFF">{html.escape(kind_label)}</text>',
    ]
    if title:
        tx = 12 + (len(kind_label) * 6.8 + 18) + 12
        parts.append(
            f'<text x="{tx:.1f}" y="21" font-family="Inter,Segoe UI,sans-serif" font-size="11.5" font-weight="600" fill="{p["ink"]}">{title}</text>'
        )
    return parts


def render_svg_ds(spec_text: str, palette: dict[str, str] | None = None) -> str:
    """Turn a JSON spec into a crisp theme-matched inline SVG diagram. Falls back safely on invalid input."""
    try:
        spec = json.loads(spec_text.strip())
    except Exception as exc:
        return f'<div class="nf-ds-fallback">Data structure diagram spec error: {html.escape(str(exc))}</div>'

    p = _pal(palette)
    kind = str(spec.get("type", "array")).lower()
    title = html.escape(str(spec.get("title", "")))
    uid = f"{abs(hash(spec_text)) % 99999}"
    if kind == "array":
        return _svg_array(spec, title, p, uid)
    if kind == "linked_list":
        return _svg_linked_list(spec, title, p, uid)
    if kind == "tree":
        return _svg_tree(spec, title, p, uid)
    if kind == "graph":
        return _svg_graph(spec, title, p, uid)
    if kind == "comparison":
        return _svg_comparison(spec, title, p, uid)
    if kind == "sliding_window":
        return _svg_sliding_window(spec, title, p, uid)
    if kind == "dp_table":
        return _svg_dp_table(spec, title, p, uid)
    if kind == "stack_queue":
        return _svg_stack_queue(spec, title, p, uid)
    if kind == "concept_flow":
        return _svg_concept_flow(spec, title, p, uid)
    return f'<div class="nf-ds-fallback">Unsupported diagram type: {html.escape(kind)}</div>'


def _svg_array(spec: dict[str, Any], title: str, p: dict[str, str], uid: str) -> str:
    values = spec.get("values") or []
    highlights = {int(i) for i in (spec.get("highlight") or []) if str(i).isdigit()}
    pointers: dict[str, int] = spec.get("pointers") or {}
    cell_w, gap, pad_x = 60, 9, 26
    w = max(320, pad_x * 2 + len(values) * (cell_w + gap) - gap)
    h = 166 if pointers else 132
    top_y = 54

    parts = _svg_header(w, h, "ARRAY", title, p, uid)
    for idx, val in enumerate(values):
        x = pad_x + idx * (cell_w + gap)
        is_hl = idx in highlights
        fill = p["accent2"] if is_hl else p["surface"]
        stroke = p["accent2"] if is_hl else p["accent"]
        tcol = "#FFFFFF" if is_hl else p["ink"]
        parts.append(
            f'<rect x="{x}" y="{top_y}" width="{cell_w}" height="48" rx="10" fill="{fill}" stroke="{stroke}" stroke-width="1.8" filter="url(#dsSh_{uid})"/>'
        )
        parts.append(
            f'<text x="{x + cell_w / 2}" y="{top_y + 29}" text-anchor="middle" font-family="JetBrains Mono,Consolas,monospace" font-size="14.5" font-weight="700" fill="{tcol}">{html.escape(str(val))}</text>'
        )
        parts.append(
            f'<text x="{x + cell_w / 2}" y="{top_y + 65}" text-anchor="middle" font-family="JetBrains Mono,Consolas,monospace" font-size="10.5" fill="{p["muted"]}">[{idx}]</text>'
        )

    ptr_grouped: dict[int, list[str]] = {}
    for name, idx in pointers.items():
        if isinstance(idx, int) and 0 <= idx < len(values):
            ptr_grouped.setdefault(idx, []).append(str(name))
    for idx, names in ptr_grouped.items():
        px = pad_x + idx * (cell_w + gap) + cell_w / 2
        label = ", ".join(names)
        parts.append(
            f'<path d="M{px} {top_y + 82} L{px} {top_y + 70}" stroke="{p["accent"]}" stroke-width="1.8" marker-end="url(#dsArr_{uid})"/>'
        )
        parts.append(
            f'<text x="{px}" y="{top_y + 98}" text-anchor="middle" font-family="JetBrains Mono,Consolas,monospace" font-size="10.5" font-weight="700" fill="{p["accent"]}">{html.escape(label)}</text>'
        )
    parts.append("</svg>")
    return "".join(parts)


def _svg_linked_list(spec: dict[str, Any], title: str, p: dict[str, str], uid: str) -> str:
    values = spec.get("values") or []
    doubly = bool(spec.get("doubly", False))
    box_w, box_h, gap, pad_x = 74, 44, 34, 24
    w = max(360, pad_x * 2 + (len(values) + 1) * (box_w + gap))
    h = 122
    y = 54

    parts = _svg_header(w, h, "DOUBLY LIST" if doubly else "LINKED LIST", title, p, uid)
    for idx, val in enumerate(values):
        x = pad_x + idx * (box_w + gap)
        parts.append(
            f'<rect x="{x}" y="{y}" width="{box_w}" height="{box_h}" rx="10" fill="{p["surface"]}" stroke="{p["accent"]}" stroke-width="1.8" filter="url(#dsSh_{uid})"/>'
        )
        parts.append(f'<line x1="{x + box_w - 22}" y1="{y + 2}" x2="{x + box_w - 22}" y2="{y + box_h - 2}" stroke="{p["border"]}" stroke-width="1.4"/>')
        parts.append(
            f'<text x="{x + (box_w - 22) / 2}" y="{y + 27}" text-anchor="middle" font-family="JetBrains Mono,Consolas,monospace" font-size="14" font-weight="700" fill="{p["ink"]}">{html.escape(str(val))}</text>'
        )
        parts.append(f'<circle cx="{x + box_w - 11}" cy="{y + box_h / 2}" r="3.4" fill="{p["accent"]}"/>')
        ax1, ax2 = x + box_w - 6, x + box_w + gap - 2
        if doubly and idx < len(values) - 1:
            parts.append(f'<line x1="{ax1}" y1="{y + 15}" x2="{ax2}" y2="{y + 15}" stroke="{p["accent"]}" stroke-width="1.9" marker-end="url(#dsArr_{uid})"/>')
            parts.append(f'<line x1="{ax2}" y1="{y + 30}" x2="{ax1}" y2="{y + 30}" stroke="{p["accent2"]}" stroke-width="1.9" marker-end="url(#dsArr_{uid})"/>')
        else:
            parts.append(f'<line x1="{ax1}" y1="{y + box_h / 2}" x2="{ax2}" y2="{y + box_h / 2}" stroke="{p["accent"]}" stroke-width="1.9" marker-end="url(#dsArr_{uid})"/>')

    null_x = pad_x + len(values) * (box_w + gap)
    parts.append(f'<rect x="{null_x}" y="{y + 7}" width="54" height="30" rx="8" fill="#FEE2E2" stroke="#DC2626" stroke-width="1.4"/>')
    parts.append(f'<text x="{null_x + 27}" y="{y + 26}" text-anchor="middle" font-family="JetBrains Mono,Consolas,monospace" font-size="10.5" font-weight="700" fill="#991B1B">NULL</text>')
    parts.append("</svg>")
    return "".join(parts)


def _svg_tree(spec: dict[str, Any], title: str, p: dict[str, str], uid: str) -> str:
    nodes = spec.get("values") or []
    highlights = {str(x) for x in (spec.get("highlight") or [])}
    if not nodes:
        return '<div class="nf-ds-fallback">Empty tree</div>'
    levels = int(math.floor(math.log2(len(nodes)))) + 1
    w = max(390, (2**levels) * 48)
    h = 68 + levels * 72
    coords: dict[int, tuple[float, float]] = {}

    for idx, val in enumerate(nodes):
        if val is None:
            continue
        lvl = int(math.floor(math.log2(idx + 1)))
        pos_in_lvl = idx - (2**lvl - 1)
        slots = 2**lvl
        tx = (w / (slots + 1)) * (pos_in_lvl + 1)
        ty = 66 + lvl * 68
        coords[idx] = (tx, ty)

    parts = _svg_header(w, h, "TREE", title, p, uid)
    # Smooth cubic Bezier edges!
    for idx, (ex, ey) in coords.items():
        for child_idx in (2 * idx + 1, 2 * idx + 2):
            if child_idx in coords:
                cx, cy = coords[child_idx]
                mid_y = (ey + cy) / 2
                parts.append(
                    f'<path d="M{ex:.1f} {ey:.1f} C{ex:.1f} {mid_y:.1f}, {cx:.1f} {mid_y:.1f}, {cx:.1f} {cy:.1f}" fill="none" stroke="{p["border"]}" stroke-width="2.2"/>'
                )

    for idx, (nx, ny) in coords.items():
        val = str(nodes[idx])
        is_hl = val in highlights or str(idx) in highlights
        fill = p["accent2"] if is_hl else p["accent"]
        parts.append(f'<circle cx="{nx:.1f}" cy="{ny:.1f}" r="20" fill="{fill}" stroke="{p["card"]}" stroke-width="2.4" filter="url(#dsSh_{uid})"/>')
        parts.append(
            f'<text x="{nx:.1f}" y="{ny + 5:.1f}" text-anchor="middle" font-family="JetBrains Mono,Consolas,monospace" font-size="13" font-weight="700" fill="#FFFFFF">{html.escape(val)}</text>'
        )
    parts.append("</svg>")
    return "".join(parts)


def _svg_graph(spec: dict[str, Any], title: str, p: dict[str, str], uid: str) -> str:
    nodes = spec.get("nodes") or []
    edges = spec.get("edges") or []
    directed = bool(spec.get("directed", False))
    if not nodes:
        return '<div class="nf-ds-fallback">Empty graph</div>'
    w, h = 480, 290
    cx, cy, r = w / 2, (h + 36) / 2, 92
    pos: dict[str, tuple[float, float]] = {}
    for i, n in enumerate(nodes):
        angle = -math.pi / 2 + (2 * math.pi * i) / len(nodes)
        pos[str(n)] = (cx + r * math.cos(angle), cy + r * math.sin(angle))

    parts = _svg_header(w, h, "DIRECTED GRAPH" if directed else "GRAPH", title, p, uid)
    for edge in edges:
        if len(edge) < 2:
            continue
        u, v = str(edge[0]), str(edge[1])
        wt = edge[2] if len(edge) > 2 else None
        if u not in pos or v not in pos:
            continue
        x1, y1 = pos[u]
        x2, y2 = pos[v]
        dx, dy = x2 - x1, y2 - y1
        dist = max(1.0, math.hypot(dx, dy))
        sx, sy = x1 + (dx / dist) * 20, y1 + (dy / dist) * 20
        ex, ey = x2 - (dx / dist) * 22, y2 - (dy / dist) * 22
        marker = f' marker-end="url(#dsArr_{uid})"' if directed else ""
        parts.append(f'<line x1="{sx:.1f}" y1="{sy:.1f}" x2="{ex:.1f}" y2="{ey:.1f}" stroke="{p["muted"]}" stroke-width="2"{marker}/>')
        if wt is not None:
            mx, my = (sx + ex) / 2, (sy + ey) / 2
            parts.append(f'<rect x="{mx - 12:.1f}" y="{my - 9:.1f}" width="24" height="17" rx="5" fill="{p["card"]}" stroke="{p["border"]}" stroke-width="1"/>')
            parts.append(f'<text x="{mx:.1f}" y="{my + 3.5:.1f}" text-anchor="middle" font-family="JetBrains Mono,Consolas,monospace" font-size="10" font-weight="700" fill="{p["accent"]}">{html.escape(str(wt))}</text>')

    for n, (x, y) in pos.items():
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="19" fill="{p["surface"]}" stroke="{p["accent"]}" stroke-width="2.2" filter="url(#dsSh_{uid})"/>')
        parts.append(
            f'<text x="{x:.1f}" y="{y + 5:.1f}" text-anchor="middle" font-family="JetBrains Mono,Consolas,monospace" font-size="13" font-weight="700" fill="{p["ink"]}">{html.escape(n)}</text>'
        )
    parts.append("</svg>")
    return "".join(parts)


def _wrap_text(text: str, max_chars: int = 24) -> list[str]:
    words = str(text or "").split()
    lines: list[str] = []
    cur = ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > max_chars:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        lines.append(cur)
    return lines[:3] or [""]

def _svg_comparison(spec: dict[str, Any], title: str, p: dict[str, str], uid: str) -> str:
    """Side-by-side textbook comparison cards with crisp labels, badges, steps & summary pill."""
    left = spec.get("left") or {}
    right = spec.get("right") or {}
    w, h = 700, 232
    card_w, gap, pad_x = 320, 24, 18
    parts = _svg_header(w, h, "COMPARISON", title, p, uid)

    for idx, (side, col) in enumerate([(left, p["accent"]), (right, p["accent2"])]):
        x = pad_x + idx * (card_w + gap)
        y = 48
        ch = 166
        heading = html.escape(str(side.get("title") or ("Option A" if idx == 0 else "Option B"))[:34])
        badge = html.escape(str(side.get("badge") or "")[:18])
        steps = [str(s) for s in (side.get("points") or side.get("steps") or [])][:4]
        foot = html.escape(str(side.get("summary") or "")[:40])

        parts.append(
            f'<rect x="{x}" y="{y}" width="{card_w}" height="{ch}" rx="12" fill="{p["surface"]}" stroke="{col}" stroke-width="1.8" filter="url(#dsSh_{uid})"/>'
        )
        parts.append(f'<rect x="{x}" y="{y}" width="{card_w}" height="32" rx="12" fill="{col}"/>')
        parts.append(f'<rect x="{x}" y="{y + 18}" width="{card_w}" height="14" fill="{col}"/>')
        parts.append(
            f'<text x="{x + 14}" y="{y + 21}" font-family="Inter,Segoe UI,sans-serif" font-size="11.5" font-weight="700" fill="#FFFFFF">{heading}</text>'
        )
        if badge:
            bw = max(46, len(badge) * 6.4 + 14)
            parts.append(f'<rect x="{x + card_w - bw - 10}" y="{y + 7}" width="{bw:.0f}" height="18" rx="9" fill="#FFFFFF" fill-opacity="0.22"/>')
            parts.append(
                f'<text x="{x + card_w - bw / 2 - 10:.1f}" y="{y + 19.5}" text-anchor="middle" font-family="JetBrains Mono,Consolas,monospace" font-size="9.5" font-weight="700" fill="#FFFFFF">{badge}</text>'
            )
        sy = y + 52
        for si, st_txt in enumerate(steps):
            parts.append(f'<circle cx="{x + 18}" cy="{sy - 4}" r="6.5" fill="{col}" fill-opacity="0.16"/>')
            parts.append(f'<text x="{x + 18}" y="{sy - 0.5}" text-anchor="middle" font-family="Inter,Segoe UI,sans-serif" font-size="8.5" font-weight="800" fill="{col}">{si + 1}</text>')
            parts.append(f'<text x="{x + 31}" y="{sy}" font-family="Inter,Segoe UI,sans-serif" font-size="10.5" fill="{p["ink"]}">{html.escape(st_txt[:42])}</text>')
            sy += 24
        if foot:
            parts.append(f'<rect x="{x + 12}" y="{y + ch - 28}" width="{card_w - 24}" height="20" rx="6" fill="{p["card"]}" stroke="{p["border"]}" stroke-width="1"/>')
            parts.append(f'<text x="{x + card_w / 2}" y="{y + ch - 14.5}" text-anchor="middle" font-family="JetBrains Mono,Consolas,monospace" font-size="9.5" font-weight="700" fill="{col}">{foot}</text>')

    parts.append(
        f'<text x="{w / 2}" y="136" text-anchor="middle" font-family="Inter,Segoe UI,sans-serif" font-size="11" font-weight="900" fill="{p["muted"]}">VS</text>'
    )
    parts.append("</svg>")
    return "".join(parts)

def _svg_sliding_window(spec: dict[str, Any], title: str, p: dict[str, str], uid: str) -> str:
    """Crisp array strip with shaded active window [L..R] and step annotation."""
    values = spec.get("values") or [2, 1, 5, 1, 3, 2]
    l_idx = int(spec.get("left", spec.get("l", 0)))
    r_idx = int(spec.get("right", spec.get("r", min(2, len(values) - 1))))
    l_idx = max(0, min(l_idx, len(values) - 1))
    r_idx = max(l_idx, min(r_idx, len(values) - 1))
    note = html.escape(str(spec.get("note") or f"Active window [{l_idx}..{r_idx}]"))

    cell_w, gap, pad_x = 60, 8, 28
    w = max(380, pad_x * 2 + len(values) * (cell_w + gap) - gap)
    h = 200
    top_y = 66
    parts = _svg_header(w, h, "SLIDING WINDOW", title, p, uid)

    wx = pad_x + l_idx * (cell_w + gap) - 6
    ww = (r_idx - l_idx + 1) * (cell_w + gap) - gap + 12
    parts.append(
        f'<rect x="{wx}" y="{top_y - 12}" width="{ww}" height="86" rx="12" fill="{p["accent2"]}" fill-opacity="0.14" stroke="{p["accent2"]}" stroke-width="2" stroke-dasharray="5 3"/>'
    )
    parts.append(
        f'<text x="{wx + ww / 2}" y="{top_y - 18}" text-anchor="middle" font-family="JetBrains Mono,Consolas,monospace" font-size="9.5" font-weight="700" fill="{p["accent2"]}">window [{l_idx}..{r_idx}]</text>'
    )
    for idx, val in enumerate(values):
        x = pad_x + idx * (cell_w + gap)
        in_win = l_idx <= idx <= r_idx
        fill = p["accent2"] if in_win else p["surface"]
        stroke = p["accent2"] if in_win else p["border"]
        tcol = "#FFFFFF" if in_win else p["ink"]
        parts.append(f'<rect x="{x}" y="{top_y}" width="{cell_w}" height="46" rx="9" fill="{fill}" stroke="{stroke}" stroke-width="1.6"/>')
        parts.append(f'<text x="{x + cell_w / 2}" y="{top_y + 28}" text-anchor="middle" font-family="JetBrains Mono,Consolas,monospace" font-size="14" font-weight="700" fill="{tcol}">{html.escape(str(val))}</text>')
        parts.append(f'<text x="{x + cell_w / 2}" y="{top_y + 62}" text-anchor="middle" font-family="JetBrains Mono,Consolas,monospace" font-size="10" fill="{p["muted"]}">[{idx}]</text>')

    lx = pad_x + l_idx * (cell_w + gap) + cell_w / 2
    rx = pad_x + r_idx * (cell_w + gap) + cell_w / 2
    parts.append(f'<text x="{lx}" y="{top_y + 92}" text-anchor="middle" font-family="JetBrains Mono,Consolas,monospace" font-size="10.5" font-weight="800" fill="{p["accent"]}">L={l_idx}</text>')
    parts.append(f'<text x="{rx}" y="{top_y + 92}" text-anchor="middle" font-family="JetBrains Mono,Consolas,monospace" font-size="10.5" font-weight="800" fill="{p["accent"]}">R={r_idx}</text>')
    parts.append(f'<rect x="{pad_x}" y="{top_y + 102}" width="{w - pad_x * 2}" height="22" rx="6" fill="{p["surface"]}" stroke="{p["border"]}"/>')
    parts.append(f'<text x="{w / 2}" y="{top_y + 116.5}" text-anchor="middle" font-family="Inter,Segoe UI,sans-serif" font-size="10" font-weight="600" fill="{p["ink"]}">{note[:74]}</text>')
    parts.append("</svg>")
    return "".join(parts)

def _svg_dp_table(spec: dict[str, Any], title: str, p: dict[str, str], uid: str) -> str:
    """Annotated 1D DP memoization/tabulation table with base cases and recurrence note."""
    values = spec.get("values") or [0, 1, 1, 2, 3, 5, 8]
    labels = spec.get("labels") or [f"dp[{i}]" for i in range(len(values))]
    base_idxs = {int(i) for i in (spec.get("base") or [0, 1]) if str(i).isdigit()}
    hl_idx = spec.get("highlight")
    hl_set = {int(i) for i in (hl_idx if isinstance(hl_idx, list) else ([hl_idx] if hl_idx is not None else [])) if str(i).isdigit()}
    formula = html.escape(str(spec.get("formula") or ""))

    cell_w, gap, pad_x = 64, 6, 26
    w = max(420, pad_x * 2 + len(values) * (cell_w + gap) - gap)
    h = 178 if formula else 150
    top_y = 60
    parts = _svg_header(w, h, "DP TABLE", title, p, uid)

    for idx, val in enumerate(values):
        x = pad_x + idx * (cell_w + gap)
        is_hl = idx in hl_set
        is_base = idx in base_idxs
        fill = p["accent"] if is_hl else (p["accent2"] if is_base else p["surface"])
        stroke = fill if (is_hl or is_base) else p["border"]
        tcol = "#FFFFFF" if (is_hl or is_base) else p["ink"]
        lbl = str(labels[idx]) if idx < len(labels) else f"[{idx}]"
        parts.append(f'<text x="{x + cell_w / 2}" y="{top_y - 6}" text-anchor="middle" font-family="JetBrains Mono,Consolas,monospace" font-size="9.5" fill="{p["muted"]}">{html.escape(lbl)}</text>')
        parts.append(f'<rect x="{x}" y="{top_y}" width="{cell_w}" height="44" rx="9" fill="{fill}" stroke="{stroke}" stroke-width="1.6"/>')
        parts.append(f'<text x="{x + cell_w / 2}" y="{top_y + 27}" text-anchor="middle" font-family="JetBrains Mono,Consolas,monospace" font-size="14" font-weight="700" fill="{tcol}">{html.escape(str(val))}</text>')
        if is_base:
            parts.append(f'<text x="{x + cell_w / 2}" y="{top_y + 58}" text-anchor="middle" font-family="Inter,Segoe UI,sans-serif" font-size="8.5" font-weight="700" fill="{p["accent2"]}">base</text>')
        elif is_hl:
            parts.append(f'<text x="{x + cell_w / 2}" y="{top_y + 58}" text-anchor="middle" font-family="Inter,Segoe UI,sans-serif" font-size="8.5" font-weight="700" fill="{p["accent"]}">current</text>')

    if formula:
        parts.append(f'<rect x="{pad_x}" y="{top_y + 72}" width="{w - pad_x * 2}" height="24" rx="7" fill="{p["surface"]}" stroke="{p["accent"]}" stroke-width="1.2"/>')
        parts.append(f'<text x="{w / 2}" y="{top_y + 88}" text-anchor="middle" font-family="JetBrains Mono,Consolas,monospace" font-size="10.5" font-weight="700" fill="{p["ink"]}">{formula[:64]}</text>')
    parts.append("</svg>")
    return "".join(parts)

def _svg_stack_queue(spec: dict[str, Any], title: str, p: dict[str, str], uid: str) -> str:
    """Visual LIFO Stack vs FIFO Queue side-by-side textbook schematic."""
    stack_vals = [str(v) for v in (spec.get("stack") or ["C", "B", "A"])][:4]
    queue_vals = [str(v) for v in (spec.get("queue") or ["A", "B", "C"])][:4]
    w, h = 680, 214
    parts = _svg_header(w, h, "STACK VS QUEUE", title, p, uid)

    # Left: Stack (LIFO)
    sx, sy = 76, 54
    parts.append(f'<text x="{sx + 70}" y="{sy}" text-anchor="middle" font-family="Inter,Segoe UI,sans-serif" font-size="11.5" font-weight="700" fill="{p["accent"]}">Stack (LIFO — DFS)</text>')
    parts.append(f'<path d="M{sx + 20} {sy + 14} V{sy + 132} H{sx + 120} V{sy + 14}" fill="none" stroke="{p["accent"]}" stroke-width="2.2"/>')
    for i, v in enumerate(stack_vals):
        by = sy + 132 - (i + 1) * 28 + 3
        is_top = i == len(stack_vals) - 1
        parts.append(f'<rect x="{sx + 27}" y="{by}" width="86" height="23" rx="6" fill="{p["accent"] if is_top else p["surface"]}" stroke="{p["accent"]}" stroke-width="1.3"/>')
        parts.append(f'<text x="{sx + 70}" y="{by + 15.5}" text-anchor="middle" font-family="JetBrains Mono,Consolas,monospace" font-size="11.5" font-weight="700" fill="{"#FFFFFF" if is_top else p["ink"]}">{html.escape(v[:8])}</text>')
    parts.append(f'<text x="{sx + 165}" y="{sy + 48}" font-family="Inter,Segoe UI,sans-serif" font-size="9.5" font-weight="700" fill="{p["accent"]}">← push / pop</text>')

    # Divider
    parts.append(f'<line x1="335" y1="50" x2="335" y2="196" stroke="{p["border"]}" stroke-dasharray="4 4"/>')

    # Right: Queue (FIFO)
    qx, qy = 374, 54
    parts.append(f'<text x="{qx + 130}" y="{qy}" text-anchor="middle" font-family="Inter,Segoe UI,sans-serif" font-size="11.5" font-weight="700" fill="{p["accent2"]}">Queue (FIFO — BFS)</text>')
    parts.append(f'<line x1="{qx + 22}" y1="{qy + 46}" x2="{qx + 240}" y2="{qy + 46}" stroke="{p["accent2"]}" stroke-width="2.2"/>')
    parts.append(f'<line x1="{qx + 22}" y1="{qy + 96}" x2="{qx + 240}" y2="{qy + 96}" stroke="{p["accent2"]}" stroke-width="2.2"/>')
    for i, v in enumerate(queue_vals):
        bx = qx + 30 + i * 52
        is_front = i == 0
        parts.append(f'<rect x="{bx}" y="{qy + 52}" width="44" height="38" rx="7" fill="{p["accent2"] if is_front else p["surface"]}" stroke="{p["accent2"]}" stroke-width="1.3"/>')
        parts.append(f'<text x="{bx + 22}" y="{qy + 75}" text-anchor="middle" font-family="JetBrains Mono,Consolas,monospace" font-size="11.5" font-weight="700" fill="{"#FFFFFF" if is_front else p["ink"]}">{html.escape(v[:5])}</text>')
    parts.append(f'<text x="{qx + 30}" y="{qy + 118}" font-family="Inter,Segoe UI,sans-serif" font-size="9.5" font-weight="700" fill="{p["accent2"]}">← dequeue (front)</text>')
    parts.append(f'<text x="{qx + 150}" y="{qy + 118}" font-family="Inter,Segoe UI,sans-serif" font-size="9.5" font-weight="700" fill="{p["muted"]}">enqueue (back) ←</text>')
    parts.append("</svg>")
    return "".join(parts)

def _svg_concept_flow(spec: dict[str, Any], title: str, p: dict[str, str], uid: str) -> str:
    """Clean 3-to-5 step horizontal process diagram with crisp labels & subtitles."""
    steps = list(spec.get("steps") or [])[:5]
    if not steps:
        return '<div class="nf-ds-fallback">Empty concept flow</div>'
    box_w, gap, pad_x = 122, 26, 20
    w = max(440, pad_x * 2 + len(steps) * box_w + (len(steps) - 1) * gap)
    h = 152
    parts = _svg_header(w, h, "STEP FLOW", title, p, uid)
    for i, st in enumerate(steps):
        if isinstance(st, str):
            st_title, st_sub = st, ""
        else:
            st_title = str(st.get("label") or st.get("title") or f"Step {i + 1}")
            st_sub = str(st.get("sub") or st.get("detail") or "")
        x = pad_x + i * (box_w + gap)
        y = 54
        col = p["accent"] if i % 2 == 0 else p["accent2"]
        parts.append(f'<rect x="{x}" y="{y}" width="{box_w}" height="74" rx="11" fill="{p["surface"]}" stroke="{col}" stroke-width="1.8" filter="url(#dsSh_{uid})"/>')
        parts.append(f'<circle cx="{x + 16}" cy="{y + 16}" r="8.5" fill="{col}"/>')
        parts.append(f'<text x="{x + 16}" y="{y + 19.5}" text-anchor="middle" font-family="Inter,Segoe UI,sans-serif" font-size="9.5" font-weight="800" fill="#FFFFFF">{i + 1}</text>')
        tlines = _wrap_text(st_title, 15)[:2]
        for li, ln in enumerate(tlines):
            parts.append(f'<text x="{x + box_w / 2}" y="{y + 39 + li * 13}" text-anchor="middle" font-family="Inter,Segoe UI,sans-serif" font-size="10.2" font-weight="700" fill="{p["ink"]}">{html.escape(ln)}</text>')
        if st_sub:
            parts.append(f'<text x="{x + box_w / 2}" y="{y + 66}" text-anchor="middle" font-family="JetBrains Mono,Consolas,monospace" font-size="8.6" fill="{p["muted"]}">{html.escape(st_sub[:18])}</text>')
        if i < len(steps) - 1:
            ax1 = x + box_w + 3
            ax2 = x + box_w + gap - 3
            parts.append(f'<line x1="{ax1}" y1="{y + 37}" x2="{ax2}" y2="{y + 37}" stroke="{p["accent"]}" stroke-width="2" marker-end="url(#dsArr_{uid})"/>')
    parts.append("</svg>")
    return "".join(parts)
