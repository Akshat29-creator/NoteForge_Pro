"""Regression tests for the 5 deterministic fixes found in Phase 7 live evaluations."""

from __future__ import annotations

import asyncio

from backend.prompt_engine.pipeline import _ollama_json_call
from backend.prompt_engine.schemas import TitleTldrCandidate
from backend.prompt_engine.validator import (
    extract_and_strip_fact_tags,
    normalize_markdown_fences_and_callouts,
    validate_section_markdown,
)
from backend.render.typography import build_print_profile_css
from backend.rules.auto_repair import apply_deterministic_fixes


def test_strip_fact_tags_preserves_trailing_newline_and_punctuation() -> None:
    md = (
        "## Code: Python Implementation\n"
        "Use `lo + (hi - lo) // 2` to avoid overflow {f1,f2}.\n\n"
        "```python\n"
        "print(42)  # {f3}\n"
        "```\n"
        "Result is constant time {f4} .\n"
    )
    cleaned, prov = extract_and_strip_fact_tags(md)
    assert "## Code: Python Implementation\n" in cleaned
    assert "\n\n```python\n" in cleaned
    assert "```python" not in [ln for ln in cleaned.splitlines() if ln.startswith("## ")]
    assert "print(42)  # {f3}" in cleaned  # never touch code blocks
    assert "overflow." in cleaned
    assert "constant time." in cleaned
    assert "constant time ." not in cleaned
    assert len(prov) == 2


def test_normalize_unglues_inline_fences_and_autocloses_callouts() -> None:
    broken = (
        "## Code: Python Implementation```python\n"
        "x = 1\n"
        "```\n\n"
        "::: definition\n"
        "ROW_NUMBER assigns unique integers.\n"
        "::: warning\n"
        "Ties still increment.\n\n"
        "## Next Section\n"
        "Clean text.\n"
    )
    assert validate_section_markdown(broken)["valid"] is False
    fixed, fx = normalize_markdown_fences_and_callouts(broken)
    assert fx
    assert "## Code: Python Implementation\n\n```python" in fixed
    res = validate_section_markdown(fixed)
    assert res["valid"] is True, res["errors"]


def test_paired_glued_fences_are_now_detected_by_validator() -> None:
    paired_glued = (
        "Intro text.```mermaid\nflowchart LR\n  A --> B\n```\n"
        "## Code: Impl```python\nx = 1\n```\n"
    )
    res = validate_section_markdown(paired_glued)
    assert res["valid"] is False
    assert any(e["kind"] == "glued_fence" for e in res["errors"])


def test_banned_phrase_very_does_not_match_every() -> None:
    clean = "Repeat the loop while `lo <= hi` to ensure every index is checked and everything terminates."
    res_clean = validate_section_markdown(clean)
    assert "very" not in res_clean["banned_hits"]

    dirty = "Binary search is very fast on sorted inputs."
    res_dirty = validate_section_markdown(dirty)
    assert "very" in res_dirty["banned_hits"]


def test_auto_repair_normalizes_fences_and_callouts() -> None:
    raw = "## Architecture: Flow```mermaid\nflowchart LR\n  A --> B\n```\n\n::: tip\nKeep stateless."
    repaired, fixes = apply_deterministic_fixes(raw)
    assert fixes
    assert validate_section_markdown(repaired)["valid"] is True


def test_grayscale_and_print_saver_lighten_code_blocks() -> None:
    for prof in ("grayscale_safe", "print_saver"):
        css = build_print_profile_css(print_profile=prof)
        assert ".nf-code.code-dark" in css
        assert ".nf-code-body" in css


def test_ollama_json_call_think_fallback(monkeypatch) -> None:
    calls: list[dict] = []

    class FakeResp:
        def __init__(self, content: str):
            self._content = content

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return {"message": {"content": self._content}}

    class FakeClient:
        def __init__(self, timeout: float):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, url: str, json: dict):
            calls.append(json)
            if json.get("think") is True:
                raise TimeoutError("simulated thinking timeout")
            return FakeResp('{"title": "Binary Search", "tldr": "Halves sorted arrays each step."}')

    import httpx

    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    out = asyncio.run(
        _ollama_json_call(
            base_url="http://127.0.0.1:11434",
            model="qwen3.5:9b",
            system="sys",
            user="usr",
            schema_cls=TitleTldrCandidate,
            options={"temperature": 0.6},
            think=True,
        )
    )
    assert out["title"] == "Binary Search"
    assert len(calls) == 2
    assert calls[0]["think"] is True and "format" not in calls[0]
    assert calls[1]["think"] is False and "format" in calls[1]
