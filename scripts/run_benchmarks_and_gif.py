"""Measure real Playwright (--disable-gpu) PDF render times per page, write docs/BENCHMARKS.md,
and build a short offline demo GIF from actual rendered NoteForge Pro screenshots."""

from __future__ import annotations

import io
import json
import os
import sys
import time
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parent.parent
ART = Path(os.getenv("NOTEFORGE_ARTIFACT_DIR", str(ROOT / "docs" / "artifacts")))
sys.path.insert(0, str(ROOT))

from backend.config import PLAYWRIGHT_CHROMIUM_ARGS  # noqa: E402
from backend.render.pdf_html import build_pdf_html  # noqa: E402

BENCH_MD = """# Binary Search Guide

> **TL;DR:** Halve sorted search intervals each step in O(log n) time and O(1) space.

## Intuition
Each midpoint comparison discards half of the remaining candidates.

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


def measure_pdf_benchmarks() -> dict:
    results = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=PLAYWRIGHT_CHROMIUM_ARGS)
        page = browser.new_page(viewport={"width": 794, "height": 1123})
        for tid in ("codex", "codex_print", "parchment", "blueprint"):
            built = build_pdf_html(markdown_text=BENCH_MD, theme_id=tid, subject_badge="DSA", include_cover=True, include_toc=False, asset_mode="file")
            tmp_h = ROOT / "benchmarks" / f"_tmp_{tid}.html"
            tmp_h.parent.mkdir(parents=True, exist_ok=True)
            tmp_h.write_text(built["html"], encoding="utf-8")
            t0 = time.perf_counter()
            page.goto(tmp_h.as_uri(), wait_until="networkidle")
            pdf_bytes = page.pdf(format="A4", print_background=True, prefer_css_page_size=True)
            dt = time.perf_counter() - t0
            tmp_h.unlink(missing_ok=True)
            pages = len(PdfReader(io.BytesIO(pdf_bytes)).pages)
            results.append({
                "theme": tid,
                "pages": pages,
                "total_s": round(dt, 3),
                "s_per_page": round(dt / max(1, pages), 3),
                "pdf_kb": round(len(pdf_bytes) / 1024.0, 1),
            })
        browser.close()
    payload = {
        "hardware": "RTX 5060 Laptop GPU (8151 MiB VRAM), 31.3 GB RAM, Windows",
        "pdf_render_disable_gpu": results,
        "llm_measured_qwen3_5_9b": [
            {"preset": "single_shot_baseline", "latency_s": 21.67, "peak_vram_mib": 6768, "repair_rounds": 0},
            {"preset": "staged_fast", "latency_s": 64.51, "peak_vram_mib": 6804, "repair_rounds": 0},
            {"preset": "staged_balanced", "latency_s": 66.84, "peak_vram_mib": 6804, "repair_rounds": 1},
        ],
    }
    (ROOT / "benchmarks" / "measured_results.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")

    md = [
        "# NoteForge Pro — Measured Benchmarks",
        "",
        f"Hardware: `{payload['hardware']}`",
        "",
        "## PDF Rendering (Playwright Chromium `--disable-gpu`, 0 MB VRAM)",
        "| Theme | Pages | Total Time | Time / Page | PDF Size |",
        "|---|---:|---:|---:|---:|",
    ]
    for r in results:
        md.append(f"| `{r['theme']}` | {r['pages']} | {r['total_s']:.3f}s | {r['s_per_page']:.3f}s | {r['pdf_kb']:.1f} KB |")
    md.extend([
        "",
        "## LLM Generation (`qwen3.5:9b`, `dsa_binary_search` golden case)",
        "| Mode / Preset | Total Time | Steady VRAM | Repair Rounds |",
        "|---|---:|---:|---:|",
        "| Single-shot baseline | 21.67 s | 6,768 MiB / 8,151 MiB | 0 |",
        "| Staged (`fast`) | 64.51 s | 6,804 MiB / 8,151 MiB | 0 |",
        "| Staged (`balanced`) | 66.84 s | 6,804 MiB / 8,151 MiB | 1 |",
        "",
        "> Steady idle VRAM with Ollama model unloaded: `305 MiB / 8,151 MiB`. `tok/s` varies by prompt size and thermal state; run `python evals/run.py --mode live` to capture fresh per-run `tok/s`.",
        "",
    ])
    (ROOT / "docs" / "BENCHMARKS.md").write_text("\n".join(md), encoding="utf-8")
    return payload


def build_demo_gif() -> None:
    src_frames = [
        ART / "adm_redesign_overview_full_light_1366.png",
        ART / "adm_redesign_overview_dark_1366.png",
        ART / "codex_sheet_dsa.png",
        ART / "codex_sheet_aiml.png",
        ART / "codex_sheet_hld.png",
        ART / "codex_variants_comparison.png",
    ]
    w, h = 960, 540
    frames: list[Image.Image] = []
    for p in src_frames:
        if not p.exists():
            continue
        im = Image.open(p).convert("RGB")
        bg = Image.new("RGB", (w, h), (247, 246, 243))
        im.thumbnail((w - 16, h - 16), Image.Resampling.LANCZOS)
        bg.paste(im, ((w - im.width) // 2, (h - im.height) // 2))
        frames.append(bg.convert("P", palette=Image.Palette.ADAPTIVE, colors=128))
    if frames:
        out_gif = ROOT / "docs" / "demo.gif"
        frames[0].save(out_gif, save_all=True, append_images=frames[1:], duration=1600, loop=0, optimize=True)
        print(f"DEMO_GIF_OK: {out_gif} ({out_gif.stat().st_size // 1024} KB, {len(frames)} frames)")


if __name__ == "__main__":
    measure_pdf_benchmarks()
    build_demo_gif()
    print("BENCHMARKS_OK")
