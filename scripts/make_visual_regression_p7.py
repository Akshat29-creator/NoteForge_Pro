"""Render all 13 PDF themes + 3 print profiles after Phase 3 typography changes into one contact sheet."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.pdf.exporter import render_html_to_pdf  # noqa: E402
from backend.pdf.lint import lint_pdf  # noqa: E402
from backend.render.pdf_html import build_pdf_html  # noqa: E402
from backend.render.themes import THEMES, list_themes  # noqa: E402

SAMPLE_MD = """# Binary Search

> **TL;DR:** Binary search locates a target inside a sorted array by halving the search interval each step with lo and hi pointers, guaranteeing O(log n) worst-case time complexity and O(1) extra space while avoiding integer overflow using safe midpoint arithmetic.

## Intuition
Binary search eliminates half the remaining candidates on every comparison against the middle element.

## Complexity
| Case | Time | Space |
| --- | --- | --- |
| Best | O(1) | O(1) |
| Average | O(log n) | O(1) |
| Worst | O(log n) | O(1) |

## Code
```python
def binary_search(nums, target):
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
```
"""


def main() -> None:
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs" / "assets"
    out_dir.mkdir(parents=True, exist_ok=True)
    items: list[tuple[str, str, str]] = [(t["id"], t["id"], "screen") for t in list_themes()]
    items.extend([
        ("codex [gray]", "codex", "grayscale_safe"),
        ("codex [saver]", "codex", "print_saver"),
    ])

    tiles: list[tuple[str, Image.Image, dict]] = []
    report: list[dict] = []
    with tempfile.TemporaryDirectory(prefix="nf_vreg_") as td:
        for label, tid, prof in items:
            built = build_pdf_html(
                markdown_text=SAMPLE_MD,
                title="Binary Search",
                theme_id=tid,
                layout="flowing",
                include_cover=False,
                include_toc=False,
                print_profile=prof,
            )
            html_out = built["html"]
            pdf_p = Path(td) / f"{tid}_{prof}.pdf"
            render_html_to_pdf(html_out, pdf_p, title="Binary Search", include_cover=False, quality="screen")
            lres = lint_pdf(
                pdf_p,
                html_out,
                is_dark_page=bool(THEMES[tid].get("is_dark_page")) and prof == "screen",
                has_cover=False,
                contrast_passed=True,
            )
            doc = pdfium.PdfDocument(str(pdf_p))
            bm = doc[0].render(scale=0.8).to_pil().convert("RGB")
            doc.close()
            bm.thumbnail((320, 452))
            tiles.append((label, bm, lres))
            report.append({
                "label": label,
                "theme_id": tid,
                "profile": prof,
                "pages": lres["page_count"],
                "min_font_pt": lres["min_font_pt"],
                "passed": lres["passed"],
                "warnings": [w["code"] for w in lres["warnings"]],
            })

    cols = 5
    rows = (len(tiles) + cols - 1) // cols
    tw, th = 336, 488
    canvas = Image.new("RGB", (cols * tw + 16, rows * th + 16), (244, 241, 234))
    draw = ImageDraw.Draw(canvas)
    for idx, (label, img, lres) in enumerate(tiles):
        r, c = divmod(idx, cols)
        x = 12 + c * tw
        y = 12 + r * th
        canvas.paste(img, (x, y + 26))
        status = "PASS" if lres["min_font_pt"] and lres["min_font_pt"] >= 8.0 else f"WARN {lres['min_font_pt']}"
        color = (22, 101, 52) if status == "PASS" else (180, 83, 9)
        draw.text((x + 2, y + 6), f"{label} ({lres['min_font_pt']}pt {status})", fill=color)

    sheet_path = out_dir / "p7_visual_regression_sheet.png"
    canvas.save(sheet_path)
    json_path = out_dir / "p7_visual_regression_report.json"
    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"sheet": str(sheet_path), "count": len(report), "all_min_font_ge_8": all((x["min_font_pt"] or 0) >= 8.0 for x in report)}, indent=2))


if __name__ == "__main__":
    main()
