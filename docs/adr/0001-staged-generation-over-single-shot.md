# ADR 0001: Staged Generation Pipeline Over Single-Shot Prompts for Local 9B Models

## Status
Accepted (2026-12-20)

## Context
NoteForge Pro targets consumer Windows laptops with **8 GB VRAM** running local 7B–9B models (default `qwen3.5:9b`, `num_ctx=8192`). Asking a 9B model in a single shot to simultaneously extract facts, preserve exact code/math, organize pedagogy, adhere to strict Markdown/callouts/Mermaid contracts, stay concise, and cite provenance causes:
- Hallucinated complexities, numbers, or links.
- Dropped high-importance source details mid-document.
- Broken callouts, ragged tables, and repetition loops late in long outputs.
- No actionable way to localize or repair a single faulty paragraph.

## Decision
Replace single-shot generation with a **7-stage Prompt Engine**:
1. `EXTRACT` atomic facts (JSON schema, verbatim code/formulas, importance `1–3`).
2. `PLAN` section outline (JSON schema; deterministic check guarantees every importance-3 fact is assigned).
3. `WRITE` one section at a time (streamed, `{fN}` provenance tags, repetition detector).
4. `VALIDATE` deterministically (AST, fences, callouts, tables, KaTeX, Mermaid, banned phrases, sentence caps).
5. `CRITIQUE` semantically (JSON schema, gated by Fast/Balanced/Thorough preset).
6. `REPAIR` only the failing paragraph (max 2 rounds, fallback with `[check]` flag).
7. `ASSEMBLE` (best-of-3 Title/TL;DR, deterministic glossary/index, Length Advisor check).

## Consequences
- **Positive:** Substantially stronger structural reliability, verbatim preservation, fact traceability, and targeted repair; Fast preset skips critique/repair to stay snappy while Balanced/Thorough trade latency for extra semantic checks.
- **Negative:** Higher wall-clock latency (3–5+ model calls per section in Balanced/Thorough vs 1 call for single-shot).
- **Mitigation:** Expose Fast / Balanced / Thorough speed presets, keep deterministic validation free, and gate every future prompt change on `evals/harness.py`.
