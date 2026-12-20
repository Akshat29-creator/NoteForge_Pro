"""All M6 exporters: Markdown, self-contained HTML, DOCX, PNG ZIP, Anki CSV (w/ cloze & code cards), JSON, ZIP project bundle, Master Notes Book, Cheat Sheet of Cheat Sheets, and Revision Planner."""

from __future__ import annotations

import csv
import io
import json
import math
import re
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pypdfium2 as pdfium


def generate_anki_csv(md_text: str, project_title: str, tags: list[str] | None = None) -> str:
    """Export Anki-compatible CSV (Front, Back, Tags) including Q/A, definitions, code cards, and cloze deletions."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Front", "Back", "Tags"])
    base_tag = " ".join(["noteforge"] + [re.sub(r"\s+", "_", t) for t in (tags or [])])

    count = 0
    # 1. Explicit Q/A pairs
    for m in re.finditer(r"\*\*Q\d*[:.]?\*\*\s*(.+?)\n+\*\*A\d*[:.]?\*\*\s*(.+?)(?=\n\n|\n\*\*Q|\Z)", md_text, flags=re.DOTALL):
        writer.writerow([m.group(1).strip(), m.group(2).strip(), f"{base_tag} qa"])
        count += 1

    # 2. Flashcard tables (`| # | Front | Back | Tag |` or `| Front | Back |`)
    for tbl in re.finditer(r"(\|[^\n]+\|\n\|[\s|:-]+\|\n(?:\|[^\n]+\|\n?)+)", md_text):
        lines = [ln.strip() for ln in tbl.group(1).strip().splitlines()]
        hdr = [c.strip().lower() for c in lines[0].strip("|").split("|")]
        if any("front" in h for h in hdr) and any("back" in h for h in hdr):
            fi = next(i for i, h in enumerate(hdr) if "front" in h)
            bi = next(i for i, h in enumerate(hdr) if "back" in h)
            for row in lines[2:]:
                cols = [c.strip() for c in row.strip("|").split("|")]
                if fi < len(cols) and bi < len(cols):
                    writer.writerow([cols[fi], cols[bi], f"{base_tag} card"])
                    count += 1

    # 3. Definition callouts -> Concept + Cloze cards
    for m in re.finditer(r":::\s*definition\s*\n([\s\S]*?)\n:::", md_text):
        body = " ".join(ln.strip() for ln in m.group(1).splitlines() if ln.strip())
        bm = re.match(r"\*\*([^*]+)\*\*[:\s-]*(.+)", body)
        if bm:
            term, defn = bm.group(1).strip(), bm.group(2).strip()
            writer.writerow([f"Define: {term} ({project_title})", defn, f"{base_tag} definition"])
            writer.writerow([f"{{{{c1::{term}}}}}: {defn}", term, f"{base_tag} cloze"])
            count += 2

    # 4. Code snippet recall cards
    for idx, m in enumerate(re.finditer(r"```([a-zA-Z0-9+#_-]+)[^\n]*\n([\s\S]*?)```", md_text), start=1):
        lang = m.group(1).lower()
        if lang in {"mermaid", "chart", "svg-ds", "prereq", "stat-cards", "timeline", "steps"}:
            continue
        code = m.group(2).strip()
        first = code.splitlines()[0] if code else ""
        writer.writerow([
            f"[{lang.upper()}] Trace or explain snippet #{idx} ({project_title}): {first}",
            f"<pre><code>{code}</code></pre>",
            f"{base_tag} code {lang}",
        ])
        count += 1

    # 5. Bold-keyterm cloze fallback if deck would otherwise be tiny
    if count < 5:
        for m in re.finditer(r"^[-*]\s+([^\n]*\*\*([^*]{2,35})\*\*[^\n]{8,140})$", md_text, flags=re.MULTILINE):
            sentence, term = m.group(1).strip(), m.group(2).strip()
            cloze_front = sentence.replace(f"**{term}**", f"{{{{c1::{term}}}}}", 1)
            writer.writerow([cloze_front, term, f"{base_tag} cloze"])
            count += 1
            if count >= 20:
                break

    return buf.getvalue()


def export_docx_bytes(title: str, md_text: str) -> bytes:
    """Export Markdown into a clean styled .docx Word document."""
    import docx

    d = docx.Document()
    d.add_heading(title, level=0)
    in_code = False
    code_buf: list[str] = []

    for raw in md_text.replace("\r\n", "\n").splitlines():
        line = raw.rstrip()
        if line.strip().startswith("```"):
            if in_code:
                p = d.add_paragraph("\n".join(code_buf))
                p.style.font.name = "Consolas"
                code_buf = []
                in_code = False
            else:
                in_code = True
            continue
        if in_code:
            code_buf.append(line)
            continue
        if line.startswith(":::"):
            continue
        if line.startswith("### "):
            d.add_heading(line[4:].strip(), level=3)
        elif line.startswith("## "):
            d.add_heading(line[3:].strip(), level=2)
        elif line.startswith("# "):
            continue
        elif line.startswith(("- ", "* ")):
            d.add_paragraph(re.sub(r"\*\*([^*]+)\*\*", r"\1", line[2:].strip()), style="List Bullet")
        elif line.startswith("> "):
            p = d.add_paragraph(re.sub(r"\*\*([^*]+)\*\*", r"\1", line[2:].strip()))
            p.italic = True
        elif line.strip() and not re.match(r"^\|?[\s:-]+\|[\s|:-]+$", line):
            d.add_paragraph(re.sub(r"\*\*([^*]+)\*\*", r"\1", line.strip()))

    out = io.BytesIO()
    d.save(out)
    return out.getvalue()


def export_pdf_pages_png_zip(pdf_path: Path, dpi: int = 130) -> bytes:
    """Render every page of an exported PDF to PNG via pypdfium2 and bundle into a ZIP archive."""
    buf = io.BytesIO()
    doc = pdfium.PdfDocument(str(pdf_path))
    scale = dpi / 72.0
    try:
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for idx in range(len(doc)):
                page = doc[idx]
                try:
                    pil_img = page.render(scale=scale).to_pil().convert("RGB")
                    p_buf = io.BytesIO()
                    pil_img.save(p_buf, format="PNG")
                    zf.writestr(f"{pdf_path.stem}_page_{idx + 1:02d}.png", p_buf.getvalue())
                finally:
                    page.close()
    finally:
        doc.close()
    return buf.getvalue()


def export_project_zip(
    project: dict[str, Any],
    markdown_text: str,
    sources: list[dict[str, Any]],
) -> bytes:
    """Bundle markdown, metadata JSON, Anki CSV, and uploaded source files into one portable ZIP."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        slug = re.sub(r"[^A-Za-z0-9_-]+", "_", project["title"]).strip("_") or "project"
        zf.writestr(f"{slug}/notes.md", markdown_text)
        zf.writestr(f"{slug}/project.json", json.dumps({"project": project, "sources": sources}, indent=2))
        zf.writestr(f"{slug}/flashcards_anki.csv", generate_anki_csv(markdown_text, project["title"], project.get("tags")))
        for s in sources:
            sp = s.get("storage_path")
            if sp and Path(sp).exists():
                zf.write(sp, arcname=f"{slug}/sources/{s['filename']}")
    return buf.getvalue()


def build_master_book_markdown(
    projects_with_docs: list[tuple[dict[str, Any], str]],
    *,
    book_title: str = "Master CS Notes Book",
    cheat_sheet_mode: bool = False,
) -> str:
    """Combine multiple projects into one Master Notes book (or Cheat Sheet of Cheat Sheets) with global index."""
    parts = [
        f"# {book_title}",
        "",
        f"> **TL;DR:** Combined study volume merging **{len(projects_with_docs)}** NoteForge Pro project(s) into a unified reference with global Table of Contents and topic index.",
        "",
    ]
    all_tags: set[str] = set()
    for p, md in projects_with_docs:
        all_tags.update(p.get("tags") or [])
        domain_tag = (p.get("cs_domain") or "general").upper()
        parts.append(f"## {p['title']} ({domain_tag})")
        parts.append("")
        clean_body = re.sub(r"^#\s+[^\n]+\n*", "", (md or "").strip(), count=1)
        if cheat_sheet_mode:
            # Condense each project to headings, tables, code & callout bullets
            kept_lines: list[str] = []
            for ln in clean_body.splitlines():
                if ln.startswith(("### ", "- ", "* ", "|", "> ", "```", ":::", "$$")) or re.match(r"^\d+\.\s", ln):
                    kept_lines.append(ln)
                elif len(kept_lines) < 25 and ln.strip():
                    kept_lines.append(ln[:160])
            clean_body = "\n".join(kept_lines[:80])
        else:
            # Demote internal ## to ### so project titles stay top-level book chapters
            clean_body = re.sub(r"^##\s+", "### ", clean_body, flags=re.MULTILINE)
        parts.append(clean_body)
        parts.append("\n---\n")

    if all_tags:
        parts.append("## Global Tag Index")
        parts.append(", ".join(f"**{t}**" for t in sorted(all_tags)))
    return "\n".join(parts)


def build_revision_planner(
    projects_with_docs: list[tuple[dict[str, Any], str]],
    *,
    days: int = 7,
    start_date: datetime | None = None,
) -> dict[str, Any]:
    """Produce a realistic daily study schedule with topic groupings and page ranges to read."""
    base = start_date or datetime.now()
    total_days = max(1, min(60, days))
    topics: list[dict[str, Any]] = []
    running_page = 1
    for p, md in projects_with_docs:
        pages = int(p.get("page_count") or max(1, math.ceil(len(md.split()) / 320)))
        topics.append({
            "project_id": p["id"],
            "title": p["title"],
            "domain": p.get("cs_domain") or "general",
            "page_start": running_page,
            "page_end": running_page + pages - 1,
            "pages": pages,
        })
        running_page += pages

    schedule: list[dict[str, Any]] = []
    if not topics:
        return {"days": total_days, "total_pages": 0, "schedule": []}

    chunk_size = max(1, math.ceil(len(topics) / total_days))
    for d_idx in range(total_days):
        slice_items = topics[d_idx * chunk_size : (d_idx + 1) * chunk_size]
        if not slice_items:
            break
        schedule.append({
            "day": d_idx + 1,
            "date": (base + timedelta(days=d_idx)).strftime("%Y-%m-%d"),
            "topics": slice_items,
            "pages_to_read": sum(t["pages"] for t in slice_items),
            "page_range": f"pp. {slice_items[0]['page_start']}-{slice_items[-1]['page_end']}",
        })
    return {
        "days": len(schedule),
        "total_pages": running_page - 1,
        "schedule": schedule,
    }
