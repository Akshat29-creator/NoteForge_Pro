"""Regression tests for:
1. Stuck Render spinner (RENDER finalized to done before persisting chat message & included in done SSE payload).
2. Removal of page_target_miss error/warning in PDF Lint.
3. Strict page-count fitting (e.g. 1,450 words + 2 images + cover + Codex -> <= 4 pages).
4. Default single-flow ('flowing') layout instead of silent multi-column override.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from PIL import Image
from pypdf import PdfReader

from backend.pdf.page_fit import compute_page_word_budget, render_pdf_with_page_fit
from backend.design.director import direct_design
from backend.pdf.exporter import render_html_to_pdf
from backend.pdf.lint import lint_pdf
from backend.render.theme_css import structural_theme_css
from backend.render.themes import get_theme


def _make_dummy_png(path: Path, color: tuple[int, int, int]) -> Path:
    img = Image.new("RGB", (1024, 640), color)
    img.save(path)
    return path


def _make_1450_word_hld_markdown(img1: str, img2: str) -> str:
    sections = []
    para = (
        "Distributed load balancers sit between clients and backend application pools, "
        "terminating TLS connections, enforcing health checks, routing requests with minimal "
        "latency, and absorbing sudden traffic bursts across availability zones. "
        "Stateful sticky sessions reduce cache misses when needed, while stateless services "
        "enable seamless horizontal autoscaling and zero-downtime rolling deployments. "
    )
    sections.append("# Load Balancers: System Design Guide\n")
    sections.append("> **TL;DR:** Load balancers distribute traffic reliably across healthy backend servers.\n")
    for idx in range(1, 7):
        sections.append(f"## {idx}. Architecture Component {idx}\n")
        for _ in range(5):
            sections.append(para + "\n")
        if idx == 2:
            sections.append(f"![[img:{img1}|Load Balancer Overview|size=full|align=center]]\n")
        if idx == 4:
            sections.append(f"![[img:{img2}|Health Check Cutaway|size=full|align=center]]\n")
        if idx == 3:
            sections.append(
                "```mermaid\n"
                "flowchart LR\n"
                "  Client --> LB[Load Balancer]\n"
                "  LB --> S1[App Server 1]\n"
                "  LB --> S2[App Server 2]\n"
                "```\n"
            )
    md = "\n".join(sections)
    assert len(md.split()) >= 1400, f"Expected >= 1400 words, got {len(md.split())}"
    return md


def test_director_defaults_to_flowing_for_dense_short_notes() -> None:
    d3 = direct_design(domain="hld", word_count=1451, target_pages=3, length_choice="standard")
    d4 = direct_design(domain="hld", word_count=1451, target_pages=4, length_choice="standard")
    assert d3["layout"] == "flowing"
    assert d4["layout"] == "flowing"


def test_codex_theme_respects_density_override() -> None:
    codex = get_theme("codex")
    css0 = structural_theme_css(codex, density_level=0)
    css2 = structural_theme_css(codex, density_level=2)
    assert "margin: 18mm 20mm 18mm 20mm" in css0
    assert "font-size: 10.5pt" in css0
    assert "margin: 18mm 20mm 18mm 20mm" not in css2
    assert "font-size: 10.5pt" not in css2


def test_page_word_budget_scales_with_pages_and_images() -> None:
    lo4, hi4 = compute_page_word_budget(4, include_cover=True, include_toc=False, planned_ai_images=2)
    lo8, hi8 = compute_page_word_budget(8, include_cover=True, include_toc=True, planned_ai_images=2)
    assert 100 <= lo4 < hi4 <= 650
    assert hi8 > hi4


def test_lint_pdf_never_emits_page_target_miss(tmp_path: Path) -> None:
    html = (
        "<html><body>"
        "<h1>Page 1</h1><p>Hello world content on page one.</p>"
        "<div style='page-break-before:always'></div>"
        "<h1>Page 2</h1><p>Hello world content on page two.</p>"
        "</body></html>"
    )
    out = tmp_path / "mismatch.pdf"
    render_html_to_pdf(html, out, title="Mismatch", include_cover=False)
    res = lint_pdf(out, html, is_dark_page=False, has_cover=False, target_min=1, target_max=1)
    assert res["page_count"] == 2
    assert res["checks"]["page_count_matches"] is True
    assert not any(w.get("code") == "page_target_miss" for w in res["warnings"])


def test_render_pdf_with_page_fit_honors_4_pages_codex_with_images(tmp_path: Path) -> None:
    img1 = _make_dummy_png(tmp_path / "lb_overview.png", (43, 58, 103))
    img2 = _make_dummy_png(tmp_path / "lb_health.png", (31, 122, 109))
    md = _make_1450_word_hld_markdown(img1.name, img2.name)
    out_pdf = tmp_path / "lb_4p.pdf"

    _built, pdf_info, lint_info = asyncio.run(
        render_pdf_with_page_fit(
            markdown_text=md,
            title="Load Balancers",
            theme_id="codex",
            layout="flowing",
            code_theme="dark",
            include_cover=True,
            include_toc=False,
            toc_explicit=False,
            available_images={img1.name: img1, img2.name: img2},
            image_captions={img1.name: "Load Balancer Overview", img2.name: "Health Check Cutaway"},
            out_pdf=out_pdf,
            is_dark_page=False,
            target_min=3,
            target_max=4,
        )
    )
    actual_pages = len(PdfReader(str(out_pdf)).pages)
    assert pdf_info["page_count"] == actual_pages
    assert actual_pages <= 4, f"Expected <= 4 pages, got {actual_pages} (density={lint_info['density_level_used']})"
    assert not any(w.get("code") == "page_target_miss" for w in lint_info["warnings"])


def test_pipeline_finalizes_render_stage_before_persisting_and_in_done_event() -> None:
    src = Path("backend/api/pg_studio_routes.py").read_text(encoding="utf-8")
    idx_render_done = src.index('_stage_ev("RENDER", "done"')
    idx_add_msg = src.index("await repo.add_message(pid, role=\"assistant\"")
    idx_done_event = src.index("event: done", idx_add_msg)
    assert idx_render_done < idx_add_msg
    assert "'stages': list(stage_log)" in src[idx_done_event : idx_done_event + 400]
