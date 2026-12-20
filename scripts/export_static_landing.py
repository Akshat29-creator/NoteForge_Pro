"""Export NoteForge Pro's landing page as a standalone static portfolio site (no backend required).

Outputs to dist-landing/:
- Syncs config/site.yaml + content/landing.yaml + real evals/benchmarks -> landingContent.json
- Builds Vite static bundle with frontend/vite.landing.config.ts (CTAs point to GitHub repo & install guide)
- Renames landing.html -> index.html
- Optionally records a smooth demo.webm video via headless Chromium (--disable-gpu)
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIR = ROOT / "frontend"
OUT_DIR = ROOT / "dist-landing"


def record_demo_video(site_dir: Path, out_webm: Path, duration_s: int = 12) -> None:
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from playwright.sync_api import sync_playwright

    from backend.config import PLAYWRIGHT_CHROMIUM_ARGS

    tmp_vid_dir = ROOT / "data" / "tmp_vid"
    if tmp_vid_dir.exists():
        shutil.rmtree(tmp_vid_dir, ignore_errors=True)
    tmp_vid_dir.mkdir(parents=True, exist_ok=True)

    class QuietHandler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(site_dir), **kwargs)

        def log_message(self, format, *args):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=PLAYWRIGHT_CHROMIUM_ARGS)
            ctx = browser.new_context(
                viewport={"width": 1280, "height": 720},
                record_video_dir=str(tmp_vid_dir),
                record_video_size={"width": 1280, "height": 720},
            )
            page = ctx.new_page()
            page.goto(f"http://127.0.0.1:{port}/", wait_until="networkidle")
            total_h = page.evaluate("() => document.body.scrollHeight")
            steps = max(20, duration_s * 5)
            sleep_s = duration_s / steps
            for i in range(steps + 1):
                y = int((i / steps) * max(0, total_h - 720))
                page.evaluate(f"window.scrollTo({{top: {y}, behavior: 'auto'}})")
                time.sleep(sleep_s)
            ctx.close()
            browser.close()
        webm_files = list(tmp_vid_dir.glob("*.webm"))
        if webm_files:
            shutil.move(str(webm_files[0]), str(out_webm))
            print(f"RECORDED DEMO VIDEO: {out_webm} ({round(out_webm.stat().st_size/1024, 1)} KB)")
    finally:
        srv.shutdown()
        shutil.rmtree(tmp_vid_dir, ignore_errors=True)


def main() -> None:
    skip_video = "--skip-video" in sys.argv
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_landing_data.py")], check=True)
    npm_cmd = "npm.cmd" if sys.platform == "win32" else "npm"
    subprocess.run(
        [npm_cmd, "exec", "--", "vite", "build", "--config", "vite.landing.config.ts"],
        cwd=str(FRONTEND_DIR),
        check=True,
    )
    landing_html = OUT_DIR / "landing.html"
    index_html = OUT_DIR / "index.html"
    if landing_html.exists():
        landing_html.replace(index_html)

    if not skip_video:
        record_demo_video(OUT_DIR, OUT_DIR / "demo.webm", duration_s=12)

    print(f"STATIC PORTFOLIO EXPORT READY: {OUT_DIR}")


if __name__ == "__main__":
    main()
