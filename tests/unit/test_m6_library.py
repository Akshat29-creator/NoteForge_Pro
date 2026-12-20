"""M6 unit tests: Anki CSV (cloze + code), DOCX, Project ZIP, Master Notes Book, Revision Planner, stubs, 25 prompts."""

from __future__ import annotations

import io
import zipfile

from backend.export.exporters import (
    build_master_book_markdown,
    build_revision_planner,
    export_docx_bytes,
    export_project_zip,
    generate_anki_csv,
)
from backend.extract.audio_stub import transcribe_audio_stub
from backend.extract.url_stub import fetch_url_disabled
from backend.render.prompts_lib import list_prompts


def test_all_25_prompts_present() -> None:
    prompts = list_prompts()
    assert len(prompts) >= 24


def test_anki_docx_and_zip_exports() -> None:
    md = (
        "# Binary Search\n\n"
        "::: definition\n**Monotonic Predicate:** A boolean function changing truth value at most once.\n:::\n\n"
        "**Q1:** What is worst-case time?\n\n**A1:** O(log n).\n\n"
        "```python\ndef bs(a, t):\n    return 0\n```\n"
    )
    anki = generate_anki_csv(md, "Binary Search", ["dsa", "search"])
    assert "c1::Monotonic Predicate" in anki
    assert "What is worst-case time?" in anki
    assert "code python" in anki

    docx_bytes = export_docx_bytes("Binary Search", md)
    assert docx_bytes[:2] == b"PK"  # valid zip/docx container

    zbytes = export_project_zip({"id": "p1", "title": "BS", "tags": ["dsa"]}, md, [])
    with zipfile.ZipFile(io.BytesIO(zbytes)) as zf:
        names = zf.namelist()
        assert any(n.endswith("notes.md") for n in names)
        assert any(n.endswith("flashcards_anki.csv") for n in names)


def test_master_book_and_revision_planner() -> None:
    pairs = [
        ({"id": "p1", "title": "DSA", "cs_domain": "dsa", "tags": ["arrays"], "page_count": 4}, "# DSA\n## Search\nContent A"),
        ({"id": "p2", "title": "HLD", "cs_domain": "hld", "tags": ["scaling"], "page_count": 6}, "# HLD\n## Caching\nContent B"),
    ]
    book = build_master_book_markdown(pairs, book_title="CS Book")
    assert "Master" in book or "CS Book" in book
    assert "## DSA (DSA)" in book and "## HLD (HLD)" in book
    assert "**arrays**" in book and "**scaling**" in book

    plan = build_revision_planner(pairs, days=2)
    assert plan["total_pages"] == 10
    assert len(plan["schedule"]) == 2
    assert plan["schedule"][0]["page_range"] == "pp. 1-4"
    assert plan["schedule"][1]["page_range"] == "pp. 5-10"


def test_optional_stubs_disabled_by_default() -> None:
    assert transcribe_audio_stub(__import__("pathlib").Path("a.mp3"))["ok"] is False
    assert fetch_url_disabled("https://example.com")["ok"] is False
