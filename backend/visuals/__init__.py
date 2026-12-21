"""Phase 4 visual routing, JSON-spec Mermaid templates, grounded auto-charts, and PNG metadata."""

from backend.visuals.charts import build_grounded_chart_svg, extract_numeric_table_series
from backend.visuals.mermaid_spec import MERMAID_TEMPLATES, build_mermaid_with_fallback, spec_to_mermaid
from backend.visuals.metadata import (
    check_document_visual_consistency,
    embed_png_metadata,
    read_png_metadata,
)
from backend.visuals.router import VisualDecision, route_visual_opportunity

__all__ = [
    "MERMAID_TEMPLATES",
    "VisualDecision",
    "build_grounded_chart_svg",
    "build_mermaid_with_fallback",
    "check_document_visual_consistency",
    "embed_png_metadata",
    "extract_numeric_table_series",
    "read_png_metadata",
    "route_visual_opportunity",
    "spec_to_mermaid",
]
