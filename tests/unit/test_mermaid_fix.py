"""Regression tests for balanced-delimiter Mermaid sanitization, batch validation, and fallback safety."""

from __future__ import annotations

import asyncio
import os
import re

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from backend.render.mermaid_sanitize import (
    MERMAID_PROMPT_RULES,
    sanitize_mermaid_blocks_in_markdown,
    sanitize_mermaid_code,
)
from backend.render.pdf_html import build_pdf_html
from backend.verify.mermaid_validator import (
    validate_and_fix_markdown_mermaid,
    validate_mermaid_batch_sync,
)


def test_sanitizer_fixes_common_llm_mistakes() -> None:
    cases = [
        # Nested empty brackets (real DB failure from prj_0892218f7b20 #4!)
        """graph TD
    Start([Start]) --> Init[Window = [], MaxSum = 0]
    Init --> Check[list[i] == target]""",
        # Unquoted parens + <br/> + dir TB + clashing style lines (real LB failure)
        """flowchart LR
    subgraph LB_Cluster [Load Balancer (Active)]
        dir TB
        LB1[LB Node 1<br/>(Primary)]
        LB2[Redis Cluster (Read-Through Cache)]
    end
    style LB1 fill:#f9f,stroke:#333
    classDef bad fill:#faa""",
        # LaTeX math delimiters & <= >= inside diamonds and rects
        """graph TD
    A["$list[i] == target$"] --> B{$Sum == target$}
    B -- $Sum > target$ --> C[Set low = mid + 1]
    B -- \\leq k --> D{Window size >= k?}""",
        # Reserved lowercase 'end' node ID + unclosed subgraph
        """flowchart TD
    subgraph API Layer (L7)
        Start([Begin]) --> Check{Valid?}
        Check -->|Yes (200 OK)| end[Finish]
        Check -->|No (4xx/5xx)| Err[Log & Retry]
    Err --> end""",
        # Cylinder, circle, stadium with punctuation + smart quotes + Unicode ops
        """flowchart LR
    U((User (Web))) -->|"HTTPS / JSON"| S([Gateway (v2)])
    S --> DB[(Sharded DB / Postgres)]
    S → C[“Latency ≤ 20ms”]""",
        # Bare flowchart header without direction
        """flowchart
    A[Step 1: Parse] --> B[Step 2: Validate]""",
        # Sequence diagram left intact (only style dropped)
        """sequenceDiagram
    participant C as Client
    participant S as Server (API)
    C->>S: GET /items (limit=10)
    S-->>C: 200 OK""",
    ]

    sanitized = [sanitize_mermaid_code(c) for c in cases]
    assert 'Init["Window = [], MaxSum = 0"]' in sanitized[0]
    assert 'Check["list[i] == target"]' in sanitized[0]
    assert "direction TB" in sanitized[1]
    assert "style LB1" not in sanitized[1]
    assert "classDef bad" not in sanitized[1]
    assert "$" not in sanitized[2]
    assert "EndNode" in sanitized[3]
    assert sanitized[3].rstrip().endswith("end")
    assert sanitized[5].splitlines()[0] == "flowchart TD"

    # Real Mermaid 11 parse + render verification in ONE headless Chromium pass
    results = validate_mermaid_batch_sync(sanitized)
    failures = [(i, r["error"], sanitized[i]) for i, r in enumerate(results) if not r["ok"]]
    assert not failures, f"Sanitized Mermaid cases failed render: {failures}"


def test_sanitizer_fixes_all_real_db_mermaid_blocks() -> None:
    owner_url = os.getenv("MIGRATION_DATABASE_URL", "").strip()
    if not owner_url:
        pytest.skip("MIGRATION_DATABASE_URL not set")

    async def _fetch_docs() -> list[tuple[str, str]]:
        eng = create_async_engine(owner_url, pool_size=1, max_overflow=0)
        try:
            async with eng.connect() as conn:
                rows = (await conn.execute(text("SELECT project_id, markdown FROM documents"))).all()
                return [(str(r[0]), str(r[1] or "")) for r in rows]
        finally:
            await eng.dispose()

    rows = asyncio.run(_fetch_docs())
    blocks: list[tuple[str, str]] = []
    for pid, md in rows:
        for b in re.findall(r"```mermaid\s*\n([\s\S]*?)```", md, flags=re.IGNORECASE):
            blocks.append((pid, sanitize_mermaid_code(b)))
    if not blocks:
        pytest.skip("No Mermaid blocks in PostgreSQL documents")

    results = validate_mermaid_batch_sync([b for _, b in blocks])
    failures = [
        (pid, r["error"][:200])
        for (pid, _), r in zip(blocks, results)
        if not r["ok"]
    ]
    assert not failures, f"Real DB Mermaid blocks still failed: {failures}"


def test_sanitize_markdown_helper_and_prompt_rules() -> None:
    md = "# Title\n\n```mermaid\nflowchart\n    A[Foo (Bar)] --> B[Baz]\n```\n"
    out, changed = sanitize_mermaid_blocks_in_markdown(md)
    assert changed == 1
    assert 'A["Foo (Bar)"]' in out
    assert "flowchart TD" in out
    assert "MERMAID 11" in MERMAID_PROMPT_RULES


def test_batch_validator_falls_back_cleanly_without_breaking_siblings() -> None:
    md = (
        "# Test\n\n"
        "```mermaid\nflowchart LR\n    A[Input (Raw)] --> B[Output]\n```\n\n"
        "```mermaid\nNOT A VALID DIAGRAM @@@ ###\n```\n"
    )
    res = asyncio.run(validate_and_fix_markdown_mermaid(md, ollama=None, max_retries=0))
    assert res["total"] == 2
    assert res["fixed_llm"] == 0
    assert res["fallbacks"] == 1
    assert 'A["Input (Raw)"]' in res["markdown"]
    assert "Mermaid fallback" in res["markdown"]


def test_pdf_html_uses_per_block_mermaid_guard() -> None:
    md = "# Doc\n\n```mermaid\nflowchart TD\n    A[Start (1)] --> B[End]\n```\n"
    built = build_pdf_html(markdown_text=md, include_cover=False, include_toc=False)
    assert "for (let i = 0; i < nodes.length; i++)" in built["html"]
    assert "Diagram Summary (auto-fallback)" in built["html"]
    assert 'A[&quot;Start (1)&quot;]' in built["html"]
