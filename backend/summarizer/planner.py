"""Query-aware summary budgeting (config/summary.yaml) and global map-reduce outline planner."""

from __future__ import annotations

from typing import Any

from backend.rules.schema import load_summary_config


def plan_summary_budget(
    facts: list[dict[str, Any]],
    *,
    summary_mode: str = "standard",
    target_pages: int = 3,
    source_word_count: int = 0,
    preset: str = "balanced",
) -> dict[str, Any]:
    """Map length level (cheat_sheet / standard / deep_dive) to fact/token budgets & teaching-order outline."""
    cfg = load_summary_config().get("modes") or {}
    mode_key = summary_mode if summary_mode in cfg else "standard"
    m = cfg.get(mode_key) or cfg.get("default") or {}

    pages = max(1, int(target_pages))
    fpp_min = int(m.get("facts_per_page_min", 5))
    fpp_max = int(m.get("facts_per_page_max", 12))
    fact_budget = min(len(facts), max(fpp_min, pages * fpp_max)) if facts else 0
    # Fast preset on long (~15-100p) inputs uses extract-only cap to keep latency low
    is_long_source = source_word_count >= 4000
    extract_only_first_pass = is_long_source and preset.lower() == "fast"

    # Keep teaching order by preserving first-seen heading order
    outline_order: list[str] = []
    grouped: dict[str, list[dict[str, Any]]] = {}
    selected_facts = facts[:fact_budget] if fact_budget else []
    for f in selected_facts:
        h = str(f.get("heading") or "Overview").strip()
        if h not in grouped:
            outline_order.append(h)
            grouped[h] = []
        grouped[h].append(f)

    return {
        "summary_mode": mode_key,
        "target_pages": pages,
        "fact_budget": fact_budget,
        "facts_selected": len(selected_facts),
        "facts_total": len(facts),
        "compression_ratio_min": float(m.get("compression_ratio_min", 0.25)),
        "compression_ratio_max": float(m.get("compression_ratio_max", 1.60)),
        "tldr_words_min": int(m.get("tldr_words_min", 40)),
        "tldr_words_max": int(m.get("tldr_words_max", 70)),
        "is_long_source": is_long_source,
        "extract_only_first_pass": extract_only_first_pass,
        "outline": [
            {"heading": h, "facts": grouped[h], "fact_ids": [x["id"] for x in grouped[h]]}
            for h in outline_order
        ],
    }
