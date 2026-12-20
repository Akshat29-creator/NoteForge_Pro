# ADR 0005: Constrained Deterministic Design Director & Validators

## Status
Accepted

## Context
Asking a 9B local model to invent CSS, layout geometry, table structures, Mermaid syntax, and theme colors produces inconsistent, clipped, or low-contrast PDFs and wastes context tokens.

## Decision
Keep visual design, page estimation, callout parsing, WCAG AA contrast checks, table/code/fence validation, `{fN}` provenance stripping, and PDF lint **deterministic Python code driven by YAML configs** (`config/length.yaml`, `config/design_rules.yaml`, `config/style_rules.yaml`). Reserve the LLM strictly for content synthesis, structured fact extraction, and optional tie-breaking/critique.

## Consequences
- **Positive:** Zero-cost validation, guaranteed AA contrast and theme consistency, reproducible diffs, predictable failure localization.
- **Negative:** New themes or domain rules require editing structured CSS/YAML rather than free-form prompting.
