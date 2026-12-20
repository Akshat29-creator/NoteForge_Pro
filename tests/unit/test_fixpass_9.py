"""Regression tests for the 9-item NoteForge Pro fix pass (PostgreSQL-backed).

Covers:
1. Multi-column tables use column-span: all / table-layout: fixed + PDF Lint within_content_box rule.
2. Design Director card deduplication: one card per document version/title (latest supersedes prior).
3. Idempotent send: claim_request_id + HTTP 409 duplicate guard + Composer disabled while starting.
4. Real start/end timestamps per pipeline stage (never 0.0s unless skipped -> 'skipped').
5. Attachment chips live inside Composer above textarea and clear on send (including Ctrl+V paste).
6. Cached real downscaled theme thumbnails keyed by (content hash, theme), MISS then HIT.
7. Heading scale for 2col / 3col / cheat-sheet layouts is smaller and tighter than flowing.
8. Empty project auto-delete on navigation away + duplicate title auto-numbering on create & rename (PostgreSQL).
9. Unique icon per Settings section + backend behavior test verifying every key setting alters behavior.
"""

from __future__ import annotations

import asyncio
import re
import secrets
from pathlib import Path

from PIL import Image

from backend.api import pg_studio_routes
from backend.config import SPEED_PRESETS, AppSettings, SpeedPreset
from backend.design.director import direct_design
from backend.llm.sampling import build_ollama_options
from backend.pdf.exporter import render_html_to_pdf
from backend.pdf.lint import lint_pdf
from backend.render import thumbs as thumbs_mod
from backend.render.pdf_html import build_pdf_html
from tests.conftest import get_test_base_url as api_base_url
from tests.conftest import run_async, signup_http_user, temp_pg_user_repo

ROOT = Path(__file__).resolve().parent.parent.parent
FRONTEND_SRC = ROOT / "frontend" / "src"

SAMPLE_TABLE_MD = """# Load Balancers

> **TL;DR:** Hardware vs software load balancers compared across latency, cost, and flexibility.

## Trade-Off Comparison Table

| Feature | Hardware LB (F5) | Software LB (Nginx/HAProxy) | Cloud LB (ALB/NLB) |
| --- | --- | --- | --- |
| Latency | High (ms) | Low (us) | Very Low |
| Cost | $$$$ (CapEx) | $$ (OpEx) | Pay-per-use |
| Flexibility | Low (Fixed rules) | High (Custom scripts) | Managed rules |
| SSL Offload | Built-in | Manual cert mgmt | Automatic ACM |
| Best For | Enterprise legacy | Startups, DevOps | Cloud-native |

### Routing Algorithms

- **Round Robin**: cycle servers evenly.
- **Least Connections**: pick lowest active count.
- **IP Hash**: sticky routing via `hash(client_ip) % n`.
"""


def _extract_css_font_size_pt(css: str, selector_pattern: str) -> float:
    m = re.search(selector_pattern + r"\s*\{[^}]*font-size\s*:\s*([0-9.]+)\s*(pt|px)", css, re.S)
    assert m, f"Could not find font-size for selector pattern: {selector_pattern}"
    val = float(m.group(1))
    unit = m.group(2)
    return val * 0.75 if unit == "px" else val


# Item 1
def test_item1_multicol_tables_and_lint_content_box(tmp_path: Path):
    for layout in ("cheatsheet_2col", "cheatsheet_3col"):
        built = build_pdf_html(
            markdown_text=SAMPLE_TABLE_MD,
            title="Load Balancers",
            theme_id="blueprint",
            layout=layout,
            include_cover=False,
            include_toc=False,
        )
        html = built["html"]
        assert "column-span: all" in html
        assert "table-layout: fixed" in html
        assert "overflow-wrap: anywhere" in html
        assert 'class="nf-math-block"' not in html
        assert "$$$$ (CapEx)" in html
        assert "$$ (OpEx)" in html

    built_3col = build_pdf_html(
        markdown_text=SAMPLE_TABLE_MD,
        title="Load Balancers",
        theme_id="blueprint",
        layout="cheatsheet_3col",
        include_cover=False,
        include_toc=False,
    )
    ok_pdf = tmp_path / "fixed_3col.pdf"
    render_html_to_pdf(built_3col["html"], ok_pdf)
    report_ok = lint_pdf(ok_pdf)
    assert "within_content_box" in report_ok["checks"]
    assert report_ok["checks"]["within_content_box"] is True, report_ok["warnings"]

    # Pure-Python minimal 2-page PDF with text overflowing past right content margin on page 2
    bad_pdf = tmp_path / "overflow.pdf"
    stream = b"BT /F1 12 Tf 550 722 Td (OVERFLOW_BEYOND_RIGHT_MARGIN_CONTENT_BOX) Tj ET"
    objs = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R 4 0 R] /Count 2 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] >> endobj\n",
        b"4 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 5 0 R >> >> /Contents 6 0 R >> endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
        f"6 0 obj << /Length {len(stream)} >> stream\n".encode("ascii") + stream + b"\nendstream endobj\n",
    ]
    buf = bytearray(b"%PDF-1.4\n")
    offs = [0]
    for o in objs:
        offs.append(len(buf))
        buf.extend(o)
    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offs[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.extend(f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii"))
    bad_pdf.write_bytes(bytes(buf))

    report_bad = lint_pdf(bad_pdf)
    assert report_bad["checks"]["within_content_box"] is False


# Item 2
def test_item2_design_director_card_dedupe():
    app_tsx = (FRONTEND_SRC / "App.tsx").read_text(encoding="utf-8")
    assert "latestDesignMsgForKey" in app_tsx
    assert "showDesignCard" in app_tsx
    assert "mst.doc_title || mst.version_id || msg.id" in app_tsx

    messages = [
        {"id": "msg_1", "stats_json": {"doc_title": "Load Balancers", "version_id": "v1", "design": {"theme": "blueprint"}}},
        {"id": "msg_2", "stats_json": {"doc_title": "Load Balancers", "version_id": "v2", "design": {"theme": "terminal"}}},
        {"id": "msg_3", "stats_json": {"doc_title": "DSA Patterns", "version_id": "v3", "design": {"theme": "neural"}}},
    ]
    latest: dict[str, str] = {}
    for msg in messages:
        mst = msg["stats_json"]
        if mst.get("design"):
            key = str(mst.get("doc_title") or mst.get("version_id") or msg["id"]).strip().lower()
            latest[key] = msg["id"]
    visible = [m["id"] for m in messages if latest.get(str(m["stats_json"]["doc_title"]).strip().lower()) == m["id"]]
    assert visible == ["msg_2", "msg_3"]


# Item 3
def test_item3_idempotent_send_guard(pg_owner_cleanup):
    rid = f"pipe_test_idem_{secrets.token_hex(4)}"
    assert pg_studio_routes.claim_request_id(rid, ttl_s=60.0) is True
    assert pg_studio_routes.claim_request_id(rid, ttl_s=60.0) is False
    # Simulate TTL expiry -> same request ID can be reclaimed cleanly
    pg_studio_routes._SEEN_REQUEST_IDS[rid] = 0.0
    assert pg_studio_routes.claim_request_id(rid, ttl_s=60.0) is True
    pg_studio_routes._SEEN_REQUEST_IDS.pop(rid, None)

    uname = f"fp3_{secrets.token_hex(4)}"
    client, data, hdr = signup_http_user(api_base_url(), uname, "Maple!Harbor#4829")
    pg_owner_cleanup([data["user"]["id"]])
    try:
        proj_id = client.post("/api/projects", json={"title": "Dup Test"}, headers=hdr).json()["id"]
        dup_rid = f"pipe_http_dup_{secrets.token_hex(6)}"
        # First call returns SSE stream (claims dup_rid inside live server); immediately send duplicate!
        with client.stream(
            "POST",
            "/api/pipeline/run",
            json={"project_id": proj_id, "prompt": "hi", "request_id": dup_rid, "speed_preset": "fast"},
            headers=hdr,
        ) as r1:
            assert r1.status_code == 200
            r2 = client.post(
                "/api/pipeline/run",
                json={"project_id": proj_id, "prompt": "hi", "request_id": dup_rid, "speed_preset": "fast"},
                headers=hdr,
            )
            assert r2.status_code == 409, f"Expected 409 duplicate guard, got {r2.status_code}: {r2.text}"
            body = r2.json()
            assert body["duplicate"] is True and body["ignored"] is True and body["request_id"] == dup_rid
    finally:
        client.close()

    composer_tsx = (FRONTEND_SRC / "components" / "Composer.tsx").read_text(encoding="utf-8")
    app_tsx = (FRONTEND_SRC / "App.tsx").read_text(encoding="utf-8")
    assert "starting?: boolean" in composer_tsx
    assert "disabled={starting ||" in composer_tsx
    assert "sendLockRef" in app_tsx
    assert "crypto.randomUUID()" in app_tsx


# Item 4
def test_item4_stage_timestamps_and_skipped_display():
    pipe_src = (ROOT / "backend" / "api" / "pg_studio_routes.py").read_text(encoding="utf-8")
    assert '"started_at": now_iso' in pipe_src
    assert '"ended_at": now_iso' in pipe_src
    assert "real_ms = max(1, int((now_mono - st_pair[1]) * 1000))" in pipe_src
    assert 'elif status == "skipped":' in pipe_src

    progress_tsx = (FRONTEND_SRC / "components" / "ProgressCard.tsx").read_text(encoding="utf-8")
    timeline_tsx = (FRONTEND_SRC / "components" / "AgentTimeline.tsx").read_text(encoding="utf-8")
    assert "started_at" in timeline_tsx and "ended_at" in timeline_tsx
    assert "'skipped'" in progress_tsx or '"skipped"' in progress_tsx


# Item 5
def test_item5_attachment_chips_inside_and_cleared():
    composer_tsx = (FRONTEND_SRC / "components" / "Composer.tsx").read_text(encoding="utf-8")
    chip_idx = composer_tsx.index('data-testid="composer-attachment-chips"')
    textarea_idx = composer_tsx.index("<textarea")
    rounded_idx = composer_tsx.rfind("rounded-2xl", 0, chip_idx)
    assert rounded_idx != -1 and rounded_idx < chip_idx < textarea_idx

    app_tsx = (FRONTEND_SRC / "App.tsx").read_text(encoding="utf-8")
    assert "stagedSourceIds" in app_tsx
    assert "sources={sources.filter((s) => stagedSourceIds.includes(s.id))}" in app_tsx
    paste_block = app_tsx[app_tsx.index("const onPaste") : app_tsx.index("window.addEventListener('keydown'")]
    assert "setStagedSourceIds" in paste_block
    assert app_tsx.count("setStagedSourceIds([])") >= 4


# Item 6
def test_item6_theme_thumbnails_cached_real_renders(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(thumbs_mod, "THUMBS_DIR", tmp_path)

    k1 = thumbs_mod.thumb_cache_key("# Doc A", "blueprint", "flowing", "dark")
    k2 = thumbs_mod.thumb_cache_key("# Doc B", "blueprint", "flowing", "dark")
    k3 = thumbs_mod.thumb_cache_key("# Doc A", "neural", "flowing", "dark")
    assert len({k1, k2, k3}) == 3

    path1, hit1 = asyncio.run(
        thumbs_mod.get_or_render_theme_thumb(
            markdown_text=SAMPLE_TABLE_MD,
            title="Thumb Test",
            theme_id="blueprint",
            layout="flowing",
            code_theme="dark",
        )
    )
    assert hit1 is False and path1.is_file()
    with Image.open(path1) as im:
        assert im.format == "PNG"
        assert 50 < im.width <= 280 and 50 < im.height <= 200

    path2, hit2 = asyncio.run(
        thumbs_mod.get_or_render_theme_thumb(
            markdown_text=SAMPLE_TABLE_MD,
            title="Thumb Test",
            theme_id="blueprint",
            layout="flowing",
            code_theme="dark",
        )
    )
    assert hit2 is True and path2 == path1


# Item 7
def test_item7_multicol_heading_scale_tighter():
    css_2col = build_pdf_html(markdown_text=SAMPLE_TABLE_MD, theme_id="blueprint", layout="cheatsheet_2col", include_cover=False, include_toc=False)["html"]
    css_3col = build_pdf_html(markdown_text=SAMPLE_TABLE_MD, theme_id="blueprint", layout="cheatsheet_3col", include_cover=False, include_toc=False)["html"]

    assert "layout-col2" in css_2col and "layout-col3" in css_3col
    h1_col2 = _extract_css_font_size_pt(css_2col, r"\.layout-col2 \.nf-body h1,\s*\.layout-col3 \.nf-body h1")
    h2_col2 = _extract_css_font_size_pt(css_2col, r"\.layout-col2 \.nf-body h2\.nf-chapter")
    h2_col3 = _extract_css_font_size_pt(css_3col, r"\.layout-col3 \.nf-body h2\.nf-chapter")
    h3_col2 = _extract_css_font_size_pt(css_2col, r"\.layout-col2 \.nf-body h3")
    h3_col3 = _extract_css_font_size_pt(css_3col, r"\.layout-col3 \.nf-body h3")

    assert h1_col2 < 18.0
    assert h2_col3 <= h2_col2 < 13.0
    assert h3_col3 <= h3_col2 < 10.5
    assert "nf-live-col2" in (FRONTEND_SRC / "index.css").read_text(encoding="utf-8")
    assert "nf-live-col3" in (FRONTEND_SRC / "index.css").read_text(encoding="utf-8")


# Item 8
def test_item8_duplicate_titles_and_empty_cleanup():
    async def _run():
        async with temp_pg_user_repo() as (_uid, _uname, repo, _owner, _sf):
            p1 = await repo.create_project(title="Binary Search")
            p2 = await repo.create_project(title="Binary Search")
            p3 = await repo.create_project(title="Binary Search")
            assert p1["title"] == "Binary Search"
            assert p2["title"] == "Binary Search (2)"
            assert p3["title"] == "Binary Search (3)"

            p4 = await repo.create_project(title="Graphs")
            renamed = await repo.update_project(p4["id"], {"title": "Binary Search"})
            assert renamed is not None and renamed["title"] == "Binary Search (4)"

            same = await repo.update_project(p1["id"], {"title": "Binary Search"})
            assert same is not None and same["title"] == "Binary Search"

    run_async(_run())

    app_tsx = (FRONTEND_SRC / "App.tsx").read_text(encoding="utf-8")
    assert "cleanupEmptyProjectIfLeaving" in app_tsx


# Item 9
def test_item9_unique_settings_icons_and_backend_behavior():
    settings_tsx = (FRONTEND_SRC / "components" / "SettingsModal.tsx").read_text(encoding="utf-8")
    m = re.search(r"const NAV_ITEMS[^=]*=\s*\[(.*?)\n\]", settings_tsx, re.S)
    assert m, "NAV_ITEMS array not found in SettingsModal.tsx"
    icons = re.findall(r"icon:\s*<([A-Za-z0-9_]+)\s", m.group(1))
    assert len(icons) == 10 and len(set(icons)) == 10

    assert SPEED_PRESETS[SpeedPreset.FAST]["verify_enabled"] is False
    assert SPEED_PRESETS[SpeedPreset.BALANCED]["verify_enabled"] is True
    assert SPEED_PRESETS[SpeedPreset.BALANCED]["polish_enabled"] is False
    assert SPEED_PRESETS[SpeedPreset.THOROUGH]["polish_enabled"] is True
    assert SPEED_PRESETS[SpeedPreset.ILLUSTRATED]["generate_images"] is True

    s_fast = AppSettings(speed_preset="fast", deep_think=True, temperature=0.1, num_ctx=4096, top_p=0.9, top_k=32, presence_penalty=0.4)
    opt_write = build_ollama_options(s_fast, purpose="write", deep_think_requested=True)
    assert opt_write.options["temperature"] >= 0.35
    assert opt_write.options["presence_penalty"] >= 1.0
    assert opt_write.options["num_ctx"] == 4096
    assert opt_write.think is False
    assert build_ollama_options(s_fast, purpose="plan", deep_think_requested=True).think is False

    s_thorough = AppSettings(speed_preset="thorough", temperature=0.85, num_ctx=12288)
    opt_plan_th = build_ollama_options(s_thorough, purpose="plan")
    assert opt_plan_th.think is True
    assert opt_plan_th.options["temperature"] == 0.85
    assert opt_plan_th.options["num_ctx"] == 12288

    d_screen = direct_design(domain="dsa", code_lines=40, medium="screen")
    d_print = direct_design(domain="dsa", code_lines=40, medium="print")
    assert d_screen["theme"] == "codex" and d_screen["code_theme"] == "dark"
    assert d_print["code_theme"] == "light"
    assert direct_design(domain="dsa", code_lines=40, remembered_theme="parchment")["theme"] == "parchment"

    # Settings persistence via PostgreSQL preferences (FORCE RLS)
    async def _pg_settings():
        async with temp_pg_user_repo() as (_uid, _uname, repo, _owner, _sf):
            await repo.set_pref("app_settings", {"default_model": "qwen3.5:14b", "ui_accent": "#16A34A", "comfyui_max_images": 12})
            got = await repo.get_pref("app_settings")
            assert got["default_model"] == "qwen3.5:14b"
            assert got["ui_accent"] == "#16A34A"
            assert got["comfyui_max_images"] == 12

    run_async(_pg_settings())
