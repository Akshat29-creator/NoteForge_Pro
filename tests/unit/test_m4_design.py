"""M4 unit tests: WCAG AA contrast fixer, colorblind-safe chips, extra PDF sections, QR code, bookmarks."""

from __future__ import annotations

from pathlib import Path

from pypdf import PdfReader

from backend.pdf.exporter import render_html_to_pdf
from backend.render.contrast import auto_fix_contrast, contrast_ratio
from backend.render.extras import extract_formulas, extract_top_takeaways, generate_qr_data_uri
from backend.render.pdf_html import build_pdf_html


def test_wcag_contrast_autofix() -> None:
    # Pale yellow on white fails WCAG AA badly -> must auto-darken to >= 4.5
    bad = auto_fix_contrast("#fde047", "#ffffff", min_ratio=4.5)
    assert bad["ratio_before"] < 2.0
    assert bad["was_fixed"] is True
    assert bad["ratio_after"] >= 4.5 and bad["passes_aa"] is True

    # Dark navy on white already passes
    good = auto_fix_contrast("#1e3a8a", "#ffffff", min_ratio=4.5)
    assert good["was_fixed"] is False
    assert contrast_ratio("#1e3a8a", "#ffffff") >= 4.5


def test_extras_and_qr_generation() -> None:
    md = (
        "# ML Notes\n\n> **TL;DR:** Minimize empirical loss.\n\n"
        "$$J(\\theta) = \\frac{1}{m} \\sum_{i=1}^{m} (h_\\theta(x_i) - y_i)^2$$\n\n"
        "::: remember\nScale features before gradient descent.\n:::\n"
    )
    assert len(extract_formulas(md)) >= 1
    assert len(extract_top_takeaways(md)) >= 2
    qr = generate_qr_data_uri("http://127.0.0.1:8000/api/projects/prj_1/export/anki")
    assert qr.startswith("data:image/png;base64,")


def test_pdf_bookmarks_colorblind_and_extras(tmp_path: Path) -> None:
    md = (
        "# Gradient Descent\n\n> **TL;DR:** Step opposite the gradient.\n\n"
        "## Update Rule\n\n$$\\theta_{t+1} = \\theta_t - \\eta \\nabla J(\\theta_t)$$\n\n"
        "Runs in O(n) per epoch vs O(n^2) Hessian inversion.\n\n"
        "## Self Check\n\n**Q1:** Why standardize features?\n\n**A1:** Keeps loss contours spherical for faster convergence.\n"
    )
    built = build_pdf_html(
        markdown_text=md,
        theme_id="emerald_science",
        colorblind_safe=True,
        accent_override="#fde047",  # intentionally unreadable to test auto-fix!
        include_cover=True,
        include_toc=True,
        include_formula_sheet=True,
        include_top_ten=True,
        include_selftest=True,
        include_srs=True,
        include_qr=True,
    )
    assert built["contrast_report"]["accent"]["was_fixed"] is True
    assert "! O(n^2)" in built["html"] or "! O(n^2)" in built["html"].replace("&#x27;", "'")
    assert "Formula Sheet" in built["html"]
    assert "Spaced-Repetition Review Schedule" in built["html"]
    assert "Self-Test Answer Key" in built["html"]
    assert "data:image/png;base64," in built["html"]

    pdf_out = tmp_path / "m4_test.pdf"
    res = render_html_to_pdf(
        built["html"], pdf_out, title="Gradient Descent", bookmarks=built["toc_titles"]
    )
    assert res["page_count"] >= 4
    reader = PdfReader(str(pdf_out))
    assert len(reader.outline) >= 1
