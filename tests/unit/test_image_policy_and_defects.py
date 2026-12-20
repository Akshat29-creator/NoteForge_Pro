"""Comprehensive unit & regression tests for Parts 1-8:
- Image Policy budgets, modes, eligibility, forbidden sections, user upload priority, min distance 2p
- Prompt Builder style lock, positive no-text constraint, DPI/multiple sizing, cache key, real caption
- Quality Checks (blank, sharpness, dHash dup, palette fit, edges clear), candidate selection, ledger
- GPU hand-off batch order (unload LLM -> ComfyUI candidates -> free -> conditional reload; Fast skips reload)
- Anchor placement (after heading + first para, never after last section, never forbidden sections)
- Defects A-J: Concept Explainer vs HLD mode, tiny-input CLARIFY, honest provenance,
  Pandoc currency vs math + page-3 line, numeric consistency, meta-phrase ban, Assumed values callout,
  SQL dialect lint (Postgres inline ENUM + undefined tables), kb/cs_facts.yaml contradiction catch (Read-Through!),
  TOC page numbers, cover rule spacing, TL;DR subtitle + Quick Revision, adjust drop order
- New PDF Lint rules: image_far_from_section, image_only_page, blank_space >35%, oversize_image, missing_caption_or_alt
"""

from __future__ import annotations

import asyncio
import io
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from backend.advisor.estimator import estimate_lengths
from backend.advisor.metrics import compute_content_metrics
from backend.prompt_engine.auto_mode import resolve_auto_prompt_id
from backend.images.pipeline_orchestrator import (
    DROP_ORDER,
    drop_one_optional_layer,
    ensure_tldr_and_quick_revision,
    run_batch_image_generation,
)
from backend.images.placement import place_images_in_sections
from backend.images.policy import compute_image_budget, is_section_eligible, plan_image_slots
from backend.images.prompt_builder import (
    build_real_caption,
    build_structured_image_prompt,
    build_style_lock,
    cache_key_for_candidate,
    compute_generation_size,
)
from backend.images.quality_checks import run_deterministic_checks, select_best_candidate
from backend.kb.cs_facts import check_kb_contradictions, load_cs_facts, retrieve_cs_facts
from backend.pdf.exporter import render_html_to_pdf
from backend.pdf.lint import extract_toc_page_numbers, lint_pdf
from backend.render.pdf_html import build_pdf_html
from backend.render.theme_css import cover_svg_motif
from backend.render.themes import get_theme
from backend.verify.checks import check_formula_symbols, check_provenance
from backend.verify.math_and_consistency import (
    check_numeric_consistency,
    clean_meta_phrases_and_group_assumptions,
    compute_capacity_numbers,
    detect_currency_spans,
    extract_and_validate_math,
    find_meta_phrases,
    is_currency_span,
    lint_sql_blocks,
)


def _make_good_png(seed_offset: int = 0) -> bytes:
    """Create a sharp, palette-aligned, clean-border synthetic 960x640 studio image."""
    img = Image.new("RGB", (960, 640), (251, 249, 244))  # Codex warm off-white bg
    draw = ImageDraw.Draw(img)
    # Centered geometric diorama with crisp edges & generous margins (zero border clutter)
    draw.rectangle([240 + seed_offset * 15, 190, 440 + seed_offset * 15, 420], fill=(43, 58, 103), outline=(27, 36, 51), width=4)
    draw.ellipse([480 - seed_offset * 10, 210, 700 - seed_offset * 10, 410], fill=(184, 85, 43), outline=(27, 36, 51), width=4)
    # Add fine interior detail lines for Laplacian sharpness
    for i in range(0, 140, 12):
        draw.line([260 + seed_offset * 15, 220 + i, 420 + seed_offset * 15, 220 + i], fill=(251, 249, 244), width=2)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_blank_png() -> bytes:
    img = Image.new("RGB", (960, 640), (251, 249, 244))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


# --- Part 1: Image Policy ---
def test_image_policy_budget_and_layouts() -> None:
    assert compute_image_budget(image_mode="off", target_pages=10)["max_body_images"] == 0
    assert compute_image_budget(image_mode="cover_only", target_pages=10)["max_body_images"] == 0
    assert compute_image_budget(image_mode="balanced", target_pages=4, layout="flowing")["max_body_images"] == 1
    assert compute_image_budget(image_mode="balanced", target_pages=3, layout="flowing")["max_body_images"] == 1
    assert compute_image_budget(image_mode="balanced", target_pages=12, layout="flowing")["max_body_images"] == 4
    assert compute_image_budget(image_mode="balanced", target_pages=6, layout="cheatsheet_2col")["max_body_images"] == 0
    assert compute_image_budget(image_mode="balanced", target_pages=6, layout="interview_card")["max_body_images"] == 0


def test_image_eligibility_and_plan_slots_priority_and_distance() -> None:
    ok_req, r_req = is_section_eligible(title="Requirements", elements=[])
    assert not ok_req and "forbidden_section" in r_req
    ok_code, r_code = is_section_eligible(title="Core Ideas", elements=["code"])
    assert not ok_code and "technical_element" in r_code
    ok_user, r_user = is_section_eligible(title="Latency Analogy", elements=[], has_user_image=True)
    assert not ok_user and r_user == "user_uploaded_image_priority"

    secs = [
        {"id": "s1", "title": "Requirements", "goal": "FR/NFR", "elements": [], "est_words": 200},
        {"id": "s2", "title": "Latency vs Throughput Analogy", "goal": "Latency vs throughput intuition", "elements": [], "est_words": 250},
        {"id": "s3", "title": "Queueing Overview", "goal": "Queue mental model", "elements": [], "est_words": 200},  # < 2 pages away!
        {"id": "s4", "title": "Quick Revision", "goal": "Recap", "elements": [], "est_words": 150},
    ]
    res = plan_image_slots(sections=secs, image_mode="balanced", target_pages=4, layout="flowing")
    assert len(res["slots"]) == 1
    assert res["slots"][0]["section_id"] == "s2"
    assert res["slots"][0]["purpose"] == "analogy"
    assert any(sk["section_id"] == "s1" for sk in res["skipped"])
    assert any(sk["section_id"] == "s4" and sk["reason"] == "last_section_forbidden" for sk in res["skipped"])


# --- Part 2: Prompt Builder ---
def test_prompt_builder_style_lock_positive_no_text_sizing_and_cache() -> None:
    codex = get_theme("codex")
    lock = build_style_lock(codex)
    assert "no text" in lock.lower() and "no logos" in lock.lower() and "#" not in lock
    built = asyncio.run(
        build_structured_image_prompt(
            concept="One fast sports car beside a wide highway of slow trucks with labeled chart",
            theme=codex,
            purpose="analogy",
        )
    )
    assert built["negative_prompt_honored"] is False
    assert "diagram" not in built["prompt"].lower().split("no interface elements")[0]
    assert "labeled" not in built["prompt"].lower()
    w, h = compute_generation_size("3:2", printed_width_in=4.3, min_dpi=150, supersample=2.0, multiple=64)
    assert w % 64 == 0 and h % 64 == 0 and w >= int(4.3 * 150)

    k1 = cache_key_for_candidate(prompt="p", seed=42, style_lock=lock, checkpoint="m", workflow_hash="wf1")
    k2 = cache_key_for_candidate(prompt="p", seed=42, style_lock=lock, checkpoint="m", workflow_hash="wf1")
    k3 = cache_key_for_candidate(prompt="p", seed=43, style_lock=lock, checkpoint="m", workflow_hash="wf1")
    assert k1 == k2 and k1 != k3

    cap = build_real_caption(concept="Fast sports car beside slow trucks", purpose="analogy", section_title="Latency vs Throughput", llm_caption="Latency vs Throughput")
    assert cap.endswith("AI-generated illustration") and not cap.lower().startswith("latency vs throughput.")


# --- Part 3 & Part 6: Quality Checks, Selection, Ledger, Caching & GPU Hand-off ---
def test_quality_checks_and_gpu_handoff_order(tmp_path: Path) -> None:
    codex = get_theme("codex")
    good_png = _make_good_png(0)
    blank_png = _make_blank_png()
    qc_good = run_deterministic_checks(good_png, theme=codex)
    qc_blank = run_deterministic_checks(blank_png, theme=codex)
    assert qc_good["passed"] is True
    assert qc_blank["passed"] is False and qc_blank["checks"]["not_blank"]["pass"] is False

    # Near-duplicate detection
    qc_dup = run_deterministic_checks(good_png, theme=codex, existing_dhashes=[qc_good["dhash"]])
    assert qc_dup["checks"]["not_duplicate"]["pass"] is False

    # Verify strict GPU hand-off order + caching + Fast skips reload (callback ledger!)
    events: list[str] = []
    recorded_ledger: list[dict] = []
    calls = {"gen": 0}

    async def fake_unload(model: str):
        events.append("unload_llm")
        return [model]

    async def fake_free(url: str):
        events.append("free_comfy")
        return True

    async def fake_warmup(model: str):
        events.append("reload_llm")

    async def fake_gen(base_url, prompt, **kwargs):
        calls["gen"] += 1
        events.append(f"gen_seed_{kwargs.get('seed')}")
        return _make_good_png(calls["gen"] % 4)

    class FakeOllama:
        async def unload_model(self, model=None):
            return await fake_unload(model or "")

    slots = [{
        "id": "slot_2_analogy", "section_id": "s2", "section_title": "Mental Model & Analogy",
        "purpose": "analogy", "concept": "Fast sports car on narrow lane beside wide truck highway",
        "aspect_ratio": "3:2", "size_pct": 60, "align": "center", "size_class": "md",
    }]
    res = asyncio.run(
        run_batch_image_generation(
            user_id="u1", project_id="p1", slots=slots, theme=codex,
            uploads_dir=tmp_path / "uploads", cache_dir=tmp_path / "cache",
            comfy_base_url="http://127.0.0.1:8188", ollama_client=FakeOllama(),
            model="qwen3.5:9b", speed_preset="fast", candidates_per_slot=3,
            reload_llm_after=True,  # Fast MUST still skip reload!
            gen_bytes_fn=fake_gen, unload_llm_fn=fake_unload, free_comfy_fn=fake_free, warmup_llm_fn=fake_warmup,
            ledger_record_fn=recorded_ledger.append,
        )
    )
    assert events[0] == "unload_llm"
    assert events[-1] == "free_comfy"
    assert "reload_llm" not in events  # Fast skips reload!
    assert len(res["accepted"]) == 1
    assert calls["gen"] == 3
    assert len(recorded_ledger) == 3
    assert len({e["slot_id"] for e in recorded_ledger}) == 1

    # Re-running with same cache_dir hits cache (0 new ComfyUI calls!)
    asyncio.run(
        run_batch_image_generation(
            user_id="u1", project_id="p2", slots=slots, theme=codex,
            uploads_dir=tmp_path / "uploads2", cache_dir=tmp_path / "cache",
            comfy_base_url="http://127.0.0.1:8188", ollama_client=FakeOllama(),
            model="qwen3.5:9b", speed_preset="balanced", candidates_per_slot=3,
            reload_llm_after=True,
            gen_bytes_fn=fake_gen, unload_llm_fn=fake_unload, free_comfy_fn=fake_free, warmup_llm_fn=fake_warmup,
        )
    )
    assert calls["gen"] == 3  # 100% cache hit!
    assert "reload_llm" in events  # Balanced reloads LLM when later stage needs it!


# --- Part 4: Placement ---
def test_anchor_placement_after_first_paragraph_and_never_last() -> None:
    md = (
        "# Title\n\n"
        "## Mental Model & Analogy\n"
        "First explanation paragraph describing the highway.\n\n"
        "Second paragraph with extra nuance.\n\n"
        "## Interview Questions\n"
        "Some question.\n"
    )
    placed, rep = place_images_in_sections(
        md,
        [
            {"id": "slot_ok", "section_title": "Mental Model & Analogy", "filename": "car.png", "caption": "Sports car vs trucks. AI-generated illustration"},
            {"id": "slot_bad", "section_title": "Interview Questions", "filename": "bad.png", "caption": "Never place here"},
        ],
    )
    assert rep[0]["placed"] is True
    assert rep[1]["placed"] is False
    lines = placed.splitlines()
    p1_idx = next(i for i, l in enumerate(lines) if "First explanation paragraph" in l)
    img_idx = next(i for i, l in enumerate(lines) if "car.png" in l)
    p2_idx = next(i for i, l in enumerate(lines) if "Second paragraph" in l)
    assert p1_idx < img_idx < p2_idx
    assert "bad.png" not in placed


# --- Part 7: Defects A-J ---
def test_mode_selection_and_tiny_clarify() -> None:
    pid, _ = resolve_auto_prompt_id("Latency vs Throughput", [], "auto")
    assert pid == "cs_concept_explainer"
    pid_hld, _ = resolve_auto_prompt_id("Design a distributed URL shortener", [], "auto")
    assert pid_hld == "cs_hld"

    metrics = compute_content_metrics("Latency vs Throughput", sources=[])
    metrics["source_count"] = 0
    adv = estimate_lengths(metrics)
    assert adv["clarify_required"] is True
    assert len(adv["clarify"]["options"]) == 3
    assert "Concept" in adv["clarify"]["options"][0]["label"]


def test_honest_provenance_never_100_pct_without_sources() -> None:
    prov = check_provenance("Latency is response time.", [])
    assert prov["document_state"] == "general_knowledge"
    assert prov["sourced_pct"] == 0 and prov["general_knowledge_pct"] == 100
    assert prov["summary"] == "sourced 0%, general knowledge 100%"
    assert "100% sourced" not in prov["summary"]


def test_pandoc_currency_and_page3_formula_validation() -> None:
    # Currency literals are NOT math
    assert is_currency_span("50") is True
    assert is_currency_span("500,000/month") is True
    assert detect_currency_spans("Cost is $50 per node or $500,000/month total.") == ["$50", "$500,000/month"]

    # Exact failing line from page 3 of Latency vs Throughput!
    page3 = (
        "- Baseline Throughput per Instance ($T_{inst}$): $100 \\text{ req/sec}$\n"
        "- Target Throughput ($T_{target}$): $1,000,000 \\text{ req/sec}$\n"
        "- Scaling Factor ($S$): $T_{target} / T_{inst} = 1,000,000 / 100 = 10,000$\n"
        "- Number of Instances Required ($N$): $\\lceil S \\times 1 \\rceil = 10,000 \\text{ instances}$\n"
        "- Total Hardware Cost Estimate: $N \\times \\$50/\\text{instance/month} = \\$500,000/\\text{month}$\n"
    )
    res = extract_and_validate_math(page3)
    assert res["total"] >= 7  # previously reported '0 math'!
    assert r"\text{\$}" in res["markdown"]
    assert res["fallbacks"] == 0

    # Rendered HTML protects that exact line as .nf-math-inline instead of breaking raw LaTeX
    built = build_pdf_html(markdown_text=f"# Cost\n\n{page3}", include_cover=False, include_toc=False)
    assert "nf-math-inline" in built["html"]
    assert r"\text{\$}50" in built["html"]


def test_numeric_consistency_meta_ban_and_sql_lint() -> None:
    cap = compute_capacity_numbers(target_rps=10_000, instance_rps=500, avg_latency_ms=50, cost_per_instance_month=50)
    assert cap["instances_needed"] == 20 and cap["concurrency_total"] == 500.0 and cap["monthly_cost_usd"] == 1000.0

    bad_nums = (
        "- Throughput Goal: Support up to 10,000 RPS per service instance.\n"
        "- Baseline Throughput per Instance ($T_{inst}$): $100 \\text{ req/sec}$\n"
    )
    conflicts = check_numeric_consistency(bad_nums)
    assert len(conflicts) == 1 and 100.0 in conflicts[0]["values"] and 10000.0 in conflicts[0]["values"]

    meta_md = (
        "## Assumptions\n"
        "- No specific traffic numbers were provided in the prompt.\n"
        "*Assumption: Each instance handles 500 req/s.*\n"
    )
    assert len(find_meta_phrases(meta_md)) >= 1
    cleaned, acts = clean_meta_phrases_and_group_assumptions(meta_md)
    assert len(find_meta_phrases(cleaned)) == 0
    assert "Assumed values" in cleaned and len(acts) >= 2

    sql_md = (
        "Database: PostgreSQL\n\n"
        "### Entity Relationships\n- Orders link with Products via OrderItems.\n\n"
        "```sql\nCREATE TABLE users (id BIGINT PRIMARY KEY);\n"
        "CREATE TABLE orders (id BIGINT PRIMARY KEY, user_id BIGINT REFERENCES users(id), status ENUM('PENDING','SHIPPED'));\n```\n"
    )
    sql_issues = lint_sql_blocks(sql_md)
    kinds = {i["kind"] for i in sql_issues}
    assert "sql_dialect_enum" in kinds
    assert "sql_undefined_table" in kinds


def test_kb_facts_and_read_through_contradiction() -> None:
    facts = load_cs_facts()
    assert 10 <= len(facts) <= 20
    matched = asyncio.run(retrieve_cs_facts("read-through caching latency", use_embeddings=False))
    assert any(f["id"] == "read_through" for f in matched)
    wrong_txt = "Pattern: Read-through caching. The application checks the database first; if a miss occurs, it fetches from DB and populates the cache."
    flags = check_kb_contradictions(wrong_txt)
    assert any(fl["fact_id"] == "read_through" for fl in flags)


def test_cover_rule_spacing_tldr_quick_revision_and_drop_order() -> None:
    svg = cover_svg_motif("codex_gen", "#2B3A67", "#B8552B", seed_title="Latency vs Throughput")
    assert 'y1="210"' in svg  # rule moved cleanly above title area!
    md = ensure_tldr_and_quick_revision("# Latency vs Throughput\n\n## Core Definitions\nLatency is time per request. Throughput is requests per second.", "Latency vs Throughput")
    assert "> **TL;DR:**" in md and "## Quick Revision" in md

    built = build_pdf_html(markdown_text=md, theme_id="codex", include_cover=True, include_toc=True, provenance_state="general_knowledge")
    assert "Generated from a short prompt, no source material supplied" in built["html"]
    assert "Latency is time per request." in built["html"]  # cover subtitle taken from TL;DR!

    assert DROP_ORDER == ["images", "ai_added", "practice", "interview", "extra_subsections", "tighten_spacing"]
    sample_md = "## Intro\n![[img:a.png|cap|slot=unlocked]]\n![[img:b.png|cap|slot=locked1]]\n::: ai-added\nExtra\n:::\n## Practice\nQ1\n## Interview\nI1\n"
    m1, d1 = drop_one_optional_layer(sample_md, "images", locked_slot_ids={"locked1"})
    assert d1 and "a.png" not in m1 and "b.png" in m1
    m2, d2 = drop_one_optional_layer(m1, "ai_added")
    assert d2 and "ai-added" not in m2
    m3, d3 = drop_one_optional_layer(m2, "practice")
    assert d3 and "## Practice" not in m3


def test_new_pdf_lint_rules_and_toc_page_numbers(tmp_path: Path) -> None:
    good_img = tmp_path / "good.png"
    good_img.write_bytes(_make_good_png(0))
    # HTML missing alt and image-only page + oversize image check
    bad_html = (
        '<html><body><figure class="nf-fig"><img src="' + good_img.as_uri() + '" alt="" /><figcaption></figcaption></figure>'
        '<div style="page-break-before:always"></div>'
        '<img src="' + good_img.as_uri() + '" style="width:100%;height:500px" alt="big" />'
        '<div style="page-break-before:always"></div><p>Tiny tail page</p>'
        '</body></html>'
    )
    out = tmp_path / "bad_lint.pdf"
    render_html_to_pdf(bad_html, out, title="Bad", include_cover=False)
    res = lint_pdf(out, bad_html, is_dark_page=False, has_cover=False, target_min=1, target_max=1, enforce_target_warning=True)
    codes = {w["code"] for w in res["warnings"]}
    assert "missing_caption_or_alt" in codes
    assert "image_only_page" in codes
    assert "oversize_image" in codes
    assert "page_target_miss" in codes

    # Real TOC page numbers extracted accurately
    toc_html = (
        "<html><body><h1>Cover</h1><div style='page-break-before:always'></div>"
        "<h2>Core Definitions</h2><p>Alpha</p><div style='page-break-before:always'></div>"
        "<h2>Quick Revision</h2><p>Beta</p></body></html>"
    )
    toc_pdf = tmp_path / "toc.pdf"
    render_html_to_pdf(toc_html, toc_pdf, title="TOC", include_cover=True)
    pgs = extract_toc_page_numbers(toc_pdf, ["Core Definitions", "Quick Revision"])
    assert pgs["Core Definitions"] == 2 and pgs["Quick Revision"] == 3
