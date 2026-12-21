# Hierarchical Summarization Engine (Phase 2)

NoteForge Pro replaces single-pass summarization with a deterministic-first, evidence-based pipeline under `backend/summarizer/`.

## Pipeline Stages
1. **Structure-aware atomic segmentation (`segmenter.py`):** splits by headings, slides, pages, speaker turns, and paragraphs while keeping **Markdown tables, fenced code blocks, and `$$...$$` formulas atomic**.
2. **Fact extraction & salience (`facts.py`):** extracts candidate facts with kind classification (`definition`, `formula`, `code`, `table`, `step`, `exam_note`, `fact`) and salience scoring weighted by position, emphasis, cross-segment repetition, kind, user `must_include` terms, and exam focus. Deduplicates via embedding cosine similarity (when supplied) or token Jaccard clustering while retaining **all** `source_ids`.
3. **Multi-source conflict detection (`conflicts.py`):** detects numeric disagreements across sources (including inline `[Source A: ...]` labels) and emits a `::: warning` **Conflicts across sources** callout instead of silently picking one value.
4. **Query-aware budgeting (`planner.py`):** reads `config/summary.yaml` (`cheat_sheet`, `standard`, `deep_dive`) to set fact budgets, compression ratio bounds, and TL;DR bounds, preserving teaching order across 30–100 page sources (`extract_only_first_pass` activates automatically under `Fast` for long inputs).
5. **Layered output (`layers.py`):** generates selectable layers from one canonical fact base:
   - `tldr` (40–70 words, title-anchored)
   - `key_takeaways` (up to 8 crisp bullets)
   - `sections` (section notes with `{fN}` tags + multi-source badges)
   - `glossary` (definitions)
   - `quick_revision` (standalone `Section: concrete fact` items — zero boilerplate)
   - `one_page_digest` (*"If You Only Read One Page"* top-salience selection)
   Supports **`abstractive`** (default), **`extractive`** (direct quotes/facts), and **`simpler`** (reading-level rewrite). Tiny prompts (`< 15` words, no files) return `clarify_required: true` with a clarifying question and a `general_knowledge` provenance label.
6. **Faithfulness & coverage (`faithfulness.py`):** sentence-level entailment against cited facts + numeric support verification, outputting a coverage report (`"covered X/Y key facts; missing: ..."`), faithfulness score, compression ratio, and redundancy ratio.

## Retrieval Improvement (`backend/retrieval/rrf.py`)
- Lightweight deterministic stemming (`losing` ↔ `loss`, `indexes` ↔ `index`, etc.).
- Atomic table/code/math chunking with heading context in `evals/run.py::compute_retrieval_hit_at_k`.
- Safe fallback returning up to 3 chunks on tiny 1–3 chunk prompts when lexical overlap is zero.
