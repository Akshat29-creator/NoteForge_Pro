"""Unit tests for Phase 5 study features (P1a–P1e, P2, P3k PPTX export)."""

from __future__ import annotations

import csv
import io
from datetime import date, timedelta
from pathlib import Path

from pptx import Presentation

from backend.study import (
    StylePreset,
    build_batch_manifest,
    build_learning_path,
    build_targeted_revision_sheet,
    compare_documents,
    cross_doc_qa,
    due_cards,
    export_anki_csv,
    export_slides_pptx,
    fact_check_user_notes,
    generate_study_pack,
    grade_quiz_attempt,
    merge_new_material,
    sm2_review,
)


def _sample_facts() -> list[dict]:
    return [
        {
            "id": "f1",
            "heading": "Binary Search",
            "kind": "definition",
            "importance": 3,
            "salience": 0.95,
            "text": "Binary Search: halves the sorted search interval each iteration for O(log n) lookup.",
        },
        {
            "id": "f2",
            "heading": "Two Pointers",
            "kind": "definition",
            "importance": 2,
            "salience": 0.80,
            "text": "Two Pointers: maintains two moving indices to avoid nested loops on ordered arrays.",
        },
        {
            "id": "f3",
            "heading": "Binary Search",
            "kind": "code",
            "importance": 3,
            "salience": 0.90,
            "text": (
                "```python\n"
                "def bs(a, t):\n"
                "    lo, hi = 0, len(a) - 1\n"
                "    while lo <= hi:\n"
                "        mid = (lo + hi) // 2\n"
                "        if a[mid] == t:\n"
                "            return mid\n"
                "        if a[mid] < t:\n"
                "            lo = mid + 1\n"
                "        else:\n"
                "            hi = mid - 1\n"
                "    return -1\n"
                "print(bs([1, 3, 5, 7], 5))\n"
                "# Expected Output: 2\n"
                "```"
            ),
        },
        {
            "id": "f4",
            "heading": "Invariant",
            "kind": "fact",
            "importance": 2,
            "salience": 0.70,
            "text": "Always update lo or hi strictly past mid to guarantee loop termination.",
        },
    ]


def test_study_pack_cards_quiz_cheat_sheet_and_interview() -> None:
    facts = _sample_facts()
    valid_ids = {f["id"] for f in facts}

    pack = generate_study_pack(title="Search Patterns", facts=facts, verify_code_in_sandbox=False)
    card_types = {c["card_type"] for c in pack["flashcards"]}
    quiz_types = {q["type"] for q in pack["quiz"]}

    assert {"basic", "cloze", "code"}.issubset(card_types)
    assert {"mcq", "trace_output", "short_answer"}.issubset(quiz_types)
    assert len(pack["interview_qa"]) >= 2
    assert "# Search Patterns — One-Page Cheat Sheet" in pack["cheat_sheet_md"]
    assert "{f1}" in pack["cheat_sheet_md"]

    for card in pack["flashcards"]:
        assert card["fact_id"] in valid_ids
    for item in pack["quiz"]:
        assert item["fact_id"] in valid_ids


def test_quiz_grading_and_targeted_revision_sheet() -> None:
    facts = _sample_facts()
    pack = generate_study_pack(title="Search Patterns", facts=facts)

    answers: dict[str, str] = {}
    for q in pack["quiz"]:
        if q["topic"] == "Binary Search":
            answers[q["id"]] = q["answer"]
        else:
            answers[q["id"]] = "wrong answer"

    graded = grade_quiz_attempt(pack["quiz"], answers)
    assert graded["topic_scores"]["Binary Search"] == 1.0
    assert "Two Pointers" in graded["weak_topics"]
    assert "Binary Search" not in graded["weak_topics"]
    assert 0.0 < graded["accuracy"] < 1.0

    sheet = build_targeted_revision_sheet(graded["weak_topics"], facts)
    assert "## Two Pointers" in sheet
    assert "## Binary Search" not in sheet
    assert "{f2}" in sheet

    empty_sheet = build_targeted_revision_sheet([], facts)
    assert "No weak topics flagged" in empty_sheet


def test_sm2_progression_reset_due_and_anki_csv() -> None:
    start = date(2026, 12, 21)
    card = {"id": "c1", "front": "Define BFS", "back": "Level-order graph traversal", "card_type": "basic", "topic": "Graphs"}

    r1 = sm2_review(card, quality=5, today=start)
    assert r1["repetitions"] == 1 and r1["interval_days"] == 1
    assert r1["due_date"] == (start + timedelta(days=1)).isoformat()

    r2 = sm2_review(r1, quality=5, today=start + timedelta(days=1))
    assert r2["repetitions"] == 2 and r2["interval_days"] == 6

    r3 = sm2_review(r2, quality=5, today=start + timedelta(days=7))
    assert r3["repetitions"] == 3 and 14 <= r3["interval_days"] <= 17

    reset = sm2_review(r3, quality=1, today=start + timedelta(days=20))
    assert reset["repetitions"] == 0 and reset["interval_days"] == 1
    assert reset["ease_factor"] >= 1.3

    cards = [
        {"id": "new", "front": "Q1", "back": "A1"},
        {"id": "overdue", "front": "Q2", "back": "A2", "due_date": "2026-12-20"},
        {"id": "future", "front": "Q3", "back": "A3", "due_date": "2026-12-30"},
    ]
    due_ids = [c["id"] for c in due_cards(cards, today=start)]
    assert due_ids == ["new", "overdue"]

    csv_text = export_anki_csv([r1], deck_name="AlgoDeck")
    rows = list(csv.reader(io.StringIO(csv_text)))
    assert len(rows) == 1
    assert rows[0][0] == "Define BFS"
    assert "AlgoDeck basic Graphs" in rows[0][2]


def test_merge_preserves_locked_block_and_produces_diff() -> None:
    locked = "<!-- LOCKED -->\nDo not rewrite my personal mnemonic: LH <= HI.\n<!-- /LOCKED -->"
    existing = (
        "# Search Notes\n\n"
        "## Binary Search\n"
        "Binary search works on sorted arrays.\n\n"
        f"{locked}\n\n"
        "## Complexity\n"
        "Time complexity is O(log n).\n"
    )
    new_facts = [
        {"id": "f10", "heading": "Binary Search", "text": "Use mid = lo + (hi - lo) // 2 to avoid integer overflow in C++."},
        {"id": "f11", "heading": "Edge Cases", "text": "Empty array returns -1 immediately."},
    ]

    res = merge_new_material(existing, new_facts, locked_blocks=[locked])
    assert locked in res["markdown"]
    assert res["locked_preserved"] == 1
    assert res["added_count"] == 2
    assert "Binary Search" in res["sections_changed"]
    assert "Edge Cases" in res["sections_changed"]
    assert "+ - Use mid = lo + (hi - lo) // 2" in res["diff"]["Binary Search"][0]
    assert "## Edge Cases" in res["markdown"]


def test_fact_check_user_notes_is_non_destructive() -> None:
    note = (
        "# Caching Notes\n\n"
        "## Cache-Aside\n"
        "In cache-aside, the application checks the database first before checking the cache.\n"
    )
    res = fact_check_user_notes(
        note,
        reference_outline=["Cache-Aside", "Eviction Policy"],
        prerequisites=["TTL", "Hash Map"],
    )
    assert res["rewritten"] is False
    assert any(c["fact_id"] == "cache_aside" for c in res["kb_contradictions"])
    assert "Eviction Policy" in res["missing_outline_sections"]
    assert "TTL" in res["missing_prerequisites"]
    assert "Hash Map" in res["missing_prerequisites"]
    assert "1 KB contradiction(s)" in res["summary"]


def test_compare_cross_doc_qa_batch_learning_path_and_style_preset() -> None:
    doc_a = {
        "id": "d1",
        "title": "Cache-Aside",
        "markdown": "Cache-Aside checks the cache first.\n\nOn a miss the app queries PostgreSQL and writes back with TTL.",
        "facts": [
            {"id": "a1", "text": "Application checks cache before querying database."},
            {"id": "a2", "text": "Only requested keys are populated lazily on cache miss."},
        ],
    }
    doc_b = {
        "id": "d2",
        "title": "Write-Through",
        "markdown": "Write-Through updates cache and backing database synchronously on every write.",
        "facts": [
            {"id": "b1", "text": "Application checks cache before querying database."},
            {"id": "b2", "text": "Writes commit synchronously to database before acknowledging client."},
        ],
    }
    cmp = compare_documents(doc_a, doc_b)
    assert len(cmp["shared"]) == 1
    assert len(cmp["only_a"]) == 1
    assert len(cmp["only_b"]) == 1
    assert "| Shared facts | 1 | 1 |" in cmp["comparison_table_md"]

    hits = cross_doc_qa("synchronously backing database", [doc_a, doc_b], top_k=2)
    assert hits and hits[0]["doc_id"] == "d2"
    assert hits[0]["show_in_source"]["doc_id"] == "d2"
    assert hits[0]["show_in_source"]["chunk_idx"] >= 1

    files = [{"name": "01_arrays.md", "text": "word " * 300}, {"name": "02_trees.md", "text": "word " * 600}]
    per_file = build_batch_manifest(files, merge_master=False)
    assert per_file["mode"] == "per_file" and per_file["total_docs"] == 2
    master = build_batch_manifest(files, merge_master=True)
    assert master["mode"] == "master_book" and master["total_est_pages"] >= 3
    assert master["global_toc"][0]["title"] == "01 Arrays"

    # Includes a cycle (c -> d -> c) to confirm cycle-safe handling without recursion error.
    modules = [
        {"id": "dp", "title": "Dynamic Programming", "prereqs": ["rec"], "pages": 4},
        {"id": "rec", "title": "Recursion", "prereqs": ["arr"], "pages": 2},
        {"id": "arr", "title": "Arrays", "prereqs": [], "pages": 2},
        {"id": "c", "title": "Cycle A", "prereqs": ["d"], "pages": 1},
        {"id": "d", "title": "Cycle B", "prereqs": ["c"], "pages": 1},
    ]
    plan = build_learning_path(modules)
    ids = [p["id"] for p in plan]
    assert ids.index("arr") < ids.index("rec") < ids.index("dp")
    assert len(ids) == 5
    assert plan[0]["page_range"] == "1-2"
    assert plan[1]["page_range"] == "3-4"

    preset = StylePreset(name="Exam Crisp", mode_id="dsa", summary_mode="cheatsheet", theme_id="academic_ink")
    assert preset.print_profile == "screen"
    assert "TL;DR" in preset.sections


def test_export_slides_pptx_roundtrip(tmp_path: Path) -> None:
    out = tmp_path / "slides" / "binary_search.pptx"
    facts = _sample_facts()
    # Add extra facts under same heading to exercise continuation slide splitting.
    for i in range(5):
        facts.append({"id": f"ex{i}", "heading": "Binary Search", "kind": "fact", "text": f"Extra rule {i}."})

    meta = export_slides_pptx("Binary Search Deck", facts, out, bullets_per_slide=4)
    assert out.is_file() and meta["size_kb"] > 0

    prs = Presentation(str(out))
    assert len(prs.slides) == meta["slide_count"]
    assert prs.slides[0].shapes.title.text == "Binary Search Deck"
    # Title + 2 Binary Search slides (6 non-code facts @ 4/slide) + Two Pointers + Invariant = 5 slides
    assert len(prs.slides) == 5
    slide_titles = [sl.shapes.title.text for sl in prs.slides]
    assert "Binary Search (cont.)" in slide_titles
    all_text = "\n".join(sh.text for sl in prs.slides for sh in sl.shapes if sh.has_text_frame)
    assert "[f1]" in all_text and "[f2]" in all_text and "[f4]" in all_text
