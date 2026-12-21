"""Multi-source conflict detector (same entity/metric, differing numeric value across sources)."""

from __future__ import annotations

import re
from typing import Any

_METRIC_PATTERNS: dict[str, str] = {
    "rate_limit_rps": r"(\d[\d,]*(?:\.\d+)?)\s*(?:requests?\s*/\s*second|req/sec|req/s|rps)",
    "redis_ttl_s": r"ttl\s*(?:of|=|:)?\s*(\d[\d,]*)\s*(?:s|sec|seconds?)",
    "latency_ms": r"latency[^.\n]{0,20}?(\d[\d,]*(?:\.\d+)?)\s*ms",
    "timeout_ms": r"timeout[^.\n]{0,20}?(\d[\d,]*(?:\.\d+)?)\s*ms",
    "replication_factor": r"\brf\s*=\s*(\d+)",
}


def detect_multisource_conflicts(facts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Detect conflicting numeric values for the same metric across different source IDs."""
    # Support inline [Source A: name] markers even inside a single combined source text
    seen: dict[str, list[dict[str, Any]]] = {}
    for f in facts:
        txt = str(f.get("text") or "")
        inline_src = re.match(r"\[Source\s+([^:\]]+)(?::\s*([^\]]+))?\]", txt, re.IGNORECASE)
        src_label = (inline_src.group(2) or inline_src.group(1)).strip() if inline_src else ",".join(f.get("source_ids") or ["src1"])
        for metric, pat in _METRIC_PATTERNS.items():
            for m in re.finditer(pat, txt, re.IGNORECASE):
                raw_v = m.group(1).replace(",", "")
                try:
                    num = float(raw_v)
                except ValueError:
                    continue
                seen.setdefault(metric, []).append(
                    {"source": src_label, "value": num, "raw": m.group(0), "fact_id": f.get("id", "")}
                )

    conflicts: list[dict[str, Any]] = []
    for metric, entries in seen.items():
        by_val = {round(e["value"], 4) for e in entries}
        by_src = {e["source"] for e in entries}
        if len(by_val) >= 2 and len(by_src) >= 2:
            conflicts.append(
                {
                    "metric": metric,
                    "values": sorted(by_val),
                    "entries": entries[:6],
                    "message": f"Sources disagree on {metric.replace('_', ' ')}: {sorted(by_val)}",
                }
            )
    return conflicts


def format_conflicts_callout(conflicts: list[dict[str, Any]]) -> str:
    if not conflicts:
        return ""
    lines = ["::: warning", "**Conflicts across sources**"]
    for c in conflicts:
        details = "; ".join(f"`{e['source']}` → {e['raw']}" for e in c["entries"][:4])
        lines.append(f"- **{c['metric'].replace('_', ' ').title()}:** {details}")
    lines.append(":::")
    return "\n".join(lines)
