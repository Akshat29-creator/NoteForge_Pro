# Prompts & Note Modes

All prompts live as versioned Markdown files under `prompts/` — no giant hardcoded prompt strings inside route handlers.

## Directory Layout
- `prompts/_core/` — `master_system.md` (anti-hallucination, faithfulness, formatting rules) and `language.md` (English / Hindi / Hinglish handling).
- `prompts/stages/` — `extract_facts.md`, `plan_outline.md`, `write_section.md`, `critic.md`, `repair.md`, `assemble_tldr.md`.
- `prompts/cs/` — 14 CS-specialized modes: `dsa.md`, `aiml.md`, `hld.md`, `lld.md`, `core_cs.md`, `concept_explainer.md`, `sql.md`, `web_backend.md`, `devops_cloud.md`, `cybersecurity.md`, `math_ml.md`, `prog_lang.md`, `interview_card.md`, `cheat_sheet_merged.md`.
- `prompts/*.md` — 12 general modes: `detailed_study_notes.md`, `exam_revision.md`, `one_page_cheatsheet.md`, `formula_sheet.md`, `flashcards.md`, `qa_viva.md`, `quick_summary.md`, `compare_contrast.md`, `cornell_notes.md`, `meeting_minutes.md`, `research_digest.md`, `eli12.md`.
- `prompts/examples/` — curated few-shot gold examples across `dsa/`, `aiml/`, and `hld/`.

## Auto Mode Selection
`backend/prompt_engine/auto_mode.py` deterministically detects domain and intent behind the scenes (`"X vs Y"` → `cs_concept_explainer`; `"Design ..."` → `cs_hld`; DSA/ML/Core CS keywords → matching CS template). Explicit user mode overrides always win.

See [`PROMPT_ENGINE_ARCHITECTURE.md`](PROMPT_ENGINE_ARCHITECTURE.md) for budget pruning, repetition detection, and eval-gated prompt publishing.
