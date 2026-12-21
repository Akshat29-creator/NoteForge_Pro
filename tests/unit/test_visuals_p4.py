"""Unit tests for Phase 4 visual router, Mermaid JSON-spec templates, grounded charts, and PNG metadata."""

from __future__ import annotations

import asyncio
import io

from PIL import Image

from backend.visuals import (
    MERMAID_TEMPLATES,
    build_grounded_chart_svg,
    build_mermaid_with_fallback,
    check_document_visual_consistency,
    embed_png_metadata,
    extract_numeric_table_series,
    read_png_metadata,
    route_visual_opportunity,
    spec_to_mermaid,
)


def test_router_priority_never_sends_tech_to_image_model() -> None:
    assert route_visual_opportunity(section_title="Analogy", has_user_image=True).tool == "user_image"
    assert route_visual_opportunity(section_title="Benchmark Latency", numeric_rows=4).tool == "chart"
    assert route_visual_opportunity(section_title="SQL vs NoSQL Comparison").tool == "table"
    assert route_visual_opportunity(section_title="Sliding Window Array").tool == "svg_ds"
    assert route_visual_opportunity(section_title="Request Flow Architecture").tool == "mermaid"
    for tech in ("Requirements", "API Design", "Data Model", "Capacity Estimation", "Quick Revision"):
        d = route_visual_opportunity(section_title=tech, image_mode="rich")
        assert d.tool != "ai_illustration" and d.never_image_gen is True
    assert route_visual_opportunity(section_title="Mental Model Analogy", image_mode="balanced").tool == "ai_illustration"
    assert route_visual_opportunity(section_title="Mental Model Analogy", image_mode="off").tool == "none"


def test_all_10_mermaid_templates_and_node_cap() -> None:
    assert len(MERMAID_TEMPLATES) == 10
    for name, spec in MERMAID_TEMPLATES.items():
        code, warns = spec_to_mermaid(spec)
        assert any(code.startswith(h) for h in ("flowchart ", "sequenceDiagram", "stateDiagram-v2")), name
        assert not warns

    big_spec = {
        "kind": "flowchart",
        "nodes": [{"id": f"N{i}", "label": "X" * 60} for i in range(18)],
        "edges": [[f"N{i}", f"N{i+1}", "edge"] for i in range(17)],
    }
    code, warns = spec_to_mermaid(big_spec)
    assert warns and "N12" not in code
    assert "…" in code


def test_mermaid_repair_caps_at_2_and_falls_back_to_list() -> None:
    calls = 0

    async def bad_repair(c: str, err: str) -> str:
        nonlocal calls
        calls += 1
        return c

    res = asyncio.run(
        build_mermaid_with_fallback(
            MERMAID_TEMPLATES["cache"],
            validate_fn=lambda c: "syntax error",
            repair_fn=bad_repair,
            max_repairs=5,
        )
    )
    assert res["ok"] is False and res["format"] == "fallback_list"
    assert res["repairs"] == 2 and calls == 2
    assert "Cache" in res["content"]


def test_grounded_auto_chart_refuses_ungrounded_numbers() -> None:
    tbl = (
        "| Store | Latency ms |\n| --- | --- |\n"
        "| Redis | 1 |\n| Postgres | 8 |\n| MongoDB | 12 |\n"
    )
    series = extract_numeric_table_series(tbl)
    assert series is not None and len(series["points"]) == 3
    bad = build_grounded_chart_svg(
        title="Read Latency",
        points=series["points"],
        x_label=series["x_label"],
        y_label=series["y_label"],
        source_note="bench table",
        allowed_numbers={1.0, 8.0},  # 12 missing -> must refuse!
    )
    assert bad["ok"] is False and "12" in bad["reason"]
    ok = build_grounded_chart_svg(
        title="Read Latency",
        points=series["points"],
        x_label=series["x_label"],
        y_label=series["y_label"],
        source_note="bench table",
        allowed_numbers={1.0, 8.0, 12.0},
    )
    assert ok["ok"] is True and "<svg" in ok["svg"] and "Source: bench table" in ok["svg"]


def test_png_metadata_roundtrip_and_consistency() -> None:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), (240, 235, 225)).save(buf, format="PNG")
    tagged = embed_png_metadata(
        buf.getvalue(),
        {"prompt": "sports car beside trucks", "seed": 30626, "model": "flux2-klein-4b", "slot_id": "s2"},
    )
    meta = read_png_metadata(tagged)
    assert meta["seed"] == "30626" and meta["model"] == "flux2-klein-4b" and meta["slot_id"] == "s2"

    ledger_bad = [
        {"decision": "selected", "style_lock": "codex", "aspect_ratio": "3:2", "frame_style": "border"},
        {"decision": "accepted", "style_lock": "midnight", "aspect_ratio": "3:2", "frame_style": "shadow"},
    ]
    chk = check_document_visual_consistency(ledger_bad, budget=1)
    assert chk["consistent"] is False and len(chk["issues"]) == 3
