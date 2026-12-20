"""Automated PDF Lint quality auditor (rasterizes every page via PyMuPDF + inspects HTML/metadata)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import numpy as np
import pymupdf
from pypdf import PdfReader


def extract_toc_page_numbers(pdf_path: Path, toc_titles: list[str]) -> dict[str, int]:
    """Scan rendered PDF pages via PyMuPDF to find the exact 1-based page number of each TOC heading.
    Skips matches inside the TOC box itself so headings after page 2 never report the TOC's own page."""
    if not toc_titles or not pdf_path.is_file():
        return {}
    doc = pymupdf.open(str(pdf_path))
    raw_pages = [page.get_text() or "" for page in doc]
    doc.close()
    texts = [re.sub(r"\s+", " ", t.lower()) for t in raw_pages]
    mapping: dict[str, int] = {}
    start_idx = 1 if len(texts) > 1 else 0
    for idx_t, title in enumerate(toc_titles, start=1):
        needle = re.sub(r"\s+", " ", (title or "").strip().lower())[:34]
        if not needle:
            continue
        found_pages: list[int] = []
        for p_i in range(start_idx, len(texts)):
            t_low = texts[p_i]
            # Count occurrences; on a page containing 'contents' + 'tl;dr', headings appear once inside TOC
            hits = t_low.count(needle)
            if hits >= 2:
                mapping[title] = p_i + 1
                found_pages = [p_i + 1]
                break
            if hits == 1:
                found_pages.append(p_i + 1)
        if title not in mapping and found_pages:
            # If matched inside the TOC page (with 'contents') AND also on a later page, pick the later page!
            non_toc = [p for p in found_pages if not ("contents" in texts[p - 1] and p == start_idx + 1)]
            mapping[title] = non_toc[0] if non_toc else found_pages[0]
    return mapping


def lint_pdf(
    pdf_path: Path,
    html_content: str = "",
    *,
    is_dark_page: bool = False,
    has_cover: bool = True,
    target_min: int | None = None,
    target_max: int | None = None,
    contrast_passed: bool = True,
    enforce_target_warning: bool = False,
) -> dict[str, Any]:
    """Run all automated PDF quality checks and return structured warnings + pass flag."""
    warnings: list[dict[str, str]] = []
    checks: dict[str, bool] = {
        "no_empty_callouts": True,
        "no_orphaned_headings": True,
        "no_horizontal_overflow": True,
        "within_content_box": True,
        "no_excess_blank_pages": True,
        "no_image_only_pages": True,
        "no_oversize_images": True,
        "captions_and_alt_present": True,
        "images_near_sections": True,
        "fonts_embedded": True,
        "bookmarks_present": True,
        "contrast_aa": contrast_passed,
        "page_count_matches": True,
    }

    # 1b. Every <figure class="nf-fig"> must have non-empty alt text AND figcaption
    for m in re.finditer(r'<figure\b[^>]*class="[^"]*nf-fig[^"]*"[^>]*>([\s\S]*?)</figure>', html_content):
        frag = m.group(1)
        alt_m = re.search(r'<img\b[^>]*\balt="([^"]*)"', frag)
        cap_m = re.search(r"<figcaption[^>]*>([\s\S]*?)</figcaption>", frag)
        cap_txt = re.sub(r"<[^>]+>", "", cap_m.group(1)).strip() if cap_m else ""
        if not alt_m or not alt_m.group(1).strip() or not cap_txt:
            checks["captions_and_alt_present"] = False
            warnings.append({"code": "missing_caption_or_alt", "message": "Image figure is missing alt text or caption."})
            break

    # 1. Empty callouts or empty TL;DR blockquotes in HTML
    for m in re.finditer(r'class="nf-callout-body">([\s\S]*?)</div>', html_content):
        plain = re.sub(r"<[^>]+>", "", m.group(1)).strip()
        if not plain or plain.lower() in {"tl;dr:", "tldr:"}:
            checks["no_empty_callouts"] = False
            warnings.append({"code": "empty_callout", "message": "Empty callout box detected."})
            break
    if checks["no_empty_callouts"]:
        for m in re.finditer(r"<blockquote[^>]*>([\s\S]*?)</blockquote>", html_content):
            plain = re.sub(r"<[^>]+>", "", m.group(1)).strip()
            if not plain or plain.lower() in {"tl;dr:", "tldr:", "tl;dr", "tldr"}:
                checks["no_empty_callouts"] = False
                warnings.append({"code": "empty_callout", "message": "Empty TL;DR blockquote detected."})
                break

    # 2. PDF rasterization + structural audit
    doc = pymupdf.open(str(pdf_path))
    page_count = len(doc)
    bg_target = np.array([14, 20, 36]) if is_dark_page else np.array([255, 255, 255])
    blank_pages: list[int] = []
    image_only_pages: list[int] = []
    oversize_image_pages: list[int] = []
    overflow_pages: list[int] = []
    content_box_pages: list[int] = []
    orphan_pages: list[int] = []
    page_texts_low: list[str] = []
    page_has_img: list[bool] = []
    fonts_total = 0

    for i, page in enumerate(doc):
        pno = i + 1
        fonts_total += len(page.get_fonts() or [])
        rect = page.rect
        # Content box inside A4/Letter horizontal margins (~10mm = 28.3pt minimum margin; cover is full-bleed)
        is_cover = has_cover and pno == 1
        cb_left = 0.0 if is_cover else 24.0
        cb_right = rect.width if is_cover else rect.width - 24.0

        # Overflow check on text blocks + strict content-box check on text blocks & images/drawings
        blocks = page.get_text("blocks") or []
        for b in blocks:
            x0, y0, x1, y1, text, *_ = b
            if not text.strip():
                continue
            if x1 > rect.width + 8:
                overflow_pages.append(pno)
                break
            if not is_cover and (x0 < cb_left - 4 or x1 > cb_right + 4):
                content_box_pages.append(pno)
                break
        usable_h = max(1.0, rect.height - 86.0)
        page_texts_low.append(re.sub(r"\s+", " ", (page.get_text() or "").lower()))
        imgs_info = page.get_image_info(xrefs=False) or []
        page_has_img.append(len(imgs_info) > 0)

        if not is_cover:
            body_text_chars = sum(len(b[4].strip()) for b in blocks if b[4].strip() and b[1] > 42 and b[3] < rect.height - 38)
            if imgs_info and body_text_chars < 30:
                image_only_pages.append(pno)
            for img_info in imgs_info:
                bbox = img_info.get("bbox")
                if bbox:
                    ih = float(bbox[3] - bbox[1])
                    iw = float(bbox[2] - bbox[0])
                    if ih > usable_h * 0.34 or iw > (cb_right - cb_left) * 0.98:
                        oversize_image_pages.append(pno)
                        break

        if not is_cover and pno not in content_box_pages:
            for img_info in imgs_info:
                bbox = img_info.get("bbox")
                if bbox and (bbox[0] < cb_left - 4 or bbox[2] > cb_right + 4):
                    content_box_pages.append(pno)
                    break

        # Orphaned heading heuristic (very short last text block near bottom edge)
        if pno < page_count and not (has_cover and pno == 1):
            text_blocks = [b for b in blocks if b[4].strip() and b[1] > 42 and b[3] < rect.height - 38]
            if text_blocks:
                last_b = sorted(text_blocks, key=lambda b: b[1])[-1]
                last_txt = last_b[4].strip()
                if len(last_txt) < 60 and last_b[1] > rect.height * 0.84 and re.match(r"^(?:\d{2}\s+)?[A-Z][^.!]{2,55}$", last_txt):
                    orphan_pages.append(pno)

        # Blankness ratio (skip cover and last page): >35% blank space fails even with images/diagrams
        if pno < page_count and not (has_cover and pno == 1):
            pix = page.get_pixmap(dpi=60, alpha=False)
            arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
            diff = np.abs(arr[:, :, :3].astype(np.int16) - bg_target.astype(np.int16)).max(axis=2)
            ink_ratio = float((diff > 18).mean())
            content_blocks = [b for b in blocks if b[4].strip() and b[1] > 42 and b[3] < rect.height - 38]
            spans = [(b[1], b[3]) for b in content_blocks] + [
                (float(im["bbox"][1]), float(im["bbox"][3])) for im in imgs_info if im.get("bbox")
            ]
            if spans:
                min_y = max(36.0, min(s[0] for s in spans))
                max_y = min(rect.height - 32.0, max(s[1] for s in spans))
                fill_ratio = max(0.0, (max_y - min_y) / usable_h)
            else:
                fill_ratio = 0.0
            if ink_ratio < 0.015 or (fill_ratio < 0.65 and len(page.get_drawings() or []) < 4):
                blank_pages.append(pno)

    doc.close()

    if overflow_pages:
        checks["no_horizontal_overflow"] = False
        warnings.append({"code": "overflow", "message": f"Horizontal overflow on page(s): {overflow_pages[:5]}"})
    if content_box_pages:
        checks["within_content_box"] = False
        warnings.append({"code": "outside_content_box", "message": f"Element extends past content box on page(s): {content_box_pages[:5]}"})
    if orphan_pages:
        checks["no_orphaned_headings"] = False
        warnings.append({"code": "orphan_heading", "message": f"Possible orphaned heading at bottom of page(s): {orphan_pages[:5]}"})
    if blank_pages:
        checks["no_excess_blank_pages"] = False
        warnings.append({"code": "blank_page", "message": f"Mostly blank page(s) detected: {blank_pages[:5]}"})
    if fonts_total == 0:
        checks["fonts_embedded"] = False
        warnings.append({"code": "fonts", "message": "No embedded fonts reported in PDF metadata."})

    if image_only_pages:
        checks["no_image_only_pages"] = False
        warnings.append({"code": "image_only_page", "message": f"Image-only page(s) detected: {image_only_pages[:5]}"})
    if oversize_image_pages:
        checks["no_oversize_images"] = False
        warnings.append({"code": "oversize_image", "message": f"Image exceeds 32% of content height on page(s): {oversize_image_pages[:5]}"})
    # Check image anchor proximity: data-section vs caption page
    far_images: list[str] = []
    for fm in re.finditer(r'<figure\b[^>]*data-section="([^"]+)"[^>]*>[\s\S]*?<figcaption[^>]*>([\s\S]*?)</figcaption>', html_content):
        sec_need = re.sub(r"\s+", " ", fm.group(1).strip().lower())[:28]
        cap_need = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", fm.group(2)).strip().lower())[:28]
        sec_pg = next((i + 1 for i, t in enumerate(page_texts_low) if sec_need and sec_need in t), None)
        img_pg = next((i + 1 for i, t in enumerate(page_texts_low) if cap_need and cap_need in t and page_has_img[i]), None)
        if sec_pg is not None and img_pg is not None and abs(img_pg - sec_pg) > 1:
            far_images.append(f"{fm.group(1)[:24]} (sec p{sec_pg}, img p{img_pg})")
    if far_images:
        checks["images_near_sections"] = False
        warnings.append({"code": "image_far_from_section", "message": f"Image placed far from its section: {', '.join(far_images[:3])}"})

    # 3. Bookmarks check via pypdf
    reader = PdfReader(str(pdf_path))
    has_bookmarks = len(reader.outline or []) > 0
    if not has_bookmarks and page_count > 1:
        checks["bookmarks_present"] = False
        warnings.append({"code": "bookmarks", "message": "PDF has no outline bookmarks."})

    # 4. Target page count check (only emitted when enforce_target_warning=True after adjust loop!)
    if enforce_target_warning and target_min is not None and target_max is not None:
        lo_b = target_min * 0.85
        hi_b = target_max * 1.15
        if page_count < lo_b or page_count > hi_b:
            checks["page_count_matches"] = False
            warnings.append({
                "code": "page_target_miss",
                "message": f"Target {target_min}-{target_max}, actual {page_count}",
            })
    else:
        checks["page_count_matches"] = True

    return {
        "passed": all(checks.values()),
        "page_count": page_count,
        "checks": checks,
        "warnings": warnings,
        "fonts_count": fonts_total,
    }
