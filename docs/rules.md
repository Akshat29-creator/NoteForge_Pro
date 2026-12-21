# NoteForge Pro Rules Engine Catalog

The unified Rules Engine (`backend/rules/`) runs deterministically at **`VALIDATE`** and again post-**`RENDER`**. Rules are defined as declarative YAML in `config/rules/*.yaml` with severity (`error` blocks export, `warn` flags, `info` advises), scope, check type, and auto-fix strategy.

## Override Policy
- **Admin defaults:** stored globally in PostgreSQL `settings` (`rules.global_severity_defaults`) via `PUT /admin/api/rules/defaults`.
- **Per-user overrides:** stored under PostgreSQL `FORCE RLS` in `preferences` (`rules.user_overrides`) via `PUT /api/rules/overrides`. Users may override **only `warn` and `info` rules**; attempting to downgrade or ignore an `error` rule returns HTTP `400`.

## Auto-Repair Loop
1. Deterministic fixes run first (`apply_deterministic_fixes`): strip banned meta-phrases, group loose assumptions, sanitize LaTeX `\$`/braces, insert blank lines before pipe tables / `:::` callouts, add `'text'` tags to untagged code fences, deduplicate near-identical bullets, and insert cover provenance badge.
2. Targeted LLM repair (`repair_failing_paragraphs`) runs **only** on failing paragraph excerpts (never the whole document), capped at **2 rounds**.

## Rules Matrix (34 Rules across 7 Categories)

| Category | Rules | File | Scope Highlights |
| --- | --- | --- | --- |
| Content | `C1`–`C7` | `config/rules/content.yaml` | Fact tags, ungrounded numbers, cross-section conflicts, KB contradictions (`kb/cs_facts.yaml`), banned meta phrases, high-importance coverage, cover provenance label |
| Summary | `S1`–`S5` | `config/rules/summary.yaml` | TL;DR 40–70w & title term, section opening takeaway, compression ratio (`config/summary.yaml`), duplicate bullets, standalone Quick Revision |
| Style | `Y1` | `config/rules/style.yaml` | Sentence length (`avg < 20`, `max 35`), passive-voice ceiling, banned filler, glossary consistency, abbreviation defined at first use |
| Math / Code | `M1`–`M2` | `config/rules/math_code.yaml` | LaTeX balance, currency vs math, symbol defs, Python sandbox (`# Expected Output:` multi-line fixed), nested-loop vs Big-O heuristic, SQL dialect (`sqlglot` + undefined tables), fence language tags |
| Structure | `T1` | `config/rules/structure.yaml` | Required sections, heading hierarchy skips, unclosed fences/callouts, table columns, pipe-table blank lines, page budget ±15% |
| Layout | `L1`–`L10` | `config/rules/layout.yaml` | Blank pages (`>35%`), orphan headings, split blocks, content box overflow, figure+caption pairing, TOC page accuracy, embedded fonts, bookmarks/links, WCAG AA contrast, **min 8 pt font (`L10`)** |
| Images | `I1`–`I8` | `config/rules/images.yaml` | Forbidden sections, image budget, Mermaid ≤12 nodes / label cap, size class ≤32%, QC pass, **≥150 DPI at placement**, alt text & caption ≠ title, section anchor |

## Speed Preset Rule & Check Matrix
| Preset | Pipeline Stages | Deterministic Rules (`C1–T1`, `L1–L10`, `I1–I8`) | LLM Critique & Repair | Thinking (`think=true`) |
| --- | --- | --- | --- | --- |
| `fast` | `extract`, `plan`, `write`, `validate`, `assemble` | Validate runs free deterministic checks (`C`, `S`, `Y`, `M`, `T`); PDF Lint runs on export | Off (`critique_mode: none`, `max_repair_rounds: 0`) | Off |
| `balanced` | Adds `critique` + `repair` | Full deterministic validation + post-render lint (`L1–L10`, `I1–I8`) | Runs on warning/error (`critique_mode: on_warning`, up to `2` rounds) | Off |
| `thorough` | All stages + deep think | Full deterministic validation + post-render lint + optional vision QC | Always runs (`critique_mode: always`, up to `2` rounds) | On for `plan` & `critique` |

## API Endpoints
- `GET /api/rules/catalog` — list all rules with effective severities.
- `POST /api/rules/evaluate` — evaluate Markdown and return `QualityReport`.
- `PUT /api/rules/overrides` — save per-user `warn`/`info` overrides only.
- `POST /api/rules/finding-action` — Accept/Ignore a `warn`/`info` finding.
- `PUT /admin/api/rules/defaults` — set admin global severity defaults.
