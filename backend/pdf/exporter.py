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
    subject: str = "Study Notes",
    keywords: str = "",
    language: str = "en",
) -> dict[str, Any]:
    """Generate PDF via headless Chromium (--disable-gpu, 0 MB VRAM) and return exact pypdf page count."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_html = out_path.with_suffix(".render.html")
    tmp_html.write_text(html_content, encoding="utf-8")

    # Keep Chromium scale at 1.0 across all presets so L10 >=8pt font floor holds (small preset optimizes images instead)
    scale = {"screen": 1.0, "print": 1.0, "small": 1.0}.get(quality, 1.0)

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
        "/Subject": subject or title,
        "/Creator": "NoteForge Pro by Akshat Awasthi (Local Offline Studio)",
        "/Producer": "Playwright Chromium (--disable-gpu) + pypdf",
    }
    if keywords.strip():
        meta_dict["/Keywords"] = keywords.strip()
    if author.strip():
        meta_dict["/Author"] = author.strip()
    writer.add_metadata(meta_dict)
    try:
        from pypdf.generic import NameObject, TextStringObject

        writer._root_object[NameObject("/Lang")] = TextStringObject(language or "en")
    except Exception:
        pass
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


def export_pdf_with_accurate_toc(
    build_kwargs: dict[str, Any],
    out_path: Path,
    *,
    subject: str = "Study Notes",
    keywords: str = "",
    language: str = "en",
    quality: str = "screen",
) -> dict[str, Any]:
    """Two-pass PDF export ensuring TOC displays exact real rendered PDF page numbers (Rule L6)."""
    from backend.pdf.lint import extract_toc_page_numbers
    from backend.render.pdf_html import build_pdf_html

    built1 = build_pdf_html(**build_kwargs)
    res1 = render_html_to_pdf(
        built1["html"],
        out_path,
        title=built1["title"],
        author=str(build_kwargs.get("author") or ""),
        subject=subject,
        keywords=keywords,
        language=language,
        quality=quality,
        page_size=str(build_kwargs.get("page_size") or "A4"),
        bookmarks=built1["toc_titles"],
        include_cover=bool(build_kwargs.get("include_cover", True)),
    )
    toc_titles = built1.get("toc_titles") or []
    if not toc_titles or not build_kwargs.get("include_toc", True):
        return {**res1, "built": built1, "toc_page_numbers": {}}
    pages_map = extract_toc_page_numbers(out_path, toc_titles)
    built2 = build_pdf_html(**{**build_kwargs, "toc_page_numbers": pages_map})
    res2 = render_html_to_pdf(
        built2["html"],
        out_path,
        title=built2["title"],
        author=str(build_kwargs.get("author") or ""),
        subject=subject,
        keywords=keywords,
        language=language,
        quality=quality,
        page_size=str(build_kwargs.get("page_size") or "A4"),
        bookmarks=built2["toc_titles"],
        include_cover=bool(build_kwargs.get("include_cover", True)),
    )
    return {**res2, "built": built2, "toc_page_numbers": pages_map}
