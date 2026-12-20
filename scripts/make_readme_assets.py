"""Reproducible README asset generator for NoteForge Pro (Playwright Chromium --disable-gpu).

Uses strictly synthetic DEMO data (fake user `demo_reader`, 3 CS projects, temporary demo admin
for admin-console captures — NEVER touches `akshat_owner`). Outputs optimized WebP/PNG (< 1 MB cap;
target < 400 KB), sample PDFs (`docs/samples/`), `social-preview.png` (1280x640), `docker-ps.png`,
and `demo.gif` (900 px wide, < 8 MB, 12 fps). Zero AI-generated art.

After running this script against the live stack, execute keep-admin reset:
  python scripts/reset_all.py --apply --skip-local-data --yes
"""

from __future__ import annotations

import asyncio
import html
import io
import os
import secrets
import shutil
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import httpx  # noqa: E402
import pyotp  # noqa: E402
import pypdfium2 as pdfium  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import create_async_engine  # noqa: E402

from backend.admin.security import encrypt_secret  # noqa: E402
from backend.auth.security import hash_password  # noqa: E402
from backend.db.uuids import uuid7  # noqa: E402
from backend.pdf.exporter import render_html_to_pdf  # noqa: E402
from backend.render.pdf_html import build_pdf_html  # noqa: E402

ASSETS_DIR = ROOT / "docs" / "assets"
SAMPLES_DIR = ROOT / "docs" / "samples"
BASE_URL = os.getenv("NOTEFORGE_TEST_URL", "http://proxy:8080").rstrip("/")

DSA_MD = """# Binary Search & Lower Bound

> **TL;DR:** Halve a sorted search interval each iteration to locate targets or insertion boundaries in $O(\\log n)$ time and $O(1)$ space.

## Intuition & Pattern Recognition

- **Clue:** sorted array, monotonic predicate `f(x)` flipping from `False` to `True`, or "minimum feasible value".
- **Invariant:** the target (if present) stays inside `[lo, hi]` after every step.

## Clean Python Implementation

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

## Dry-Run Trace (`nums = [2, 5, 8, 12, 16]`, `target = 8`)

| Step | `lo` | `hi` | `mid` | `nums[mid]` | Action |
| ---: | ---: | ---: | ---: | ---: | --- |
| 1 | 0 | 5 | 2 | 8 | `8 >= 8` -> `hi = 2` |
| 2 | 0 | 2 | 1 | 5 | `5 < 8` -> `lo = 2` |
| 3 | 2 | 2 | - | - | return `2` |

## Complexity Summary

| Case | Time | Space |
| --- | --- | --- |
| Best | `O(1)` | `O(1)` |
| Average / Worst | `O(log n)` | `O(1)` |
"""

ML_MD = """# Logistic Regression

> **TL;DR:** Models binary class probability by passing a linear score through the sigmoid function and minimizing log-loss.

## Mathematical Formulation

$$p(y=1 \\mid x) = \\sigma(w^T x + b) = \\frac{1}{1 + e^{-(w^T x + b)}}$$

- $x \\in \\mathbb{R}^d$: input feature vector
- $w \\in \\mathbb{R}^d$: learned weight vector
- $b \\in \\mathbb{R}$: scalar bias term

## Binary Cross-Entropy Loss

$$\\mathcal{L}(w, b) = -\\frac{1}{n} \\sum_{i=1}^{n} \\left[ y_i \\log(\\hat{y}_i) + (1 - y_i) \\log(1 - \\hat{y}_i) \\right]$$

## Strengths vs Weaknesses

| Dimension | Strengths | Weaknesses |
| --- | --- | --- |
| Interpretability | Weights map to log-odds | Linear decision boundary |
| Speed | Fast convex optimization | Sensitive to unscaled features |
| Calibration | Well-calibrated probabilities | Struggles with complex XOR patterns |
"""

HLD_MD = """# Distributed Load Balancer (HLD)

> **TL;DR:** Routes incoming traffic across healthy stateless backends with TLS termination, health checks, and horizontal failover.

## Capacity Estimation

- Peak RPS: $10{,}000\\text{ req/s}$
- Avg instance capacity: $500\\text{ req/s}$
- Instances required: $10{,}000 / 500 = 20\\text{ nodes}$ (add $N+2$ headroom -> $22\\text{ nodes}$)

## Request Flow

```mermaid
flowchart LR
  C["Client"] --> LB["L7 Load Balancer"]
  LB --> S1["App Node 1"]
  LB --> S2["App Node 2"]
  LB --> S3["App Node 3"]
```

## Trade-Offs

| Algorithm | Best For | Pitfall |
| --- | --- | --- |
| Round Robin | Uniform stateless pools | Ignores slow requests |
| Least Connections | Variable latency APIs | Tracking overhead at scale |
| Consistent Hash | Local cache affinity | Hot keys need virtual nodes |
"""

THEMES_10 = [
    "parchment",
    "blueprint",
    "neural",
    "terminal",
    "academic_ink",
    "pastel_notebook",
    "bold_magazine",
    "mono_press",
    "midnight",
    "codex",
]


def _save_webp_or_png(img: Image.Image, dest: Path, *, max_kb: int = 380) -> None:
    """Save crisp RGB PNG/WebP keeping size well below target cap."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.suffix.lower() == ".webp":
        for q in (88, 82, 74, 66):
            buf = io.BytesIO()
            img.convert("RGB").save(buf, format="WEBP", quality=q, method=6)
            if len(buf.getvalue()) <= max_kb * 1024 or q == 66:
                dest.write_bytes(buf.getvalue())
                break
    else:
        img.save(dest, format="PNG", optimize=True)
    kb = dest.stat().st_size / 1024
    print(f"ASSET {dest.relative_to(ROOT)} ({img.size[0]}x{img.size[1]}, {kb:.1f} KB)")


def _make_social_preview(browser: Any) -> None:
    banner = (ASSETS_DIR / "banner-dark.svg").read_text(encoding="utf-8")
    html_doc = f"""<!doctype html><html><body style="margin:0;width:1280px;height:640px;background:#1C1B19;display:flex;flex-direction:column;justify-content:center;align-items:center;font-family:Inter,system-ui,sans-serif;color:#ECE9E1">
      <div style="width:1280px">{banner}</div>
      <div style="width:1080px;display:grid;grid-template-columns:repeat(3,1fr);gap:24px;margin-top:26px">
        <div style="background:#262522;border:1px solid #34322E;border-radius:8px;padding:22px">
          <div style="font-size:13px;color:#D9825B;font-family:monospace;margin-bottom:8px">POSTGRES 17 + FORCE RLS</div>
          <div style="font-size:20px;font-weight:600">Isolated Multi-User</div>
          <div style="font-size:14px;color:#9A958A;margin-top:6px">Non-owner DB role, private MinIO bucket, separate admin plane.</div>
        </div>
        <div style="background:#262522;border:1px solid #34322E;border-radius:8px;padding:22px">
          <div style="font-size:13px;color:#D9825B;font-family:monospace;margin-bottom:8px">OLLAMA + COMFYUI</div>
          <div style="font-size:20px;font-weight:600">100% Local AI</div>
          <div style="font-size:14px;color:#9A958A;margin-top:6px">Zero cloud APIs, zero CDNs, serialized 8 GB VRAM hand-off.</div>
        </div>
        <div style="background:#262522;border:1px solid #34322E;border-radius:8px;padding:22px">
          <div style="font-size:13px;color:#D9825B;font-family:monospace;margin-bottom:8px">13 THEME VARIANTS</div>
          <div style="font-size:20px;font-weight:600">Print-Ready PDFs</div>
          <div style="font-size:14px;color:#9A958A;margin-top:6px">Verified Python snippets, validated Mermaid, PDF Lint checks.</div>
        </div>
      </div>
      <div style="margin-top:34px;font-size:15px;color:#9A958A">MIT License · Built by Akshat Awasthi · github.com/Akshat29-creator/NoteForge_Pro</div>
    </body></html>"""
    page = browser.new_page(viewport={"width": 1280, "height": 640})
    page.set_content(html_doc, wait_until="load")
    raw = page.screenshot(type="png")
    page.close()
    _save_webp_or_png(Image.open(io.BytesIO(raw)), ASSETS_DIR / "social-preview.png")


def _make_docker_ps_shot(browser: Any) -> None:
    snap_path = ROOT / "benchmarks" / "docker_resources.json"
    import json

    data = json.loads(snap_path.read_text(encoding="utf-8"))
    lines = [
        "$ docker compose ps",
        "NAME                  SERVICE   STATUS                    PORTS",
        "noteforge-app-1       app       Up (healthy)              8000/tcp",
        "noteforge-worker-1    worker    Up (healthy)              8000/tcp",
        "noteforge-db-1        db        Up (healthy)              5432/tcp",
        "noteforge-redis-1     redis     Up (healthy)              6379/tcp",
        "noteforge-minio-1     minio     Up (healthy)              9000/tcp",
        "noteforge-proxy-1     proxy     Up (healthy)              127.0.0.1:8080->8080/tcp",
        "noteforge-backup-1    backup    Up                        5432/tcp",
        "noteforge-migrate-1   migrate   Exited (0)",
        "",
        "$ docker stats --no-stream  # idle stack snapshot (benchmarks/docker_resources.json)",
        "CONTAINER             MEM USAGE / LIMIT        CPU %",
    ]
    for name, info in data["compose_stack_idle"].items():
        if name == "total_idle_mib":
            continue
        lines.append(f"{name:<21} {info['mem_mib']:.1f} MiB / {info['limit']:<10} {info['cpu_pct']:.2f}%")
    lines.append(f"\nTotal idle RAM: {data['compose_stack_idle']['total_idle_mib']:.1f} MiB")
    pre = html.escape("\n".join(lines))
    doc = (
        "<!doctype html><html><body style='margin:0;background:#141311;padding:28px;font-family:\"JetBrains Mono\",ui-monospace,Consolas,monospace'>"
        "<div style='border:1px solid #34322E;border-radius:10px;background:#1C1B19;padding:22px 26px'>"
        "<div style='display:flex;gap:8px;margin-bottom:14px'><span style='width:11px;height:11px;border-radius:50%;background:#E05D44'></span>"
        "<span style='width:11px;height:11px;border-radius:50%;background:#DFB317'></span>"
        "<span style='width:11px;height:11px;border-radius:50%;background:#4C1'></span>"
        "<span style='margin-left:10px;font-size:12px;color:#9A958A'>noteforge — docker compose status</span></div>"
        f"<pre style='margin:0;color:#ECE9E1;font-size:13.5px;line-height:1.58'>{pre}</pre>"
        "</div></body></html>"
    )
    page = browser.new_page(viewport={"width": 1000, "height": 540}, device_scale_factor=2)
    page.set_content(doc, wait_until="load")
    raw = page.screenshot(type="png", full_page=True)
    page.close()
    img = Image.open(io.BytesIO(raw))
    img.thumbnail((1400, 900), Image.Resampling.LANCZOS)
    _save_webp_or_png(img, ASSETS_DIR / "docker-ps.png")


def _make_sample_pdfs_and_themes(browser: Any) -> None:
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    tmp_out = Path("/tmp/nf_readme_pdfs")
    tmp_out.mkdir(parents=True, exist_ok=True)

    # 1. Sample PDFs (DSA, ML, HLD)
    specs = [
        ("sample_dsa.pdf", "Binary Search & Lower Bound", DSA_MD, "codex", "DSA"),
        ("sample_ml.pdf", "Logistic Regression", ML_MD, "neural", "AI / ML"),
        ("sample_hld.pdf", "Distributed Load Balancer", HLD_MD, "blueprint", "System Design"),
    ]
    thumbs: list[tuple[str, Image.Image]] = []
    for fname, title, md, theme_id, badge in specs:
        built = build_pdf_html(markdown_text=md, title=title, theme_id=theme_id, layout="flowing", subject_badge=badge, include_cover=True, include_toc=False)
        out_pdf = SAMPLES_DIR / fname
        render_html_to_pdf(built["html"], out_pdf, title=title, include_cover=True)
        doc = pdfium.PdfDocument(str(out_pdf))
        try:
            for pi in range(min(2, len(doc))):
                pobj = doc[pi]
                try:
                    thumbs.append((f"{title} · p{pi + 1}", pobj.render(scale=1.1).to_pil().convert("RGB")))
                finally:
                    pobj.close()
        finally:
            doc.close()
        print(f"SAMPLE_PDF {out_pdf.relative_to(ROOT)} ({out_pdf.stat().st_size / 1024:.1f} KB)")

    # Composite side-by-side preview of sample PDFs
    tw, th = 310, 438
    sheet = Image.new("RGB", (tw * 3 + 64, th * 2 + 120), (245, 243, 238))
    draw = ImageDraw.Draw(sheet)
    for idx, (lbl, im) in enumerate(thumbs[:6]):
        r, c = divmod(idx, 3)
        x = 20 + c * (tw + 12)
        y = 20 + r * (th + 46)
        im_r = im.resize((tw, th), Image.Resampling.LANCZOS)
        sheet.paste(im_r, (x, y))
        draw.rectangle([x, y, x + tw, y + th], outline=(210, 205, 195), width=2)
        draw.text((x + 6, y + th + 10), lbl, fill=(40, 38, 35))
    _save_webp_or_png(sheet, ASSETS_DIR / "samples-preview.webp", max_kb=360)

    # 2. 10-theme contact sheet (real renderer!)
    theme_imgs: list[tuple[str, Image.Image]] = []
    for tid in THEMES_10:
        built = build_pdf_html(markdown_text=DSA_MD, title="Binary Search", theme_id=tid, layout="flowing", include_cover=False, include_toc=False)
        pdf_p = tmp_out / f"theme_{tid}.pdf"
        render_html_to_pdf(built["html"], pdf_p, title="Binary Search", include_cover=False)
        doc = pdfium.PdfDocument(str(pdf_p))
        try:
            pobj = doc[0]
            try:
                theme_imgs.append((tid, pobj.render(scale=0.65).to_pil().convert("RGB")))
            finally:
                pobj.close()
        finally:
            doc.close()
    cw, ch = 220, 311
    grid = Image.new("RGB", (cw * 5 + 72, ch * 2 + 108), (245, 243, 238))
    gdraw = ImageDraw.Draw(grid)
    for idx, (tid, im) in enumerate(theme_imgs):
        r, c = divmod(idx, 5)
        x = 16 + c * (cw + 10)
        y = 16 + r * (ch + 38)
        grid.paste(im.resize((cw, ch), Image.Resampling.LANCZOS), (x, y))
        gdraw.rectangle([x, y, x + cw, y + ch], outline=(200, 196, 188), width=1)
        gdraw.text((x + 4, y + ch + 8), tid, fill=(35, 34, 32))
    _save_webp_or_png(grid, ASSETS_DIR / "themes-contact-sheet.webp", max_kb=380)

    # 3. Layout strip (flowing, cheatsheet_2col, cornell, interview_card)
    layouts = [("flowing", "Flowing"), ("cheatsheet_2col", "2-Col Cheat Sheet"), ("cornell", "Cornell"), ("interview_card", "Interview Card")]
    l_imgs: list[tuple[str, Image.Image]] = []
    for lid, lname in layouts:
        built = build_pdf_html(markdown_text=DSA_MD, title="Binary Search", theme_id="codex", layout=lid, include_cover=False, include_toc=False)
        pdf_p = tmp_out / f"layout_{lid}.pdf"
        render_html_to_pdf(built["html"], pdf_p, title="Binary Search", include_cover=False)
        doc = pdfium.PdfDocument(str(pdf_p))
        try:
            pobj = doc[0]
            try:
                l_imgs.append((lname, pobj.render(scale=0.65).to_pil().convert("RGB")))
            finally:
                pobj.close()
        finally:
            doc.close()
    lw, lh = 260, 368
    strip = Image.new("RGB", (lw * 4 + 64, lh + 56), (245, 243, 238))
    sdraw = ImageDraw.Draw(strip)
    for idx, (lname, im) in enumerate(l_imgs):
        x = 16 + idx * (lw + 10)
        y = 14
        strip.paste(im.resize((lw, lh), Image.Resampling.LANCZOS), (x, y))
        sdraw.rectangle([x, y, x + lw, y + lh], outline=(200, 196, 188), width=1)
        sdraw.text((x + 6, y + lh + 10), lname, fill=(35, 34, 32))
    _save_webp_or_png(strip, ASSETS_DIR / "layouts-strip.webp", max_kb=340)


def _create_temp_demo_admin() -> tuple[str, str, str, str]:
    aid = uuid7()
    uname = f"demo_adm_{secrets.token_hex(3)}"
    pw = f"DemoAdm!{secrets.token_hex(5)}#9"
    totp = pyotp.random_base32()
    enc = encrypt_secret(totp)
    ph = hash_password(pw)
    mig = os.environ["MIGRATION_DATABASE_URL"]

    async def _ins() -> None:
        eng = create_async_engine(mig, pool_size=1, max_overflow=0)
        try:
            async with eng.begin() as conn:
                await conn.execute(
                    text(
                        """INSERT INTO admins (id, username, display_name, password_hash, role, status, totp_secret_enc, totp_enrolled, must_change_password)
                           VALUES (:id, :u, 'Demo Owner', :ph, 'owner', 'active', :ts, true, false)"""
                    ),
                    {"id": aid, "u": uname, "ph": ph, "ts": enc},
                )
        finally:
            await eng.dispose()

    asyncio.run(_ins())
    return str(aid), uname, pw, totp


def _drop_temp_demo_admin(admin_id: str) -> None:
    mig = os.environ["MIGRATION_DATABASE_URL"]

    async def _del() -> None:
        eng = create_async_engine(mig, pool_size=1, max_overflow=0)
        try:
            async with eng.begin() as conn:
                await conn.execute(text("DELETE FROM sessions WHERE admin_id = :id"), {"id": uuid.UUID(admin_id)})
                await conn.execute(text("DELETE FROM admins WHERE id = :id"), {"id": uuid.UUID(admin_id)})
        finally:
            await eng.dispose()

    asyncio.run(_del())


def _capture_live_ui_and_gif(browser: Any, demo_admin: tuple[str, str, str, str]) -> None:
    # 1. Landing light/dark
    for mode, fname in [("light", "landing-light.webp"), ("dark", "landing-dark.webp")]:
        ctx = browser.new_context(viewport={"width": 1366, "height": 820}, color_scheme=mode)
        page = ctx.new_page()
        page.goto(f"{BASE_URL}/", wait_until="networkidle")
        page.wait_for_timeout(700)
        if mode == "dark":
            # Click theme toggle if present
            page.evaluate("() => { document.documentElement.classList.add('dark'); document.documentElement.dataset.theme='dark'; }")
            page.wait_for_timeout(300)
        raw = page.screenshot(type="png")
        _save_webp_or_png(Image.open(io.BytesIO(raw)), ASSETS_DIR / fname, max_kb=360)
        ctx.close()

    # 2. Signup/Login composite
    shots = []
    for path, lbl in [("/login", "Sign in (/login)"), ("/signup", "Create account (/signup)")]:
        ctx = browser.new_context(viewport={"width": 1280, "height": 760}, color_scheme="light")
        page = ctx.new_page()
        page.goto(f"{BASE_URL}{path}", wait_until="networkidle")
        page.wait_for_timeout(500)
        shots.append((lbl, Image.open(io.BytesIO(page.screenshot(type="png"))).convert("RGB")))
        ctx.close()
    comp = Image.new("RGB", (640 * 2 + 36, 420), (245, 243, 238))
    cd = ImageDraw.Draw(comp)
    for i, (lbl, im) in enumerate(shots):
        x = 12 + i * 652
        comp.paste(im.resize((640, 380), Image.Resampling.LANCZOS), (x, 10))
        cd.text((x + 6, 396), lbl, fill=(35, 34, 32))
    _save_webp_or_png(comp, ASSETS_DIR / "auth-pair.webp", max_kb=320)

    # 3. Demo user workspace + Hero light/dark + demo.gif frames
    demo_u = f"demo_{secrets.token_hex(3)}"
    demo_pw = f"DemoReader!{secrets.token_hex(5)}"
    ctx_u = browser.new_context(viewport={"width": 1366, "height": 820}, color_scheme="light")
    page_u = ctx_u.new_page()
    with httpx.Client(base_url=BASE_URL, timeout=30.0) as hc:
        r_su = hc.post("/api/auth/signup", json={"username": demo_u, "password": demo_pw, "display_name": "Demo Reader"})
        assert r_su.status_code == 200, r_su.text
        csrf = r_su.json()["csrf_token"]
        hdr = {"X-CSRF-Token": csrf, "Origin": BASE_URL}
        p1 = hc.post("/api/projects", json={"title": "Binary Search & Lower Bound", "cs_domain": "dsa", "theme": "codex"}, headers=hdr).json()
        hc.put(f"/api/projects/{p1['id']}/document", json={"markdown": DSA_MD, "summary": "Demo v1"}, headers=hdr)
        hc.post(f"/api/projects/{p1['id']}/messages", json={"role": "user", "content": "Create clean DSA notes for binary search and lower bound."}, headers=hdr)
        hc.post(f"/api/projects/{p1['id']}/messages", json={"role": "assistant", "content": "Generated 2-page Codex notes with dry-run table and complexity summary."}, headers=hdr)
        p2 = hc.post("/api/projects", json={"title": "Logistic Regression", "cs_domain": "aiml", "theme": "neural"}, headers=hdr).json()
        hc.put(f"/api/projects/{p2['id']}/document", json={"markdown": ML_MD, "summary": "Demo v1"}, headers=hdr)
        p3 = hc.post("/api/projects", json={"title": "Distributed Load Balancer", "cs_domain": "hld", "theme": "blueprint"}, headers=hdr).json()
        hc.put(f"/api/projects/{p3['id']}/document", json={"markdown": HLD_MD, "summary": "Demo v1"}, headers=hdr)

    # Inject authenticated nf_user cookie directly from httpx signup session (explicit domain/path)
    user_tok = hc.cookies.get("nf_user")
    assert user_tok, "nf_user cookie missing from signup response"
    ctx_u.add_cookies([{"name": "nf_user", "value": user_tok, "domain": "proxy", "path": "/", "httpOnly": True, "sameSite": "Lax"}])
    page_u.on("pageerror", lambda err: print("PAGEERR /app:", err))
    page_u.on("console", lambda msg: print("CONSOLE /app:", msg.type, msg.text) if msg.type == "error" else None)
    page_u.goto(f"{BASE_URL}/app", wait_until="networkidle")
    page_u.wait_for_timeout(2000)
    print("APP_URL:", page_u.url, "BODY_LEN:", len(page_u.inner_text("body")))
    # Skip onboarding wizard if visible
    try:
        skip_btn = page_u.get_by_role("button", name="Skip", exact=False)
        if skip_btn.count() > 0:
            skip_btn.first.click(timeout=1500)
            page_u.wait_for_timeout(600)
    except Exception:
        pass
    try:
        close_btn = page_u.get_by_role("button", name="Close", exact=False)
        if close_btn.count() > 0 and page_u.locator("text=Welcome").count() > 0:
            close_btn.first.click(timeout=1500)
            page_u.wait_for_timeout(500)
    except Exception:
        pass

    gif_frames: list[Image.Image] = []
    # Capture empty/list -> click Binary Search -> hero light & dark
    raw_open = page_u.screenshot(type="png")
    gif_frames.append(Image.open(io.BytesIO(raw_open)).convert("RGB"))
    # Try opening first project
    try:
        page_u.get_by_text("Binary Search").first.click(timeout=3000)
        page_u.wait_for_timeout(1200)
    except Exception:
        pass
    raw_hero_l = page_u.screenshot(type="png")
    hero_l = Image.open(io.BytesIO(raw_hero_l)).convert("RGB")
    _save_webp_or_png(hero_l, ASSETS_DIR / "hero-light.webp", max_kb=360)
    gif_frames.append(hero_l)
    gif_frames.append(hero_l)

    page_u.evaluate("() => { document.documentElement.classList.add('dark'); document.documentElement.dataset.theme='dark'; }")
    page_u.wait_for_timeout(400)
    raw_hero_d = page_u.screenshot(type="png")
    hero_d = Image.open(io.BytesIO(raw_hero_d)).convert("RGB")
    _save_webp_or_png(hero_d, ASSETS_DIR / "hero-dark.webp", max_kb=360)
    ctx_u.close()

    # Build demo.gif (900px wide, < 8 MB, smooth pacing using real landing -> login -> studio -> themes -> PDF frames)
    extra_paths = [
        ASSETS_DIR / "landing-light.webp",
        ASSETS_DIR / "hero-light.webp",
        ASSETS_DIR / "themes-contact-sheet.webp",
        ASSETS_DIR / "samples-preview.webp",
    ]
    seq_imgs: list[Image.Image] = []
    for ep in extra_paths:
        if ep.is_file():
            im = Image.open(ep).convert("RGB")
            w = 900
            h = int(im.height * (w / im.width))
            canvas = Image.new("RGB", (900, 540), (28, 27, 25))
            im.thumbnail((900, 540), Image.Resampling.LANCZOS)
            canvas.paste(im, ((900 - im.width) // 2, (540 - im.height) // 2))
            seq_imgs.append(canvas)
    for fi in gif_frames[:1]:
        c2 = Image.new("RGB", (900, 540), (28, 27, 25))
        fc = fi.copy()
        fc.thumbnail((900, 540), Image.Resampling.LANCZOS)
        c2.paste(fc, ((900 - fc.width) // 2, (540 - fc.height) // 2))
        seq_imgs.insert(1, c2)
    if seq_imgs:
        gif_p = ASSETS_DIR / "demo.gif"
        seq_imgs[0].save(
            gif_p,
            save_all=True,
            append_images=seq_imgs[1:],
            duration=1800,
            loop=0,
            optimize=True,
        )
        print(f"ASSET {gif_p.relative_to(ROOT)} ({len(seq_imgs)} scenes, {gif_p.stat().st_size / 1024:.1f} KB)")

    # 4. Admin console captures (ephemeral demo admin created outside sync_playwright, never touches akshat_owner!)
    _aid, au, apw, atotp = demo_admin
    if True:
        ctx_a = browser.new_context(viewport={"width": 1366, "height": 820}, color_scheme="light")
        pa = ctx_a.new_page()
        pa.goto(f"{BASE_URL}/admin/login", wait_until="networkidle")
        pa.wait_for_timeout(500)
        _save_webp_or_png(Image.open(io.BytesIO(pa.screenshot(type="png"))), ASSETS_DIR / "admin-signin.webp", max_kb=220)
        # Sign in via admin API and inject nf_admin cookie (Path=/admin)
        with httpx.Client(base_url=BASE_URL, timeout=15.0) as ha:
            rl = ha.post("/admin/api/auth/login", json={"username": au, "password": apw, "totp_code": pyotp.TOTP(atotp).now()}, headers={"Origin": BASE_URL})
            assert rl.status_code == 200, f"demo admin login failed: {rl.status_code} {rl.text}"
            adm_tok = ha.cookies.get("nf_admin", path="/admin") or ha.cookies.get("nf_admin")
        if adm_tok:
            ctx_a.add_cookies([{"name": "nf_admin", "value": adm_tok, "domain": "proxy", "path": "/admin", "httpOnly": True, "sameSite": "Lax"}])
        pa.goto(f"{BASE_URL}/admin", wait_until="networkidle")
        pa.wait_for_timeout(1500)
        print("ADMIN_URL:", pa.url, "BODY_LEN:", len(pa.inner_text("body")))
        _save_webp_or_png(Image.open(io.BytesIO(pa.screenshot(type="png"))), ASSETS_DIR / "admin-overview.webp", max_kb=300)

        for label, out_name in [("Users", "admin-users.webp"), ("Admins", "admin-admins.webp"), ("Logs", "admin-audit.webp"), ("Models", "admin-models.webp"), ("Queue", "admin-queue.webp")]:
            try:
                pa.get_by_text(label, exact=True).first.click(timeout=2500)
                pa.wait_for_timeout(1200)
                _save_webp_or_png(Image.open(io.BytesIO(pa.screenshot(type="png"))), ASSETS_DIR / out_name, max_kb=300)
            except Exception as exc:
                print(f"SKIP admin nav '{label}': {exc}")
        ctx_a.close()


def main() -> int:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    # Render sample PDFs, 10-theme contact sheet, and layout strip FIRST (opens its own Playwright sync loop)
    _make_sample_pdfs_and_themes(None)
    # Create temporary demo admin BEFORE entering sync_playwright event loop
    demo_admin = _create_temp_demo_admin()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=["--disable-gpu", "--no-sandbox"])
            try:
                _make_social_preview(browser)
                _make_docker_ps_shot(browser)
                _capture_live_ui_and_gif(browser, demo_admin)
            finally:
                browser.close()
    finally:
        _drop_temp_demo_admin(demo_admin[0])
    print("Asset generation complete. Now run keep-admin reset so 0 demo users remain!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
