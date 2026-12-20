"""Render real sample PDF theme showcase images (10 themes x 3 layouts) via NoteForge Pro's own renderer."""

from __future__ import annotations

import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PIL import Image  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

from backend.config import PLAYWRIGHT_CHROMIUM_ARGS  # noqa: E402
from backend.render.pdf_html import build_pdf_html  # noqa: E402
from backend.render.themes import list_themes  # noqa: E402

OUT_DIR = ROOT / "frontend" / "public" / "landing" / "themes"

SAMPLE_MD = """# Binary Search & Lower Bound

> **TL;DR:** Halve a monotonic search space every iteration to locate targets or boundaries in `O(log n)` time and `O(1)` extra space.

## Intuition & Pattern Recognition

Use binary search whenever a sorted array or answer space yields a monotonic **True/False** predicate.

::: remember
Avoid integer overflow with `mid = lo + (hi - lo) // 2` and verify your loop invariant on 1- and 2-element arrays.
:::

## Complexity Summary

| Variant | Best | Average | Worst | Space |
| --- | --- | --- | --- | --- |
| Exact Match | `O(1)` | `O(log n)` | `O(log n)` | `O(1)` |
| Lower Bound | `O(log n)` | `O(log n)` | `O(log n)` | `O(1)` |
| Search on Answer | `O(n log M)` | `O(n log M)` | `O(n log M)` | `O(1)` |

## Clean Python Template

```python
def lower_bound(nums: list[int], target: int) -> int:
    lo, hi = 0, len(nums)
    while lo < hi:
        mid = lo + (hi - lo) // 2
        if nums[mid] < target:
            lo = mid + 1
        else:
            hi = mid
    return lo
```

## Dry Run Trace

| Step | lo | hi | mid | nums[mid] | Action |
| --- | --- | --- | --- | --- | --- |
| 1 | 0 | 6 | 3 | 8 | 8 >= 7 -> hi = 3 |
| 2 | 0 | 3 | 1 | 3 | 3 < 7 -> lo = 2 |
| 3 | 2 | 3 | 2 | 7 | 7 >= 7 -> hi = 2 |
"""

LAYOUT_SPECS = [
    ("flowing", "flowing"),
    ("2col", "cheatsheet_2col"),
    ("cheat", "cheatsheet_3col"),
]


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    themes = list_themes()
    print(f"Rendering {len(themes)} themes x {len(LAYOUT_SPECS)} layouts into {OUT_DIR}")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=PLAYWRIGHT_CHROMIUM_ARGS)
        try:
            page = browser.new_page(viewport={"width": 794, "height": 1000}, device_scale_factor=1)
            for t in themes:
                tid = t["id"]
                code_theme = "light" if tid in {"mono_press", "parchment", "academic_ink", "minimal_notion"} else "dark"
                for short_key, layout_arg in LAYOUT_SPECS:
                    out_fp = OUT_DIR / f"{tid}_{short_key}.webp"
                    built = build_pdf_html(
                        markdown_text=SAMPLE_MD,
                        title="Binary Search & Lower Bound",
                        theme_id=tid,
                        layout=layout_arg,
                        code_theme=code_theme,
                        include_cover=False,
                        include_toc=False,
                        append_unused_images=False,
                    )
                    page.set_content(built["html"], wait_until="load")
                    try:
                        page.wait_for_function("window.__nfReady === true", timeout=6000)
                    except Exception:
                        pass
                    page.wait_for_timeout(80)
                    raw_png = page.screenshot(type="png", full_page=False)
                    im = Image.open(io.BytesIO(raw_png)).convert("RGB")
                    # Resize cleanly to crisp showcase width (~620px) for fast offline loading & Lighthouse 90+
                    target_w = 620
                    target_h = int(im.height * (target_w / im.width))
                    im = im.resize((target_w, target_h), Image.Resampling.LANCZOS)
                    im.save(str(out_fp), format="WEBP", quality=84, method=4)
                print(f"  OK {tid}")
        finally:
            browser.close()
    print("DONE:", len(list(OUT_DIR.glob("*.webp"))), "webp renders generated.")


if __name__ == "__main__":
    main()
