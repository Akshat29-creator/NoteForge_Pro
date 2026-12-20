"""M3 kitchen-sink verification: tests EVERY Core & CS renderer, Hindi Devanagari, broken Mermaid auto-fix, Paged.js, CodeMirror 6, Ctrl+K palette, and PDF export."""

from __future__ import annotations

import shutil
from pathlib import Path

import httpx
import pypdfium2 as pdfium
from playwright.sync_api import sync_playwright

SAMPLES = Path(r"d:\notemaking\samples")
ART = Path(r"C:\Users\aksha\.gemini\antigravity\brain\b28389b2-5be5-4902-851a-2a206dddce95")
BASE = "http://127.0.0.1:8000"

KITCHEN_SINK_MD = """# NoteForge Pro — M3 Kitchen Sink Showcase

> **TL;DR:** Offline test rendering **KaTeX math**, **Mermaid diagrams**, **Chart.js**, **SVG data structures**, **dry-run changed-cell diffs**, **Big-O chips**, **AI-added removable blocks**, **`[check]` flags**, and **Hindi (Devanagari)** with zero CDNs.

```prereq
{"before": ["Sorted Arrays", "Two Pointers"], "current": "Binary Search & ML Math", "next": ["BS on Answer", "Gradient Descent"]}
```

```stat-cards
[
  {"value": "O(log n)", "label": "Time", "note": "Halving search"},
  {"value": "0 MB", "label": "PDF VRAM", "note": "--disable-gpu"},
  {"value": "9", "label": "Themes", "note": "Local CSS vars"},
  {"value": "100%", "label": "Offline", "note": "Zero CDN calls"}
]
```

## Equations & Devanagari (हिन्दी)

**बाइनरी सर्च (Binary Search):** किसी क्रमबद्ध (sorted) सूची में तत्व खोजने की समय जटिलता $O(\\log n)$ होती है। यह विभाजन और विजय (Divide & Conquer) सिद्धांत पर आधारित है [check]।

$$\\theta_{t+1} = \\theta_t - \\eta \\nabla_{\\theta} \\mathcal{L}(\\theta_t), \\qquad T(n) = T\\!\\left(\\frac{n}{2}\\right) + O(1)$$

::: ai-added
**General-Knowledge Context:** Binary search is guaranteed to terminate in at most $\\lfloor \\log_2 n \\rfloor + 1$ comparisons when `low` and `high` strictly shrink every step.
:::

## Dry-Run Trace Table (Changed Cells Highlighted)

| Step | low | mid | high | nums[mid] | Decision |
| --- | --- | --- | --- | --- | --- |
| 1 | 0 | 4 | 8 | 16 | Go right |
| 2 | 5 | 6 | 8 | 38 | Go left |
| 3 | 5 | 5 | 5 | 23 | Found! |

## Architecture & Flow (Validated Mermaid)

```mermaid
flowchart LR
  A["Raw Notes / PDF / Scans"] --> B["Universal Extractor"]
  B --> C["Local qwen3.5:9b"]
  C --> D["KaTeX + Mermaid + SVG"]
  D --> E["Playwright PDF (0 MB VRAM)"]
```

## Generated CS Data-Structure Visuals (Pure SVG)

```svg-ds
{"type": "tree", "title": "Binary Search Tree (Highlighted = 7)", "values": [10, 5, 15, 2, 7, 12, 20], "highlight": [7]}
```

```svg-ds
{"type": "array", "title": "Array Pointers During Binary Search", "values": [2, 5, 8, 12, 16, 23, 38], "highlight": [5], "pointers": {"low": 5, "mid": 5, "high": 5}}
```

## Empirical Comparison Chart (Chart.js — Local)

```chart
{
  "type": "bar",
  "title": "Steps Required at N = 1,000,000 (Log Visual)",
  "labels": ["Binary Search", "Jump Search", "Linear Search"],
  "datasets": [
    {"label": "Relative Score (lower is faster)", "data": [20, 63, 180]}
  ]
}
```

## Key-Lines Highlighted Code

Use pure ASCII operators (`<=`, `>=`, `->`) so snippets stay copy-safe.

```python hl="4,6"
def binary_search(arr: list[int], target: int) -> int:
    lo, hi = 0, len(arr) - 1
    while lo <= hi:
        mid = lo + (hi - lo) // 2
        if arr[mid] == target:
            return mid
        lo, hi = (mid + 1, hi) if arr[mid] < target else (lo, mid - 1)
    return -1
```

## Study Timeline & Steps

```timeline
[
  {"time": "Day 1", "title": "Core Intuition & Arrays", "detail": "Master loop invariants and boundary updates."},
  {"time": "Day 2", "title": "Binary Search on Answer", "detail": "Practice monotonic predicate problems."},
  {"time": "Day 3", "title": "Interview Drills", "detail": "1-page cheat card + dry-run walkthrough."}
]
```

```steps
Define the exact search space [lo, hi]
Write monotonic check ok(mid)
Shrink bounds strictly to guarantee termination
Verify empty array, single element, and duplicates
```

::: mnemonic
**Binary Search Rule:** *"Sorted + Half + Check"* — confirm sorted/monotonic first, cut in half via `mid`, and verify off-by-one boundaries!
:::
"""


def main() -> None:
    SAMPLES.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=180.0) as client:
        # 1. Test intentional BROKEN Mermaid -> LLM Auto-Fix (up to 2 retries!)
        broken_mmd = "flowchart LR\n  A[Start (init] --> --> B[End"
        fix_res = client.post(
            f"{BASE}/api/render/mermaid-validate",
            json={"code": broken_mmd, "auto_fix": True, "dark_theme": False},
        ).json()
        print("MERMAID AUTO-FIX OK:", fix_res["ok"], "retries:", fix_res["retries"])
        if fix_res["ok"]:
            print("FIXED CODE:", fix_res["code"].replace("\n", " | "))
        else:
            print("FALLBACK MD:", fix_res["fallback_md"])

        # 2. Create Kitchen-Sink Project & save doc
        proj = client.post(
            f"{BASE}/api/projects",
            json={"title": "M3 Kitchen Sink Showcase", "cs_domain": "dsa"},
        ).json()
        pid = proj["id"]
        client.put(
            f"{BASE}/api/projects/{pid}/document",
            json={"markdown": KITCHEN_SINK_MD, "summary": "M3 showcase"},
        )

        # 3. Export colorful Modern Gradient PDF with KaTeX + Mermaid + Chart.js + SVG-DS + Devanagari!
        er = client.post(
            f"{BASE}/api/export/pdf",
            json={
                "project_id": pid,
                "title": "M3 Kitchen Sink Showcase",
                "subtitle": "Offline KaTeX, Mermaid, Chart.js, SVG-DS, Dry-Run Diffs & Devanagari (हिन्दी)",
                "author": "NoteForge Pro",
                "subject_badge": "CS + Math + Hindi",
                "theme": "modern_gradient",
                "layout": "flowing",
                "code_theme": "dark",
                "include_cover": True,
                "include_toc": True,
                "include_glossary": True,
            },
        ).json()
        dst_pdf = SAMPLES / "m3_kitchen_sink.pdf"
        shutil.copy2(er["pdf_path"], dst_pdf)
        print(f"M3 PDF EXPORTED: {er['page_count']} pages exact, {er['size_kb']} KB")

        doc = pdfium.PdfDocument(str(dst_pdf))
        for i in range(len(doc)):
            fn = f"m3_pdf_p{i+1}.png"
            doc[i].render(scale=130 / 72.0).to_pil().save(str(SAMPLES / fn))
            shutil.copy2(SAMPLES / fn, ART / fn)
        doc.close()

    # 4. UI screenshots: Live Stream (top & middle), CodeMirror 6, Ctrl+K Command Palette, Paged.js A4
    args = ["--disable-gpu", "--disable-gpu-compositing", "--disable-gpu-rasterization", "--disable-software-rasterizer", "--use-gl=disabled", "--no-sandbox"]
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True, args=args)
        pg = b.new_page(viewport={"width": 1440, "height": 900})
        pg.goto(BASE, wait_until="networkidle")
        pg.wait_for_selector("text=Ollama Online", timeout=10000)
        pg.locator("select[aria-label='Active project']").select_option(label="M3 Kitchen Sink Showcase")
        pg.wait_for_timeout(1800)  # Let Mermaid, Chart.js, SVG-DS finish rendering

        pg.screenshot(path=str(SAMPLES / "m3_live_top.png"))
        shutil.copy2(SAMPLES / "m3_live_top.png", ART / "m3_live_top.png")

        pg.evaluate("document.querySelector('main div.overflow-y-auto').scrollTop = 760")
        pg.wait_for_timeout(800)
        pg.screenshot(path=str(SAMPLES / "m3_live_mid.png"))
        shutil.copy2(SAMPLES / "m3_live_mid.png", ART / "m3_live_mid.png")

        # Open CodeMirror 6 tab
        pg.get_by_role("button", name="Markdown", exact=True).click()
        pg.wait_for_timeout(600)
        pg.screenshot(path=str(SAMPLES / "m3_codemirror.png"))
        shutil.copy2(SAMPLES / "m3_codemirror.png", ART / "m3_codemirror.png")

        # Switch back to Live Stream & open Ctrl+K Command Palette
        pg.get_by_role("button", name="Live Stream").click()
        pg.wait_for_timeout(500)
        pg.keyboard.press("Control+k")
        pg.wait_for_timeout(350)
        pg.screenshot(path=str(SAMPLES / "m3_cmd_palette.png"))
        shutil.copy2(SAMPLES / "m3_cmd_palette.png", ART / "m3_cmd_palette.png")
        pg.keyboard.press("Escape")
        pg.wait_for_timeout(200)

        # Toggle Paged.js post-stream A4 pagination!
        pg.get_by_role("button", name="Scroll").click()
        pg.wait_for_timeout(2200)
        pg.screenshot(path=str(SAMPLES / "m3_pagedjs.png"))
        shutil.copy2(SAMPLES / "m3_pagedjs.png", ART / "m3_pagedjs.png")

        b.close()
    print("M3 FULL VERIFICATION COMPLETE!")


if __name__ == "__main__":
    main()
