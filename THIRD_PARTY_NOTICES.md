# Third-Party Notices

NoteForge Pro itself is licensed under the **MIT License** (see [`LICENSE`](LICENSE), Copyright (c) 2026 Akshat Awasthi).
This file lists the licenses of direct Python dependencies, frontend dependencies, bundled fonts, icon sets, container images, and external (unbundled) AI models.

> **Verification basis:** Python package licenses were read directly from `importlib.metadata` inside the built `noteforge-pro:local` Docker image; frontend licenses were read from `frontend/node_modules/*/package.json`; container and model licenses are from their upstream repositories and model cards.

---

## 1. Notable Copyleft / Weak-Copyleft Notices

| Component | Version / Source | License | Impact & Handling |
| --- | --- | --- | --- |
| `psycopg` (`psycopg[binary]`) | `3.3.10` | **LGPL-3.0-only** | Weak copyleft. Imported unmodified as a dynamic Python library; does not require relicensing NoteForge Pro source code. Keep unmodified or preserve relinking ability when distributing. |
| `pgsty/minio` *(container image)* | pinned digest in `docker-compose.yml` | **AGPL-3.0** *(MinIO server)* | Runs as an unmodified, separate container accessed strictly over the HTTP S3 API. Not imported or bundled into NoteForge Pro Python/JS code. Review AGPL-3.0 obligations if you modify MinIO or offer a hosted service. |
| `grafana/grafana` *(optional `obs` profile)* | pinned digest in `docker-compose.yml` | **AGPL-3.0** | Disabled by default (`profiles: ["obs"]`). Separate unmodified container. |

`pymupdf` (AGPL-3.0) and `ebooklib` (AGPL-3.0+) were **removed** on branch `deps/permissive-pdf-epub` (merged into `main` at `f66495f`). PDF parsing/rendering/linting now uses `pypdf` (BSD-3-Clause), `pypdfium2` (Apache-2.0 / BSD-3-Clause), and `pdfminer.six` (MIT); EPUB parsing uses Python's stdlib `zipfile` + `xml.etree.ElementTree` + `beautifulsoup4` (MIT).

---

## 2. Direct Python Dependencies (`requirements.txt`)

| Package | Version | License |
| --- | --- | --- |
| `fastapi` | 0.168.3 | MIT |
| `uvicorn` | 0.58.0 | BSD-3-Clause |
| `httpx` | 0.29.0 | BSD-3-Clause |
| `pydantic` | 2.14.4 | MIT |
| `pyyaml` | 6.0.5 | MIT |
| `psutil` | 7.2.2 | BSD-3-Clause |
| `python-multipart` | 0.0.37 | Apache-2.0 |
| `pillow` | 13.0.0 | MIT-CMU |
| `pypdf` | 7.4.2 | BSD-3-Clause |
| `playwright` | 1.66.1 | Apache-2.0 |
| `pypdfium2` | 5.15.2 | BSD-3-Clause, Apache-2.0, dependency licenses (PDFium) |
| `pdfminer.six` | 20260107 | MIT |
| `python-docx` | 1.2.0 | MIT |
| `python-pptx` | 1.0.2 | MIT |
| `openpyxl` | 3.1.5 | MIT |
| `beautifulsoup4` | 4.15.0 | MIT |
| `markdown` | 3.11.4 | BSD-3-Clause |
| `jinja2` | 3.1.6 | BSD-3-Clause |
| `numpy` | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| `pygments` | 2.21.0 | BSD-2-Clause |
| `qrcode` | 8.3.1 | BSD-3-Clause |
| `argon2-cffi` | 25.1.0 | MIT |
| `pyotp` | 2.12.5 | MIT |
| `cryptography` | 51.0.1 | Apache-2.0 OR BSD-3-Clause |
| `sqlalchemy` | 2.1.10 | MIT |
| `asyncpg` | 0.32.0 | Apache-2.0 |
| `psycopg` | 3.3.10 | **LGPL-3.0-only** |
| `alembic` | 1.20.1 | MIT |
| `pgvector` | 0.5.1 | MIT |
| `greenlet` | 3.5.6 | MIT AND PSF-2.0 |
| `redis` | 8.2.1 | MIT |
| `minio` *(Python SDK)* | 7.2.20 | Apache-2.0 |
| `prometheus-client` | 0.27.0 | Apache-2.0 AND BSD-2-Clause |
| `pytest` | 9.2.0 | MIT |
| `pytest-asyncio` | 1.5.0 | Apache-2.0 |

*(All legacy manual scripts under `tests/smoke/` have also been ported from `fitz`/`pymupdf` to `pypdfium2` + `pypdf` — zero `pymupdf`/`fitz` imports remain in the repository.)*

---

## 3. Direct Frontend Dependencies (`frontend/package.json`) & Fonts

| Package | Version | License |
| --- | --- | --- |
| `react`, `react-dom` | 18.3.1 | MIT |
| `codemirror`, `@codemirror/lang-markdown`, `@codemirror/state`, `@codemirror/theme-one-dark`, `@codemirror/view` | 6.0.2 / 6.x | MIT |
| `framer-motion` | 15.0.3 | MIT |
| `lenis` | 1.3.32 | MIT |
| `katex` (`@types/katex`) | 0.19.1 (0.16.8) | MIT |
| `mermaid` | 13.0.0 | MIT |
| `chart.js` | 4.6.3 | MIT |
| `pagedjs` | 0.4.3 | MIT |
| `highlight.js` | 11.13.0 | BSD-3-Clause |
| `lucide-react` & Lucide static README icons | 0.468.0 | ISC (see `docs/assets/icons/LICENSE-icons.txt`) |
| `typescript` *(dev)* | 5.9.3 | Apache-2.0 |
| `vite`, `tailwindcss`, `postcss`, `autoprefixer`, `@vitejs/plugin-react`, `@types/react*` *(dev)* | 6.x / 3.x / 8.x | MIT |

**Bundled Fonts (all SIL Open Font License 1.1 — redistribution and commercial embedding permitted; standalone resale of font files prohibited):**
`@fontsource/fraunces` (5.3.2), `@fontsource/ibm-plex-mono` (5.3.2), `@fontsource/ibm-plex-sans` (5.3.1), `@fontsource/inter` (5.3.2), `@fontsource/jetbrains-mono` (5.3.1), `@fontsource/noto-sans-devanagari` (5.3.2), `@fontsource/poppins` (5.3.1), `@fontsource/source-serif-4` (5.3.2), `@fontsource/space-grotesk` (5.3.1).

---

## 4. Core Container Images (`docker-compose.yml`)

| Service | Upstream Image | License |
| --- | --- | --- |
| `db` | `pgvector/pgvector` (PostgreSQL 17 + pgvector) | PostgreSQL License (permissive) |
| `redis` | `redis` | RSALv2 / SSPLv1 (or BSD-3-Clause for <= 7.2) — verify tag before commercial SaaS hosting |
| `minio` | `pgsty/minio` | **AGPL-3.0** (separate unmodified container) |
| `proxy` | `caddy` | Apache-2.0 |
| `backup` | `postgres:17-alpine` + `age` | PostgreSQL License + BSD-3-Clause (`age`) |

---

## 5. External AI Models (NOT Bundled in This Repository)

NoteForge Pro **does not distribute model weights**. Users download them locally via Ollama or ComfyUI / Hugging Face, and each model's own license terms govern its use:

| Model | Role | Where Users Download | License | Commercial Use |
| --- | --- | --- | --- | --- |
| **Qwen3.5-9B** (`qwen3.5:9b`) | Default multimodal LLM (text + vision OCR) | `ollama pull qwen3.5:9b` or [Hugging Face `Qwen/Qwen3.5-9B`](https://huggingface.co/Qwen/Qwen3.5-9B) | **Apache-2.0** | Permitted |
| **FLUX.2 [klein] 4B** (`flux-2-klein-4b-fp8.safetensors`) | Optional local illustrations via ComfyUI | [Hugging Face `black-forest-labs/FLUX.2-klein-4B`](https://huggingface.co/black-forest-labs/FLUX.2-klein-4B) | **Apache-2.0** | Permitted *(unlike BFL's larger non-commercial models; verify exact variant card before redistribution)* |
| **nomic-embed-text** (`nomic-embed-text:latest`) | Local 768-dim chunk embeddings for hybrid retrieval | `ollama pull nomic-embed-text` or [Hugging Face `nomic-ai/nomic-embed-text-v1.5`](https://huggingface.co/nomic-ai/nomic-embed-text-v1.5) | **Apache-2.0** | Permitted |
