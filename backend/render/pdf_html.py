"""Transforms NoteForge Markdown + local images into magazine-quality self-contained HTML for PDF export."""

from __future__ import annotations

import base64
import html
import mimetypes
import re
from datetime import datetime
from pathlib import Path
from typing import Any

import markdown as md_lib
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import TextLexer, get_lexer_by_name
from pygments.util import ClassNotFound

from backend.config import ROOT_DIR
from backend.render.contrast import COLORBLIND_BIGO, COLORBLIND_CHART_PALETTE, auto_fix_contrast
from backend.render.extras import (
    build_formula_sheet_html,
    build_key_dates_html,
    build_qr_card_html,
    build_selftest_and_answers_html,
    build_srs_schedule_html,
    build_top_ten_html,
)
from backend.render.mermaid_sanitize import sanitize_mermaid_code
from backend.render.svg_ds import render_svg_ds
from backend.render.theme_css import cover_svg_motif, local_font_faces_css, structural_theme_css
from backend.render.themes import get_theme

KATEX_DIST = ROOT_DIR / "frontend" / "node_modules" / "katex" / "dist"
MERMAID_JS = ROOT_DIR / "frontend" / "node_modules" / "mermaid" / "dist" / "mermaid.min.js"
CHART_JS = ROOT_DIR / "frontend" / "node_modules" / "chart.js" / "dist" / "chart.umd.js"


def _strip_accidental_prose_indent(md_text: str) -> str:
    """Prevent 4-space indented LLM prose (e.g. '    *Conclusion:* ...') from turning into wide <pre><code> blocks."""
    out: list[str] = []
    in_fence = False
    for line in md_text.splitlines():
        st = line.strip()
        if st.startswith("```"):
            in_fence = not in_fence
            out.append(line)
            continue
        if in_fence:
            out.append(line)
            continue
        # Only dedent 4+ space indented prose/italic/bold lines (preserve nested list bullets & real code fences)
        if re.match(r"^[ \t]{4,}(\*[^*\s]|\*\*|Note:|Conclusion:|Answer:|Mitigation:|Tip:|Example:|\(|[A-Z][a-z])", line):
            out.append(line.lstrip())
        else:
            out.append(line)
    return "\n".join(out)


def normalize_markdown_callouts(md_text: str) -> str:
    """Fix single-line '# Title > **TL;DR:**', multi-line empty TL;DR leaders, empty ::: callouts, and indented prose."""
    text = (md_text or "").replace("\r\n", "\n")
    text = _strip_accidental_prose_indent(text)
    # 1. Split accidental '# Title > **TL;DR:** ...' onto H1 + blockquote
    text = re.sub(
        r"^(#\s+[^\n>]+?)\s+>\s*(\*{0,2}TL;?DR:?\*{0,2})",
        r"\1\n\n> \2",
        text,
        flags=re.MULTILINE | re.IGNORECASE,
    )
    # 2. Merge '> **TL;DR:**\nnext plain line' into a single non-empty blockquote
    text = re.sub(
        r"^(>\s*\*{0,2}TL;?DR:?\*{0,2})\s*\n(?!>|\s*#|```|:::|\s*$)([^\n]+)",
        r"\1 \2",
        text,
        flags=re.MULTILINE | re.IGNORECASE,
    )
    # 3. Drop completely empty callout blocks ::: type\n:::
    text = re.sub(r":::\s*[a-zA-Z0-9_-]+\s*\n\s*:::\s*\n?", "", text)
    # 4. Drop empty standalone '> **TL;DR:**' lines followed by blank/EOF
    text = re.sub(r"^>\s*\*{0,2}TL;?DR:?\*{0,2}\s*$", "", text, flags=re.MULTILINE | re.IGNORECASE)
    # 5. Convert inline / backtick-wrapped callouts like '`::: definition` Body text.`' into real ::: blocks!
    out_lines: list[str] = []
    in_fence = False
    for line in text.splitlines():
        st = line.strip()
        if st.startswith("```"):
            in_fence = not in_fence
            out_lines.append(line)
            continue
        if in_fence:
            out_lines.append(line)
            continue
        # Match one or more inline '`::: type` text`' or '::: type text' segments on a single line
        m_inline = re.match(r"^`?:::\s*([a-zA-Z0-9_-]+)`?\s+(.+?)\s*(?::::)?`?\s*$", st)
        if m_inline and not st.startswith("::::") and len(m_inline.group(2).strip()) > 0:
            ctype = m_inline.group(1).lower()
            body = m_inline.group(2).strip().rstrip("`").strip()
            # Also split two inline callouts stuck on the same line (e.g. '... ::: remember ...')
            parts = re.split(r"\s+`?:::\s*([a-zA-Z0-9_-]+)`?\s+", body)
            first_body = parts[0].strip().rstrip("`").strip()
            if first_body:
                out_lines.append(f"::: {ctype}\n{first_body}\n:::")
            pi = 1
            while pi + 1 < len(parts):
                nc = parts[pi].lower()
                nb = parts[pi + 1].strip().rstrip("`").strip()
                if nb:
                    out_lines.append(f"\n::: {nc}\n{nb}\n:::")
                pi += 2
            continue
        out_lines.append(line)
    return "\n".join(out_lines)


def is_short_key_term(text: str) -> bool:
    """Bug #5 rule: ONLY short key terms (1-4 words, no trailing colon or sentence punctuation) become chips."""
    clean = re.sub(r"<[^>]+>", "", text).strip()
    if not clean or len(clean) > 36:
        return False
    if clean.endswith((":", ".", "!", "?", ";", ",")) or ":" in clean:
        return False
    words = clean.split()
    return 1 <= len(words) <= 4


def _apply_smart_keyterm_chips(html_fragment: str) -> str:
    """Add class='nf-chip' ONLY to short key-term <strong> tags; leave longer bold phrases as plain bold."""
    def _repl(m: re.Match[str]) -> str:
        inner = m.group(1)
        if is_short_key_term(inner):
            return f'<strong class="nf-chip">{inner}</strong>'
        return f"<strong>{inner}</strong>"

    # Process inline <strong>...</strong> cleanly across the whole HTML except inside code blocks
    code_stash: dict[str, str] = {}
    def _hide(cm: re.Match[str]) -> str:
        k = f"__NFCS_{len(code_stash)}__"
        code_stash[k] = cm.group(0)
        return k
    safe = re.sub(r'<div class="nf-code[\s\S]*?</div></div>', _hide, html_fragment)
    safe = re.sub(r"<strong>([^<>]{1,120})</strong>", _repl, safe)
    for k, v in code_stash.items():
        safe = safe.replace(k, v)
    return safe


def _local_font_faces_css(asset_mode: str = "file") -> str:
    return local_font_faces_css(asset_mode)


def _render_prereq_map(raw: str) -> str:
    import json
    try:
        spec = json.loads(raw.strip())
    except Exception:
        return f'<div class="nf-ds-fallback">{html.escape(raw)}</div>'
    before = [html.escape(str(x)) for x in (spec.get("before") or [])]
    current = html.escape(str(spec.get("current") or "Current Topic"))
    nxt = [html.escape(str(x)) for x in (spec.get("next") or [])]
    b_html = "".join(f'<span class="pr-chip pr-before">{x}</span>' for x in before) or '<span class="pr-chip pr-before">None</span>'
    n_html = "".join(f'<span class="pr-chip pr-next">{x}</span>' for x in nxt) or '<span class="pr-chip pr-next">—</span>'
    return (
        '<div class="nf-prereq">'
        f'<div class="pr-col"><div class="pr-lbl">Prerequisites</div><div class="pr-list">{b_html}</div></div>'
        '<div class="pr-arrow">→</div>'
        f'<div class="pr-col pr-center"><div class="pr-lbl">This Topic</div><span class="pr-chip pr-cur">{current}</span></div>'
        '<div class="pr-arrow">→</div>'
        f'<div class="pr-col"><div class="pr-lbl">Study Next</div><div class="pr-list">{n_html}</div></div>'
        '</div>'
    )


def _render_stat_cards(raw: str) -> str:
    import json
    try:
        items = json.loads(raw.strip())
    except Exception:
        return f'<div class="nf-ds-fallback">{html.escape(raw)}</div>'
    if not isinstance(items, list):
        return ""
    card_parts: list[str] = []
    for it in items:
        if not isinstance(it, dict):
            continue
        note_html = (
            f'<div class="sc-sub">{html.escape(str(it.get("note", "")))}</div>'
            if it.get("note")
            else ""
        )
        card_parts.append(
            f'<div class="nf-stat-card">'
            f'<div class="sc-val">{html.escape(str(it.get("value", "")))}</div>'
            f'<div class="sc-lbl">{html.escape(str(it.get("label", "")))}</div>'
            f"{note_html}</div>"
        )
    return f'<div class="nf-stat-grid">{"".join(card_parts)}</div>'


def _render_timeline(raw: str) -> str:
    import json
    try:
        items = json.loads(raw.strip())
    except Exception:
        return f'<div class="nf-ds-fallback">{html.escape(raw)}</div>'
    rows = "".join(
        f'<div class="tl-item"><div class="tl-dot"></div>'
        f'<div class="tl-time">{html.escape(str(it.get("time", it.get("date", ""))))}</div>'
        f'<div class="tl-body"><strong>{html.escape(str(it.get("title", "")))}</strong>'
        f'<p>{html.escape(str(it.get("detail", "")))}</p></div></div>'
        for it in (items if isinstance(items, list) else [])
        if isinstance(it, dict)
    )
    return f'<div class="nf-timeline">{rows}</div>'


def _render_steps(raw: str) -> str:
    lines = [ln.strip().lstrip("-*0123456789.) ").strip() for ln in raw.splitlines() if ln.strip()]
    items = "".join(
        f'<div class="st-item"><span class="st-num">{i}</span><span class="st-txt">{html.escape(t)}</span></div>'
        for i, t in enumerate(lines, start=1)
    )
    return f'<div class="nf-steps">{items}</div>'


def _highlight_dry_run_tables(html_fragment: str) -> str:
    """Detect Markdown tables whose first header cell is 'Step' and highlight cells changed from the previous row."""
    table_re = re.compile(r"(<table>\s*<thead>[\s\S]*?</thead>\s*<tbody>[\s\S]*?</tbody>\s*</table>)")

    def _process(m: re.Match[str]) -> str:
        tbl = m.group(1)
        th_m = re.search(r"<thead>\s*<tr>\s*<th>([\s\S]*?)</th>", tbl, flags=re.IGNORECASE)
        if not th_m or th_m.group(1).strip().lower() not in {"step", "iter", "iteration", "pass"}:
            return tbl
        prev_vals: list[str] | None = None

        def _proc_row(rm: re.Match[str]) -> str:
            nonlocal prev_vals
            row_inner = rm.group(1)
            cells = re.findall(r"<td>([\s\S]*?)</td>", row_inner)
            plain_vals = [re.sub(r"<[^>]+>", "", c).strip() for c in cells]
            if prev_vals is None or len(plain_vals) != len(prev_vals):
                prev_vals = plain_vals
                return f"<tr>{row_inner}</tr>"
            new_cells = []
            for idx, (raw_c, pv, old_v) in enumerate(zip(cells, plain_vals, prev_vals)):
                if idx > 0 and idx < len(cells) - 1 and pv != old_v:
                    new_cells.append(f'<td class="dr-changed">{raw_c}</td>')
                else:
                    new_cells.append(f"<td>{raw_c}</td>")
            prev_vals = plain_vals
            return "<tr>" + "".join(new_cells) + "</tr>"

        updated_body = re.sub(r"<tbody>([\s\S]*?)</tbody>", lambda bm: "<tbody>" + re.sub(r"<tr>([\s\S]*?)</tr>", _proc_row, bm.group(1)) + "</tbody>", tbl)
        return updated_body.replace("<table>", '<table class="nf-dryrun">', 1)

    return table_re.sub(_process, html_fragment)

CALLOUT_META: dict[str, dict[str, str]] = {
    "definition": {"label": "Definition", "color": "#2563eb", "bg": "#eff6ff", "dark_bg": "rgba(37,99,235,0.16)", "icon": "📘"},
    "remember": {"label": "Remember", "color": "#d97706", "bg": "#fffbeb", "dark_bg": "rgba(217,119,6,0.16)", "icon": "⭐"},
    "example": {"label": "Example", "color": "#059669", "bg": "#ecfdf5", "dark_bg": "rgba(5,150,105,0.16)", "icon": "💡"},
    "warning": {"label": "Warning", "color": "#ea580c", "bg": "#fff7ed", "dark_bg": "rgba(234,88,12,0.16)", "icon": "⚠️"},
    "tip": {"label": "Pro Tip", "color": "#0d9488", "bg": "#f0fdfa", "dark_bg": "rgba(13,148,136,0.16)", "icon": "✨"},
    "exam-alert": {"label": "Exam Alert", "color": "#e11d48", "bg": "#fff1f2", "dark_bg": "rgba(225,29,72,0.16)", "icon": "🎯"},
    "mnemonic": {"label": "Mnemonic", "color": "#7c3aed", "bg": "#f5f3ff", "dark_bg": "rgba(124,58,237,0.16)", "icon": "🧠"},
    "fun-fact": {"label": "Fun Fact", "color": "#0891b2", "bg": "#ecfeff", "dark_bg": "rgba(8,145,178,0.16)", "icon": "🔬"},
    "ai-added": {"label": "AI-Added", "color": "#9333ea", "bg": "#faf5ff", "dark_bg": "rgba(147,51,234,0.18)", "icon": "✦"},
}


def _cover_svg(motif: str, accent: str, accent2: str, *, seed_title: str = "NoteForge", domain: str = "dsa") -> str:
    return cover_svg_motif(motif, accent, accent2, seed_title=seed_title, domain=domain)


def _file_to_data_uri(path: Path) -> str:
    mime, _ = mimetypes.guess_type(str(path))
    if not mime:
        mime = "image/png"
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def _parse_hl_lines(spec: str) -> set[int]:
    lines: set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if "-" in part:
            bounds = part.split("-", 1)
            if bounds[0].strip().isdigit() and bounds[1].strip().isdigit():
                lines.update(range(int(bounds[0]), int(bounds[1]) + 1))
        elif part.isdigit():
            lines.add(int(part))
    return lines


def _render_code_block(lang_header: str, code_text: str, code_theme: str) -> str:
    # Support optional key-line highlighting: ```python hl="2,5-7" or ```python {hl:2,5-7}
    lang_clean = lang_header.strip()
    hl_lines: set[int] = set()
    hl_m = re.search(r'(?:hl|key-lines)=["\']?([0-9,\s-]+)["\']?', lang_clean)
    if hl_m:
        hl_lines = _parse_hl_lines(hl_m.group(1))
        lang_clean = lang_clean.replace(hl_m.group(0), "").strip()
    brace_m = re.search(r"\{(?:hl:)?([0-9,\s-]+)\}", lang_clean)
    if brace_m:
        hl_lines = _parse_hl_lines(brace_m.group(1))
        lang_clean = lang_clean.replace(brace_m.group(0), "").strip()
    lang_name = lang_clean.split()[0] if lang_clean else "text"

    try:
        lexer = get_lexer_by_name(lang_name, stripall=False)
    except ClassNotFound:
        lexer = TextLexer()

    pyg_style = "monokai" if code_theme == "dark" else "friendly"
    formatter = HtmlFormatter(
        style=pyg_style,
        noclasses=True,
        nowrap=True,
    )
    highlighted = highlight(code_text, lexer, formatter).rstrip("\n")
    raw_lines = highlighted.split("\n")
    # Adaptive font-size to avoid mid-line breaks on wide lines
    max_len = max((len(ln) for ln in code_text.splitlines()), default=0)
    size_cls = "code-sm" if max_len > 88 else "code-md"

    rows = []
    for idx, line_html in enumerate(raw_lines, start=1):
        hl_cls = " is-hl" if idx in hl_lines else ""
        badge = '<span class="hl-dot" title="Key line"></span>' if idx in hl_lines else ""
        rows.append(
            f'<div class="cl{hl_cls}"><span class="ln">{idx}</span>'
            f'<span class="lc">{line_html or "&nbsp;"}</span>{badge}</div>'
        )
    theme_cls = "code-dark" if code_theme == "dark" else "code-light"
    return (
        f'<div class="nf-code {theme_cls} {size_cls}">'
        f'<div class="nf-code-bar"><span class="nf-lang">{html.escape(lang_name.upper())}</span>'
        f'<span class="nf-code-meta">{len(raw_lines)} lines</span></div>'
        f'<div class="nf-code-body">{"".join(rows)}</div></div>'
    )


def _colorize_bigo(html_fragment: str, *, colorblind_safe: bool = False) -> str:
    """Turn standalone Big-O expressions inside text/table cells into color-coded chips."""
    bigo_re = re.compile(
        r"(?<![A-Za-z0-9_>/])O\(\s*(1|log\s*n|n\s*log\s*n|n\^?2|n²|2\^?n|2ⁿ|n!|n|k|V\s*\+\s*E|log\s*V|\(V\+E\)\s*log\s*V)\s*\)"
    )

    def _repl(m: re.Match[str]) -> str:
        raw = m.group(0)
        norm = re.sub(r"\s+", "", raw.lower())
        if norm in {"o(1)"}:
            key = "green"
        elif any(x in norm for x in ("n^2", "n²", "2^n", "2ⁿ", "n!")):
            key = "red"
        else:
            key = "amber"
        if colorblind_safe:
            bg, fg, bd, sym = COLORBLIND_BIGO[key]
            return f'<span class="bigo" style="background:{bg};color:{fg};border:1px solid {bd}">{sym}{html.escape(raw)}</span>'
        return f'<span class="bigo bigo-{key}">{html.escape(raw)}</span>'

    # Apply only outside SVG diagrams, code blocks, math blocks/spans, and HTML tags
    parts = re.split(
        r'(<svg[\s\S]*?</svg>|<div class="nf-code[\s\S]*?</div></div>|<div class="nf-math-block[\s\S]*?</div>|<span class="nf-math-inline[\s\S]*?</span>|<[^>]+>)',
        html_fragment,
    )
    for idx, part in enumerate(parts):
        if part.startswith("<"):
            continue
        parts[idx] = bigo_re.sub(_repl, part)
    return "".join(parts)


def _extract_glossary_terms(md_text: str) -> list[str]:
    terms: list[str] = []
    seen: set[str] = set()
    for match in re.finditer(r"\*\*([A-Za-z0-9][A-Za-z0-9\s/-]{1,40})\*\*", md_text):
        term = match.group(1).strip()
        if term.lower() in {"tl;dr:", "tl;dr", "q:", "a:", "scenario:", "behavior:", "solution:", "result:", "pitfall:", "note:", "example:", "step:"}:
            continue
        key = term.lower()
        if key not in seen and len(term.split()) <= 5:
            seen.add(key)
            terms.append(term)
    return terms[:32]


def _resolve_image_tag(
    filename: str,
    caption: str,
    size: str,
    align: str,
    available_images: dict[str, Path],
    warnings: list[str],
    used_images: set[str],
    legend: str = "",
    width_pct: int | None = None,
    alt_text_override: str = "",
    slot_id: str = "",
    section_title: str = "",
) -> str:
    clean_name = Path(filename.strip()).name
    target = available_images.get(clean_name) or available_images.get(clean_name.lower())
    if not target or not target.exists():
        warnings.append(f"Image tag stripped (not found in project uploads): {clean_name}")
        return ""
    used_images.add(target.name)
    data_uri = _file_to_data_uri(target)
    size_cls = {"small": "img-sm", "half": "img-half", "full": "img-full"}.get(size.lower(), "img-md")
    align_cls = {"left": "img-left", "right": "img-right", "center": "img-center"}.get(align.lower(), "img-center")
    style_extra = ""
    if width_pct is not None:
        clamped = max(45, min(65, int(width_pct)))
        style_extra = f' style="max-width:{clamped}%"'
    legend_html = ""
    if legend.strip():
        pills = []
        for item in [x.strip() for x in legend.split(";") if x.strip()]:
            low = item.lower()
            dot_col = (
                "#2563EB" if "blue" in low or "input" in low or "request" in low
                else "#0D9488" if "teal" in low or "green" in low or "health" in low or "balanc" in low
                else "#DC2626" if "coral" in low or "red" in low or "fail" in low or "bottleneck" in low
                else "#D97706" if "amber" in low or "yellow" in low or "warn" in low
                else "#64748B"
            )
            pills.append(
                f'<span class="nf-leg-pill"><span class="nf-leg-dot" style="background:{dot_col}"></span>{html.escape(item)}</span>'
            )
        legend_html = f'<div class="nf-fig-legend">{"".join(pills)}</div>'
    clean_cap = caption.strip() or target.stem.replace("_", " ").capitalize()
    cap_html = f'<figcaption>{html.escape(clean_cap)}{legend_html}</figcaption>'
    alt_text = html.escape(alt_text_override.strip() or clean_cap)
    data_attrs = ""
    if slot_id:
        data_attrs += f' data-slot-id="{html.escape(slot_id)}"'
    if section_title:
        data_attrs += f' data-section="{html.escape(section_title)}"'
    return (
        f'<figure class="nf-fig {size_cls} {align_cls}"{style_extra}{data_attrs} role="figure" aria-label="{alt_text}">'
        f'<img src="{data_uri}" alt="{alt_text}" />'
        f"{cap_html}</figure>"
    )


def build_pdf_html(
    *,
    markdown_text: str,
    title: str | None = None,
    subtitle: str | None = None,
    author: str | None = None,
    subject_badge: str | None = None,
    theme_id: str = "modern_gradient",
    layout: str = "flowing",
    code_theme: str = "dark",
    include_cover: bool = True,
    include_toc: bool = True,
    include_glossary: bool = False,
    include_formula_sheet: bool = False,
    include_top_ten: bool = False,
    include_key_dates: bool = False,
    include_selftest: bool = False,
    include_srs: bool = False,
    include_qr: bool = False,
    colorblind_safe: bool = False,
    project_id: str = "demo",
    accent_override: str | None = None,
    logo_data_uri: str | None = None,
    watermark_text: str | None = None,
    header_text: str | None = None,
    page_size: str = "A4",
    available_images: dict[str, Path] | None = None,
    image_captions: dict[str, str] | None = None,
    append_unused_images: bool = False,
    asset_mode: str = "file",
    density_level: int = 0,
    footer_credit: str = "",
    toc_page_numbers: dict[str, int] | None = None,
    provenance_state: str = "",
    cover_note: str = "",
    print_profile: str = "screen",
    duplex_gutter: bool = False,
    tablet_crop: bool = False,
    lang: str = "en",
    include_index: bool = False,
    include_lof: bool = False,
    how_to_use_strip: bool | None = None,
    optimize_images: bool = True,
) -> dict[str, Any]:
    """Render Markdown + images into a stunning self-contained HTML string + metadata."""
    theme = dict(get_theme(theme_id))
    if theme.get("id") in {"codex_print", "mono_press"}:
        code_theme = "light"
    warnings: list[str] = []
    if accent_override and re.fullmatch(r"#[0-9a-fA-F]{6}", accent_override):
        theme["accent"] = accent_override
        theme["table_head_bg"] = accent_override

    # WCAG AA contrast auto-fix on accent & ink against page background
    acc_fix = auto_fix_contrast(theme["accent"], theme["bg"], min_ratio=4.5)
    if acc_fix["was_fixed"]:
        warnings.append(
            f"WCAG AA auto-adjusted accent color {acc_fix['original']} -> {acc_fix['fixed']} "
            f"(ratio {acc_fix['ratio_before']} -> {acc_fix['ratio_after']})."
        )
        theme["accent"] = acc_fix["fixed"]
    ink_fix = auto_fix_contrast(theme["ink"], theme["bg"], min_ratio=4.5)
    if ink_fix["was_fixed"]:
        theme["ink"] = ink_fix["fixed"]

    images_map: dict[str, Path] = {}
    for k, v in (available_images or {}).items():
        images_map[k] = v
        images_map[k.lower()] = v
    captions_map = image_captions or {}
    used_images: set[str] = set()

    src_md = normalize_markdown_callouts(markdown_text or "")

    # Derive title from H1 if not supplied
    h1_match = re.search(r"^#\s+(.+)$", src_md, flags=re.MULTILINE)
    doc_title = (title or (h1_match.group(1).strip() if h1_match else "Study Notes")).strip()
    if include_cover and h1_match:
        # Remove duplicated H1 only if cover is on (keep clean flow)
        src_md = src_md[: h1_match.start()] + src_md[h1_match.end() :]

    # Protect fenced blocks (code + mermaid + chart + svg-ds + prereq + stat-cards + timeline + steps)
    code_placeholders: dict[str, str] = {}
    chart_specs: list[tuple[str, str]] = []
    has_mermaid = False
    has_math = bool(re.search(r"\$\$[\s\S]+?\$\$|\$[^\$\n]+\$", src_md))

    def _mermaid_kind_label(src: str) -> str:
        low = src.strip().lower()
        if low.startswith("sequencediagram"):
            return "SEQUENCE DIAGRAM"
        if low.startswith("classdiagram"):
            return "CLASS DIAGRAM"
        if low.startswith("erdiagram"):
            return "ER DIAGRAM"
        if low.startswith("statediagram"):
            return "STATE DIAGRAM"
        if low.startswith("mindmap"):
            return "MIND MAP"
        if low.startswith("timeline"):
            return "TIMELINE"
        if "subgraph" in low:
            return "ARCHITECTURE"
        return "FLOWCHART"

    svg_pal = {
        "bg": theme["bg"],
        "card": theme["surface"] if theme["is_dark_page"] else "#FFFFFF",
        "surface": theme["bg"] if theme["is_dark_page"] else theme["surface"],
        "ink": theme["ink"],
        "muted": theme["muted"],
        "accent": theme["accent"],
        "accent2": theme["accent2"],
        "border": theme["border"],
        "is_dark": "true" if theme["is_dark_page"] else "false",
    }

    def _stash_code(m: re.Match[str]) -> str:
        nonlocal has_mermaid
        tok = f"NF_CODE_PLACEHOLDER_{len(code_placeholders)}_"
        lang_hdr = (m.group(1) or "").strip()
        lang_low = lang_hdr.split()[0].lower() if lang_hdr else ""
        body = m.group(2)
        if lang_low == "mermaid":
            has_mermaid = True
            clean_mmd = sanitize_mermaid_code(body.strip())
            k_lbl = _mermaid_kind_label(clean_mmd)
            code_placeholders[tok] = (
                f'<div class="nf-mermaid-wrap">'
                f'<div class="nf-mmd-head"><span class="nf-mmd-pill">{k_lbl}</span></div>'
                f'<div class="mermaid">{html.escape(clean_mmd)}</div></div>'
            )
        elif lang_low == "chart":
            cid = f"nf_chart_{len(chart_specs)}"
            chart_specs.append((cid, body.strip()))
            code_placeholders[tok] = (
                f'<div class="nf-chart-wrap"><canvas id="{cid}" height="210"></canvas></div>'
            )
        elif lang_low == "svg-ds":
            code_placeholders[tok] = f'<div class="nf-svg-wrap">{render_svg_ds(body, palette=svg_pal)}</div>'
        elif lang_low == "prereq":
            code_placeholders[tok] = _render_prereq_map(body)
        elif lang_low == "stat-cards":
            code_placeholders[tok] = _render_stat_cards(body)
        elif lang_low == "timeline":
            code_placeholders[tok] = _render_timeline(body)
        elif lang_low == "steps":
            code_placeholders[tok] = _render_steps(body)
        else:
            code_placeholders[tok] = _render_code_block(lang_hdr, body, code_theme)
        return f"\n\n{tok}\n\n"

    src_md = re.sub(r"```([^\n]*)\n([\s\S]*?)```", _stash_code, src_md)

    # Protect $$block$$ and $inline$ LaTeX (respecting Pandoc currency rule + escaped \$ inside math!)
    from backend.verify.math_and_consistency import BLOCK_MATH_RE, INLINE_MATH_RE, is_currency_span

    math_placeholders: dict[str, str] = {}

    def _stash_block_math(m: re.Match[str]) -> str:
        inner = m.group(1)
        if inner.strip() == "":
            return m.group(0)
        inner_safe = inner.strip().replace(r"\$", r"\text{\$}")
        tok = f"NF_MATH_BLOCK_{len(math_placeholders)}_"
        math_placeholders[tok] = f'<div class="nf-math-block">$${html.escape(inner_safe)}$$</div>'
        return f"\n\n{tok}\n\n"

    def _stash_inline_math(m: re.Match[str]) -> str:
        raw_inner = m.group(1)
        if is_currency_span(raw_inner):
            return m.group(0)  # Pandoc dollar rule: currency stays plain text outside math mode!
        inner_safe = raw_inner.replace(r"\$", r"\text{\$}")
        tok = f"NF_MATH_INL_{len(math_placeholders)}_"
        math_placeholders[tok] = f'<span class="nf-math-inline">${html.escape(inner_safe)}$</span>'
        return tok

    # Match standalone display-math blocks and inline math (allowing escaped \$ inside inline math)
    src_md = BLOCK_MATH_RE.sub(_stash_block_math, src_md)
    src_md = INLINE_MATH_RE.sub(_stash_inline_math, src_md)
    has_math = has_math or bool(math_placeholders)

    # Resolve custom ![[img:filename|caption|legend=...|size=md|width=60|align=center|alt=...|slot=...|section=...]] tags
    def _replace_wiki_img(m: re.Match[str]) -> str:
        parts = [p.strip() for p in m.group(1).split("|")]
        fname = parts[0]
        caption = ""
        legend = ""
        alt_ovr = ""
        slot_id = ""
        sec_title = ""
        width_pct: int | None = None
        size = "md"
        align = "center"
        for p in parts[1:]:
            if p.startswith("size="):
                size = p.split("=", 1)[1]
            elif p.startswith("width="):
                try:
                    width_pct = int(p.split("=", 1)[1])
                except ValueError:
                    pass
            elif p.startswith("align="):
                align = p.split("=", 1)[1]
            elif p.startswith("legend="):
                legend = p.split("=", 1)[1]
            elif p.startswith("alt="):
                alt_ovr = p.split("=", 1)[1]
            elif p.startswith("slot="):
                slot_id = p.split("=", 1)[1]
            elif p.startswith("section="):
                sec_title = p.split("=", 1)[1]
            elif not caption:
                caption = p
        if not caption:
            caption = captions_map.get(Path(fname).name, "")
        return (
            "\n\n"
            + _resolve_image_tag(
                fname, caption, size, align, images_map, warnings, used_images,
                legend=legend, width_pct=width_pct, alt_text_override=alt_ovr,
                slot_id=slot_id, section_title=sec_title,
            )
            + "\n\n"
        )

    src_md = re.sub(r"!\[\[img:([^\]]+)\]\]", _replace_wiki_img, src_md)

    # Resolve standard Markdown images ![caption](filename)
    def _replace_md_img(m: re.Match[str]) -> str:
        caption = m.group(1).strip()
        target = m.group(2).strip()
        if target.startswith(("http://", "https://")):
            warnings.append(f"Blocked external image URL (offline mode): {target}")
            return ""
        return "\n\n" + _resolve_image_tag(target, caption, "md", "center", images_map, warnings, used_images) + "\n\n"

    src_md = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", _replace_md_img, src_md)

    # Extract custom callout blocks ::: type ... :::
    callout_placeholders: dict[str, str] = {}
    def _stash_callout(m: re.Match[str]) -> str:
        ctype = m.group(1).lower().strip()
        inner = m.group(2).strip()
        if not inner:
            return ""
        meta = CALLOUT_META.get(ctype, CALLOUT_META["definition"])
        inner_html = md_lib.markdown(inner, extensions=["tables", "sane_lists"])
        bg = meta["dark_bg"] if theme["is_dark_page"] else meta["bg"]
        tok = f"NF_CALLOUT_PLACEHOLDER_{len(callout_placeholders)}_"
        callout_placeholders[tok] = (
            f'<div class="nf-callout nf-callout-{re.sub(r"[^a-z0-9_-]", "", ctype)}" style="background:{bg};border-left-color:{meta["color"]}">'
            f'<div class="nf-callout-head" style="color:{meta["color"]}">'
            f'<span class="nf-ci">{meta["icon"]}</span>{html.escape(meta["label"])}</div>'
            f'<div class="nf-callout-body">{inner_html}</div></div>'
        )
        return f"\n\n{tok}\n\n"

    src_md = re.sub(r":::\s*([a-zA-Z0-9_-]+)\s*\n([\s\S]*?)\n:::", _stash_callout, src_md)

    # Convert main Markdown body to HTML
    body_html = md_lib.markdown(src_md, extensions=["tables", "sane_lists", "nl2br"])

    # Restore callouts, code/diagram blocks, and protected LaTeX math
    for tok, frag in callout_placeholders.items():
        body_html = body_html.replace(f"<p>{tok}</p>", frag).replace(tok, frag)
    for tok, frag in code_placeholders.items():
        body_html = body_html.replace(f"<p>{tok}</p>", frag).replace(tok, frag)
    for tok, frag in math_placeholders.items():
        body_html = body_html.replace(f"<p>{tok}</p>", frag).replace(tok, frag)

    # Render [check] provenance flag badge cleanly
    body_html = body_html.replace(
        "[check]",
        '<span class="nf-check-flag" title="Unsupported by source — review">check</span>',
    )

    # Number H2 headings as stylish chapter bands & collect TOC entries
    toc_entries: list[tuple[str, str, str]] = []
    sec_counter = 0

    def _upgrade_h2(m: re.Match[str]) -> str:
        nonlocal sec_counter
        sec_counter += 1
        plain = html.unescape(re.sub(r"<[^>]+>", "", m.group(1)).strip())
        num_str = f"{sec_counter:02d}"
        anchor = f"sec-{num_str}"
        toc_entries.append((num_str, plain, anchor))
        return (
            f'<h2 id="{anchor}" class="nf-chapter">'
            f'<span class="nf-sec-num">{num_str}</span>'
            f'<span class="nf-sec-title">{m.group(1)}</span></h2>'
        )

    body_html = re.sub(r"<h2>([\s\S]*?)</h2>", _upgrade_h2, body_html)

    # Highlight changed cells in dry-run/trace tables (first column: Step)
    body_html = _highlight_dry_run_tables(body_html)

    # Keep chapter headings + short lead-in (even containing inline <code>!) glued to following code/table/figure
    body_html = re.sub(
        r'(<h2 id="[^"]+" class="nf-chapter">[\s\S]*?</h2>\s*(?:<p>(?:(?!<p>)[\s\S]){0,260}</p>\s*)?<div class="nf-code[\s\S]*?</div></div>)',
        r'<div class="nf-keep">\1</div>',
        body_html,
    )

    # Colorize Big-O chips & smart short key-term chips (only 1-4 word bold terms, never whole sentences!)
    body_html = _colorize_bigo(body_html, colorblind_safe=colorblind_safe)
    body_html = _apply_smart_keyterm_chips(body_html)

    # Auto-append any project "must_include" images not explicitly referenced in notes
    unused_paths: list[Path] = []
    if append_unused_images:
        unique_imgs = {p.name: p for p in images_map.values()}
        for name, p in unique_imgs.items():
            if name not in used_images and p.exists():
                unused_paths.append(p)
    if unused_paths:
        figs = "".join(
            _resolve_image_tag(
                p.name,
                captions_map.get(p.name, p.stem.replace("_", " ")),
                "half",
                "center",
                images_map,
                warnings,
                used_images,
            )
            for p in unused_paths
        )
        body_html += f'<section class="nf-gallery"><h2 class="nf-chapter"><span class="nf-sec-num">+</span><span class="nf-sec-title">Attached Visual References</span></h2><div class="nf-gallery-grid">{figs}</div></section>'

    # Optional glossary from bold key terms
    glossary_html = ""
    if include_glossary:
        terms = _extract_glossary_terms(markdown_text)
        if terms:
            chips = "".join(f'<span class="nf-gloss-chip">{html.escape(t)}</span>' for t in terms)
            glossary_html = (
                '<section class="nf-glossary">'
                '<h2 class="nf-chapter"><span class="nf-sec-num">G</span>'
                '<span class="nf-sec-title">Key Terms Index</span></h2>'
                f'<div class="nf-gloss-grid">{chips}</div></section>'
            )

    # Extra toggled sections (M4)
    extras_html = ""
    toc_titles = [lbl for _, lbl, _ in toc_entries]
    if include_formula_sheet:
        f_html, f_has_math = build_formula_sheet_html(markdown_text)
        if f_html:
            extras_html += f_html
            has_math = has_math or f_has_math
    if include_top_ten:
        extras_html += build_top_ten_html(markdown_text)
    if include_key_dates:
        extras_html += build_key_dates_html(markdown_text)
    if include_srs:
        extras_html += build_srs_schedule_html(toc_titles)
    if include_selftest:
        extras_html += build_selftest_and_answers_html(markdown_text, toc_titles)
    if include_qr:
        extras_html += build_qr_card_html(project_id, doc_title)

    word_count = len(markdown_text.split())
    read_mins = max(1, round(word_count / 210))
    date_str = datetime.now().strftime("%B %d, %Y")
    badge_str = (subject_badge or "Study Guide").upper()

    logo_html = (
        f'<img src="{logo_data_uri}" alt="Brand logo" class="cover-logo" />'
        if logo_data_uri and logo_data_uri.startswith("data:image/")
        else '<span class="cover-brand">NoteForge Pro</span>'
    )
    cover_html = ""
    if include_cover:
        # Derive one-line cover subtitle from TL;DR if not explicitly supplied!
        derived_sub = (subtitle or "").strip()
        if not derived_sub:
            tldr_m = re.search(r">\s*\*\*TL;DR:\*\*\s*(.+)", markdown_text or "", flags=re.IGNORECASE)
            if tldr_m:
                raw_tldr = re.sub(r"[`*_]+", "", tldr_m.group(1)).strip()
                first_sent = re.split(r"(?<=[.!?])\s+", raw_tldr)[0]
                derived_sub = first_sent[:190]
        if not derived_sub:
            derived_sub = f"Focused technical guide covering {doc_title}."
        author_line = f'<div class="cover-author">Prepared by <strong>{html.escape(author)}</strong></div>' if author else ""
        sub_line = f'<p class="cover-sub">{html.escape(derived_sub)}</p>'
        gk_note_html = ""
        if cover_note or provenance_state == "general_knowledge":
            note_txt = cover_note or "Generated from a short prompt, no source material supplied"
            gk_note_html = f'<div class="cover-gk-note">{html.escape(note_txt)}</div>'
        cover_html = f"""
        <section class="nf-cover">
          {_cover_svg(theme["svg_motif"], theme["accent"], theme["accent2"], seed_title=doc_title, domain=badge_str)}
          <div class="cover-inner">
            <div class="cover-top">
              <span class="cover-badge">{html.escape(badge_str)}</span>
              {logo_html}
            </div>
            <div class="cover-hero">
              <h1>{html.escape(doc_title)}</h1>
              {sub_line}
              {gk_note_html}
            </div>
            <div class="cover-meta-grid">
              <div class="cover-stat"><span>{word_count:,}</span><label>Words</label></div>
              <div class="cover-stat"><span>{max(1, len(toc_entries))}</span><label>Sections</label></div>
              <div class="cover-stat"><span>{len(used_images)}</span><label>Visuals</label></div>
              <div class="cover-stat"><span>~{read_mins} min</span><label>Read Time</label></div>
            </div>
            <div class="cover-footer">
              <span>{date_str}</span>
              {author_line}
            </div>
          </div>
        </section>"""

    toc_html = ""
    if include_toc and len(toc_entries) >= 2:
        pg_map = toc_page_numbers or {}
        items = "".join(
            f'<a class="toc-item" href="#{anchor}">'
            f'<span class="toc-num">{num}</span>'
            f'<span class="toc-label">{html.escape(lbl)}</span>'
            f'<span class="toc-dots"></span>'
            + (f'<span class="toc-page">{int(pg_map[lbl])}</span>' if lbl in pg_map else '')
            + '</a>'
            for num, lbl, anchor in toc_entries
        )
        toc_html = f'<nav class="nf-toc"><div class="toc-head">Contents</div><div class="toc-grid">{items}</div></nav>'

    layout_cls = {
        "flowing": "layout-flowing",
        "cheatsheet_2col": "layout-col2",
        "cheatsheet_3col": "layout-col3",
        "cornell": "layout-cornell",
        "interview_card": "layout-interview",
    }.get(layout, "layout-flowing")

    watermark_html = (
        f'<div class="nf-watermark">{html.escape(watermark_text)}</div>'
        if watermark_text
        else ""
    )

    page_w, page_h = ("210mm", "297mm") if page_size == "A4" else ("8.5in", "11in")
    body_pad_top = "14mm" if not include_cover else "14mm"
    css_running_header = (header_text or doc_title).replace("\\", "\\\\").replace('"', "'")[:60]
    css_badge = badge_str.replace("\\", "\\\\").replace('"', "'")

    # Offline local vendor asset links (KaTeX, Mermaid, Chart.js, Devanagari fonts)
    katex_head = ""
    extra_scripts = ""
    if has_math and (KATEX_DIST / "katex.min.css").exists():
        if asset_mode == "file":
            k_css = (KATEX_DIST / "katex.min.css").resolve().as_uri()
            k_js = (KATEX_DIST / "katex.min.js").resolve().as_uri()
            k_ar = (KATEX_DIST / "contrib" / "auto-render.min.js").resolve().as_uri()
        else:
            k_css = "/vendor/katex/katex.min.css"
            k_js = "/vendor/katex/katex.min.js"
            k_ar = "/vendor/katex/contrib/auto-render.min.js"
        katex_head = (
            f'<link rel="stylesheet" href="{k_css}" />\n'
            f'<script src="{k_js}"></script>\n'
            f'<script src="{k_ar}"></script>'
        )
        extra_scripts += """
        if (window.renderMathInElement) {
          document.querySelectorAll('.nf-math-block, .nf-math-inline').forEach(el => {
            try {
              renderMathInElement(el, {
                delimiters: [
                  {left: '$$', right: '$$', display: true},
                  {left: '$', right: '$', display: false}
                ],
                throwOnError: false
              });
            } catch (e) {}
          });
        }"""

    mermaid_head = ""
    if has_mermaid and MERMAID_JS.exists():
        import json as _mjson
        m_src = MERMAID_JS.resolve().as_uri() if asset_mode == "file" else "/vendor/mermaid/mermaid.min.js"
        mermaid_head = f'<script src="{m_src}"></script>'
        mmd_vars = {
            "background": theme["bg"],
            "primaryColor": theme["surface"],
            "primaryTextColor": theme["ink"],
            "primaryBorderColor": theme["accent"],
            "secondaryColor": theme["bg"] if theme["is_dark_page"] else "#FFFFFF",
            "secondaryTextColor": theme["ink"],
            "secondaryBorderColor": theme["accent2"],
            "tertiaryColor": theme["surface"],
            "tertiaryTextColor": theme["ink"],
            "tertiaryBorderColor": theme["border"],
            "lineColor": theme["accent"],
            "textColor": theme["ink"],
            "clusterBkg": "#131C31" if theme["is_dark_page"] else theme["bg"],
            "clusterBorder": theme["border"],
            "edgeLabelBackground": theme["surface"] if theme["is_dark_page"] else "#FFFFFF",
            "actorBkg": theme["surface"],
            "actorBorder": theme["accent"],
            "actorTextColor": theme["ink"],
            "signalColor": theme["accent"],
            "noteBkgColor": theme["surface"],
            "noteTextColor": theme["ink"],
            "noteBorderColor": theme["accent2"],
            "fontFamily": "Inter, Noto Sans Devanagari, Segoe UI, sans-serif",
            "fontSize": "12px",
        }
        mmd_vars_js = _mjson.dumps(mmd_vars)
        extra_scripts += f"""
        if (window.mermaid) {{
          try {{
            mermaid.initialize({{
              startOnLoad: false,
              securityLevel: 'strict',
              theme: 'base',
              themeVariables: {mmd_vars_js},
              flowchart: {{ curve: 'basis', nodeSpacing: 44, rankSpacing: 52, padding: 14, htmlLabels: true, useMaxWidth: true }},
              sequence: {{ actorMargin: 44, messageMargin: 32, mirrorActors: false, useMaxWidth: true }},
              er: {{ useMaxWidth: true }},
              class: {{ useMaxWidth: true }}
            }});
            const nodes = Array.from(document.querySelectorAll('.mermaid'));
            for (let i = 0; i < nodes.length; i++) {{
              const el = nodes[i];
              const src = (el.textContent || '').trim();
              try {{
                await mermaid.parse(src);
                const r = await mermaid.render('nf_pdf_mmd_' + i, src);
                el.innerHTML = r.svg;
              }} catch (err) {{
                const lines = src.split('\\n').map(l => l.trim()).filter(l => l && !/^(flowchart|graph|sequenceDiagram|classDiagram|erDiagram|subgraph|end|%%)/i.test(l)).slice(0, 12);
                el.innerHTML = '<div style="text-align:left;font-size:8pt;padding:8px 10px;border:1px dashed #cbd5e1;border-radius:8px;opacity:0.9;">'
                  + '<div style="font-weight:700;margin-bottom:4px;">Diagram Summary (auto-fallback)</div>'
                  + lines.map(l => '<div style="margin:2px 0;">• ' + l.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/-->/g,' → ') + '</div>').join('')
                  + '</div>';
              }}
            }}
          }} catch (e) {{}}
        }}"""

    chart_head = ""
    if chart_specs and CHART_JS.exists():
        import json as _json
        c_src = CHART_JS.resolve().as_uri() if asset_mode == "file" else "/vendor/chartjs/chart.umd.js"
        chart_head = f'<script src="{c_src}"></script>'
        specs_js = _json.dumps(chart_specs)
        pal_js = _json.dumps(COLORBLIND_CHART_PALETTE if colorblind_safe else ['#4f46e5','#0891b2','#10b981','#f59e0b','#ec4899','#8b5cf6','#ea580c'])
        extra_scripts += f"""
        if (window.Chart) {{
          const specs = {specs_js};
          const palette = {pal_js};
          for (const [cid, raw] of specs) {{
            try {{
              const cfg = JSON.parse(raw);
              const ctx = document.getElementById(cid);
              if (!ctx) continue;
              const datasets = (cfg.datasets || []).map((ds, i) => ({{
                ...ds,
                backgroundColor: ds.backgroundColor || (cfg.type === 'pie' || cfg.type === 'doughnut' ? palette : palette[i % palette.length]),
                borderColor: ds.borderColor || palette[i % palette.length],
                borderWidth: ds.borderWidth ?? 2,
              }}));
              new Chart(ctx, {{
                type: cfg.type || 'bar',
                data: {{ labels: cfg.labels || [], datasets }},
                options: {{
                  animation: false,
                  responsive: true,
                  maintainAspectRatio: false,
                  plugins: {{ title: cfg.title ? {{ display: true, text: cfg.title }} : undefined }}
                }}
              }});
            }} catch (e) {{}}
          }}
        }}"""

    boot_script = (
        f"<script>window.__nfReady=false;(async()=>{{try{{{extra_scripts}}}finally{{window.__nfReady=true;}}}})();</script>"
        if extra_scripts
        else "<script>window.__nfReady=true;</script>"
    )
    body_font_pt = {0: "9.8pt", 1: "9.0pt", 2: "8.2pt", 3: "8.0pt", 4: "8.0pt"}.get(density_level, "9.8pt")
    body_lh = {0: "1.58", 1: "1.44", 2: "1.32", 3: "1.24", 4: "1.18"}.get(density_level, "1.58")
    page_margin = {0: "15mm 14mm", 1: "12mm 11mm", 2: "10mm 10mm", 3: "9mm 9mm", 4: "8mm 8mm"}.get(density_level, "15mm 14mm")
    theme_extra_css = structural_theme_css(theme, density_level=density_level)
    compact_fit_css = ""
    if density_level <= -1:
        compact_fit_css = """
        body { line-height: 1.72; }
        h2.nf-chapter { margin: 28px 0 12px 0 !important; padding-bottom: 6px !important; }
        h3 { margin: 18px 0 8px 0; }
        p { margin: 0 0 12px 0; }
        ul, ol { margin: 8px 0 12px 18px; }
        li { margin-bottom: 6px; }
        .nf-callout, blockquote, .nf-math-block, .nf-codex-glance, .nf-prereq, .nf-check-yourself { margin: 18px 0 !important; padding: 14px 16px !important; }
        table { margin: 18px 0 !important; }
        thead th, tbody td { padding: 9px 11px !important; }
        .nf-code { margin: 18px 0 !important; }
        .nf-code-body { padding: 10px 0 !important; line-height: 1.55 !important; }
        """
    elif density_level >= 1:
        _fig_max_h = {1: "72mm", 2: "62mm", 3: "50mm", 4: "40mm"}.get(density_level, "62mm")
        _mmd_max_h = {1: "110mm", 2: "84mm", 3: "64mm", 4: "48mm"}.get(density_level, "84mm")
        _h2_mt = {1: "14px", 2: "10px", 3: "7px", 4: "5px"}.get(density_level, "10px")
        _h2_fs = {1: "12.5pt", 2: "11.2pt", 3: "10.0pt", 4: "9.2pt"}.get(density_level, "11.2pt")
        _h3_fs = {1: "10.0pt", 2: "9.2pt", 3: "8.5pt", 4: "8.2pt"}.get(density_level, "9.2pt")
        _sec_num_fs = {1: "20pt", 2: "16pt", 3: "13pt", 4: "11pt"}.get(density_level, "16pt")
        _pad_p = {1: "5px", 2: "3.5px", 3: "2.5px", 4: "1.8px"}.get(density_level, "3.5px")
        _blk_m = {1: "7px 0", 2: "5px 0", 3: "3.5px 0", 4: "2.5px 0"}.get(density_level, "5px 0")
        _tbl_pad = {1: "4.5px 7px", 2: "3px 5.5px", 3: "2.2px 4.5px", 4: "1.8px 3.5px"}.get(density_level, "3px 5.5px")
        # Keep L10 floor >= 8.0pt across all compact density levels
        _tbl_fs = "8.0pt"
        _code_fs = "8.0pt"
        compact_fit_css = f"""
        .nf-cover {{ height: calc({page_h} - 0.5mm); }}
        .nf-body h1 {{ font-size: 16pt; margin: 0 0 6px 0; padding-bottom: 3px; }}
        h2.nf-chapter {{ font-size: {_h2_fs}; margin: {_h2_mt} 0 4px 0 !important; padding-bottom: 3px !important; gap: 7px; }}
        .nf-sec-num {{ font-size: {_sec_num_fs} !important; min-width: auto; height: auto; padding: 0 5px 0 0; }}
        h3 {{ font-size: {_h3_fs}; margin: 6px 0 2.5px 0; }}
        p {{ margin: 0 0 {_pad_p} 0; }}
        ul, ol {{ margin: 2px 0 {_pad_p} 16px; }}
        li {{ margin-bottom: 1.5px; }}
        .nf-callout, blockquote, .nf-math-block, .nf-codex-glance, .nf-prereq, .nf-check-yourself {{ margin: {_blk_m} !important; padding: 6px 9px !important; }}
        .nf-callout-body, .nf-callout-body p {{ font-size: inherit; }}
        .nf-toc {{ padding: 10px 12px; margin-bottom: 8px; }}
        table {{ margin: {_blk_m} !important; font-size: {_tbl_fs} !important; }}
        thead th, tbody td {{ padding: {_tbl_pad} !important; }}
        .nf-code {{ margin: {_blk_m} !important; }}
        .nf-code-body {{ padding: 4px 0 !important; line-height: 1.28 !important; font-size: {_code_fs} !important; }}
        .nf-fig {{ margin: 5px auto !important; padding: 4px !important; box-shadow: none !important; }}
        .nf-fig img {{ max-height: {_fig_max_h} !important; width: auto !important; max-width: 100% !important; object-fit: contain; }}
        .nf-fig figcaption {{ font-size: 8pt !important; margin-top: 3px !important; }}
        .nf-mermaid-wrap {{ margin: {_blk_m} !important; padding: 0 8px 8px !important; }}
        .nf-mermaid-wrap svg {{ max-height: {_mmd_max_h} !important; }}
        .nf-chart-wrap {{ height: 150px !important; margin: {_blk_m} !important; }}
        .nf-gloss-chip {{ font-size: 8pt; padding: 1.5px 6px; }}
        .nf-extra-section {{ margin-top: 8px; }}
        hr {{ margin: 6px 0; }}
        """
    font_faces = _local_font_faces_css(asset_mode)

    full_html = f"""<!doctype html>
<html lang="{html.escape(lang)}">
<head>
<meta charset="utf-8" />
<title>{html.escape(doc_title)}</title>
{katex_head}
{mermaid_head}
{chart_head}
<style>
  {font_faces}
  @page {{
    size: {page_w} {page_h};
    margin: {page_margin};
    background: {theme["bg"]};
    @top-left {{
      content: "{css_running_header}";
      font-family: {theme["body_font"]}, 'Noto Sans Devanagari', sans-serif;
      font-size: 8.2pt;
      color: {theme["muted"]};
      border-bottom: 1px solid {theme["border"]};
      padding-bottom: 4px;
      margin-bottom: 6px;
      white-space: nowrap;
      vertical-align: bottom;
    }}
    @top-right {{
      content: "{css_badge}";
      font-family: {theme["body_font"]}, 'Noto Sans Devanagari', sans-serif;
      font-size: 8.2pt;
      font-weight: 700;
      letter-spacing: 0.08em;
      color: {theme["accent"]};
      border-bottom: 1px solid {theme["border"]};
      padding-bottom: 4px;
      margin-bottom: 6px;
      white-space: nowrap;
      vertical-align: bottom;
    }}
    @bottom-left {{
      content: "{(footer_credit or 'NoteForge Pro · 100% Local Offline Studio').replace(chr(34), chr(39))}";
      font-family: {theme["body_font"]}, 'Noto Sans Devanagari', sans-serif;
      font-size: 8.2pt;
      color: {theme["muted"]};
      white-space: nowrap;
      vertical-align: top;
      padding-top: 4px;
    }}
    @bottom-right {{
      content: "Page " counter(page) " of " counter(pages);
      font-family: {theme["body_font"]}, 'Noto Sans Devanagari', sans-serif;
      font-size: 8.2pt;
      font-weight: 700;
      color: {theme["accent"]};
      white-space: nowrap;
      vertical-align: top;
      padding-top: 4px;
    }}
  }}
  @page :first {{
    margin: {"0" if include_cover else body_pad_top} {"0" if include_cover else "14mm"};
    @top-left {{ content: none; border: none; }}
    @top-right {{ content: none; border: none; }}
    @bottom-left {{ content: none; }}
    @bottom-right {{ content: none; }}
  }}
  * {{ box-sizing: border-box; }}
  html, body {{
    margin: 0;
    padding: 0;
    background: {theme["bg"]};
    color: {theme["ink"]};
    font-family: {theme["body_font"]}, 'Noto Sans Devanagari', sans-serif;
    font-size: {body_font_pt};
    line-height: {body_lh};
    -webkit-print-color-adjust: exact !important;
    print-color-adjust: exact !important;
  }}
  .nf-watermark {{
    position: fixed;
    top: 44%;
    left: 50%;
    transform: translate(-50%, -50%) rotate(-32deg);
    font-size: 56pt;
    font-weight: 900;
    color: {theme["accent"]};
    opacity: 0.05;
    pointer-events: none;
    z-index: 0;
    white-space: nowrap;
  }}
  /* Cover Page */
  .nf-cover {{
    position: relative;
    width: 100%;
    height: {page_h};
    background: {theme["cover_grad"]};
    color: {theme["cover_text"]};
    overflow: hidden;
    page-break-after: always;
    break-after: page;
  }}
  pre, pre code {{
    white-space: pre-wrap !important;
    word-break: break-word !important;
    overflow-wrap: anywhere !important;
    max-width: 100% !important;
  }}
  .cover-art {{
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
  }}
  .cover-inner {{
    position: relative;
    z-index: 2;
    height: 100%;
    padding: 24mm 20mm 20mm;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }}
  .cover-top {{
    display: flex;
    justify-content: space-between;
    align-items: center;
  }}
  .cover-badge {{
    display: inline-block;
    padding: 6px 14px;
    border-radius: 999px;
    background: {theme["cover_pill"]};
    font-size: 8.5pt;
    font-weight: 800;
    letter-spacing: 0.14em;
    border: 1px solid rgba(255,255,255,0.22);
  }}
  .cover-brand {{
    font-size: 10pt;
    font-weight: 700;
    opacity: 0.85;
    letter-spacing: 0.04em;
  }}
  .cover-hero {{
    margin-top: -12mm;
  }}
  .cover-hero h1 {{
    font-family: {theme["heading_font"]};
    font-size: 34pt;
    line-height: 1.09;
    font-weight: 900;
    letter-spacing: -0.03em;
    margin: 0 0 14px 0;
    max-width: 155mm;
  }}
  .cover-sub {{
    font-size: 12.5pt;
    line-height: 1.5;
    max-width: 142mm;
    opacity: 0.9;
    margin: 0;
  }}
  .cover-meta-grid {{
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 12px;
    margin-top: 14mm;
  }}
  .cover-stat {{
    background: {theme["cover_pill"]};
    border: 1px solid rgba(255,255,255,0.18);
    border-radius: 14px;
    padding: 12px 14px;
  }}
  .cover-stat span {{
    display: block;
    font-size: 16pt;
    font-weight: 800;
    line-height: 1.1;
  }}
  .cover-stat label {{
    display: block;
    font-size: 8.0pt;
    text-transform: uppercase;
    letter-spacing: 0.1em;
    opacity: 0.8;
    margin-top: 4px;
  }}
  .cover-gk-note {{
    display: inline-block;
    margin-top: 12px;
    padding: 4px 10px;
    border-radius: 6px;
    border: 1px dashed {theme["accent"]};
    background: {theme["cover_pill"]};
    font-size: 8.5pt;
    opacity: 0.92;
  }}
  .toc-page {{
    font-family: {theme["mono_font"]};
    font-size: 8pt;
    font-weight: 700;
    color: {theme["accent"]};
    font-variant-numeric: tabular-nums;
    min-width: 18px;
    text-align: right;
  }}
  .cover-footer {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding-top: 12px;
    border-top: 1px solid rgba(255,255,255,0.22);
    font-size: 9.5pt;
    opacity: 0.9;
  }}
  /* Content wrapper */
  .nf-content {{
    position: relative;
    z-index: 1;
  }}
  .layout-col2 .nf-body {{
    column-count: 2;
    column-gap: 14px;
    font-size: 8.3pt;
    line-height: 1.40;
  }}
  .layout-col3 .nf-body {{
    column-count: 3;
    column-gap: 11px;
    font-size: 8.0pt;
    line-height: 1.34;
  }}
  /* Item 1: Tables in multi-column layouts span cleanly across all columns & never overflow */
  .layout-col2 .nf-body table,
  .layout-col3 .nf-body table {{
    column-span: all;
    width: 100%;
    max-width: 100%;
    table-layout: fixed;
    overflow-wrap: anywhere;
    word-break: break-word;
    margin: 8px 0 10px 0;
  }}
  .layout-col2 .nf-body th, .layout-col2 .nf-body td,
  .layout-col3 .nf-body th, .layout-col3 .nf-body td {{
    overflow-wrap: anywhere;
    word-break: break-word;
    font-size: 8.0pt;
    padding: 4px 6px;
  }}
  /* Item 7: Smaller, tighter heading scale for 2col/3col/cheat-sheet layouts */
  .layout-col2 .nf-body h1,
  .layout-col3 .nf-body h1 {{
    column-span: all;
    font-size: 16pt;
    line-height: 1.18;
    margin: 4px 0 8px 0;
  }}
  .layout-col2 .nf-body h2.nf-chapter {{
    font-size: 10.6pt;
    line-height: 1.2;
    gap: 6px;
    margin: 10px 0 5px 0;
  }}
  .layout-col3 .nf-body h2.nf-chapter {{
    font-size: 9.6pt;
    line-height: 1.18;
    gap: 5px;
    margin: 8px 0 4px 0;
  }}
  .layout-col2 .nf-body h2.nf-chapter .nf-sec-num,
  .layout-col3 .nf-body h2.nf-chapter .nf-sec-num {{
    font-size: 8.0pt;
    padding: 1px 5px;
  }}
  .layout-col2 .nf-body h3 {{
    font-size: 9.1pt;
    line-height: 1.22;
    margin: 7px 0 3px 0;
  }}
  .layout-col3 .nf-body h3 {{
    font-size: 8.3pt;
    line-height: 1.2;
    margin: 6px 0 2.5px 0;
  }}
  .layout-col2 .nf-body .nf-tldr,
  .layout-col3 .nf-body .nf-tldr {{
    column-span: all;
    font-size: 8.0pt;
    padding: 6px 9px;
    margin: 4px 0 8px 0;
  }}
  .layout-cornell .nf-body h3 {{
    background: {theme["surface"]};
    border-left: 4px solid {theme["accent2"]};
    padding: 5px 10px;
    border-radius: 0 8px 8px 0;
  }}
  .layout-interview .nf-body {{
    font-size: 8.6pt;
    line-height: 1.42;
  }}
  /* Table of Contents */
  .nf-toc {{
    background: {theme["surface"]};
    border: 1px solid {theme["border"]};
    border-radius: 14px;
    padding: 16px 20px;
    margin-bottom: 18px;
    break-inside: avoid;
  }}
  .toc-head {{
    font-size: 9pt;
    font-weight: 800;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    color: {theme["accent"]};
    margin-bottom: 10px;
  }}
  .toc-grid {{
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 6px 18px;
  }}
  .toc-item {{
    display: flex;
    align-items: center;
    gap: 8px;
    text-decoration: none;
    color: {theme["ink"]};
    font-size: 9pt;
    padding: 3px 0;
  }}
  .toc-num {{
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 22px;
    height: 22px;
    border-radius: 6px;
    background: {theme["accent"]};
    color: #fff;
    font-size: 8.0pt;
    font-weight: 800;
    flex-shrink: 0;
  }}
  .toc-label {{ font-weight: 600; }}
  .toc-dots {{ flex: 1; border-bottom: 1px dotted {theme["border"]}; }}
  /* Headings */
  .nf-body h1 {{
    font-family: {theme["heading_font"]};
    font-size: 20pt;
    color: {theme["accent"]};
    border-bottom: 3px solid {theme["accent"]};
    padding-bottom: 6px;
    margin: 0 0 12px 0;
    break-after: avoid;
  }}
  h2.nf-chapter {{
    font-family: {theme["heading_font"]};
    font-size: 13.5pt;
    font-weight: 800;
    color: {theme["ink"]};
    display: flex;
    align-items: center;
    gap: 10px;
    margin: 18px 0 9px 0;
    padding-bottom: 5px;
    border-bottom: 2px solid {theme["border"]};
    break-inside: avoid !important;
    page-break-inside: avoid !important;
    break-after: avoid !important;
    page-break-after: avoid !important;
  }}
  .nf-sec-num {{
    display: inline-flex;
    align-items: center;
    justify-content: center;
    min-width: 26px;
    height: 26px;
    padding: 0 6px;
    border-radius: 8px;
    background: {theme["table_head_bg"]};
    color: {theme["table_head_ink"]};
    font-size: 9pt;
    font-weight: 800;
    flex-shrink: 0;
  }}
  h3 {{
    font-family: {theme["heading_font"]};
    font-size: 10.8pt;
    font-weight: 700;
    color: {theme["accent"]};
    margin: 12px 0 4px 0;
    break-after: avoid;
  }}
  p {{ margin: 0 0 7px 0; orphans: 3; widows: 3; }}
  ul, ol {{ margin: 4px 0 9px 18px; padding: 0; orphans: 2; widows: 2; }}
  li {{ margin-bottom: 3px; break-inside: avoid; page-break-inside: avoid; }}
  blockquote {{
    margin: 10px 0 12px 0;
    padding: 10px 14px;
    background: {theme["surface"]};
    border-left: 4px solid {theme["accent"]};
    border-radius: 0 10px 10px 0;
    font-size: 9.6pt;
    break-inside: avoid;
  }}
  blockquote p:last-child {{ margin-bottom: 0; }}
  strong {{
    color: {theme["ink"]};
    font-weight: 700;
  }}
  strong.nf-chip {{
    background: {"rgba(122,162,255,0.16)" if theme["is_dark_page"] else "rgba(194,83,45,0.09)"};
    padding: 0 3px;
    border-radius: 4px;
  }}
  code {{
    font-family: 'Cascadia Code', 'Consolas', 'JetBrains Mono', monospace;
    font-variant-ligatures: none;
    font-size: 8.5pt;
    background: {"#1e293b" if theme["is_dark_page"] else "#f1f5f9"};
    color: {"#7dd3fc" if theme["is_dark_page"] else theme["accent"]};
    padding: 1px 4px;
    border-radius: 4px;
    border: 1px solid {theme["border"]};
    white-space: nowrap;
  }}
  /* Callouts */
  .nf-callout {{
    border-left: 4px solid {theme["accent"]};
    border-radius: 0 11px 11px 0;
    padding: 9px 13px;
    margin: 10px 0 12px 0;
    break-inside: avoid;
    page-break-inside: avoid;
  }}
  .nf-callout-head {{
    font-size: 8.0pt;
    font-weight: 800;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    margin-bottom: 3px;
    display: flex;
    align-items: center;
    gap: 5px;
  }}
  .nf-callout-body p:last-child, .nf-callout-body ul:last-child {{ margin-bottom: 0; }}
  /* Tables */
  table {{
    width: 100%;
    max-width: 100%;
    table-layout: fixed;
    overflow-wrap: anywhere;
    word-break: break-word;
    border-collapse: separate;
    border-spacing: 0;
    margin: 10px 0 13px 0;
    font-size: 8.9pt;
    border: 1px solid {theme["border"]};
    border-radius: 10px;
    overflow: hidden;
    break-inside: avoid;
    page-break-inside: avoid;
  }}
  thead th {{
    background: {theme["table_head_bg"]};
    color: {theme["table_head_ink"]};
    text-align: left;
    padding: 7px 9px;
    font-weight: 700;
    font-size: 8.3pt;
    letter-spacing: 0.02em;
  }}
  tbody td {{
    padding: 6px 9px;
    border-top: 1px solid {theme["border"]};
    vertical-align: top;
  }}
  tbody tr:nth-child(even) {{ background: {theme["zebra_bg"]}; }}
  /* Syntax Highlighted Code Blocks */
  .nf-code {{
    border-radius: 10px;
    overflow: hidden;
    margin: 10px 0 12px 0;
    border: 1px solid {theme["border"]};
    break-inside: avoid;
    page-break-inside: avoid;
  }}
  .nf-code.code-dark {{ background: #141923; color: #f8f8f2; border-color: #263147; }}
  .nf-code.code-light {{ background: #f8fafc; color: #1e293b; border-color: #cbd5e1; }}
  .nf-code-bar {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 4px 10px;
    font-size: 8pt;
    font-weight: 700;
    letter-spacing: 0.08em;
  }}
  .code-dark .nf-code-bar {{ background: #1e2636; color: #cbd5e1; border-bottom: 1px solid #2b364d; }}
  .code-light .nf-code-bar {{ background: #e2e8f0; color: #334155; border-bottom: 1px solid #cbd5e1; }}
  .nf-code-body {{
    font-family: 'Cascadia Code', 'Consolas', 'JetBrains Mono', monospace;
    font-variant-ligatures: none;
    padding: 7px 0;
    line-height: 1.44;
  }}
  .code-md .nf-code-body {{ font-size: 8.2pt; }}
  .code-sm .nf-code-body {{ font-size: 8.0pt; }}
  .cl {{
    display: flex;
    align-items: baseline;
    padding: 0 10px 0 0;
    white-space: pre-wrap;
    word-break: break-word;
  }}
  .cl.is-hl {{
    background: rgba(250, 204, 21, 0.20);
    border-left: 3px solid #facc15;
  }}
  .ln {{
    width: 30px;
    padding-right: 9px;
    text-align: right;
    opacity: 0.45;
    user-select: none;
    flex-shrink: 0;
    font-size: 8pt;
  }}
  .lc {{ flex: 1; }}
  /* Big-O chips */
  .bigo {{
    display: inline-block;
    font-family: 'Cascadia Code', 'Consolas', monospace;
    font-size: 8.2pt;
    font-weight: 700;
    padding: 1px 6px;
    border-radius: 999px;
    white-space: nowrap;
  }}
  .bigo-green {{ background: #dcfce7; color: #166534; border: 1px solid #86efac; }}
  .bigo-amber {{ background: #fef3c7; color: #92400e; border: 1px solid #fcd34d; }}
  .bigo-red {{ background: #ffe4e6; color: #9f1239; border: 1px solid #fda4af; }}
  /* Figures & Images (55-65% default, max 30% content height, keep with following paragraph) */
  .nf-fig {{
    margin: 10px auto 12px auto;
    padding: 6px;
    background: {theme["surface"]};
    border: 1px solid {theme["border"]};
    border-radius: 10px;
    break-inside: avoid;
    page-break-inside: avoid;
    break-after: avoid;
    page-break-after: avoid;
    text-align: center;
  }}
  .nf-fig img {{
    max-width: 100%;
    max-height: 78mm;
    width: auto;
    height: auto;
    object-fit: contain;
    border-radius: 7px;
    display: block;
    margin: 0 auto;
  }}
  .nf-fig-legend {{ display: flex; flex-wrap: wrap; justify-content: center; gap: 6px; margin-top: 5px; }}
  .nf-leg-pill {{ display: inline-flex; align-items: center; gap: 4px; padding: 1.5px 7px; border-radius: 999px; font-size: 8pt; font-weight: 600; font-style: normal; background: {theme["surface"]}; border: 1px solid {theme["border"]}; color: {theme["ink"]}; }}
  .nf-leg-dot {{ display: inline-block; width: 6px; height: 6px; border-radius: 50%; flex-shrink: 0; }}
  .nf-fig figcaption {{
    font-size: 8.0pt;
    color: {theme["muted"]};
    font-style: italic;
    margin-top: 5px;
    line-height: 1.35;
  }}
  .img-sm {{ max-width: 48%; }}
  .img-half {{ max-width: 48%; }}
  .img-md {{ max-width: 60%; }}
  .img-full {{ max-width: 65%; }}
  .img-left {{ float: left; margin: 4px 14px 10px 0; }}
  .img-right {{ float: right; margin: 4px 0 10px 14px; }}
  .nf-gallery-grid {{
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 12px;
  }}
  .nf-gloss-grid {{
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }}
  .nf-gloss-chip {{
    font-size: 8.2pt;
    padding: 3px 9px;
    border-radius: 999px;
    background: {theme["surface"]};
    border: 1px solid {theme["border"]};
    color: {theme["accent"]};
    font-weight: 600;
  }}
  .cover-logo {{ max-height: 36px; max-width: 140px; object-fit: contain; border-radius: 6px; }}
  .nf-extra-page {{ page-break-before: always; break-before: page; padding-top: 2mm; }}
  .nf-extra-section {{ margin-top: 16px; break-inside: avoid; }}
  .nf-eq-grid {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 10px; margin-top: 10px; }}
  .nf-eq-card {{ position: relative; background: {theme["surface"]}; border: 1px solid {theme["border"]}; border-radius: 10px; padding: 10px; break-inside: avoid; }}
  .nf-eq-num {{ font-size: 8pt; font-weight: 800; color: {theme["accent"]}; margin-bottom: 2px; }}
  .top-grid {{ display: grid; gap: 6px; margin-top: 8px; }}
  .top-item {{ display: flex; gap: 10px; align-items: flex-start; padding: 7px 10px; background: {theme["surface"]}; border-radius: 9px; border-left: 3px solid {theme["accent"]}; font-size: 8.8pt; }}
  .top-idx {{ font-weight: 900; color: {theme["accent"]}; font-size: 10pt; min-width: 18px; }}
  .kd-list li {{ margin-bottom: 5px; font-size: 8.9pt; }}
  .st-list {{ display: grid; gap: 10px; margin-top: 10px; }}
  .st-q, .st-a {{ display: flex; gap: 10px; align-items: flex-start; padding: 9px 12px; border-radius: 10px; background: {theme["surface"]}; border: 1px solid {theme["border"]}; break-inside: avoid; font-size: 9pt; }}
  .st-qnum {{ background: {theme["accent"]}; color: #fff; font-weight: 800; font-size: 8pt; padding: 2px 7px; border-radius: 6px; flex-shrink: 0; }}
  .st-anum {{ background: #10b981; color: #fff; font-weight: 800; font-size: 8pt; padding: 2px 7px; border-radius: 6px; flex-shrink: 0; }}
  .st-lines {{ height: 22px; border-bottom: 1px dashed {theme["border"]}; margin-top: 8px; }}
  .nf-qr-card {{ display: flex; align-items: center; gap: 14px; margin-top: 18px; padding: 12px 14px; border-radius: 12px; background: {theme["surface"]}; border: 1px solid {theme["border"]}; break-inside: avoid; }}
  .nf-qr-card img {{ width: 76px; height: 76px; border-radius: 6px; border: 1px solid {theme["border"]}; background: #fff; padding: 3px; }}
  .nf-qr-sub {{ font-size: 8.0pt; color: {theme["muted"]}; margin-top: 3px; }}
  .nf-keep {{ break-inside: avoid; page-break-inside: avoid; }}
  .nf-math-block {{ margin: 10px 0; text-align: center; padding: 8px 12px; background: {theme["surface"]}; border-radius: 10px; border: 1px solid {theme["border"]}; break-inside: avoid; }}
  .nf-mermaid-wrap {{ margin: 12px 0 14px; border: 1.5px solid {theme["border"]}; border-radius: 14px; background: {"#131C31" if theme["is_dark_page"] else "#FFFFFF"}; padding: 0 12px 12px; text-align: center; break-inside: avoid !important; page-break-inside: avoid !important; display: block; }}
  .nf-mmd-head {{ display: flex; align-items: center; padding: 7px 12px; margin: 0 -12px 10px; border-bottom: 1px solid {theme["border"]}; border-radius: 12px 12px 0 0; background: {theme["surface"]}; break-after: avoid; page-break-after: avoid; }}
  .nf-mmd-pill {{ display: inline-block; font-family: 'Inter', sans-serif; font-size: 8pt; font-weight: 800; letter-spacing: 0.08em; color: #FFFFFF; background: {theme["accent"]}; padding: 2px 8px; border-radius: 999px; }}
  .nf-mermaid-wrap svg {{ max-width: 100% !important; max-height: 138mm !important; width: auto !important; height: auto !important; display: block; margin: 0 auto; }}
  .nf-mermaid-wrap .node rect, .nf-mermaid-wrap .node polygon, .nf-mermaid-wrap .node circle {{ rx: 8px; ry: 8px; stroke-width: 1.7px !important; }}
  .nf-mermaid-wrap .edgePath .path {{ stroke-width: 1.8px !important; }}
  .nf-mermaid-wrap .cluster rect {{ rx: 12px; ry: 12px; stroke-dasharray: 5 3; stroke-width: 1.4px !important; }}
  .nf-chart-wrap {{ margin: 12px auto; padding: 12px; height: 240px; max-width: 620px; background: #fff; border: 1px solid {theme["border"]}; border-radius: 12px; break-inside: avoid; }}
  .nf-svg-wrap {{ margin: 12px 0; text-align: center; break-inside: avoid; }}
  .nf-svg-ds {{ max-width: 100%; height: auto; }}
  .nf-ds-fallback {{ font-size: 8.2pt; color: {theme["muted"]}; background: {theme["surface"]}; padding: 8px; border-radius: 8px; border: 1px dashed {theme["border"]}; }}
  .dr-changed {{ background: #fef3c7 !important; color: #92400e !important; font-weight: 700; border-bottom: 2px solid #f59e0b !important; }}
  .nf-check-flag {{ display: inline-block; font-size: 8pt; font-weight: 800; text-transform: uppercase; letter-spacing: 0.05em; padding: 0 5px; margin-left: 3px; border-radius: 999px; background: #fef3c7; color: #92400e; border: 1px solid #f59e0b; vertical-align: middle; }}
  .nf-prereq {{ display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 10px 14px; margin: 10px 0 14px; border-radius: 12px; background: {theme["surface"]}; border: 1px solid {theme["border"]}; break-inside: avoid; }}
  .pr-col {{ flex: 1; }}
  .pr-center {{ text-align: center; }}
  .pr-lbl {{ font-size: 8pt; font-weight: 800; text-transform: uppercase; letter-spacing: 0.08em; color: {theme["muted"]}; margin-bottom: 4px; }}
  .pr-list {{ display: flex; flex-wrap: wrap; gap: 4px; }}
  .pr-chip {{ font-size: 8pt; font-weight: 600; padding: 2px 8px; border-radius: 999px; }}
  .pr-before {{ background: #e2e8f0; color: #334155; }}
  .pr-cur {{ background: {theme["accent"]}; color: #fff; font-weight: 800; }}
  .pr-next {{ background: #dcfce7; color: #166534; }}
  .pr-arrow {{ font-size: 14pt; color: {theme["accent"]}; font-weight: 800; }}
  .nf-stat-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr)); gap: 10px; margin: 10px 0; break-inside: avoid; }}
  .nf-stat-card {{ padding: 10px 12px; border-radius: 12px; background: {theme["surface"]}; border: 1px solid {theme["border"]}; border-top: 3px solid {theme["accent"]}; }}
  .sc-val {{ font-size: 16pt; font-weight: 900; color: {theme["accent"]}; line-height: 1.1; }}
  .sc-lbl {{ font-size: 8pt; font-weight: 700; text-transform: uppercase; color: {theme["muted"]}; margin-top: 3px; }}
  .sc-sub {{ font-size: 8pt; color: {theme["muted"]}; margin-top: 2px; }}
  .nf-timeline {{ border-left: 3px solid {theme["accent"]}; margin: 10px 0 12px 10px; padding-left: 14px; break-inside: avoid; }}
  .tl-item {{ position: relative; margin-bottom: 9px; }}
  .tl-dot {{ position: absolute; left: -21px; top: 4px; width: 10px; height: 10px; border-radius: 50%; background: {theme["accent"]}; border: 2px solid {theme["bg"]}; }}
  .tl-time {{ font-size: 8pt; font-weight: 800; color: {theme["accent"]}; text-transform: uppercase; }}
  .tl-body p {{ margin: 2px 0 0; font-size: 8.6pt; color: {theme["muted"]}; }}
  .nf-steps {{ display: grid; gap: 6px; margin: 10px 0; break-inside: avoid; }}
  .st-item {{ display: flex; align-items: center; gap: 10px; padding: 6px 10px; background: {theme["surface"]}; border-radius: 9px; border: 1px solid {theme["border"]}; }}
  .st-num {{ width: 22px; height: 22px; border-radius: 50%; background: {theme["accent"]}; color: #fff; font-size: 8pt; font-weight: 800; display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0; }}
  hr {{ border: none; border-top: 1px solid {theme["border"]}; margin: 14px 0; }}
  {theme_extra_css}
  {compact_fit_css}
  __NF_PRINT_PROFILE_CSS__
</style>
</head>
<body>
  {watermark_html}
  {cover_html}
  <main class="nf-content {layout_cls}">
    {toc_html}
    <div class="nf-body">
      __NF_HOW_TO_USE__
      {body_html}
      {glossary_html}
      {extras_html}
      __NF_INDEX_HTML__
    </div>
  </main>
  {boot_script}
</body>
</html>"""

    from backend.render.typography import (
        apply_smart_typography,
        auto_number_figures_and_tables,
        build_bold_term_index_html,
        build_print_profile_css,
        optimize_inline_images_for_pdf,
    )

    p3_css = build_print_profile_css(
        print_profile=print_profile,
        page_size=page_size,
        duplex_gutter=duplex_gutter,
        tablet_crop=tablet_crop,
        hyphenate=True,
        lang=lang,
    )
    show_how_to = how_to_use_strip if how_to_use_strip is not None else (word_count >= 1000)
    how_to_html = (
        '<aside class="nf-how-to-use"><strong class="nf-smallcaps">How to use these notes:</strong> '
        'Start with the TL;DR for the core idea, trace any tables or code step by step, '
        'then drill Quick Revision before closing.</aside>'
        if show_how_to
        else ""
    )
    idx_html = build_bold_term_index_html(body_html) if include_index else ""
    full_html = (
        full_html.replace("__NF_PRINT_PROFILE_CSS__", p3_css)
        .replace("__NF_HOW_TO_USE__", how_to_html)
        .replace("__NF_INDEX_HTML__", idx_html)
    )
    full_html = apply_smart_typography(full_html)
    full_html, numbered_items = auto_number_figures_and_tables(
        full_html,
        include_list=(include_lof or word_count >= 2500),
    )
    if optimize_images:
        full_html = optimize_inline_images_for_pdf(full_html)

    return {
        "html": full_html,
        "title": doc_title,
        "running_header": header_text or doc_title,
        "theme_id": theme["id"],
        "word_count": word_count,
        "sections_count": len(toc_entries),
        "toc_titles": toc_titles,
        "images_used": sorted(used_images),
        "numbered_items": numbered_items,
        "print_profile": print_profile,
        "contrast_report": {"accent": acc_fix, "ink": ink_fix},
        "warnings": warnings,
        "is_dark_page": bool(theme["is_dark_page"]),
    }
