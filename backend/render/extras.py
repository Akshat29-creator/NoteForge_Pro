"""Auto-generated PDF bonus sections: Formula Sheet, Top 10, Key Dates, SRS Schedule, Self-Test Split, QR Code."""

from __future__ import annotations

import base64
import html
import io
import re
from datetime import datetime, timedelta


def extract_formulas(md_text: str) -> list[str]:
    blocks = [m.group(1).strip() for m in re.finditer(r"\$\$([\s\S]+?)\$\$", md_text)]
    # Also pick noteworthy inline equations containing =, \frac, \sum, \nabla, \log
    inlines: list[str] = []
    seen = set(blocks)
    for m in re.finditer(r"(?<!\$)\$(?!\s)([^\$\n]{3,90}?)(?<!\s)\$(?!\$)", md_text):
        eq = m.group(1).strip()
        if eq not in seen and any(tok in eq for tok in ("=", "\\frac", "\\sum", "\\nabla", "\\log", "O(")):
            seen.add(eq)
            inlines.append(eq)
    return (blocks + inlines)[:18]


def extract_top_takeaways(md_text: str, limit: int = 10) -> list[str]:
    items: list[str] = []
    # 1. TL;DR
    for m in re.finditer(r"^>\s*\*\*TL;DR:\*\*\s*(.+)$", md_text, flags=re.MULTILINE):
        items.append(m.group(1).strip())
    # 2. Remember / Exam Alert / Tip callout bodies
    for m in re.finditer(r":::\s*(remember|exam-alert|tip|mnemonic)\s*\n([\s\S]*?)\n:::", md_text):
        text = " ".join(ln.strip() for ln in m.group(2).splitlines() if ln.strip())
        if text:
            items.append(text[:220])
    # 3. Bold-lead bullet items as backup
    if len(items) < limit:
        for m in re.finditer(r"^[-*]\s+(\*\*[^*]+\*\*.+)$", md_text, flags=re.MULTILINE):
            clean = m.group(1).strip()
            if clean not in items:
                items.append(clean[:200])
            if len(items) >= limit:
                break
    return items[:limit]


def extract_key_dates(md_text: str) -> list[str]:
    clean = re.sub(r"```[\s\S]*?```", "", md_text)
    found: list[str] = []
    for m in re.finditer(r"\b((?:1[5-9]\d{2}|20\d{2})|Day\s+\d+|Phase\s+\d+|Week\s+\d+|v\d+(?:\.\d+)?)\b[^\n.]{0,100}", clean):
        line = m.group(0).strip().rstrip("|")
        if len(line) > 8 and line not in found:
            found.append(line)
    return found[:12]


def generate_qr_data_uri(payload: str) -> str:
    """Generate an offline PNG QR code data URI (zero network)."""
    try:
        import qrcode

        qr = qrcode.QRCode(version=None, box_size=5, border=2)
        qr.add_data(payload)
        qr.make(fit=True)
        img = qr.make_image(fill_color="#0f172a", back_color="#ffffff")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        return ""


def build_formula_sheet_html(md_text: str) -> tuple[str, bool]:
    eqs = extract_formulas(md_text)
    if not eqs:
        return "", False
    cards = "".join(
        f'<div class="nf-eq-card"><div class="nf-eq-num">F{i}</div>'
        f'<div class="nf-math-block">$${html.escape(eq)}$$</div></div>'
        for i, eq in enumerate(eqs, start=1)
    )
    return (
        '<section class="nf-extra-page">'
        '<h2 class="nf-chapter"><span class="nf-sec-num">∑</span>'
        '<span class="nf-sec-title">Formula Sheet (Quick Reference)</span></h2>'
        f'<div class="nf-eq-grid">{cards}</div></section>',
        True,
    )


def build_top_ten_html(md_text: str) -> str:
    items = extract_top_takeaways(md_text, limit=10)
    if not items:
        return ""
    rows = "".join(
        f'<div class="top-item"><span class="top-idx">{i}</span>'
        f'<span>{html.escape(re.sub(r"[*`]", "", t))}</span></div>'
        for i, t in enumerate(items, start=1)
    )
    return (
        '<section class="nf-extra-section">'
        '<h2 class="nf-chapter"><span class="nf-sec-num">10</span>'
        '<span class="nf-sec-title">Top Things to Remember</span></h2>'
        f'<div class="top-grid">{rows}</div></section>'
    )


def build_key_dates_html(md_text: str) -> str:
    dates = extract_key_dates(md_text)
    if not dates:
        return ""
    rows = "".join(f'<li>{html.escape(d)}</li>' for d in dates)
    return (
        '<section class="nf-extra-section">'
        '<h2 class="nf-chapter"><span class="nf-sec-num">⏱</span>'
        '<span class="nf-sec-title">Key Dates &amp; Milestones</span></h2>'
        f'<ul class="kd-list">{rows}</ul></section>'
    )


def build_srs_schedule_html(toc_titles: list[str], start_date: datetime | None = None) -> str:
    """Build a 1-3-7-14-30 day spaced-repetition review tracker table."""
    base = start_date or datetime.now()
    intervals = [1, 3, 7, 14, 30]
    headers = "".join(
        f"<th>+{d}d<br/><span style='font-weight:400;opacity:0.8'>{(base + timedelta(days=d)).strftime('%b %d')}</span></th>"
        for d in intervals
    )
    topics = toc_titles[:10] if toc_titles else ["Full Notes Review"]
    body_rows = "".join(
        "<tr><td><strong>" + html.escape(t[:48]) + "</strong></td>"
        + "".join("<td style='text-align:center'>☐</td>" for _ in intervals)
        + "</tr>"
        for t in topics
    )
    return (
        '<section class="nf-extra-section">'
        '<h2 class="nf-chapter"><span class="nf-sec-num">SR</span>'
        '<span class="nf-sec-title">Spaced-Repetition Review Schedule</span></h2>'
        f'<table><thead><tr><th>Section / Topic</th>{headers}</tr></thead><tbody>{body_rows}</tbody></table>'
        '</section>'
    )


def build_selftest_and_answers_html(md_text: str, toc_titles: list[str]) -> str:
    """Parse explicit Q/A pairs if present, or synthesize section-recall self-test checkboxes, placing Answers on a separate page."""
    qa_pairs: list[tuple[str, str]] = []
    for m in re.finditer(r"\*\*Q\d*[:.]?\*\*\s*(.+?)\n+\*\*A\d*[:.]?\*\*\s*(.+?)(?=\n\n|\n\*\*Q|\Z)", md_text, flags=re.DOTALL):
        qa_pairs.append((m.group(1).strip(), m.group(2).strip()))

    if not qa_pairs:
        # Build clean active-recall prompts straight from actual headings (zero invented facts!)
        for title in toc_titles[:5]:
            qa_pairs.append((
                f"Without looking back, explain the core idea of \"{title}\" and list one key pitfall or rule.",
                f"Review Section \"{title}\" in the notes above to verify your recall accuracy.",
            ))

    if not qa_pairs:
        return ""

    q_html = "".join(
        f'<div class="st-q"><span class="st-qnum">Q{i}</span><div>'
        f'<div>{html.escape(q)}</div>'
        '<div class="st-lines"></div></div></div>'
        for i, (q, _) in enumerate(qa_pairs, start=1)
    )
    a_html = "".join(
        f'<div class="st-a"><span class="st-anum">A{i}</span>'
        f'<div>{html.escape(a)}</div></div>'
        for i, (_, a) in enumerate(qa_pairs, start=1)
    )
    return (
        '<section class="nf-extra-page">'
        '<h2 class="nf-chapter"><span class="nf-sec-num">?</span>'
        '<span class="nf-sec-title">Self-Test Check</span></h2>'
        '<p style="opacity:0.75;font-size:8.6pt">Attempt all prompts first. Answers appear on the next page.</p>'
        f'<div class="st-list">{q_html}</div></section>'
        '<section class="nf-extra-page">'
        '<h2 class="nf-chapter"><span class="nf-sec-num">✓</span>'
        '<span class="nf-sec-title">Self-Test Answer Key</span></h2>'
        f'<div class="st-list">{a_html}</div></section>'
    )


def build_qr_card_html(project_id: str, project_title: str) -> str:
    payload = f"http://127.0.0.1:8000/api/projects/{project_id}/export/anki"
    uri = generate_qr_data_uri(payload)
    if not uri:
        return ""
    return (
        '<div class="nf-qr-card">'
        f'<img src="{uri}" alt="QR code to local flashcards for {html.escape(project_title)}" />'
        '<div><strong>Local Flashcard Deck (Anki CSV)</strong>'
        f'<div class="nf-qr-sub">Scan locally when NoteForge is running or open:<br/><code>{html.escape(payload)}</code></div>'
        '</div></div>'
    )
