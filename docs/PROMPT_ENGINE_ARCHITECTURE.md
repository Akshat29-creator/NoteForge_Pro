# NoteForge Pro — Prompt Engine Architecture

NoteForge Pro breaks document generation into focused, schema-constrained stages so a **9B local model on 8 GB VRAM** produces faithful, structured, print-ready study notes without relying on a single giant prompt.

```mermaid
flowchart LR
  SRC["Source Chunks + Glossary"] --> EX["1. EXTRACT (JSON Schema)"]
  EX --> PL["2. PLAN (Outline JSON + Imp-3 Check)"]
  PL --> EXSEL["Gold Example Selector (nomic-embed-text)"]
  PL --> WR["3. WRITE (Section-by-Section Stream + Rep Guard)"]
  EXSEL --> WR
  WR --> VAL["4. VALIDATE (Deterministic AST + Tags + KaTeX + Mermaid)"]
  VAL --> CR["5. CRITIQUE (Semantic JSON, Preset-Gated)"]
  CR --> RP["6. REPAIR (Targeted Paragraph, max 2 rounds)"]
  RP --> VAL
  VAL --> AS["7. ASSEMBLE (Best-of-3 Title/TL;DR + Glossary + Length Loop)"]
  AS --> PDF["Flagship Codex PDF Renderer (Light / Print-Saver / Dark)"]
```

## Key Subsystems
- **Prompt Registry (`backend/prompt_engine/registry.py`):** Versioned Markdown templates in `prompts/_core/`, `prompts/stages/`, and `prompts/cs/` with YAML front matter (`id`, `version`, `stage`, `sampling_profile`, `output_schema`, `required_vars`, `token_budget`) rendered via Jinja2. Every run records `id@version` trace metadata.
- **Prompt Composer (`backend/prompt_engine/composer.py`):** Assembles `core system + style profile + language + mode + glossary + facts + max 1 gold example + task`, echoes shortened hard rules at the end for recency bias, wraps untrusted source material in `<source_facts>...</source_facts>`, and drops overflow strictly in order: `example -> low-importance facts -> glossary`.
- **Sampling & Repetition Guard (`config/sampling.yaml`):** Enforces `temperature > 0.3` for free-text writing, aborts streamed repetition loops immediately to retry once at higher `presence_penalty`, and scores best-of-3 candidates deterministically for Title + TL;DR.
- **Language & Style Engine:** Offline detection via `lingua-py` plus Devanagari/Hinglish heuristics, per-user tone/level/density/analogies, and terminology normalization outside code fences.
- **Eval Harness & Publish Gating (`evals/`):** Deterministic quality metrics + position-swapped 9B pairwise judge (flagged as weak evidence). Prompt/sampling updates cannot publish if any hard metric regresses on `evals/golden_set.yaml`.
