"""Universal local file extractor covering docs, spreadsheets, slides, PDFs, EPUB, HTML, code & images."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import logging
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup

from backend.extract.detect import detect_domain, detect_language, estimate_tokens
from backend.extract.images import inspect_image_quality

logger = logging.getLogger("noteforge.extract")

CODE_EXTS = {
    ".py", ".js", ".ts", ".tsx", ".jsx", ".cpp", ".cc", ".c", ".h", ".hpp",
    ".java", ".go", ".rs", ".sql", ".sh", ".ps1", ".yaml", ".yml", ".toml", ".css",
}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
TEXT_EXTS = {".txt", ".md", ".markdown", ".rst", ".log"}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _rows_to_markdown_table(rows: list[list[Any]], max_rows: int = 80) -> tuple[str, dict[str, Any]]:
    if not rows:
        return "", {}
    trimmed = rows[:max_rows]
    headers = [str(c if c is not None else "").strip() or f"Col{i+1}" for i, c in enumerate(trimmed[0])]
    md_lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    numeric_cols: dict[str, list[float]] = {h: [] for h in headers}
    for row in trimmed[1:]:
        padded = [str(row[i] if i < len(row) and row[i] is not None else "").strip().replace("\n", " ") for i in range(len(headers))]
        md_lines.append("| " + " | ".join(padded) + " |")
        for h, val in zip(headers, padded):
            try:
                num = float(val.replace(",", "").replace("%", ""))
                numeric_cols[h].append(num)
            except ValueError:
                pass
    chart_candidates = {k: v[:24] for k, v in numeric_cols.items() if len(v) >= 2}
    meta = {
        "row_count": max(0, len(rows) - 1),
        "col_count": len(headers),
        "headers": headers,
        "truncated": len(rows) > max_rows,
        "chart_series": chart_candidates,
    }
    return "\n".join(md_lines), meta


def extract_file(file_path: Path, filename: str, *, uploads_dir: Path | None = None) -> dict[str, Any]:
    """Deterministically extract text, tables, metadata, warnings, and embedded images."""
    ext = Path(filename).suffix.lower()
    size_bytes = file_path.stat().st_size
    warnings: list[str] = []
    metadata: dict[str, Any] = {"ext": ext, "size_bytes": size_bytes}
    extracted_text = ""
    source_type = "text"
    embedded_images: list[dict[str, str]] = []

    if ext in IMAGE_EXTS:
        source_type = "image"
        img_meta, img_warns = inspect_image_quality(file_path)
        metadata.update(img_meta)
        warnings.extend(img_warns)
    elif ext in CODE_EXTS:
        source_type = "code"
        raw = file_path.read_text(encoding="utf-8", errors="replace")
        lang_tag = ext.lstrip(".")
        extracted_text = f"```{lang_tag}\n{raw}\n```"
        metadata["code_lines"] = len(raw.splitlines())
    elif ext in TEXT_EXTS:
        source_type = "markdown" if ext in {".md", ".markdown"} else "text"
        extracted_text = file_path.read_text(encoding="utf-8", errors="replace")
    elif ext == ".json":
        source_type = "json"
        raw = file_path.read_text(encoding="utf-8", errors="replace")
        try:
            obj = json.loads(raw)
            extracted_text = "```json\n" + json.dumps(obj, indent=2, ensure_ascii=False)[:30000] + "\n```"
        except json.JSONDecodeError:
            warnings.append("Invalid JSON syntax — ingested as raw text.")
            extracted_text = raw
    elif ext == ".csv":
        source_type = "csv"
        raw = file_path.read_text(encoding="utf-8", errors="replace")
        rows = list(csv.reader(io.StringIO(raw)))
        table_md, tmeta = _rows_to_markdown_table(rows)
        extracted_text = table_md
        metadata.update(tmeta)
        if tmeta.get("truncated"):
            warnings.append(f"Table preview truncated to 80 of {tmeta['row_count']+1} rows.")
    elif ext in {".xlsx", ".xls"}:
        source_type = "xlsx"
        import openpyxl

        wb = openpyxl.load_workbook(str(file_path), data_only=True, read_only=True)
        parts: list[str] = []
        for sheet_name in wb.sheetnames[:6]:
            ws = wb[sheet_name]
            rows = [list(r) for r in ws.iter_rows(values_only=True)]
            t_md, tmeta = _rows_to_markdown_table(rows)
            if t_md:
                parts.append(f"### Sheet: {sheet_name}\n\n{t_md}")
                metadata.setdefault("sheets", {})[sheet_name] = tmeta
        extracted_text = "\n\n".join(parts)
        wb.close()
    elif ext == ".pdf":
        source_type = "pdf"
        import pypdfium2 as pdfium
        from pypdf import PdfReader

        reader = PdfReader(str(file_path))
        n_pages = len(reader.pages)
        page_texts: list[str] = []
        scanned_pages: list[int] = []
        pdf_doc: Any | None = None
        try:
            for idx, page in enumerate(reader.pages):
                txt = (page.extract_text() or "").strip()
                if len(txt) < 40:
                    scanned_pages.append(idx + 1)
                    if uploads_dir and len(scanned_pages) <= 8:
                        if pdf_doc is None:
                            pdf_doc = pdfium.PdfDocument(str(file_path))
                        p_obj = pdf_doc[idx]
                        try:
                            pil_img = p_obj.render(scale=150.0 / 72.0).to_pil().convert("RGB")
                            img_name = f"{file_path.stem}_p{idx+1}.png"
                            img_out = uploads_dir / img_name
                            pil_img.save(str(img_out), format="PNG")
                            embedded_images.append({"filename": img_name, "path": str(img_out), "page": str(idx + 1)})
                        finally:
                            p_obj.close()
                page_texts.append(f"--- Page {idx+1} ---\n{txt}")
        finally:
            if pdf_doc is not None:
                pdf_doc.close()
        extracted_text = "\n\n".join(page_texts)
        metadata["pdf_pages"] = n_pages
        metadata["scanned_pages"] = scanned_pages
        if scanned_pages:
            warnings.append(
                f"{len(scanned_pages)} page(s) look scanned/image-only ({scanned_pages[:5]}). "
                "Extracted page PNGs for vision OCR."
            )
    elif ext == ".docx":
        source_type = "docx"
        import docx

        d = docx.Document(str(file_path))
        blocks: list[str] = []
        for para in d.paragraphs:
            txt = para.text.strip()
            if not txt:
                continue
            style_name = (para.style.name or "").lower()
            if "heading 1" in style_name:
                blocks.append(f"# {txt}")
            elif "heading 2" in style_name:
                blocks.append(f"## {txt}")
            elif "heading 3" in style_name:
                blocks.append(f"### {txt}")
            else:
                blocks.append(txt)
        for tbl in d.tables:
            rows = [[c.text.strip() for c in r.cells] for r in tbl.rows]
            t_md, _ = _rows_to_markdown_table(rows)
            if t_md:
                blocks.append(t_md)
        extracted_text = "\n\n".join(blocks)
    elif ext == ".pptx":
        source_type = "pptx"
        from pptx import Presentation
        from pptx.enum.shapes import MSO_SHAPE_TYPE

        prs = Presentation(str(file_path))
        slides_md: list[str] = []
        img_count = 0
        for s_idx, slide in enumerate(prs.slides, start=1):
            lines: list[str] = [f"## Slide {s_idx}"]
            for shape in slide.shapes:
                if shape.has_text_frame:
                    txt = shape.text_frame.text.strip()
                    if txt:
                        lines.append(txt)
                if shape.has_table:
                    rows = [[c.text.strip() for c in r.cells] for r in shape.table.rows]
                    t_md, _ = _rows_to_markdown_table(rows)
                    if t_md:
                        lines.append(t_md)
                if uploads_dir and shape.shape_type == MSO_SHAPE_TYPE.PICTURE and img_count < 12:
                    img_count += 1
                    i_ext = shape.image.ext or "png"
                    i_name = f"{file_path.stem}_s{s_idx}_{img_count}.{i_ext}"
                    i_path = uploads_dir / i_name
                    i_path.write_bytes(shape.image.blob)
                    embedded_images.append({"filename": i_name, "path": str(i_path), "slide": str(s_idx)})
            if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
                note = slide.notes_slide.notes_text_frame.text.strip()
                if note:
                    lines.append(f"> Speaker notes: {note}")
            slides_md.append("\n\n".join(lines))
        extracted_text = "\n\n".join(slides_md)
        metadata["slides"] = len(prs.slides)
        metadata["embedded_images"] = img_count
    elif ext in {".html", ".htm"}:
        source_type = "html"
        soup = BeautifulSoup(file_path.read_text(encoding="utf-8", errors="replace"), "html.parser")
        for tag in soup(["script", "style", "nav", "footer"]):
            tag.decompose()
        extracted_text = soup.get_text("\n", strip=True)
    elif ext == ".epub":
        source_type = "epub"
        import posixpath
        import xml.etree.ElementTree as ET
        import zipfile

        chapters: list[str] = []
        with zipfile.ZipFile(str(file_path), "r") as zf:
            names = set(zf.namelist())
            doc_paths: list[str] = []
            # Follow OPF container -> manifest -> spine reading order (stdlib XML, zero AGPL deps)
            if "META-INF/container.xml" in names:
                try:
                    croot = ET.fromstring(zf.read("META-INF/container.xml"))
                    rf = croot.find(".//{*}rootfile")
                    opf_path = rf.attrib.get("full-path", "") if rf is not None else ""
                    if opf_path in names:
                        opf_dir = posixpath.dirname(opf_path)
                        oroot = ET.fromstring(zf.read(opf_path))
                        manifest: dict[str, tuple[str, str]] = {}
                        for item in oroot.findall(".//{*}manifest/{*}item"):
                            iid = item.attrib.get("id", "")
                            href = item.attrib.get("href", "").split("#", 1)[0]
                            mtype = item.attrib.get("media-type", "")
                            if iid and href:
                                resolved = posixpath.normpath(posixpath.join(opf_dir, href)) if opf_dir else posixpath.normpath(href)
                                if not resolved.startswith("..") and resolved in names:
                                    manifest[iid] = (resolved, mtype)
                        for iref in oroot.findall(".//{*}spine/{*}itemref"):
                            entry = manifest.get(iref.attrib.get("idref", ""))
                            if entry and ("html" in entry[1] or entry[0].lower().endswith((".xhtml", ".html", ".htm"))):
                                doc_paths.append(entry[0])
                except ET.ParseError:
                    doc_paths = []
            if not doc_paths:
                doc_paths = sorted(n for n in names if n.lower().endswith((".xhtml", ".html", ".htm")) and not n.startswith("__MACOSX/"))
            for dp in doc_paths:
                if ".." in dp.split("/"):
                    continue
                soup = BeautifulSoup(zf.read(dp), "html.parser")
                for tag in soup(["script", "style"]):
                    tag.decompose()
                txt = soup.get_text("\n", strip=True)
                if txt:
                    chapters.append(txt)
        extracted_text = "\n\n---\n\n".join(chapters)
        metadata["chapters"] = len(chapters)
    else:
        source_type = "text"
        extracted_text = file_path.read_text(encoding="utf-8", errors="replace")
        warnings.append(f"Unknown extension '{ext or 'none'}' — parsed as plain text.")

    lang = detect_language(extracted_text)
    subj, cs_dom = detect_domain(extracted_text, filename=filename)
    est_tok = estimate_tokens(extracted_text)
    metadata["subject"] = subj
    metadata["cs_domain"] = cs_dom
    metadata["word_count"] = len(extracted_text.split())
    metadata["embedded_image_count"] = len(embedded_images)

    return {
        "source_type": source_type,
        "language": lang,
        "est_tokens": est_tok,
        "warnings": warnings,
        "metadata": metadata,
        "extracted_text": extracted_text,
        "embedded_images": embedded_images,
    }
