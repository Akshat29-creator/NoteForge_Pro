"""Playwright Chromium (--disable-gpu) PDF exporter with authoritative pypdf page count."""

from __future__ import annotations

import logging
import shutil
import subprocess
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright
from pypdf import PdfReader, PdfWriter

from backend.config import PLAYWRIGHT_CHROMIUM_ARGS

logger = logging.getLogger("noteforge.pdf")


def render_html_to_pdf(
    html_content: str,
    out_path: Path,
    *,
    title: str = "NoteForge Pro Notes",
    running_header: str = "NoteForge Pro",
    page_size: str = "A4",
    quality: str = "print",
    include_cover: bool = True,
    pdfa_best_effort: bool = False,
    bookmarks: list[str] | None = None,
    author: str = "",
) -> dict[str, Any]:
    """Generate PDF via headless Chromium (--disable-gpu, 0 MB VRAM) and return exact pypdf page count."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_html = out_path.with_suffix(".render.html")
    tmp_html.write_text(html_content, encoding="utf-8")

    # Adjust Chromium scale slightly per quality preset
    scale = {"screen": 1.0, "print": 1.0, "small": 0.96}.get(quality, 1.0)

    header_tpl = (
        f'<div style="width:100%;font-size:7pt;font-family:Segoe UI,sans-serif;'
        f'color:#64748b;padding:0 14mm;display:flex;justify-content:space-between;">'
        f'<span>{running_header[:70]}</span><span>NoteForge Pro</span></div>'
    )
    footer_tpl = (
        '<div style="width:100%;font-size:7pt;font-family:Segoe UI,sans-serif;'
        'color:#64748b;padding:0 14mm;display:flex;justify-content:space-between;">'
        '<span>100% Local Study Notes</span>'
        '<span>Page <span class="pageNumber"></span> of <span class="totalPages"></span></span></div>'
    )

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=PLAYWRIGHT_CHROMIUM_ARGS)
            try:
                page = browser.new_page()
                page.goto(tmp_html.as_uri(), wait_until="load")
                try:
                    page.wait_for_function("window.__nfReady === true", timeout=10000)
                except Exception:
                    pass
                page.wait_for_timeout(180)
                page.pdf(
                    path=str(out_path),
                    format=page_size,
                    print_background=True,
                    scale=scale,
                    tagged=True,
                    outline=True,
                    display_header_footer=False,
                    prefer_css_page_size=True,
                )
            finally:
                browser.close()
    finally:
        tmp_html.unlink(missing_ok=True)

    # Best-effort metadata & authoritative page count via pypdf
    reader = PdfReader(str(out_path))
    page_count = len(reader.pages)
    writer = PdfWriter()
    writer.clone_document_from_reader(reader)
    meta_dict = {
        "/Title": title,
        "/Creator": "NoteForge Pro by Akshat Awasthi (Local Offline Studio)",
        "/Producer": "Playwright Chromium (--disable-gpu) + pypdf",
    }
    if author.strip():
        meta_dict["/Author"] = author.strip()
    writer.add_metadata(meta_dict)
    # Add clickable PDF outline bookmarks (Cover + TOC sections matched to pages by text scan)
    if page_count > 0:
        writer.add_outline_item(title=title, page_number=0)
        if bookmarks:
            page_texts = [(reader.pages[i].extract_text() or "").lower() for i in range(page_count)]
            for b_title in bookmarks[:24]:
                needle = b_title.lower()[:28]
                target_pg = 1 if (include_cover and page_count > 1) else 0
                for idx, ptxt in enumerate(page_texts):
                    if needle and needle in ptxt:
                        target_pg = idx
                        break
                try:
                    writer.add_outline_item(title=b_title, page_number=target_pg)
                except Exception:
                    pass
    meta_out = out_path.with_suffix(".meta.pdf")
    with meta_out.open("wb") as fh:
        writer.write(fh)
    meta_out.replace(out_path)

    pdfa_note = None
    if pdfa_best_effort:
        gs = shutil.which("gswin64c") or shutil.which("gs")
        if gs:
            pdfa_path = out_path.with_suffix(".pdfa.pdf")
            try:
                subprocess.run(
                    [
                        gs,
                        "-dPDFA=2",
                        "-dBATCH",
                        "-dNOPAUSE",
                        "-sProcessColorModel=DeviceRGB",
                        "-sDEVICE=pdfwrite",
                        f"-sOutputFile={pdfa_path}",
                        str(out_path),
                    ],
                    check=True,
                    timeout=60,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                if pdfa_path.exists():
                    pdfa_path.replace(out_path)
                    pdfa_note = "Converted with Ghostscript PDF/A-2."
            except Exception as exc:
                pdfa_note = f"Best-effort tagged PDF kept (Ghostscript failed: {exc})."
        else:
            pdfa_note = "Best-effort tagged PDF + metadata (Ghostscript not installed)."

    size_kb = round(out_path.stat().st_size / 1024.0, 1)
    return {
        "pdf_path": str(out_path),
        "filename": out_path.name,
        "page_count": page_count,
        "size_kb": size_kb,
        "pdfa_note": pdfa_note,
    }


def render_pdf_preview_pngs(pdf_path: Path, out_dir: Path, max_pages: int = 4) -> list[Path]:
    """Render first N PDF pages to PNG via pypdfium2 (Apache-2.0/BSD-3, zero VRAM)."""
    import pypdfium2 as pdfium

    out_dir.mkdir(parents=True, exist_ok=True)
    doc = pdfium.PdfDocument(str(pdf_path))
    outputs: list[Path] = []
    try:
        scale = 130.0 / 72.0
        for idx in range(min(max_pages, len(doc))):
            page = doc[idx]
            try:
                pil_img = page.render(scale=scale).to_pil().convert("RGB")
                p = out_dir / f"{pdf_path.stem}_page{idx+1}.png"
                pil_img.save(str(p), format="PNG")
                outputs.append(p)
            finally:
                page.close()
    finally:
        doc.close()
    return outputs
