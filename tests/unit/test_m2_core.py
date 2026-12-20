"""M2 unit tests: universal extractors, detection, downscaling, prompts, themes, PDF HTML & pypdf page count."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from backend.extract.detect import detect_domain, detect_language
from backend.extract.images import downscale_image_bytes
from backend.extract.universal import extract_file
from backend.pdf.exporter import render_html_to_pdf
from backend.render.pdf_html import build_pdf_html
from backend.render.prompts_lib import list_prompts
from backend.render.themes import list_themes


def test_detect_language_and_domain() -> None:
    assert detect_language("Binary search works on sorted arrays.") == "en"
    assert detect_language("बाइनरी सर्च सॉर्टेड एरे पर काम करता है") == "hi"
    assert detect_language("Yeh binary search kaise kaam karta hai aur isme time complexity kya hai?") == "hinglish"
    assert detect_domain("Binary search uses two pointer and big-o O(log n) time complexity") == ("computer_science", "dsa")
    assert detect_domain("System design uses Redis caching, Kafka queue, load balancer, and sharding") == ("computer_science", "hld")


def test_prompts_and_themes_loaded() -> None:
    prompts = list_prompts()
    ids = {p["id"] for p in prompts}
    assert "cs_dsa" in ids and "cs_aiml" in ids and "cs_hld" in ids and "detailed_study_notes" in ids
    themes = list_themes()
    assert len(themes) >= 8


def test_image_downscale_for_vision(tmp_path: Path) -> None:
    big = tmp_path / "big.png"
    Image.new("RGB", (2400, 1200), (240, 240, 250)).save(big)
    _, w, h, resized = downscale_image_bytes(big, max_edge_px=1536)
    assert resized is True
    assert max(w, h) == 1536
    assert h == 768


def test_csv_extraction_and_pdf_export(tmp_path: Path) -> None:
    csv_file = tmp_path / "bench.csv"
    csv_file.write_text("Algorithm,Best,Worst\nBinary Search,1,20\nLinear Search,1,1000000\n", encoding="utf-8")
    ext = extract_file(csv_file, "bench.csv")
    assert ext["source_type"] == "csv"
    assert "| Algorithm | Best | Worst |" in ext["extracted_text"]
    assert "Worst" in ext["metadata"]["chart_series"]

    img_file = tmp_path / "diag.png"
    Image.new("RGB", (600, 300), (79, 70, 229)).save(img_file)

    built = build_pdf_html(
        markdown_text=(
            "# Binary Search Guide\n\n> **TL;DR:** Halves search space each step.\n\n"
            "## Complexity\n\nBinary search runs in O(log n) time and O(1) space.\n\n"
            "![[img:diag.png|Halving diagram|size=half|align=center]]\n"
            "![[img:missing_fake.png|Should strip]]\n"
        ),
        theme_id="modern_gradient",
        include_cover=True,
        include_toc=True,
        include_glossary=True,
        available_images={"diag.png": img_file},
    )
    assert "bigo-green" in built["html"]
    assert "bigo-amber" in built["html"]
    assert "diag.png" in built["images_used"]
    assert any("missing_fake.png" in w for w in built["warnings"])

    pdf_out = tmp_path / "out.pdf"
    res = render_html_to_pdf(built["html"], pdf_out, title="Binary Search Guide", include_cover=True)
    assert pdf_out.exists()
    assert res["page_count"] == 2
