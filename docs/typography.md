# PDF Typography, Print Profiles & Structure (Phase 3)

Phase 3 extends `backend/render/pdf_html.py` and `backend/pdf/exporter.py` with `backend/render/typography.py`.

## Key Additions
- **Rule `L10` (`>= 8 pt` floor):** raised `.code-sm .nf-code-body`, `@page` running headers/footers, code bar labels, line numbers, figcaptions, glossary chips, timeline labels, stat labels, and exam-alert badges from `6.0–7.9 pt` to **`>= 8.0 pt`**.
- **Smart typography (`apply_smart_typography`):** typographic curly quotes, en/em dashes (`--`/`---`), and ellipses (`...`) applied strictly outside `<code>`, `<pre>`, `<svg>`, `<style>`, `<script>`, and HTML tags.
- **Language-aware hyphenation & rhythm:** `hyphens: auto` on prose with `text-align: justify` (strictly disabled on headings, code, tables, and badges); `tabular-nums` in tables; `orphans: 3; widows: 3`; `break-after: avoid` (`keep-with-next`) on headings, captions, and callout titles; `thead { display: table-header-group; }`.
- **Print Profiles (`print_profile`):**
  - `screen`: full colors and live internal/external links.
  - `print_saver`: lightened fills with hatched border accents to reduce ink/toner.
  - `grayscale_safe`: neutral monochrome luminance bands verified via `verify_grayscale_contrast()` (`>= 4.5:1`).
- **Page geometries:** `A4`, `Letter`, `A5`; optional `duplex_gutter` (`@page :left/:right` alternating inner margins) and `tablet_crop` (`8mm` compact margins).
- **Navigation & furniture:** two-pass `export_pdf_with_accurate_toc()` for exact TOC page numbers (`L6`), automatic `Figure N` / `Table N` numbering with `#fig-N`/`#tbl-N` internal cross-reference links, **List of Figures & Tables** (for long docs or `include_lof=True`), optional bold key-term **Index** (`include_index=True`), `"How to use these notes"` strip for long docs (`>= 1000` words), and PDF metadata (`/Title`, `/Author`, `/Subject`, `/Keywords`, `/Lang`).
- **Image optimization:** oversized inline PNGs (`> 180 KB` base64) are re-encoded cleanly to JPEG (`max_dim=1280`, `quality=80`) via `optimize_inline_images_for_pdf()` to keep 10-page `small` PDFs well under `3 MB`.
