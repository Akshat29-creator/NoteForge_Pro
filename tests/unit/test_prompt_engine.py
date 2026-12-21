"""Comprehensive unit tests for the Prompt Engine (Phases A–G): Registry, Composer/Budgeter, Staged Pipeline, Sampling/Repetition, Language/Terminology, Examples/Feedback, Eval Gating & Codex Theme WCAG AA."""

from __future__ import annotations

import asyncio
import json

from backend.prompt_engine.composer import SHORT_HARD_RULES_REMINDER, PromptComposer
from backend.prompt_engine.examples import list_gold_examples, select_nearest_example
from backend.prompt_engine.language import build_style_block, detect_language_and_script, resolve_output_language
from backend.prompt_engine.pipeline import run_staged_pipeline
from backend.prompt_engine.registry import PromptRegistry
from backend.prompt_engine.repetition import RepetitionDetector, detect_repetition
from backend.prompt_engine.sampling import pick_best_tldr, resolve_stage_options
from backend.prompt_engine.terminology import check_and_normalize_terminology
from backend.prompt_engine.validator import extract_and_strip_fact_tags, validate_section_markdown
from backend.render.contrast import contrast_ratio
from backend.render.pdf_html import build_pdf_html
from backend.render.theme_css import cover_svg_motif
from backend.render.themes import get_theme
from evals.metrics import check_publish_gate, evaluate_document_metrics


def test_registry_loads_part2_prompts_and_versions():
    reg = PromptRegistry()
    for pid in ("core_master_system", "core_language", "stage_extract_facts", "stage_plan_outline", "stage_write_section", "stage_critic", "stage_repair", "stage_assemble_tldr", "cs_dsa", "cs_aiml", "cs_hld"):
        tpl = reg.get(pid)
        assert tpl.version
        assert tpl.trace()["id"] == pid


def test_composer_order_echo_delimiters_and_budget_drop():
    comp = PromptComposer()
    facts = [
        {"id": "f1", "kind": "definition", "importance": 3, "text": "Essential invariant: lo <= hi."},
        {"id": "f2", "kind": "example", "importance": 1, "text": "Minor trivia " + ("word " * 3000)},
    ]
    built = comp.compose(
        stage_prompt_id="stage_write_section",
        stage_vars={
            "title": "Binary Search",
            "goal": "Explain interval halving.",
            "elements": "code, table",
            "est_words": 200,
            "previous_title": "(start)",
            "images_for_this_section": "(none)",
        },
        mode_id="cs_dsa",
        output_language="en",
        facts=facts,
        glossary=[{"preferred": "binary search", "aliases": ["bsearch"]}],
        few_shot_example="Sample gold example " * 50,
        num_ctx=4096,
    )
    assert "<source_facts>" in built.user and "</source_facts>" in built.user
    assert SHORT_HARD_RULES_REMINDER in built.user
    assert "FAITHFUL" in built.system
    assert any("example" in d or "fact:f2" in d for d in built.dropped)
    # High-importance f1 must survive budget pruning
    assert "[f1]" in built.user


def test_sampling_guardrail_and_repetition_detector():
    opts, think, _ = resolve_stage_options("write", speed_preset="fast")
    assert opts["temperature"] > 0.3 and think is False
    _, think_plan_t, _ = resolve_stage_options("plan", speed_preset="thorough")
    assert think_plan_t is True

    rep_text = "this exact phrase repeats over and over again here. " * 6
    assert detect_repetition(rep_text, ngram_size=6, max_ngram_repeats=3) is not None

    det = RepetitionDetector(max_identical_lines=3)
    for _ in range(2):
        assert det.feed("This is an identical long repeated line in the stream.\n") is None
    assert det.feed("This is an identical long repeated line in the stream.\n") is not None

    best = pick_best_tldr(
        [
            {"title": "Bad", "tldr": "Basically it is important to note that search works very well!"},
            {"title": "Binary Search Guide", "tldr": "Binary search halves a sorted array each iteration to locate a target in O(log n) time and O(1) extra space."},
        ],
        main_term="binary search",
        key_terms=["sorted", "O(log n)", "O(1)"],
        banned_phrases=["basically", "it is important to note", "very "],
    )
    assert best["title"] == "Binary Search Guide"


def test_language_detection_style_and_terminology():
    assert detect_language_and_script("Binary search halves a sorted array.")["code"] == "en"
    assert detect_language_and_script("बाइनरी सर्च एक सॉर्टेड ऐरे में एलिमेंट खोजता है।")["code"] == "hi"
    assert detect_language_and_script("Binary search kaise kaam karta hai jab array sorted hota hai toh mid nikalte hain")["code"] == "hinglish"
    assert resolve_output_language("hinglish", "English input") == "hinglish"
    assert "concise" in build_style_block(tone="concise").lower()

    md = "Use bsearch on sorted data.\n```python\ndef bsearch(a, x):\n    return -1\n```"
    norm, flags = check_and_normalize_terminology(md, [{"preferred": "binary search", "aliases": ["bsearch"]}])
    assert "Use binary search" in norm
    assert "def bsearch(" in norm  # Code identifier untouched!
    assert len(flags) == 1


def test_validator_and_provenance_stripper():
    raw = (
        "## Intuition\n"
        "Halve the sorted array every step. {f1,f2}\n\n"
        "```mermaid\nflowchart LR\n  A --> B\n```\n\n"
        "::: remember\nTest empty arrays. {f1}\n:::\n"
    )
    res = validate_section_markdown(raw, valid_fact_ids={"f1", "f2"})
    assert res["valid"] is True and res["mermaid_valid"] == 1
    assert res["cited_fact_ids"] == ["f1", "f2"]

    stripped, prov = extract_and_strip_fact_tags(raw)
    assert "{f1" not in stripped
    assert len(prov) == 2

    bad = "## Broken\nClaim with fake id {f99}\n::: warning\nunclosed\n| A | B |\n|---|---|\n| only1 |"
    res_bad = validate_section_markdown(bad, valid_fact_ids={"f1"})
    kinds = {e["kind"] for e in res_bad["errors"]}
    assert {"invalid_fact_id", "unclosed_callout", "table_columns"} <= kinds


def test_staged_7_step_pipeline_mocked():
    call_log = []

    async def fake_json(**kwargs):
        schema_name = kwargs["schema_cls"].__name__
        call_log.append(schema_name)
        if schema_name == "ExtractedChunkFacts":
            return {
                "facts": [
                    {"id": "f1", "kind": "definition", "text": "Binary search halves a sorted array.", "source_chunk": "c1", "importance": 3},
                    {"id": "f2", "kind": "complexity", "text": "Worst case time is O(log n).", "source_chunk": "c1", "importance": 3},
                ],
                "terms": [{"term": "binary search", "defining_fact_id": "f1"}],
            }
        if schema_name == "OutlinePlan":
            return {
                "title": "Binary Search",
                "sections": [
                    {"id": "s1", "title": "Intuition", "goal": "Explain halving.", "fact_ids": ["f1"], "elements": ["callout"], "est_words": 120, "ai_added": False},
                    # Intentionally omit f2 to verify deterministic assignment puts imp=3 fact into a section!
                ],
            }
        if schema_name == "CritiqueReport":
            return {"issues": [{"type": "unclear", "quote": "it is very fast", "fact_id": "f2", "fix": "Replace with exact O(log n) bound."}]}
        return {"title": "Binary Search", "tldr": "Binary search halves a sorted array each iteration to locate targets in O(log n) time and O(1) space."}

    async def fake_stream(**kwargs):
        if "failing_paragraph" in kwargs["user"]:
            return "Binary search achieves O(log n) worst-case time complexity. {f1,f2}", None
        return "## Intuition\nBinary search halves a sorted array every step. It is very fast. {f1,f2}", None

    res = asyncio.run(
        run_staged_pipeline(
            chunks=[{"id": "c1", "text": "Binary search halves a sorted array in O(log n)."}],
            mode_id="cs_dsa",
            speed_preset="thorough",
            use_embeddings=False,
            json_caller=fake_json,
            stream_caller=fake_stream,
        )
    )
    assert "ExtractedChunkFacts" in call_log and "OutlinePlan" in call_log and "CritiqueReport" in call_log
    assert "{f1" not in res["markdown"]
    assert res["fact_coverage"] == 1.0
    assert res["repair_rounds"] in (1, 2)  # 1 critic repair + optional 1 missing imp=3 key-fact repair
    assert any(t["id"] == "core_master_system" for t in res["prompt_trace"])


def test_gold_examples_feedback_and_eval_gating():
    from sqlalchemy import text

    from backend.db.engine import user_scoped_session
    from backend.db.uuids import uuid7
    from tests.conftest import run_async, temp_pg_user_repo

    assert len(list_gold_examples("dsa")) >= 3
    ex = asyncio.run(select_nearest_example("dsa", "sorted array lo hi mid binary search", use_embeddings=False))
    assert ex is not None and ex["name"] == "binary_search"

    async def _run_pg_feedback():
        async with temp_pg_user_repo() as (uid, _uname, repo, _owner, app_sf):
            p = await repo.create_project(title="BS")
            async with user_scoped_session(app_sf, uid) as session:
                await session.execute(
                    text(
                        """INSERT INTO prompt_feedback (id, user_id, project_id, note_mode, rating, feedback)
                           VALUES (:id, CAST(:uid AS uuid), CAST(:pid AS uuid), 'dsa', 1, CAST(:fb AS jsonb))"""
                    ),
                    {"id": uuid7(), "uid": uid, "pid": p["id"], "fb": json.dumps({"kind": "gold_sft", "comment": "great"})},
                )
                await session.execute(
                    text(
                        """INSERT INTO prompt_feedback (id, user_id, project_id, note_mode, rating, feedback)
                           VALUES (:id, CAST(:uid AS uuid), CAST(:pid AS uuid), 'dsa', -1, CAST(:fb AS jsonb))"""
                    ),
                    {"id": uuid7(), "uid": uid, "pid": p["id"], "fb": json.dumps({"kind": "preference_pair", "rejected": "basically very good notes", "chosen": "good notes"})},
                )
                rows = (await session.execute(text("SELECT rating, feedback FROM prompt_feedback ORDER BY created_at ASC"))).mappings().all()
                assert len(rows) == 2
                kinds = {r["feedback"]["kind"] for r in rows}
                assert kinds == {"gold_sft", "preference_pair"}

    run_async(_run_pg_feedback())

    base = evaluate_document_metrics(
        markdown="## Intuition\nSimple binary search text.\n\n```python\nprint(3)\n# Expected Output: 3\n```\n",
        source_text="binary search sorted array",
        mode_id="cs_dsa",
        run_code_sandbox=True,
    )
    assert base["code_verify_pass_rate"] == 1.0
    worse = dict(base, required_section_coverage=0.0)
    gate = check_publish_gate(base, worse)
    assert gate["passed"] is False and gate["regressions"]


def test_codex_theme_variants_wcag_aa_and_seeded_covers():
    for tid in ("codex", "codex_print", "codex_dark"):
        th = get_theme(tid)
        assert contrast_ratio(th["ink"], th["bg"]) >= 4.5, f"{tid} ink/bg failed WCAG AA"
        assert contrast_ratio(th["muted"], th["bg"]) >= 4.5, f"{tid} muted/bg failed WCAG AA"
        assert contrast_ratio(th["table_head_ink"], th["table_head_bg"]) >= 4.5, f"{tid} table header failed WCAG AA"
        built = build_pdf_html(markdown_text="# Binary Search\n\n> **TL;DR:** O(log n) search.\n\n## Intuition\nHalve space.", theme_id=tid, subject_badge="DSA")
        assert "Fraunces" in built["html"] and "Source Serif 4" in built["html"]

    # Deterministic title-seeded cover: DSA nodes/edges vs ML waveforms
    svg_dsa_1 = cover_svg_motif("codex_gen", "#2B3A67", "#B8552B", seed_title="Binary Search", domain="dsa")
    svg_dsa_2 = cover_svg_motif("codex_gen", "#2B3A67", "#B8552B", seed_title="Binary Search", domain="dsa")
    svg_ml = cover_svg_motif("codex_gen", "#2B3A67", "#B8552B", seed_title="Logistic Regression", domain="aiml")
    assert svg_dsa_1 == svg_dsa_2 and "<circle" in svg_dsa_1
    assert "<polyline" in svg_ml
