"""Deterministic visual tool router.

Priority order:
  table -> chart (3+ numeric rows from facts) -> Mermaid/SVG spec -> user-uploaded image -> AI illustration
Technical content (code, math, schema, architecture, API, data model, metrics, flows) NEVER goes to AI image gen.
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel

VisualTool = Literal["table", "chart", "mermaid", "svg_ds", "user_image", "ai_illustration", "none"]

_TECHNICAL_RE = re.compile(
    r"\b(?:requirements?|scope|assumptions?|schema|data\s*model|sql|api|endpoint|code|algorithm|pseudocode|"
    r"complexity|math|formula|equation|capacity|architecture|topology|pipeline|sequence|state\s*machine|"
    r"class\s*diagram|er\s*diagram|trade-?off|glossary|interview|practice|quick\s*revision)\b",
    re.IGNORECASE,
)
_DIAGRAM_RE = re.compile(
    r"\b(?:architecture|flow|request|sequence|state|cache|queue|replication|dfs|bfs|recursion|tree|graph|"
    r"neural|network|pipeline|lifecycle|handshake)\b",
    re.IGNORECASE,
)
_DS_SVG_RE = re.compile(r"\b(?:array|linked\s*list|sliding\s*window|dp\s*table|two\s*pointer|stack|queue\s*cells)\b", re.IGNORECASE)
_COMPARE_RE = re.compile(r"\b(?:compare|comparison|vs\.?|versus|matrix|pros?\s+and\s+cons|strengths?)\b", re.IGNORECASE)
_ANALOGY_RE = re.compile(r"\b(?:analogy|metaphor|mental\s*model|intuition|imagine|opener|cover)\b", re.IGNORECASE)


class VisualDecision(BaseModel):
    tool: VisualTool
    reason: str
    purpose: str = ""
    never_image_gen: bool = False


def route_visual_opportunity(
    *,
    section_title: str,
    section_text: str = "",
    numeric_rows: int = 0,
    has_user_image: bool = False,
    purpose: str = "",
    image_mode: str = "balanced",
) -> VisualDecision:
    """Choose the single best visual representation deterministically."""
    title = (section_title or "").strip()
    combo = f"{title} {section_text}".strip()
    is_tech = bool(_TECHNICAL_RE.search(title))
    purp = (purpose or "").strip().lower()

    # 1. User-uploaded image always wins for that section
    if has_user_image:
        return VisualDecision(tool="user_image", reason="User-uploaded image takes priority over generated visuals.", purpose="user_asset")

    # 2. Numeric trends/comparisons with 3+ rows -> grounded chart
    if numeric_rows >= 3 and re.search(r"\b(?:benchmark|trend|latency|throughput|steps|cost|loss|accuracy|metric|size|n=|comparison)\b", combo, re.IGNORECASE):
        return VisualDecision(tool="chart", reason=f"{numeric_rows} grounded numeric rows fit a labeled chart.", purpose="data_chart", never_image_gen=True)

    # 3. Side-by-side comparison / matrix -> table
    if _COMPARE_RE.search(title) and not _ANALOGY_RE.search(title):
        return VisualDecision(tool="table", reason="Structured comparison reads clearest as a Markdown table.", purpose="comparison", never_image_gen=True)

    # 4. Data-structure cell visuals -> deterministic SVG
    if _DS_SVG_RE.search(title):
        return VisualDecision(tool="svg_ds", reason="Data-structure indices render accurately via pure SVG.", purpose="ds_diagram", never_image_gen=True)

    # 5. Flows / architectures / state machines / trees -> JSON-spec Mermaid
    if _DIAGRAM_RE.search(title):
        return VisualDecision(tool="mermaid", reason="Technical flow/structure belongs in validated Mermaid, not an image model.", purpose="diagram", never_image_gen=True)

    # 6. Technical sections NEVER route to AI image generation
    if is_tech:
        return VisualDecision(tool="table", reason=f"Technical section '{title}' is forbidden for AI illustration.", purpose="technical", never_image_gen=True)

    # 7. AI illustration ONLY for concrete analogy, opener, or cover (when image_mode != off)
    if image_mode.lower() != "off" and (purp in {"cover", "opener", "analogy"} or _ANALOGY_RE.search(title)):
        resolved_p = purp if purp in {"cover", "opener", "analogy"} else "analogy"
        return VisualDecision(tool="ai_illustration", reason=f"Concrete {resolved_p} concept eligible for style-locked illustration.", purpose=resolved_p)

    return VisualDecision(tool="none", reason="Section does not need a visual element.")
