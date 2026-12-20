"""Cached real downscaled theme thumbnail renderer (Item 6).

Renders page 1 of the current document in headless Chromium (--disable-gpu, 0 MB VRAM),
downscales to a crisp thumbnail PNG, and caches on disk by sha256(content, theme, layout, code_theme).
"""

from __future__ import annotations

import asyncio
import hashlib
import io
import logging
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

from backend.config import DATA_DIR, PLAYWRIGHT_CHROMIUM_ARGS
from backend.render.pdf_html import build_pdf_html

logger = logging.getLogger("noteforge.thumbs")
THUMBS_DIR = DATA_DIR / "thumbs"
_RENDER_LOCK = asyncio.Lock()

FALLBACK_SAMPLE_MD = """# Study Notes Preview

> **TL;DR:** Live theme preview showing typography, callouts, code blocks, and spacing.

## Core Concept

Clean visual hierarchy pairs readable serif or sans body copy with crisp accent callouts.

::: definition
**Key Term:** Highlighted inline concepts stand out for rapid review.
:::

```python
def search(arr, target):
    return target in arr
```
"""


def thumb_cache_key(markdown_text: str, theme_id: str, layout: str = "flowing", code_theme: str = "dark") -> str:
    payload = f"{(markdown_text or '').strip()}|{theme_id}|{layout}|{code_theme}".encode("utf-8", errors="replace")
    return hashlib.sha256(payload).hexdigest()[:16]


def thumb_path_for(cache_key: str, theme_id: str, thumbs_dir: Path | None = None) -> Path:
    tdir = thumbs_dir or THUMBS_DIR
    tdir.mkdir(parents=True, exist_ok=True)
    safe_theme = "".join(c for c in theme_id if c.isalnum() or c in "_-") or "theme"
    return tdir / f"{cache_key}_{safe_theme}.png"


def _render_thumb_sync(
    markdown_text: str,
    title: str,
    theme_id: str,
    layout: str,
    code_theme: str,
    out_path: Path,
    available_images: dict[str, Path] | None = None,
    image_captions: dict[str, str] | None = None,
) -> Path:
    src_md = markdown_text.strip() if (markdown_text or "").strip() else FALLBACK_SAMPLE_MD
    built = build_pdf_html(
        markdown_text=src_md,
        title=title or "Notes Preview",
        theme_id=theme_id,
        layout=layout,
        code_theme=code_theme,
        include_cover=False,
        include_toc=False,
        available_images=available_images,
        image_captions=image_captions,
        append_unused_images=False,
    )
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=PLAYWRIGHT_CHROMIUM_ARGS)
        try:
            page = browser.new_page(viewport={"width": 794, "height": 560}, device_scale_factor=1)
            page.set_content(built["html"], wait_until="load")
            try:
                page.wait_for_function("window.__nfReady === true", timeout=8000)
            except Exception:
                pass
            page.wait_for_timeout(120)
            raw_png = page.screenshot(type="png", full_page=False)
        finally:
            browser.close()

    im = Image.open(io.BytesIO(raw_png)).convert("RGB")
    im.thumbnail((280, 200), Image.Resampling.LANCZOS)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    im.save(str(out_path), format="PNG", optimize=True)
    return out_path


async def get_or_render_theme_thumb(
    *,
    markdown_text: str,
    title: str,
    theme_id: str,
    layout: str = "flowing",
    code_theme: str = "dark",
    available_images: dict[str, Path] | None = None,
    image_captions: dict[str, str] | None = None,
    thumbs_dir: Path | None = None,
) -> tuple[Path, bool]:
    """Return (png_path, cache_hit). Serializes Chromium renders with an async lock."""
    key = thumb_cache_key(markdown_text, theme_id, layout, code_theme)
    dest = thumb_path_for(key, theme_id, thumbs_dir=thumbs_dir)
    if dest.is_file() and dest.stat().st_size > 200:
        return dest, True
    async with _RENDER_LOCK:
        if dest.is_file() and dest.stat().st_size > 200:
            return dest, True
        await asyncio.to_thread(
            _render_thumb_sync,
            markdown_text,
            title,
            theme_id,
            layout,
            code_theme,
            dest,
            available_images,
            image_captions,
        )
        return dest, False
