# NoteForge Pro — Developer & Customization Guide

## 1. Tuning the Length Advisor Formula
Edit `config/length.yaml` — changes reload automatically via `/api/config/length` and `POST /api/advisor/analyze`:
- `options.cheat_sheet`, `options.standard`, `options.deep_dive`: adjust `pages_per_topic_*`, `min_pages`, `max_pages`.
- `additives`: tweak `per_image_or_diagram` (default `0.3`), `code_lines_per_page` (`40`), `per_table` (`0.15`), cover/TOC/glossary/interview/practice weights.
- `source_support.no_padding_ratio_threshold`: default `1.25` triggers the No-Padding warning when requested pages exceed honest source support.
- `adjustment.tolerance_pct`: default `10` (±10% measured from exported PDF via `pypdf`).

## 2. Adding a New Note Mode / Prompt Template
Create a `.md` file in `prompts/` (Core) or `prompts/cs/` (Computer Science) with YAML frontmatter:

```markdown
---
id: cs_my_mode
name: My Custom CS Mode
category: Computer Science
description: Short 1-line summary shown in the dropdown.
default_theme: modern_gradient
default_layout: flowing
starter_prompt: One-click starter prompt text.
---
System prompt instructions here...
```

Refresh NoteForge Pro — the new mode appears automatically in the dropdown and API (`GET /api/prompts`).

## 3. Adding a New Colorful PDF Theme
Add an entry to `THEMES` in `backend/render/themes.py` with CSS tokens (`bg`, `surface`, `ink`, `muted`, `accent`, `accent2`, `accent3`, `cover_grad`, `table_head_bg`, `zebra_bg`, `border`, `svg_motif`: `waves|blocks|dots|grid|circuits|hex`). Contrast against `bg` is automatically verified and fixed to WCAG AA (`>= 4.5:1`) by `backend/render/contrast.py`.

## 4. Zero-VRAM Playwright Policy
All Playwright Chromium launches (PDF export, Mermaid validation, screenshots) pass `PLAYWRIGHT_CHROMIUM_ARGS` from `backend/config.py`, which enforces `--disable-gpu`, `--disable-gpu-compositing`, and `--use-gl=disabled`.

## 5. PDF/A Best-Effort Note
When `PDF/A (best-effort)` is checked, NoteForge Pro emits a tagged PDF with clean metadata via Playwright + `pypdf`. If Ghostscript (`gswin64c` or `gs`) is already installed on your machine, it runs `-dPDFA=2`; NoteForge Pro never installs Ghostscript automatically.

## 6. Keyboard Shortcuts & Slash Commands
- **`Ctrl+K`**: Command Palette.
- **`Ctrl+V`**: Paste screenshot/image directly into Project Inputs.
- **Slash commands in chat:** `/cheatsheet`, `/onepage`, `/flashcards`, `/quiz`, `/summary`, `/interview`, `/translate hi`, `/shorten`, `/theme <name>`, `/pdf`.
