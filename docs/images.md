# Illustrations: Policy, Style Lock & GPU Hand-off

AI-generated illustrations are **optional** (`config/image_policy.yaml`) and strictly illustrate concepts — documents remain complete if every image is removed.

## Policy Rules
- **Modes:** `off`, `cover_only`, `balanced` (default), `rich`.
- **Allowed purposes:** `cover` (optional), `opener` (section mood), and `analogy` (concrete real-world metaphor).
- **Never generated for:** requirements, data models, schemas, code, math, capacity estimates, tables, diagrams, charts, architecture, or UI — those use Mermaid, SVG, or tables.
- **Budget:** `min(user_cap, floor(target_pages / 3))` (`0` on cheat-sheet / interview-card layouts unless explicitly requested), max 1 per section, minimum 2 pages between images.
- **User priority:** uploaded images always override generated slots in that section.

## Style Lock & Quality Checks
- `config/image_style.yaml` derives the style lock from the active PDF theme palette so figures match the page.
- Positive prompt explicitly repeats `no text, no letters, no numbers, no logos, no watermark, no interface elements` because distilled models may ignore negative prompts.
- Each slot generates `3` fixed-seed candidates, cached by `(prompt, seed, style_lock, checkpoint, workflow_hash)`.
- Deterministic checks verify non-blankness, Laplacian sharpness, perceptual dHash deduplication, palette fit, and clear margins. `Thorough` speed adds an optional vision check after swapping back to `qwen3.5:9b`.
- All candidates and decisions are recorded in the PostgreSQL `figures` ledger.

## Model Notes
Optional local generation uses **`FLUX.2 [klein] 4B`** (`black-forest-labs/FLUX.2-klein-4B`, **Apache-2.0**, not bundled in this repo) running inside host ComfyUI (`:8188`).
