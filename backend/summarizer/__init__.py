"""Phase 2 hierarchical, evidence-based Summarization Engine."""

from backend.summarizer.conflicts import detect_multisource_conflicts, format_conflicts_callout
from backend.summarizer.facts import cluster_and_dedupe_facts, extract_facts_from_segments
from backend.summarizer.faithfulness import check_faithfulness_and_coverage
from backend.summarizer.layers import build_layered_summary, summarize_pipeline
from backend.summarizer.planner import plan_summary_budget
from backend.summarizer.segmenter import segment_source_structured

__all__ = [
    "build_layered_summary",
    "check_faithfulness_and_coverage",
    "cluster_and_dedupe_facts",
    "detect_multisource_conflicts",
    "extract_facts_from_segments",
    "format_conflicts_callout",
    "plan_summary_budget",
    "segment_source_structured",
    "summarize_pipeline",
]
