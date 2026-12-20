"""Visual & functional verification suite for NoteForge Pro redesign:
1. Calls /api/design/direct on 3 inputs (binary search, ML lecture, system design).
2. Renders the SAME DSA document with code (+ Devanagari note + TL;DR + Big-O + dry-run table) in ALL 10 themes,
   runs PDF Lint on each, and builds a labeled 10-theme contact-sheet PNG (cover + body page side by side).
3. Captures Playwright (--disable-gpu) UI screenshots of: empty state, generating state, finished state,
   Settings (3 sections: Model & Performance, Design & PDF, Verification), Status popover, Length Advisor,
   Light & Dark UI, at 1366x768, 1920x1080, and 900x800.
"""

from __future__ import annotations

import asyncio
import json
import shutil
import time
from pathlib import Path

import httpx
import pymupdf
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.config import DATA_DIR, PLAYWRIGHT_CHROMIUM_ARGS, ROOT_DIR
from backend.pdf.exporter import render_html_to_pdf
from backend.pdf.lint import lint_pdf
from backend.render.pdf_html import build_pdf_html
from backend.render.themes import THEMES, list_themes

OUT_DIR = ROOT_DIR / "samples" / "redesign_shots"
ARTIFACT_DIR = Path(r"C:\Users\aksha\.gemini\antigravity\brain\b28389b2-5be5-4902-851a-2a206dddce95")
BASE_URL = "http://127.0.0.1:8000"

SAMPLE_DSA_MD = """# Binary Search & Lower Bound Patterns

> **TL;DR:** **Binary Search** halves a monotonic search space every iteration, guaranteeing O(log n) worst-case lookup with O(1) extra space.

## Intuition & Pattern Recognition

Whenever a problem mentions a **sorted array**, **monotonic predicate**, or **"minimize the maximum"**, consider binary search. Think carefully about loop invariants: every iteration must shrink the search interval `[lo, hi]` strictly so termination is guaranteed.

**Long lead-in sentence that must remain plain bold rather than a heavy chip:** Never skip verifying the boundary condition before returning an index.

::: remember
Use `mid = lo + (hi - lo) // 2` to stay immune to 32-bit integer overflow in C++ or Java.
:::

::: tip
In Python interviews, `bisect_left` matches `lower_bound`, while `bisect_right` returns the insertion slot after duplicates.
:::

## Core Iterative Template

```python hl="4,7-9"
def binary_search(nums: list[int], target: int) -> int:
    lo, hi = 0, len(nums) - 1
    while lo <= hi:
        mid = lo + (hi - lo) // 2
        if nums[mid] == target:
            return mid
        if nums[mid] < target:
            lo = mid + 1
        else:
            hi = mid - 1
    return -1

print(binary_search([2, 5, 8, 12, 16, 23, 38], 16))
```

## Dry Run Trace (`target = 16`)

| Step | lo | hi | mid | nums[mid] | Action |
| :--- | :- | :- | :-- | :-------- | :----- |
| 1 | 0 | 6 | 3 | 12 | `12 < 16` -> move `lo = 4` |
| 2 | 4 | 6 | 5 | 23 | `23 > 16` -> move `hi = 4` |
| 3 | 4 | 4 | 4 | 16 | Match! Return `4` |

## Complexity Summary

| Variant | Best | Average | Worst | Space |
| :------ | :--- | :------ | :---- | :---- |
| Iterative | O(1) | O(log n) | O(log n) | O(1) |
| Recursive | O(1) | O(log n) | O(log n) | O(log n) |
| Linear Scan | O(1) | O(n) | O(n) | O(1) |

## Quick Hindi Note (Devanagari Check)

**द्विआधारी खोज (Binary Search)** केवल क्रमबद्ध सरणी (sorted array) पर काम करती है और हर चरण में खोज स्थान को आधा कर देती है।

::: exam-alert
Off-by-one bugs happen when mixing closed intervals `[lo, hi]` with half-open updates `hi = mid`.
:::
"""

DESIGN_TEST_INPUTS = [
    (
        "binary_search_outline",
        "Binary search outline: intuition, sorted array invariant, iterative and recursive Python template, time complexity O(log n), off-by-one edge cases.\n```python\ndef bs(a, x):\n    lo, hi = 0, len(a)-1\n    while lo <= hi:\n        m = (lo+hi)//2\n        if a[m] == x: return m\n        if a[m] < x: lo = m+1\n        else: hi = m-1\n    return -1\n```" + "\n# helper\n" * 20,
    ),
    (
        "ml_lecture",
        "Machine Learning Lecture: Neural networks, backpropagation, gradient descent, regularization, overfitting, evaluation metrics.\n$$\nL(\\theta) = -\\frac{1}{m}\\sum [y\\log\\hat{y} + (1-y)\\log(1-\\hat{y})]\n$$\n$$\n\\theta := \\theta - \\alpha \\nabla L(\\theta)\n$$\n$$\n\\hat{y} = \\sigma(w^T x + b)\n$$\n$$\nJ_{reg} = L + \\lambda \\|w\\|_2^2\n$$\n$$\n\\text{F1} = \\frac{2PR}{P+R}\n$$",
    ),
    (
        "system_design_transcript",
        "System design HLD transcript: design a scalable URL shortener with load balancer, Redis caching, Kafka message queue, consistent hashing, database sharding, replication, CDN, rate limiter, CAP theorem.\n```mermaid\nflowchart LR\n  A[Client] --> B[Load Balancer]\n```\n```mermaid\nflowchart LR\n  B[API] --> C[Redis]\n```\n```mermaid\nflowchart LR\n  B[API] --> D[Postgres Shard]\n```",
    ),
]


def _copy_to_artifacts(path: Path) -> None:
    if ARTIFACT_DIR.exists() and path.exists():
        shutil.copy2(path, ARTIFACT_DIR / path.name)


def run_design_director_checks() -> list[dict]:
    print("=== 1. Auto Design Director 3-input check ===")
    results = []
    with httpx.Client(timeout=15.0) as client:
        for label, text in DESIGN_TEST_INPUTS:
            r = client.post(f"{BASE_URL}/api/design/direct", json={"text": text})
            r.raise_for_status()
            d = r.json()
            results.append({"input": label, **d})
            print(f"  [{label}] -> {d['theme_name']} ({d['layout']}, {d['code_theme']} code) | {d['reason']} | alts={[a['id'] for a in d['alternatives']]}")
    (OUT_DIR / "design_director_3_inputs.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    return results


def render_ten_theme_contact_sheet() -> list[dict]:
    print("=== 2. Rendering SAME DSA doc in all 10 PDF themes + PDF Lint ===")
    theme_dir = OUT_DIR / "themes_pdf"
    theme_dir.mkdir(parents=True, exist_ok=True)
    lint_reports = []
    tiles: list[tuple[str, Image.Image, Image.Image, bool]] = []

    for meta in list_themes():
        tid = meta["id"]
        t = THEMES[tid]
        code_theme = t["default_code_theme"]
        built = build_pdf_html(
            markdown_text=SAMPLE_DSA_MD,
            title="Binary Search & Lower Bound",
            subtitle="DSA Study Guide · All-Theme Contact Sheet Check",
            subject_badge="DSA · ALGORITHMS",
            theme_id=tid,
            layout="flowing",
            code_theme=code_theme,
            include_cover=True,
            include_toc=False,
        )
        pdf_path = theme_dir / f"dsa_{tid}.pdf"
        info = render_html_to_pdf(
            built["html"],
            pdf_path,
            title=built["title"],
            running_header=built["running_header"],
            include_cover=True,
            bookmarks=built.get("toc_titles") or [],
        )
        lint = lint_pdf(
            pdf_path,
            built["html"],
            is_dark_page=bool(t["is_dark_page"]),
            has_cover=True,
            contrast_passed=bool(built["contrast_report"]["accent"]["passes_aa"]),
        )
        lint_reports.append({"theme": tid, "pages": info["page_count"], "passed": lint["passed"], "warnings": lint["warnings"]})
        print(f"  [{tid}] {info['page_count']}p · lint={'PASS' if lint['passed'] else 'WARN'} · {lint['warnings']}")

        doc = pymupdf.open(str(pdf_path))
        p1 = doc[0].get_pixmap(dpi=85, alpha=False)
        img1 = Image.frombytes("RGB", [p1.width, p1.height], p1.samples)
        p2_idx = 1 if len(doc) > 1 else 0
        p2 = doc[p2_idx].get_pixmap(dpi=85, alpha=False)
        img2 = Image.frombytes("RGB", [p2.width, p2.height], p2.samples)
        doc.close()

        # Also save parchment/terminal/blueprint/neural/midnight full preview pages for inspection
        if tid in {"terminal", "blueprint", "neural", "midnight", "parchment", "pastel_notebook", "bold_magazine"}:
            img2.save(OUT_DIR / f"pdf_body_{tid}.png")
            _copy_to_artifacts(OUT_DIR / f"pdf_body_{tid}.png")
        tiles.append((meta["name"], img1, img2, bool(meta.get("print_warning"))))

    # Stitch 2 cols x 5 rows contact sheet (each tile shows cover + body page side by side!)
    tw, th = 220, 311
    pad, gap, label_h = 28, 22, 34
    pair_w = tw * 2 + 8
    cols, rows = 2, 5
    sheet_w = pad * 2 + cols * pair_w + (cols - 1) * gap
    sheet_h = pad * 2 + 60 + rows * (th + label_h) + (rows - 1) * gap
    sheet = Image.new("RGB", (sheet_w, sheet_h), (244, 241, 234))
    draw = ImageDraw.Draw(sheet)

    try:
        font_title = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 20)
        font_lbl = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 16)
    except Exception:
        font_title = ImageFont.load_default()
        font_lbl = ImageFont.load_default()

    draw.text((pad, pad), "NoteForge Pro — 10 PDF Design Systems (Same DSA Document w/ Code + Devanagari)", fill=(31, 30, 29), font=font_title)

    for idx, (name, cov, body, warn) in enumerate(tiles):
        r, c = divmod(idx, cols)
        x = pad + c * (pair_w + gap)
        y = pad + 60 + r * (th + label_h + gap)
        tag = f"{idx + 1}. {name}" + ("  [high ink if printed]" if warn else "")
        draw.text((x, y), tag, fill=(43, 38, 34), font=font_lbl)
        cy = y + label_h
        c_im = cov.resize((tw, th), Image.Resampling.LANCZOS)
        b_im = body.resize((tw, th), Image.Resampling.LANCZOS)
        sheet.paste(c_im, (x, cy))
        sheet.paste(b_im, (x + tw + 8, cy))
        draw.rectangle([x, cy, x + tw, cy + th], outline=(190, 184, 172), width=1)
        draw.rectangle([x + tw + 8, cy, x + pair_w, cy + th], outline=(190, 184, 172), width=1)

    out_sheet = OUT_DIR / "ten_theme_contact_sheet.png"
    sheet.save(out_sheet)
    _copy_to_artifacts(out_sheet)
    (OUT_DIR / "ten_theme_lint.json").write_text(json.dumps(lint_reports, indent=2), encoding="utf-8")
    print(f"  Saved contact sheet: {out_sheet} ({sheet.width}x{sheet.height})")
    return lint_reports


def capture_ui_screenshots() -> None:
    print("=== 3. Capturing redesigned UI screenshots via Playwright (--disable-gpu) ===")
    # Seed a clean demo project with completed doc + design metadata so finished state shows every card cleanly!
    with httpx.Client(timeout=15.0) as client:
        # Force UI light first
        client.patch(f"{BASE_URL}/api/settings", json={"ui_theme": "light", "ui_accent": "#C2532D"})
        d_res = client.post(f"{BASE_URL}/api/design/direct", json={"text": SAMPLE_DSA_MD}).json()
        proj = client.post(f"{BASE_URL}/api/projects", json={"title": "Binary Search & Lower Bound", "cs_domain": "dsa", "theme": d_res["theme"], "note_mode": "cs_dsa"}).json()
        pid = proj["id"]
        client.put(f"{BASE_URL}/api/projects/{pid}/document", json={"markdown": SAMPLE_DSA_MD, "summary": "Demo DSA doc", "page_count": 3})
        # Seed realistic user bubble (>280 chars -> Show more collapse!) + Design Director + Document chip card metadata
        from backend.store.db import Database
        _db = Database()
        _db.add_message(
            pid,
            "user",
            "Please turn my DSA binary search study outline into clean interview-ready notes. Include the intuition behind halving a monotonic search space, the exact iterative Python template with key lines highlighted, a step-by-step dry run trace table on target=16, a Big-O complexity comparison table, common off-by-one mistakes, and a brief Hindi summary in Devanagari so I can revise fast before interviews.",
        )
        _db.add_message(
            pid,
            "assistant",
            "Prepared **Binary Search & Lower Bound Patterns** — 3 pages in **Terminal**.",
            model="qwen3.5:9b",
            stats={
                "is_document": True,
                "doc_title": "Binary Search & Lower Bound Patterns",
                "mode_label": "DSA / Algorithms",
                "word_count": 396,
                "page_count": 3,
                "design": d_res,
            },
        )

        # Ensure empty project exists for empty-state capture
        empty_proj = client.post(f"{BASE_URL}/api/projects", json={"title": "Untitled Notes"}).json()
        empty_id = empty_proj["id"]

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=PLAYWRIGHT_CHROMIUM_ARGS)
        ctx = browser.new_context(viewport={"width": 1366, "height": 768})
        page = ctx.new_page()

        def shot(name: str):
            path = OUT_DIR / name
            page.screenshot(path=str(path), full_page=False)
            _copy_to_artifacts(path)
            print(f"  Captured {name}")

        # 1. Empty state @ 1366x768 Light
        page.goto(BASE_URL, wait_until="networkidle")
        page.wait_for_timeout(500)
        # Click our fresh empty project in sidebar
        page.get_by_text("Untitled Notes").first.click()
        page.wait_for_timeout(400)
        shot("ui_empty_1366_light.png")

        # 2. Empty state @ 1920x1080 Light
        page.set_viewport_size({"width": 1920, "height": 1080})
        page.wait_for_timeout(300)
        shot("ui_empty_1920_light.png")

        # 3. Empty state @ 1366x768 Dark
        page.set_viewport_size({"width": 1366, "height": 768})
        page.get_by_label("Settings").click()
        page.wait_for_timeout(250)
        page.locator("select").first.select_option("dark")
        page.wait_for_timeout(300)
        page.get_by_label("Close settings").click()
        page.wait_for_timeout(250)
        shot("ui_empty_1366_dark.png")

        # Switch back to Light for remaining shots
        page.get_by_label("Settings").click()
        page.wait_for_timeout(200)
        page.locator("select").first.select_option("light")
        page.wait_for_timeout(200)

        # 4. Settings screenshots (3 distinct sections!)
        page.get_by_role("button", name="Model & Performance").click()
        page.wait_for_timeout(200)
        shot("ui_settings_model.png")

        page.get_by_role("button", name="Design & PDF").click()
        page.wait_for_timeout(200)
        shot("ui_settings_design.png")

        page.get_by_role("button", name="Verification").click()
        page.wait_for_timeout(200)
        shot("ui_settings_verification.png")

        page.get_by_label("Close settings").click()
        page.wait_for_timeout(200)

        # 5. Status popover open
        page.get_by_label("System status").click()
        page.wait_for_timeout(300)
        shot("ui_status_popover.png")
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)

        # 6. Length Advisor card in chat flow (click example chip + send)
        page.get_by_role("button", name="Binary search outline (DSA)").click()
        page.wait_for_timeout(150)
        page.get_by_label("Generate notes").click()
        page.wait_for_timeout(700)
        shot("ui_advisor_card.png")

        # 7. Finished state (document panel open) @ 1366x768 Light
        page.get_by_text("Binary Search & Lower Bound").first.click()
        page.wait_for_timeout(600)
        shot("ui_finished_1366_light.png")

        # 8. Finished state @ 1920x1080 Light
        page.set_viewport_size({"width": 1920, "height": 1080})
        page.wait_for_timeout(350)
        shot("ui_finished_1920_light.png")

        # 9. Finished state @ 900x800 narrow responsiveness
        page.set_viewport_size({"width": 900, "height": 800})
        page.get_by_title("Collapse sidebar").click()
        page.wait_for_timeout(350)
        shot("ui_finished_900_narrow.png")

        # 10. Finished state @ 1366x768 Dark
        page.set_viewport_size({"width": 1366, "height": 768})
        page.get_by_label("Open sidebar").click()
        page.get_by_label("Settings").click()
        page.wait_for_timeout(200)
        page.locator("select").first.select_option("dark")
        page.wait_for_timeout(200)
        page.get_by_label("Close settings").click()
        page.wait_for_timeout(350)
        shot("ui_finished_1366_dark.png")

        browser.close()

    # Cleanup temp demo projects & restore Light default
    with httpx.Client(timeout=15.0) as client:
        client.patch(f"{BASE_URL}/api/settings", json={"ui_theme": "light"})
        client.delete(f"{BASE_URL}/api/projects/{empty_id}")


if __name__ == "__main__":
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    run_design_director_checks()
    render_ten_theme_contact_sheet()
    capture_ui_screenshots()
    print("=== DONE ===")
