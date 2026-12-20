# ADR 0004: Playwright Chromium (`--disable-gpu`) for PDF & Diagram Rendering

## Status
Accepted

## Context
Study PDFs require modern CSS Paged Media (`@page`, running heads, `column-span: all`), bundled OFL web fonts including Devanagari shaping, KaTeX math, Mermaid diagrams, Chart.js visuals, and Pygments code blocks — all matching the live browser preview.

## Decision
Render PDFs through **Playwright Chromium launched with `--disable-gpu`** (zero VRAM usage so the local 8 GB GPU stays reserved for Ollama/ComfyUI) and count actual exported pages via `pypdf`.

## Consequences
- **Positive:** Pixel-accurate parity between preview and PDF, full Indic shaping via `Noto Sans Devanagari`, exact page count verification, zero GPU contention.
- **Negative:** Larger install footprint (one-time Chromium download) and ~1–2 s cold browser startup per export batch.
