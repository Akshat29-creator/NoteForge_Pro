# PDF Themes & Layouts

NoteForge Pro ships **10 base themes + 3 Codex flagship variants** (`13` total in `backend/render/themes.py`), each with distinct CSS variables, cover artwork, chapter openers, callouts, tables, and code card styling — not just recolored copies.

| Theme | ID | Best For | Print-Friendly | Supported Layouts |
| --- | --- | --- | :---: | --- |
| Codex | `codex` | DSA, ML, System Design, Core CS (default) | Yes | flowing, 2-col, 3-col, Cornell, interview card |
| Codex Print | `codex_print` | Low-ink paper study copies | Yes | flowing, 2-col, 3-col, Cornell, interview card |
| Codex Dark | `codex_dark` | Late-night screen reading | No *(dark bg)* | flowing, 2-col, 3-col, interview card |
| Parchment | `parchment` | Long-form reading & mixed theory | Yes | flowing, 2-col, 3-col, Cornell |
| Blueprint | `blueprint` | System design (HLD) & LLD diagrams | Yes | flowing, 2-col, 3-col, interview card |
| Neural | `neural` | AI / ML / DL & math derivations | Yes | flowing, 2-col, 3-col, Cornell |
| Terminal | `terminal` | Code-heavy DSA & language sheets | Light-code variant | flowing, 2-col, 3-col, interview card |
| Academic Ink | `academic_ink` | OS, DBMS, Networks, Compilers | Yes | flowing, 2-col, 3-col, Cornell |
| Pastel Notebook | `pastel_notebook` | Flashcards, quick summaries, ELI12 | Yes | flowing, 2-col, interview card |
| Bold Magazine | `bold_magazine` | High-contrast revision packs | Yes | flowing, 2-col |
| Mono Press | `mono_press` | Strict grayscale / laser printing | Yes | flowing, 2-col, 3-col, Cornell |
| Midnight | `midnight` | Screen-only dark reference | No *(dark bg)* | flowing, 2-col, interview card |
| Minimal Notion | `minimal_notion` | Clean distraction-free notes | Yes | flowing, 2-col, Cornell |

All fonts (`@fontsource/*`) are bundled locally under **SIL OFL-1.1**, including `Noto Sans Devanagari` for Hindi/Hinglish PDFs.
