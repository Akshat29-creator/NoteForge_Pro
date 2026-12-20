"""Pydantic output schemas for Ollama structured JSON stages (EXTRACT, PLAN, CRITIQUE, ASSEMBLE)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

FactKind = Literal["definition", "step", "formula", "complexity", "code", "example", "comparison", "warning"]


class ExtractedFact(BaseModel):
    id: str = Field(description="Short sequential id like f1, f2")
    kind: FactKind
    text: str
    source_chunk: str = ""
    importance: int = Field(default=2, ge=1, le=3)


class ExtractedTerm(BaseModel):
    term: str
    defining_fact_id: str = ""


class ExtractedChunkFacts(BaseModel):
    facts: list[ExtractedFact] = Field(default_factory=list)
    terms: list[ExtractedTerm] = Field(default_factory=list)


class PlannedSection(BaseModel):
    id: str
    title: str
    goal: str
    fact_ids: list[str] = Field(default_factory=list)
    elements: list[str] = Field(default_factory=list)
    est_words: int = Field(default=180, ge=30, le=1200)
    ai_added: bool = False


class OutlinePlan(BaseModel):
    title: str = "Study Notes"
    sections: list[PlannedSection] = Field(default_factory=list)


class CritiqueIssue(BaseModel):
    type: Literal["unsupported", "contradiction", "unclear", "missing"]
    quote: str = ""
    fact_id: str | None = None
    fix: str


class CritiqueReport(BaseModel):
    issues: list[CritiqueIssue] = Field(default_factory=list)


class TitleTldrCandidate(BaseModel):
    title: str
    tldr: str


SCHEMA_REGISTRY: dict[str, type[BaseModel]] = {
    "ExtractedChunkFacts": ExtractedChunkFacts,
    "OutlinePlan": OutlinePlan,
    "CritiqueReport": CritiqueReport,
    "TitleTldrCandidate": TitleTldrCandidate,
}
