"""Visual regression harness: renders a fixed DSA fixture across themes and layouts
via Playwright Chromium (--disable-gpu) and diffs pixel RMSE / changed-% against approved baselines.

Usage:
  python tests/visual/test_visual_regression.py --update   # generate/approve baselines
  python tests/visual/test_visual_regression.py            # diff against baselines (tolerance 0.5%)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from backend.config import PLAYWRIGHT_CHROMIUM_ARGS
from backend.render.pdf_html import build_pdf_html

BASELINES_DIR = Path(__file__).resolve().parent / "baselines"
TOLERANCE_PCT = 0.5

FIXED_MD = """# Binary Search

> **TL;DR:** Halves a sorted search space each step in O(log n) time and O(1) space.

## Intuition
Discard half the remaining interval after comparing the midpoint against the target.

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

## Complexity
| Case | Time | Space |
|---|---|---|
| Best | O(1) | O(1) |
| Worst | O(log n) | O(1) |
"""

MATRIX = [
    ("codex", "flowing"),
    ("codex_print", "flowing"),
    ("codex_dark", "flowing"),
    ("codex", "cheatsheet_2col"),
    ("codex", "interview_card"),
    ("parchment", "flowing"),
    ("blueprint", "flowing"),
    ("terminal", "flowing"),
    ("academic_ink", "flowing"),
    ("mono_press", "flowing"),
]


def diff_images(a_path: Path, b_path: Path) -> float:
    a = np.asarray(Image.open(a_path).convert("RGB"), dtype=np.int16)
    b = np.asarray(Image.open(b_path).convert("RGB"), dtype=np.int16)
    if a.shape != b.shape:
        return 100.0
    changed = np.any(np.abs(a - b) > 6, axis=2)
    return round(float(changed.mean() * 100.0), 4)


def run_visual_regression(update: bool = False) -> int:
    BASELINES_DIR.mkdir(parents=True, exist_ok=True)
    tmp_dir = BASELINES_DIR.parent / "_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    failures = 0

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=PLAYWRIGHT_CHROMIUM_ARGS)
        page = browser.new_page(viewport={"width": 794, "height": 1123})
        for theme_id, layout in MATRIX:
            key = f"{theme_id}__{layout}"
            built = build_pdf_html(
                markdown_text=FIXED_MD,
                theme_id=theme_id,
                layout=layout,
                subject_badge="DSA",
                include_cover=False,
                include_toc=False,
                asset_mode="file",
            )
            html_p = tmp_dir / f"{key}.html"
            out_p = tmp_dir / f"{key}.png"
            base_p = BASELINES_DIR / f"{key}.png"
            html_p.write_text(built["html"], encoding="utf-8")
            page.goto(html_p.as_uri(), wait_until="networkidle")
            page.wait_for_timeout(150)
            page.screenshot(path=str(out_p), full_page=False)
            html_p.unlink(missing_ok=True)

            if update or not base_p.exists():
                base_p.write_bytes(out_p.read_bytes())
                print(f"BASELINE SAVED: {key}")
            else:
                pct = diff_images(base_p, out_p)
                ok = pct <= TOLERANCE_PCT
                print(f"{'PASS' if ok else 'FAIL'} {key}: {pct:.4f}% changed (tol {TOLERANCE_PCT}%)")
                if not ok:
                    failures += 1
        browser.close()
    return failures


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--update", action="store_true")
    args = ap.parse_args()
    raise SystemExit(run_visual_regression(update=args.update))
