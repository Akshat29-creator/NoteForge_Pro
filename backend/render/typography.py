"""Phase 3 PDF typography, print profiles, figure/table auto-numbering, cross-references, and grayscale QA."""

from __future__ import annotations

import base64
import io
import re
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

SUPPORTED_PRINT_PROFILES = frozenset({"screen", "print_saver", "grayscale_safe"})
SUPPORTED_PAGE_SIZES = frozenset({"A4", "Letter", "A5"})


def apply_smart_typography(html_text: str) -> str:
    """Convert straight quotes/dashes/ellipses strictly inside visible text nodes (never code/pre/style/script)."""
    protected: dict[str, str] = {}

    def _stash(m: re.Match[str]) -> str:
        key = f"\x00NFT{len(protected)}\x00"
        protected[key] = m.group(0)
        return key

    work = re.sub(
        r"<(code|pre|script|style|svg)\b[\s\S]*?</\1>",
        _stash,
        html_text or "",
        flags=re.IGNORECASE,
    )

    parts = re.split(r"(<[^>]+>)", work)
    for i in range(0, len(parts), 2):
        txt = parts[i]
        if not txt or ("\"" not in txt and "'" not in txt and "--" not in txt and "..." not in txt):
            continue
        txt = txt.replace("---", "\u2014").replace("--", "\u2013").replace("...", "\u2026")
        # Smart double quotes (actual Unicode literals, never raw \u escapes)
        txt = re.sub(r'(^|[\s(\[>{])"(?=\S)', "\\1\u201c", txt)
        txt = txt.replace('"', "\u201d")
        # Smart apostrophes inside words / trailing
        txt = re.sub(r"(?<=\w)'(?=\w)", "\u2019", txt)
        txt = re.sub(r"(^|[\s(\[>{])'(?=\S)", "\\1\u2018", txt)
        txt = txt.replace("'", "\u2019")
        parts[i] = txt

    out = "".join(parts)
    for key, val in protected.items():
        out = out.replace(key, val)
    return out


def build_print_profile_css(
    *,
    print_profile: str = "screen",
    page_size: str = "A4",
    duplex_gutter: bool = False,
    tablet_crop: bool = False,
    hyphenate: bool = True,
    lang: str = "en",
) -> str:
    """Emit Phase 3 typographic, pagination, @page, and print-profile CSS (all text >= 8 pt)."""
    prof = print_profile if print_profile in SUPPORTED_PRINT_PROFILES else "screen"
    psize = page_size if page_size in SUPPORTED_PAGE_SIZES else "A4"

    if tablet_crop:
        margin_css = "margin: 8mm 8mm 9mm 8mm;"
    elif duplex_gutter:
        margin_css = "margin: 14mm 14mm 14mm 14mm;"
    else:
        margin_css = ""

    duplex_css = ""
    if duplex_gutter and not tablet_crop:
        duplex_css = """
@page :left  { margin-left: 12mm; margin-right: 20mm; }
@page :right { margin-left: 20mm; margin-right: 12mm; }
"""

    hyphen_css = (
        "p, li { hyphens: auto; -webkit-hyphens: auto; text-align: justify; text-justify: inter-word; }"
        if hyphenate and lang in {"en", "de", "fr", "es", "hi"}
        else "p, li { hyphens: none; text-align: left; }"
    )

    profile_css = ""
    if prof == "print_saver":
        profile_css = """
/* Print-saver: lightened fills + hatched callout accent bars to cut toner/ink */
.nf-callout, .nf-tldr, .nf-toc, .nf-eq-card {
  background: #FFFFFF !important;
  border: 1px solid #8A8A8A !important;
  background-image: none !important;
}
.nf-callout {
  border-left: 5px solid #404040 !important;
  box-shadow: inset 3px 0 0 repeating-linear-gradient(45deg, #404040, #404040 2px, #FFFFFF 2px, #FFFFFF 4px) !important;
}
.nf-code, .nf-code.code-dark, .nf-code.code-light, .nf-code-body {
  background: #F8F8F8 !important;
  color: #111111 !important;
  border-color: #9A9A9A !important;
}
.nf-code .nf-code-bar, .code-dark .nf-code-bar, .code-light .nf-code-bar {
  background: #E8E8E8 !important;
  color: #111111 !important;
  border-bottom: 1px solid #9A9A9A !important;
}
.nf-code-body *, .nf-code pre, .nf-code span { color: #111111 !important; background: transparent !important; }
.nf-cover { background: #FFFFFF !important; color: #111111 !important; }
"""
    elif prof == "grayscale_safe":
        profile_css = """
/* Grayscale-safe: pure neutral monochrome CSS (avoids body filter rasterization so PDF text stays vector!) */
html, body, .nf-cover, .nf-content { background: #FFFFFF !important; color: #111111 !important; }
.nf-cover { border-top: 28pt solid #111111 !important; border-bottom: 4pt solid #111111 !important; }
.nf-cover *, .cover-sub, .cover-meta, .cover-author, .cover-brand, .nf-muted { color: #000000 !important; }
.nf-cover svg { opacity: 0.14 !important; }
.cover-badge, .nf-cover-pill { background: #FFFFFF !important; color: #000000 !important; border: 1px solid #000000 !important; }
img { filter: grayscale(100%) contrast(1.08); }
.nf-doc-title, h1, h2, h3, h4, .nf-sec-num, .nf-section-badge, a { color: #111111 !important; border-color: #333333 !important; }
.nf-section-badge { background: #E6E6E6 !important; color: #111111 !important; }
.nf-callout, .nf-tldr, .nf-toc {
  background: #F4F4F4 !important;
  color: #111111 !important;
  border: 1px solid #2A2A2A !important;
  border-left: 5px solid #1A1A1A !important;
}
.nf-chip, .nf-gloss-chip, .nf-bigo, code {
  background: #EBEBEB !important;
  color: #111111 !important;
  border-color: #555555 !important;
}
.nf-code, .nf-code.code-dark, .nf-code.code-light, .nf-code-body, .nf-code-wrap, pre, pre code {
  background: #F6F6F6 !important;
  color: #111111 !important;
  border-color: #444444 !important;
}
.nf-code-body *, .nf-code pre, .nf-code span, .nf-code-wrap *, pre * { color: #111111 !important; background: transparent !important; }
.nf-code .nf-code-bar, .code-dark .nf-code-bar, .code-light .nf-code-bar, .nf-code-hdr, .nf-code-bar {
  background: #222222 !important;
  color: #FFFFFF !important;
}
.nf-code .nf-code-bar *, .code-dark .nf-code-bar *, .code-light .nf-code-bar *, .nf-code-hdr *, .nf-code-bar * { color: #FFFFFF !important; background: transparent !important; }
table thead th {
  background: #222222 !important;
  color: #FFFFFF !important;
}
"""

    return f"""
/* === Phase 3 Typography, Pagination & Print Profile ({prof}, {psize}) === */
@page {{ size: {psize}; {margin_css} }}
{duplex_css}
{hyphen_css}
h1, h2, h3, h4, h5, h6, code, pre, .nf-code, table th, .nf-badge {{
  hyphens: none !important;
  -webkit-hyphens: none !important;
  text-align: left;
}}
p, li {{ orphans: 3; widows: 3; }}
h1, h2, h3, h4, .nf-callout-title, figcaption {{
  break-after: avoid;
  page-break-after: avoid;
}}
table {{ font-variant-numeric: tabular-nums; }}
thead {{ display: table-header-group; }}
tr, .nf-fig, .nf-callout {{ break-inside: avoid; page-break-inside: avoid; }}
.nf-smallcaps {{ font-size: 8.2pt !important; text-transform: uppercase; letter-spacing: 0.06em; font-weight: 700; }}
.nf-continued {{ font-size: 8pt; font-style: italic; color: #555; }}
.nf-how-to-use {{
  border: 1px solid rgba(43,58,103,0.22);
  background: rgba(43,58,103,0.04);
  border-radius: 6px;
  padding: 9px 14px;
  margin: 10px 0 16px 0;
  font-size: 8.8pt;
  break-inside: avoid;
}}
.nf-lof, .nf-index {{
  border-top: 1px solid rgba(0,0,0,0.14);
  margin-top: 18px;
  padding-top: 12px;
  break-inside: avoid;
  font-size: 8.5pt;
}}
.nf-index-grid {{ display: flex; flex-wrap: wrap; gap: 6px 14px; }}
/* L10 floor: guarantee >= 8pt readable font size for body/code/tables/captions/headers/footers */
.nf-code-body, .code-sm .nf-code-body, .code-md .nf-code-body,
.nf-code-head, .nf-fig figcaption, .nf-gloss-chip, .nf-leg-pill,
.nf-eq-num, .nf-mmd-pill, .nf-check-flag, .pr-lbl, .sc-lbl, .sc-sub,
.tl-time, .nf-running-hdr, .nf-running-ftr, .nf-bigo, td, th {{
  font-size: max(8pt, 1em);
}}
.code-sm .nf-code-body {{ font-size: 8.2pt !important; }}
.nf-code-bar, .nf-code-head, .nf-fig figcaption, .nf-gloss-chip, .nf-leg-pill,
.nf-eq-num, .nf-mmd-pill, .nf-check-flag, .pr-lbl, .sc-lbl, .sc-sub,
.tl-time, .bigo, .nf-bigo, .toc-num {{ font-size: 8.2pt !important; }}
.toc-num {{ min-width: 20px !important; text-align: center; }}
.nf-how-to-use {{ font-size: 8.8pt !important; }}
{profile_css}
"""


def auto_number_figures_and_tables(html_text: str, *, include_list: bool = False) -> tuple[str, list[dict[str, str]]]:
    """Add Figure N / Table N ids + captions, link 'see Figure N'/'Table N', and optionally append LOF/LOT."""
    items: list[dict[str, str]] = []
    fig_n = 0
    tbl_n = 0

    def _num_fig(m: re.Match[str]) -> str:
        nonlocal fig_n
        fig_n += 1
        tag, inner = m.group(1), m.group(2)
        fid = f"fig-{fig_n}"
        cap_m = re.search(r"<figcaption[^>]*>([\s\S]*?)</figcaption>", inner)
        label = re.sub(r"<[^>]+>", "", cap_m.group(1)).strip() if cap_m else f"Figure {fig_n}"
        if cap_m and not re.match(r"^Figure\s+\d+", label, re.IGNORECASE):
            new_cap = re.sub(r"(<figcaption[^>]*>)", rf"\1<strong>Figure {fig_n}:</strong> ", inner, count=1)
            inner = new_cap
        items.append({"kind": "Figure", "num": str(fig_n), "id": fid, "label": label[:80]})
        if 'id="' not in tag:
            tag = tag[:-1] + f' id="{fid}">'
        return f"{tag}{inner}</figure>"

    out = re.sub(r"(<figure\b[^>]*class=\"[^\"]*nf-fig[^\"]*\"[^>]*>)([\s\S]*?)</figure>", _num_fig, html_text or "")

    def _num_tbl(m: re.Match[str]) -> str:
        nonlocal tbl_n
        tbl_n += 1
        tid = f"tbl-{tbl_n}"
        hdr_m = re.search(r"<th[^>]*>([\s\S]*?)</th>", m.group(2))
        first_th = re.sub(r"<[^>]+>", "", hdr_m.group(1)).strip() if hdr_m else f"Table {tbl_n}"
        items.append({"kind": "Table", "num": str(tbl_n), "id": tid, "label": first_th[:60]})
        tag = m.group(1)
        if 'id="' not in tag:
            tag = tag[:-1] + f' id="{tid}">'
        return f"{tag}{m.group(2)}</table>"

    out = re.sub(r"(<table\b[^>]*>)([\s\S]*?)</table>", _num_tbl, out)

    # Link explicit prose cross-references: "Figure 2" -> <a href="#fig-2">Figure 2</a>
    out = re.sub(
        r"(?<!href=\"#)(?<!>)\b(Figure|Table)\s+(\d+)\b",
        lambda m: f'<a class="nf-xref" href="#{"fig" if m.group(1)=="Figure" else "tbl"}-{m.group(2)}">{m.group(1)} {m.group(2)}</a>',
        out,
    )

    if include_list and items:
        rows = "".join(
            f'<li><a href="#{it["id"]}"><strong>{it["kind"]} {it["num"]}</strong></a> — {it["label"]}</li>'
            for it in items
        )
        lof_html = f'<section class="nf-lof"><h3>List of Figures &amp; Tables</h3><ul>{rows}</ul></section>'
        if "</body>" in out:
            out = out.replace("</body>", f"{lof_html}</body>", 1)
        else:
            out += lof_html
    return out, items


def build_bold_term_index_html(html_text: str) -> str:
    """Build an alphabetical Index block from short key-term chips (<strong class='nf-chip'>)."""
    terms = sorted(
        {
            re.sub(r"<[^>]+>", "", m.group(1)).strip().rstrip(":")
            for m in re.finditer(r'<strong\s+class="nf-chip"[^>]*>([\s\S]*?)</strong>', html_text or "")
        },
        key=str.lower,
    )
    terms = [t for t in terms if 2 <= len(t) <= 36][:60]
    if not terms:
        return ""
    chips = "".join(f'<span>{t}</span>' for t in terms)
    return f'<section class="nf-index"><h3>Index</h3><div class="nf-index-grid">{chips}</div></section>'


def optimize_inline_images_for_pdf(html_text: str, *, max_dim: int = 1280, jpeg_quality: int = 80) -> str:
    """Re-encode oversized inline base64 PNGs inside HTML to compact JPEG/PNG so 10p small PDF stays <3 MB."""
    def _opt(m: re.Match[str]) -> str:
        prefix, b64 = m.group(1), m.group(2)
        if len(b64) < 180_000:
            return m.group(0)
        try:
            raw = base64.b64decode(b64)
            with Image.open(io.BytesIO(raw)) as im:
                im_rgb = im.convert("RGB")
                im_rgb.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
                buf = io.BytesIO()
                im_rgb.save(buf, format="JPEG", quality=jpeg_quality, optimize=True)
                comp = base64.b64encode(buf.getvalue()).decode("ascii")
                if len(comp) < len(b64):
                    return f"data:image/jpeg;base64,{comp}"
        except Exception:
            return m.group(0)
        return f"{prefix}{b64}"

    return re.sub(r"(data:image/png;base64,)([A-Za-z0-9+/=]+)", _opt, html_text or "")


def verify_grayscale_contrast(pdf_path: Path) -> dict[str, Any]:
    """Convert rendered PDF pages to grayscale and measure dynamic contrast & ink legibility."""
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(str(pdf_path))
    p_ratios: list[float] = []
    try:
        for i in range(len(doc)):
            pg = doc[i]
            try:
                arr = np.asarray(pg.render(scale=72.0 / 72.0).to_pil().convert("L"), dtype=np.float32)
            finally:
                pg.close()
            lo = float(np.percentile(arr, 1))
            hi = float(np.percentile(arr, 99))
            l1 = (hi / 255.0) + 0.05
            l2 = (lo / 255.0) + 0.05
            p_ratios.append(round(max(l1, l2) / min(l1, l2), 2))
    finally:
        doc.close()
    min_cr = min(p_ratios) if p_ratios else 0.0
    return {"pages": len(p_ratios), "min_contrast_ratio": min_cr, "per_page": p_ratios, "passed": min_cr >= 4.5}
