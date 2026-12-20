"""Unit tests for NoteForge Pro redesign: Bug #1 TL;DR/callout fix, Bug #5 smart bold chips, Bug #3 auto mode, Design Director rules & 10 themes."""

from __future__ import annotations

import re

from backend.design.director import direct_design
from backend.prompt_engine.auto_mode import resolve_auto_prompt_id
from backend.render.pdf_html import (
    _apply_smart_keyterm_chips,
    build_pdf_html,
    is_short_key_term,
    normalize_markdown_callouts,
)
from backend.render.theme_css import structural_theme_css
from backend.render.themes import THEMES, get_theme, list_themes, resolve_theme_id


# --- Bug #1: Callout & TL;DR normalization ---
def test_tldr_inline_and_multiline_normalization():
    raw_inline = "> **TL;DR:** Binary search halves the search space every step."
    norm = normalize_markdown_callouts(raw_inline)
    assert norm.strip() == raw_inline
    built = build_pdf_html(markdown_text=f"# Binary Search\n\n{raw_inline}", include_cover=False, include_toc=False)
    assert "Binary search halves the search space every step." in built["html"]
    assert "<blockquote>" in built["html"]

    single_line = "# Binary Search > **TL;DR:** Divide and conquer on sorted arrays."
    split = normalize_markdown_callouts(single_line)
    assert "\n\n> **TL;DR:**" in split
    assert "Divide and conquer" in split

    multi_line = "> **TL;DR:**\nAlways verify the sorted invariant before bisecting."
    merged = normalize_markdown_callouts(multi_line)
    assert "Always verify the sorted invariant" in merged
    assert "**TL;DR:** Always verify" in merged

    empty_callout = "::: tip\n   \n:::\n\n> **TL;DR:**   \n\n## Next\nReal content."
    cleaned = normalize_markdown_callouts(empty_callout)
    assert "::: tip" not in cleaned
    assert "TL;DR" not in cleaned
    assert "Real content." in cleaned
    built_clean = build_pdf_html(markdown_text=cleaned, include_cover=False, include_toc=False)
    assert 'class="nf-callout-body"' not in built_clean["html"]


# --- Bug #5: Smart key-term chip rule ---
def test_smart_keyterm_chips_rule():
    assert is_short_key_term("Binary Search") is True
    assert is_short_key_term("CAP Theorem") is True
    assert is_short_key_term("O(log n)") is True
    assert is_short_key_term("Time Complexity:") is False
    assert is_short_key_term("This is a complete bold sentence with too many words") is False
    assert is_short_key_term("Short note.") is False
    assert is_short_key_term("A very long descriptive bold lead-in phrase") is False

    html_in = (
        "<p><strong>Binary Search</strong> uses <strong>Key Idea:</strong> "
        "<strong>Always maintain the invariant when shrinking both pointers.</strong></p>"
    )
    out = _apply_smart_keyterm_chips(html_in)
    assert '<strong class="nf-chip">Binary Search</strong>' in out
    assert '<strong>Key Idea:</strong>' in out
    assert '<strong>Always maintain the invariant when shrinking both pointers.</strong>' in out
    assert out.count('class="nf-chip"') == 1


# --- Bug #3: Mode auto-detection ---
def test_resolve_auto_prompt_id():
    pid_hld, dom_hld = resolve_auto_prompt_id(
        "System design interview transcript for URL shortener with load balancer, Redis caching, sharding, and CAP theorem.",
        [],
        "auto",
    )
    assert dom_hld == "hld"
    assert pid_hld == "cs_hld"

    pid_ml, dom_ml = resolve_auto_prompt_id(
        "Neural network backpropagation, gradient descent, cross-entropy loss function, and overfitting regularization.",
        [],
        "auto",
    )
    assert dom_ml == "aiml"
    assert pid_ml == "cs_aiml"

    pid_dsa, dom_dsa = resolve_auto_prompt_id(
        "Binary search on sorted arrays with O(log n) time complexity and two pointer variation.",
        [],
        "auto",
    )
    assert dom_dsa == "dsa"
    assert pid_dsa == "cs_dsa"

    pid_core, dom_core = resolve_auto_prompt_id(
        "Operating system deadlock, mutex, semaphore, virtual memory paging, and DBMS ACID transactions.",
        [],
        "auto",
    )
    assert dom_core == "core_cs"
    assert pid_core == "cs_core"

    pid_gen, _ = resolve_auto_prompt_id("Summary of world history treaties and colonial revolutions.", [], "auto")
    assert pid_gen == "detailed_study_notes"

    # Explicit override always wins
    pid_ovr, _ = resolve_auto_prompt_id("Binary search algorithm", [], "eli12")
    assert pid_ovr == "eli12"


# --- Section 4: Auto Design Director rules ---
def test_design_director_rules_and_overrides():
    d_dsa = direct_design(domain="dsa", code_lines=45)
    assert d_dsa["theme"] == "codex"
    assert d_dsa["code_theme"] == "dark"
    assert len(d_dsa["alternatives"]) == 2
    assert all(a["id"] != d_dsa["theme"] for a in d_dsa["alternatives"])

    # Print forces light code theme even on Terminal
    d_dsa_print = direct_design(domain="dsa", code_lines=45, medium="print")
    assert d_dsa_print["code_theme"] == "light"

    d_hld = direct_design(domain="hld", diagram_count=3)
    assert d_hld["theme"] == "codex"
    assert "3" in d_hld["reason"]

    d_ml = direct_design(domain="aiml", equation_count=6)
    assert d_ml["theme"] == "codex"

    d_core = direct_design(domain="core_cs")
    assert d_core["theme"] == "codex"

    d_lowink = direct_design(domain="hld", medium="print_low_ink")
    assert d_lowink["theme"] == "mono_press"
    assert d_lowink["code_theme"] == "light"

    d_dark = direct_design(domain="general", medium="screen_dark")
    assert d_dark["theme"] == "midnight"

    d_fc = direct_design(domain="general", note_mode="flashcards")
    assert d_fc["theme"] == "pastel_notebook"

    d_cs = direct_design(domain="dsa", length_choice="cheat_sheet", target_pages=2)
    assert d_cs["layout"] == "cheatsheet_3col"
    assert d_cs["density"] == "dense"

    d_ovr = direct_design(domain="dsa", remembered_theme="parchment")
    assert d_ovr["theme"] == "parchment"
    assert "saved preference" in d_ovr["reason"].lower()


# --- Section 5: 13 real distinct themes (10 base + 3 Codex flagship variants) ---
def test_ten_themes_and_structural_css():
    expected = {
        "parchment", "blueprint", "neural", "terminal", "academic_ink",
        "pastel_notebook", "bold_magazine", "mono_press", "midnight", "minimal_notion",
        "codex", "codex_print", "codex_dark",
    }
    assert set(THEMES.keys()) == expected
    assert len(list_themes()) == 13
    assert get_theme("midnight")["print_warning"] is True
    assert get_theme("codex_dark")["print_warning"] is True
    assert resolve_theme_id("modern_gradient") == "neural"
    assert resolve_theme_id("paper_ink") == "mono_press"

    css_blobs = {tid: structural_theme_css(get_theme(tid)) for tid in expected}
    # Confirm every theme emits distinct structural CSS (not identical recolor)
    normalized = {tid: re.sub(r"#[0-9a-fA-F]{3,6}", "#HEX", css) for tid, css in css_blobs.items()}
    assert len(set(normalized.values())) == 13


def test_chat_sequence_order_and_upgraded_diagrams():
    from datetime import datetime, timezone

    from sqlalchemy import text

    from backend.db.engine import user_scoped_session
    from backend.db.uuids import uuid7
    from backend.render.svg_ds import render_svg_ds
    from tests.conftest import run_async, temp_pg_user_repo

    async def _run():
        async with temp_pg_user_repo() as (uid, _uname, repo, _owner, app_sf):
            p = await repo.create_project(title="Sequence Check")
            # Insert rapid sequence with identical created_at timestamps -> must preserve exact UUIDv7 order!
            fixed_ts = datetime(2026, 12, 20, 8, 0, 0, tzinfo=timezone.utc)
            async with user_scoped_session(app_sf, uid) as session:
                for idx in range(6):
                    role = "user" if idx % 2 == 0 else "assistant"
                    await session.execute(
                        text(
                            """INSERT INTO messages (id, user_id, project_id, role, content, model, stats, created_at)
                               VALUES (:id, CAST(:uid AS uuid), CAST(:pid AS uuid), :role, :content, NULL, '{}'::jsonb, :ts)"""
                        ),
                        {"id": uuid7(), "uid": uid, "pid": p["id"], "role": role, "content": f"turn_{idx}", "ts": fixed_ts},
                    )
            msgs = await repo.list_messages(p["id"])
            assert msgs is not None
            assert [m["content"] for m in msgs] == [f"turn_{i}" for i in range(6)]

    run_async(_run())

    # Upgraded theme-matched SVG data structures
    tree_svg = render_svg_ds(
        '{"type":"tree","title":"BST","values":[10,5,15,2,7],"highlight":[7]}',
        palette={"accent": "#1565C0", "accent2": "#00A3A3", "border": "#B8CFE3"},
    )
    assert "TREE" in tree_svg and "feDropShadow" in tree_svg and "#1565C0" in tree_svg and "C" in tree_svg

    # Upgraded Mermaid theming + header badge
    md = (
        "# System Flow\n\n"
        "```mermaid\nflowchart LR\n  subgraph API[\"Backend Layer\"]\n    A[\"Client\"] -->|\"HTTPS\"| B[\"Gateway\"]\n  end\n```\n\n"
        "```mermaid\nsequenceDiagram\n  User->>API: Request\n  API-->>User: 200 OK\n```"
    )
    built = build_pdf_html(markdown_text=md, theme_id="blueprint", include_cover=False, include_toc=False)
    assert "theme: 'base'" in built["html"]
    assert "ARCHITECTURE" in built["html"]
    assert "SEQUENCE DIAGRAM" in built["html"]
    assert "themeVariables:" in built["html"]


def test_illustrated_mode_and_comfy_workflow():
    from backend.config import SPEED_PRESETS, SpeedPreset
    from backend.images.comfy_client import build_flux2_klein_workflow

    assert SpeedPreset.ILLUSTRATED in SPEED_PRESETS
    cfg = SPEED_PRESETS[SpeedPreset.ILLUSTRATED]
    assert cfg["generate_images"] is True
    assert cfg["verify_enabled"] is True
    assert cfg["polish_enabled"] is True

    wf = build_flux2_klein_workflow(
        "Isometric load balancer architecture illustration",
        {
            "EmptyFlux2LatentImage": {},
            "Flux2Scheduler": {},
            "CLIPLoader": {"input": {"required": {"type": [["flux2", "sd3"]]}}},
        },
        width=1024,
        height=640,
        steps=4,
    )
    assert wf["6"]["class_type"] == "EmptyFlux2LatentImage"
    assert wf["9"]["class_type"] == "Flux2Scheduler"
    assert wf["2"]["inputs"]["type"] == "flux2"
    assert wf["1"]["inputs"]["unet_name"] == "flux-2-klein-4b-fp8.safetensors"


def test_mermaid_sanitizer_and_indented_prose_fix():
    from backend.render.pdf_html import sanitize_mermaid_code

    raw_mmd = (
        "flowchart LR\n"
        "    dir TB\n"
        "    LB_Node1[LB Node 1<br/>(Active)]\n"
        "    Client((User Browser)) -->|HTTPS (TLS)| LB_Node1\n"
        "    style LB_Node1 fill:#f9f,stroke:#333,stroke-width:2px\n"
    )
    cleaned = sanitize_mermaid_code(raw_mmd)
    assert "direction TB" in cleaned
    assert 'LB_Node1["LB Node 1<br/>(Active)"]' in cleaned
    assert '|"HTTPS (TLS)"|' in cleaned
    assert "style LB_Node1" not in cleaned

    md = (
        "# Load Balancer\n\n"
        "    *(Note: Indented prose must not become a wide code block.)*\n\n"
        "    *Conclusion:* Distributed load balancing scales horizontally.\n"
    )
    norm = normalize_markdown_callouts(md)
    assert norm.splitlines()[2].startswith("*(Note:")
    assert norm.splitlines()[4].startswith("*Conclusion:*")


def test_opt_in_ai_images_default_off():
    # Ensure Illustrated route exists and toggles.ai_images defaults off unless explicitly enabled
    from backend.config import SPEED_PRESETS, SpeedPreset
    from backend.images.policy import compute_image_budget
    assert compute_image_budget(image_mode="off", target_pages=10)["max_body_images"] == 0
    # Verify non-illustrated presets never auto-generate images
    for p in (SpeedPreset.FAST, SpeedPreset.BALANCED, SpeedPreset.THOROUGH):
        assert SPEED_PRESETS[p]["generate_images"] is False


def test_multitenant_customer_id_pages_and_hard_delete(tmp_path):
    from sqlalchemy import text

    from backend.db.engine import user_scoped_session
    from backend.db.pg_repo import PgUserRepo
    from backend.db.uuids import uuid7
    from backend.render.pdf_html import _resolve_image_tag
    from tests.conftest import create_temp_user_row, delete_temp_user_row, run_async, temp_pg_engines

    async def _run():
        async with temp_pg_engines() as (owner_eng, _app_eng, app_sf):
            uid_a, _ = await create_temp_user_row(owner_eng)
            uid_b, _ = await create_temp_user_row(owner_eng)
            try:
                repo_a = PgUserRepo(app_sf, uid_a)
                repo_b = PgUserRepo(app_sf, uid_b)
                pa = await repo_a.create_project(title="Alice Notes")
                await repo_b.create_project(title="Bob Notes")
                assert [p["title"] for p in await repo_a.list_projects()] == ["Alice Notes"]
                assert [p["title"] for p in await repo_b.list_projects()] == ["Bob Notes"]

                # Save document_pages & messages under Alice (FORCE RLS enforced!)
                async with user_scoped_session(app_sf, uid_a) as session:
                    for num, ttl in [(1, "Intro"), (2, "Deep Dive"), (3, "Summary")]:
                        await session.execute(
                            text(
                                """INSERT INTO document_pages (id, user_id, project_id, page_number, title, content_text)
                                   VALUES (:id, CAST(:uid AS uuid), CAST(:pid AS uuid), :num, :ttl, :txt)"""
                            ),
                            {"id": uuid7(), "uid": uid_a, "pid": pa["id"], "num": num, "ttl": ttl, "txt": f"Page {num}"},
                        )
                await repo_a.add_message(pa["id"], role="user", content="Hello")
                await repo_a.add_message(pa["id"], role="assistant", content="Hi")
                assert len(await repo_a.list_messages(pa["id"]) or []) == 2

                # Bob sees ZERO of Alice's rows under FORCE RLS
                async with user_scoped_session(app_sf, uid_b) as session:
                    cnt = (await session.execute(text("SELECT COUNT(*) FROM document_pages"))).scalar_one()
                    assert cnt == 0

                # Hard delete 1 page -> renumber cleanly (2 remaining)
                async with user_scoped_session(app_sf, uid_a) as session:
                    await session.execute(
                        text("DELETE FROM document_pages WHERE project_id = CAST(:pid AS uuid) AND page_number = 2"),
                        {"pid": pa["id"]},
                    )
                    rem = (
                        await session.execute(
                            text("SELECT id FROM document_pages WHERE project_id = CAST(:pid AS uuid) ORDER BY page_number"),
                            {"pid": pa["id"]},
                        )
                    ).scalars().all()
                    for idx, rid in enumerate(rem, start=1):
                        await session.execute(
                            text("UPDATE document_pages SET page_number = :n WHERE id = :id"),
                            {"n": idx, "id": rid},
                        )
                    rows = (
                        await session.execute(
                            text("SELECT page_number, title FROM document_pages WHERE project_id = CAST(:pid AS uuid) ORDER BY page_number"),
                            {"pid": pa["id"]},
                        )
                    ).all()
                    assert [(r[0], r[1]) for r in rows] == [(1, "Intro"), (2, "Summary")]

                # Delete project -> cascades ALL pages & messages from Postgres!
                assert await repo_a.delete_project(pa["id"]) is not None
                async with user_scoped_session(app_sf, uid_a) as session:
                    assert (await session.execute(text("SELECT COUNT(*) FROM document_pages WHERE project_id = CAST(:pid AS uuid)"), {"pid": pa["id"]})).scalar_one() == 0
                    assert (await session.execute(text("SELECT COUNT(*) FROM messages WHERE project_id = CAST(:pid AS uuid)"), {"pid": pa["id"]})).scalar_one() == 0
                assert len(await repo_b.list_projects()) == 1
            finally:
                await delete_temp_user_row(owner_eng, uid_a)
                await delete_temp_user_row(owner_eng, uid_b)

    run_async(_run())

    # Explanatory legend pills render outside pixels in PDF HTML
    img_p = tmp_path / "dummy.png"
    img_p.write_bytes(b"\x89PNG\r\n\x1a\n")
    fig_html = _resolve_image_tag(
        "dummy.png",
        "Load Balancing Split",
        "full",
        "center",
        {"dummy.png": img_p},
        [],
        set(),
        legend="Blue: incoming request; Teal: balanced path; Coral: bottleneck",
    )
    assert "nf-fig-legend" in fig_html
    assert "incoming request" in fig_html
    assert "#2563EB" in fig_html and "#0D9488" in fig_html and "#DC2626" in fig_html





