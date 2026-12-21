"""Unit tests for Phase 3 PDF typography, print profiles, numbering, metadata, and L10 >=8pt fix."""

from __future__ import annotations

from pathlib import Path

from pypdf import PdfReader

from backend.pdf.exporter import export_pdf_with_accurate_toc, render_html_to_pdf
from backend.pdf.lint import lint_pdf
from backend.render.pdf_html import build_pdf_html
from backend.render.typography import (
    apply_smart_typography,
    auto_number_figures_and_tables,
    build_bold_term_index_html,
    build_print_profile_css,
    verify_grayscale_contrast,
)


def test_smart_typography_skips_code_and_tags() -> None:
    src = '<p>He said "it\'s fast" -- wait...</p><pre><code>x = "raw" -- keep...</code></pre>'
    out = apply_smart_typography(src)
    assert "\u201cit\u2019s fast\u201d" in out
    assert "\u2013" in out and "\u2026" in out
    assert '<code>x = "raw" -- keep...</code>' in out


def test_print_profiles_and_page_geometries() -> None:
    ps = build_print_profile_css(print_profile="print_saver", page_size="Letter", duplex_gutter=True)
    assert "size: Letter" in ps and "@page :left" in ps and "Print-saver" in ps
    gs = build_print_profile_css(print_profile="grayscale_safe", page_size="A5", tablet_crop=True)
    assert "size: A5" in gs and "grayscale(100%)" in gs and "8mm" in gs


def test_auto_numbering_crossrefs_and_index() -> None:
    html = (
        '<p>See Table 1 and Figure 1 below.</p>'
        '<figure class="nf-fig"><img alt="x" src="a.png"><figcaption>Analogy</figcaption></figure>'
        '<table><thead><tr><th>Metric</th></tr></thead><tbody><tr><td>10</td></tr></tbody></table>'
        '<strong class="nf-chip">Binary Search</strong>'
    )
    out, items = auto_number_figures_and_tables(html, include_list=True)
    assert len(items) == 2
    assert 'id="fig-1"' in out and 'id="tbl-1"' in out
    assert 'href="#fig-1"' in out and 'href="#tbl-1"' in out
    assert "List of Figures &amp; Tables" in out
    idx = build_bold_term_index_html(out)
    assert "Binary Search" in idx


def test_l10_passes_and_metadata_written(tmp_path: Path) -> None:
    md = (
        "# Binary Search & Lower Bound\n\n"
        "> **TL;DR:** Halve a sorted search interval on every iteration to locate targets or insertion boundaries in logarithmic time and constant extra space.\n\n"
        "## Intuition\n"
        'Binary search maintains the invariant that "if present, target stays in [lo, hi]" -- zero linear scan.\n\n'
        "| Case | Time | Space |\n| --- | --- | --- |\n| Best | O(1) | O(1) |\n| Worst | O(log n) | O(1) |\n\n"
        "```python\ndef lower_bound(a, t):\n    lo, hi = 0, len(a)\n    while lo < hi:\n        m = (lo + hi) // 2\n        if a[m] < t: lo = m + 1\n        else: hi = m\n    return lo\n```\n"
    )
    out_pdf = tmp_path / "p3_codex.pdf"
    res = export_pdf_with_accurate_toc(
        {
            "markdown_text": md,
            "theme_id": "codex",
            "title": "Binary Search & Lower Bound",
            "include_cover": True,
            "include_toc": True,
            "include_index": True,
            "include_lof": True,
            "how_to_use_strip": True,
            "print_profile": "screen",
        },
        out_pdf,
        subject="Algorithms Study Notes",
        keywords="binary search, dsa",
        language="en",
    )
    assert res["toc_page_numbers"]
    reader = PdfReader(str(out_pdf))
    assert reader.metadata.get("/Subject") == "Algorithms Study Notes"
    assert reader.metadata.get("/Keywords") == "binary search, dsa"
    assert str(reader.trailer["/Root"].get("/Lang")) == "en"

    lint = lint_pdf(out_pdf, res["built"]["html"], has_cover=True)
    assert lint["checks"]["min_font_size_ok"] is True, f"min_font_pt={lint.get('min_font_pt')} warnings={lint['warnings']}"
    assert (lint["min_font_pt"] or 0.0) >= 8.0


def test_grayscale_profile_contrast_and_size_cap(tmp_path: Path) -> None:
    md = (
        "# Grayscale QA\n\n"
        "> **TL;DR:** Confirm neutral luminance separation, crisp borders, and compact file size across a clean study document.\n\n"
        "## Core Table\n\n| Item | Value |\n| --- | --- |\n| Latency | 12 ms |\n| Throughput | 500 RPS |\n"
    )
    built = build_pdf_html(
        markdown_text=md,
        theme_id="codex",
        title="Grayscale QA",
        print_profile="grayscale_safe",
        include_cover=True,
        include_toc=True,
    )
    out_pdf = tmp_path / "gs.pdf"
    res = render_html_to_pdf(built["html"], out_pdf, title="Grayscale QA", quality="small", include_cover=True)
    gs = verify_grayscale_contrast(out_pdf)
    assert gs["passed"] is True, gs
    assert res["size_kb"] < 3072.0
