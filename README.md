<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/banner-light.svg">
  <img alt="NoteForge Pro — local, offline, multi-user AI study-notes studio" src="docs/assets/banner-light.svg" width="100%">
</picture>

<p>Local, offline, multi-user AI study-notes studio. Turns raw PDFs, slides, screenshots, and handwriting into themed, print-ready PDFs on your own machine.</p>

<p>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-B8552B?style=flat-square&logo=opensourceinitiative&logoColor=white"></a>
  <img alt="Python 3.12" src="https://img.shields.io/badge/python-3.12-2B3A67?style=flat-square&logo=python&logoColor=white">
  <img alt="Node 22" src="https://img.shields.io/badge/node-22-2B3A67?style=flat-square&logo=nodedotjs&logoColor=white">
  <img alt="Docker Compose" src="https://img.shields.io/badge/docker-compose-2B3A67?style=flat-square&logo=docker&logoColor=white">
  <img alt="PostgreSQL 17" src="https://img.shields.io/badge/postgresql-17%20%2B%20pgvector-2B3A67?style=flat-square&logo=postgresql&logoColor=white">
  <img alt="Ollama local runtime" src="https://img.shields.io/badge/ollama-local-2B3A67?style=flat-square&logo=ollama&logoColor=white">
  <a href="https://github.com/Akshat29-creator/NoteForge_Pro/actions/workflows/ci.yml"><img alt="CI status" src="https://github.com/Akshat29-creator/NoteForge_Pro/actions/workflows/ci.yml/badge.svg"></a>
  <img alt="Runs locally" src="https://img.shields.io/badge/privacy-runs%20locally-3E6B5A?style=flat-square&logo=letsencrypt&logoColor=white">
</p>

<p>
  <a href="#features">Features</a> &middot;
  <a href="#demo">Demo</a> &middot;
  <a href="#quick-start-docker">Quick start</a> &middot;
  <a href="#architecture">Architecture</a> &middot;
  <a href="#security-and-privacy">Security</a> &middot;
  <a href="docs/ARCHITECTURE.md">Docs</a>
</p>

</div>

---

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.webp">
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/hero-light.webp">
    <img alt="NoteForge Pro studio workspace with chat column and live A4 Codex preview" src="docs/assets/hero-light.webp" width="100%">
  </picture>
</p>

<a id="demo"></a>
<p align="center">
  <img alt="Animated walkthrough of NoteForge Pro landing page, studio preview, 10-theme contact sheet, and generated PDF pages" src="docs/assets/demo.gif" width="900">
  <br>
  <sub><a href="docs/assets/demo.mp4">Download HD walkthrough (<code>demo.mp4</code>, 1280&times;720 H.264, 875 KB)</a></sub>
</p>

## What it is

NoteForge Pro is a self-hosted web studio for turning raw study material—typed notes, PDFs, slide decks, spreadsheets, EPUBs, code files, whiteboard photos, and handwritten scans—into structured study documents exported as themed A4 PDFs. It pairs a React + Vite frontend and FastAPI backend with PostgreSQL 17 (`pgvector` + `FORCE ROW LEVEL SECURITY`), Redis, MinIO, and local host AI runtimes (Ollama and optional ComfyUI). Every font, icon, script, and diagram renderer is bundled locally so no cloud APIs, API keys, or CDNs are required at runtime.

### At a glance

<table>
  <tr>
    <td width="33%" valign="top">
      <picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/icons/dark/lock.svg"><img alt="" src="docs/assets/icons/light/lock.svg" width="20" height="20"></picture> <b>Local-first</b><br>
      Runs against host Ollama and local Chromium on <code>127.0.0.1:8080</code> with no cloud APIs.
    </td>
    <td width="33%" valign="top">
      <picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/icons/dark/palette.svg"><img alt="" src="docs/assets/icons/light/palette.svg" width="20" height="20"></picture> <b>13 theme variants</b><br>
      10 base PDF themes plus 3 Codex variants with distinct typography, callouts, and layouts.<!-- src: backend/render/themes.py -->
    </td>
    <td width="33%" valign="top">
      <picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/icons/dark/ruler.svg"><img alt="" src="docs/assets/icons/light/ruler.svg" width="20" height="20"></picture> <b>Length-aware</b><br>
      Deterministic content metrics estimate page ranges and adjust layout without filler.
    </td>
  </tr>
  <tr>
    <td width="33%" valign="top">
      <picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/icons/dark/code.svg"><img alt="" src="docs/assets/icons/light/code.svg" width="20" height="20"></picture> <b>CS-aware</b><br>
      Dedicated prompts for DSA, AI/ML, HLD, LLD, Core CS, SQL, dry-run tables, and Big-O chips.
    </td>
    <td width="33%" valign="top">
      <picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/icons/dark/check-circle.svg"><img alt="" src="docs/assets/icons/light/check-circle.svg" width="20" height="20"></picture> <b>Verified output</b><br>
      Local Mermaid parse checks, restricted Python snippet runner, formula and PDF Lint checks.
    </td>
    <td width="33%" valign="top">
      <picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/icons/dark/users.svg"><img alt="" src="docs/assets/icons/light/users.svg" width="20" height="20"></picture> <b>Multi-user &amp; private</b><br>
      PostgreSQL <code>FORCE RLS</code>, private MinIO prefixes, and a metadata-only admin console.
    </td>
  </tr>
</table>

## Why local

- **Private inputs:** Lecture slides, internal notes, and handwritten scans never leave your machine.
- **No per-token bills or keys:** Inference runs on your own GPU via Ollama (`qwen3.5:9b`) and optional ComfyUI (`FLUX.2 [klein] 4B`).
- **Offline rendering:** Bundled `@fontsource/*` fonts (including `Noto Sans Devanagari`), KaTeX, Mermaid, and Chart.js avoid external CDN calls.
- **Reproducible storage:** PostgreSQL 17, Redis, MinIO, and Caddy run in pinned Docker Compose containers with scheduled `pg_dump` backups.

> [!NOTE]
> Local 9B models are smaller than hosted frontier models and require a capable GPU (8 GB VRAM recommended for `qwen3.5:9b` with `q8_0` KV cache). Always verify formulas, complexities, and factual claims against your source material before exams or production use.

<details>
<summary><b>Table of contents</b></summary>

- [Features](#features)
- [How it works](#how-it-works)
- [Architecture](#architecture)
- [Themes and sample output](#themes-and-sample-output)
- [Quick start (Docker)](#quick-start-docker)
- [Configuration](#configuration)
- [Operations](#operations)
- [Performance and resources](#performance-and-resources)
- [Quality and evaluation](#quality-and-evaluation)
- [Security and privacy](#security-and-privacy)
- [Tech stack](#tech-stack)
- [Project structure](#project-structure)
- [Testing and CI](#testing-and-ci)
- [Roadmap](#roadmap)
- [Limitations and known issues](#limitations-and-known-issues)
- [FAQ](#faq)
- [Contributing, License &amp; Author](#contributing)

</details>

---

<a id="features"></a>
## Features

### <picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/icons/dark/upload.svg"><img alt="" src="docs/assets/icons/light/upload.svg" width="20" height="20"></picture> Input and extraction
Accepts pasted text, screenshots, Markdown, source code, JSON, CSV, XLSX, PDF, DOCX, PPTX, EPUB, and HTML via drag-and-drop or upload. PDF text extraction uses `pypdf` with scanned pages rasterized via `pypdfium2` for local vision OCR; EPUB archives are parsed with stdlib `zipfile` + `xml.etree.ElementTree` + `beautifulsoup4` in spine order. Every upload passes size, magic-byte sniffing, PDF page count, and zip-bomb checks before entering per-user MinIO storage.

### <picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/icons/dark/ruler.svg"><img alt="" src="docs/assets/icons/light/ruler.svg" width="20" height="20"></picture> Length Advisor
Deterministic Python code counts words, tokens, topics, code blocks/lines, equations, tables, images, and diagrams, then computes page-range options (Cheat Sheet, Standard, Deep Dive) from `config/length.yaml`. Short prompts under 15 words trigger one clarifying question instead of padding empty pages. Content not drawn from uploaded sources is tagged as AI-added when expansion is explicitly enabled.

### <picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/icons/dark/workflow.svg"><img alt="" src="docs/assets/icons/light/workflow.svg" width="20" height="20"></picture> Staged writing pipeline
Splits generation into explicit, observable stages: `ANALYZE`, `ADVISOR`, `PLAN`, `WRITE`, `VERIFY`, `POLISH`, and `RENDER`. Writing streams section by section over SSE with idempotent `request_id` deduplication (`409` on duplicate sends) and real `started_at`/`ended_at`/`ms` stage timestamps (`skipped` when bypassed by speed preset). Sampling enforces `temperature >= 0.35` with non-thinking mode during writing to prevent repetition loops on `qwen3.5:9b`.

### <picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/icons/dark/palette.svg"><img alt="" src="docs/assets/icons/light/palette.svg" width="20" height="20"></picture> Design Director and themes
Deterministic rules in `config/design_rules.yaml` select the theme, layout (`flowing`, `cheatsheet_2col`, `cheatsheet_3col`, `cornell`, `interview_card`), code theme (`dark` / `light`), and density based on domain, ratios, and print vs. screen intent. Users can override and remember picks per domain without regenerating text.

### <picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/icons/dark/image.svg"><img alt="" src="docs/assets/icons/light/image.svg" width="20" height="20"></picture> Optional local illustrations
Disabled/skipped cleanly when ComfyUI is offline. Governed by `config/image_policy.yaml` and `config/image_style.yaml`: allows only `cover`, `opener`, and `analogy` purposes (never code, schemas, math, tables, or diagrams), budgets `min(user_cap, floor(target_pages / 3))`, generates 3 fixed-seed candidates per slot with deterministic sharpness/blank/dHash/palette checks, records decisions in the PostgreSQL `figures` ledger, and serializes GPU hand-off (`keep_alive=0` before ComfyUI, free VRAM afterward). See [`docs/images.md`](docs/images.md).

### <picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/icons/dark/code.svg"><img alt="" src="docs/assets/icons/light/code.svg" width="20" height="20"></picture> CS modes and verified code
Fourteen specialized CS templates live in `prompts/cs/` (DSA, AI/ML, HLD, LLD, Core CS, Concept Explainer, SQL, Web/Backend, DevOps/Cloud, Cybersecurity, Math for ML, Programming Languages, Interview Card, Merged Cheat Sheet). Python snippets can run inside a restricted subprocess (`tempdir`, timeout, labeled **"restricted sandbox, for your own notes only"**), Mermaid diagrams are parsed locally with retry fallback, and math formulas are validated with KaTeX.

### <picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/icons/dark/book.svg"><img alt="" src="docs/assets/icons/light/book.svg" width="20" height="20"></picture> Cited Q&amp;A and hybrid retrieval
Chunks are indexed in PostgreSQL with both a generated `search_tsv` GIN `tsvector` column and a 768-dimension HNSW `pgvector` embedding column (`nomic-embed-text`), merged via Reciprocal Rank Fusion strictly inside the caller's `FORCE RLS` session.

### <picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/icons/dark/file-text.svg"><img alt="" src="docs/assets/icons/light/file-text.svg" width="20" height="20"></picture> Exports and library
Exports PDF (CPU-only Playwright `--disable-gpu` + PDF Lint), Markdown, standalone HTML, DOCX, PNG-pages ZIP, Anki CSV flashcards (with cloze and code cards), JSON, project ZIP, Master Notes Book merges, and multi-day revision schedules.

### <picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/icons/dark/shield.svg"><img alt="" src="docs/assets/icons/light/shield.svg" width="20" height="20"></picture> Accounts and isolated admin console
Separate `/signup` + `/login` user plane (`nf_user`, `Path=/`) and `/admin/login` + `/admin` operations console (`nf_admin`, `Path=/admin`). Admins see only metadata views (`admin_meta_*`) and cannot view note text, filenames, prompts, or messages.

<p align="center">
  <img alt="NoteForge Pro landing page in light mode" src="docs/assets/landing-light.webp" width="49%">
  <img alt="NoteForge Pro landing page in dark mode" src="docs/assets/landing-dark.webp" width="49%">
</p>
<p align="center">
  <img alt="NoteForge Pro sign in and account creation screens" src="docs/assets/auth-pair.webp" width="100%">
</p>
<p align="center">
  <img alt="Admin Console overview showing status strip, needs attention, and recent audit activity" src="docs/assets/admin-overview.webp" width="49%">
  <img alt="Admin Console users metadata table showing counts and quotas without user content" src="docs/assets/admin-users.webp" width="49%">
</p>
<p align="center">
  <img alt="Plain Admin sign in page with zero marketing text" src="docs/assets/admin-signin.webp" width="60%">
</p>

---

## How it works

```mermaid
flowchart LR
  IN["Inputs (PDF/PPTX/IMG/MD)"] --> AN["ANALYZE (deterministic)"]
  AN --> AD["ADVISOR (config/length.yaml)"]
  AD --> PL["PLAN (sections + slots)"]
  PL --> WR["WRITE (SSE section stream)"]
  WR --> VR["VERIFY (Mermaid / Python / math)"]
  VR --> PO["POLISH (Thorough only)"]
  PO --> RN["RENDER (Playwright CPU + Lint)"]
  RN --> ST["MinIO + Postgres (FORCE RLS)"]
```

| Stage | Purpose | Type | Measured / Notes |
| --- | --- | --- | --- |
| `ANALYZE` | Classify input, detect domain/language, compute metrics | Deterministic | ms-scale; sets auto mode |
| `ADVISOR` | Estimate page ranges; clarify prompts under 15 words | Deterministic | Driven by `config/length.yaml` |
| `PLAN` | Produce section outline and eligible image slots | LLM + Deterministic | Deep think allowed in `Thorough` |
| `WRITE` | Stream Markdown section by section over SSE | LLM (`temp >= 0.35`) | `64.51 s` staged fast total<!-- src: benchmarks/measured_results.json --> |
| `VERIFY` | Parse Mermaid, run restricted Python sandbox, check symbols | Deterministic | Skipped in `Fast` preset |
| `POLISH` | Fix formatting defects, orphan headings, filler | Deterministic / LLM | Enabled in `Thorough` preset |
| `RENDER` | Build themed HTML, export PDF (`--disable-gpu`), run PDF Lint | Deterministic | `0.31`–`0.358 s/page`<!-- src: benchmarks/measured_results.json --> |

---

<a id="architecture"></a>
## Architecture

Full narrative and ADRs live in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md). Static SVG exports sit in `docs/diagrams/`.

- **System context** ([`a-system-context.svg`](docs/diagrams/a-system-context.svg)): Browser clients hit Caddy (`127.0.0.1:8080`), which fronts FastAPI (`app`), `worker`, PostgreSQL 17 (`FORCE RLS`), Redis, MinIO, CPU-only Playwright, host Ollama, and optional host ComfyUI.
- **Container & network view** ([`b-container-view.svg`](docs/diagrams/b-container-view.svg)): `backend` is `internal: true`; only `proxy` publishes `127.0.0.1:8080`; `host_ai` bridges solely to host Ollama/ComfyUI.
- **Generation sequence** ([`c-generation-sequence.svg`](docs/diagrams/c-generation-sequence.svg)): Idempotent SSE pipeline with single-slot GPU hand-off and MinIO persistence.
- **GPU scheduler state** ([`d-gpu-scheduler-state.svg`](docs/diagrams/d-gpu-scheduler-state.svg)): Priority queue ordering `Q&A > edit > generate > image` across one 8 GB VRAM card.
- **ER diagram** ([`e-er-diagram.svg`](docs/diagrams/e-er-diagram.svg)): Alembic `0001`–`0003` schema marking 19 `FORCE RLS` per-user tables plus separate `admins` and append-only `audit_log`.
- **Auth & admin lifecycle** ([`f-auth-admin-lifecycle.svg`](docs/diagrams/f-auth-admin-lifecycle.svg)): Separate `nf_user` and `nf_admin` cookies, `.env` bootstrap, invite → `PENDING` → dual-control approval.
- **Privacy boundary** ([`g-privacy-data-flow.svg`](docs/diagrams/g-privacy-data-flow.svg)): Everything stays local; only manual model pulls touch the network.

<p align="center">
  <img alt="NoteForge Pro system context diagram" src="docs/diagrams/a-system-context.svg" width="100%">
</p>
<p align="center">
  <img alt="NoteForge Pro container and network topology diagram" src="docs/diagrams/b-container-view.svg" width="100%">
</p>

---

## Themes and sample output

<p align="center">
  <img alt="Contact sheet showing Binary Search rendered across 10 NoteForge Pro PDF themes" src="docs/assets/themes-contact-sheet.webp" width="100%">
</p>
<p align="center">
  <img alt="Layout strip comparing Flowing, 2-Column Cheat Sheet, Cornell, and Interview Card layouts" src="docs/assets/layouts-strip.webp" width="100%">
</p>
<p align="center">
  <img alt="Side-by-side pages from generated DSA Codex, ML Neural, and HLD Blueprint sample PDFs" src="docs/assets/samples-preview.webp" width="100%">
</p>

Sample PDFs generated directly by the app renderer (no personal data):
[`docs/samples/sample_dsa.pdf`](docs/samples/sample_dsa.pdf) &middot;
[`docs/samples/sample_ml.pdf`](docs/samples/sample_ml.pdf) &middot;
[`docs/samples/sample_hld.pdf`](docs/samples/sample_hld.pdf)

| Theme | Best for | Print-friendly | Layouts supported |
| --- | --- | :---: | --- |
| `codex` / `codex_print` / `codex_dark` | DSA, ML, HLD, Core CS | Yes (`codex_dark`: screen) | flowing, 2-col, 3-col, Cornell, interview card |
| `parchment` | Long-form study & mixed theory | Yes | flowing, 2-col, 3-col, Cornell |
| `blueprint` | System design (HLD) & LLD | Yes | flowing, 2-col, 3-col, interview card |
| `neural` | AI / ML / DL & math | Yes | flowing, 2-col, 3-col, Cornell |
| `terminal` | Code-heavy DSA sheets | Light-code variant | flowing, 2-col, 3-col, interview card |
| `academic_ink` | OS, DBMS, Networks, Compilers | Yes | flowing, 2-col, 3-col, Cornell |
| `pastel_notebook` | Flashcards, quick summaries | Yes | flowing, 2-col, interview card |
| `bold_magazine` | High-contrast revision packs | Yes | flowing, 2-col |
| `mono_press` | Low-ink laser printing | Yes | flowing, 2-col, 3-col, Cornell |
| `midnight` / `minimal_notion` | Screen reading / clean notes | `minimal_notion`: Yes | flowing, 2-col, interview card |

Full theme guide: [`docs/themes.md`](docs/themes.md).

---

<a id="quick-start-docker"></a>
## Quick start (Docker)

### Prerequisites
| Requirement | Recommended | Notes |
| --- | --- | --- |
| OS | Windows 10/11 (WSL2) | Also works on Linux/macOS with Docker Compose v2 |
| Docker | Docker Desktop (Compose v2) | Cap WSL2 RAM in `%UserProfile%\.wslconfig` |
| GPU | NVIDIA GPU, 8 GB VRAM | Shared between Ollama and optional ComfyUI |
| RAM | 32 GB | Leave headroom for host Ollama |
| Ollama | Installed on host (`:11434`) | Pull models below; see [`docs/WSL2_OLLAMA_NETWORKING.md`](docs/WSL2_OLLAMA_NETWORKING.md) |
| ComfyUI *(optional)* | Host (`:8188`) | Required only for local illustrations |

### Steps
```bash
git clone https://github.com/Akshat29-creator/NoteForge_Pro.git
cd NoteForge_Pro
python scripts/init_env.py
docker compose up -d --build --wait
ollama pull qwen3.5:9b
ollama pull nomic-embed-text
```

1. Open `http://127.0.0.1:8080/admin/login` and sign in with `ADMIN_BOOTSTRAP_USERNAME` and `ADMIN_BOOTSTRAP_PASSWORD` from `.env`.
2. Complete the forced password change, enroll TOTP via QR code, and store the 10 backup codes offline.
3. Scrub the bootstrap password from `.env`:
   ```bash
   python scripts/scrub_admin_password.py
   ```
4. Open `http://127.0.0.1:8080/signup` to create a normal user account and enter `/app`.

> [!WARNING]
> Keep `.env` private and never commit it. Store your 10 admin backup codes offline; if lost, recovery requires running `docker compose run --rm app python -m noteforge.admin_cli reset-owner` on the host machine.

> [!TIP]
> Docker Desktop on Windows can show high RAM usage because WSL2 caches Linux memory. Add `memory=12GB` under `[wsl2]` in `%UserProfile%\.wslconfig`, then run `wsl --shutdown` so Docker leaves RAM free for host Ollama.

See [`docs/install.md`](docs/install.md) for the full troubleshooting table.

---

## Configuration

Generate `.env` from [`.env.example`](.env.example). Full variable reference: [`docs/configuration.md`](docs/configuration.md).

| File | Controls |
| --- | --- |
| `.env` *(generated)* | Secrets, DB roles, Redis URLs, MinIO credentials, host AI URLs, retention, ports |
| `config/length.yaml` | Page estimation formula, tolerances, auto-tighten/expand rules |
| `config/design_rules.yaml` | Deterministic theme, layout, code-theme, and density selection rules |
| `config/image_policy.yaml` | Image mode defaults, budget formula, allowed/forbidden sections |
| `config/image_style.yaml` | Theme-derived style lock prompt template and no-text/no-logo rules |
| `config/sampling.yaml` | Non-thinking writing options (`temperature >= 0.35`), deep-think stages |
| `config/style_rules.yaml` | Banned filler phrases and terminology rules |
| `config/site.yaml` | Creator identity, profile metadata, links, and license string |

---

## Operations

| Task | Command |
| --- | --- |
| Start / rebuild stack | `docker compose up -d --build` (or `make up`) |
| Stop stack (keep volumes) | `docker compose down` (or `make down`) |
| Tail logs | `docker compose logs -f --tail=100 app worker proxy` (or `make logs`) |
| Run migrations | `docker compose run --rm migrate` (or `make migrate`) |
| Backup now | `docker compose exec backup /usr/local/bin/backup.sh --once` (or `make backup`) |
| Verify restore | `python scripts/backup_restore_test.py` (or `make restore`) |
| Reset users (dry run, keep admins) | `python scripts/reset_all.py` (or `make reset`) |
| Reset + seed demo | `python scripts/reset_all.py --demo` (or `make reset-demo`) |
| Scrub admin bootstrap password | `python scripts/scrub_admin_password.py` (or `make scrub-admin-password`) |
| Start observability profile | `docker compose --profile obs up -d` (or `make obs-up`) |
| Isolated test suite | `docker compose --profile test run --rm test-runner` |
| Run mock / live evals | `make eval` / `make eval-live` |
| Lint / clean caches | `make lint` / `make clean-repo` |

`scripts/reset_all.py` defaults to dry run, keeps `admins` and `audit_log` unless `--include-admins` is passed (refused while `ADMIN_BOOTSTRAP_PASSWORD` is empty), creates a `pg_dump` + MinIO manifest backup with SHA-256, appends `"system.reset"`, and validates the audit chain. Full runbook: [`docs/operations.md`](docs/operations.md).

---

## Performance and resources

Measured on `RTX 5060 Laptop GPU (8151 MiB VRAM), 31.3 GB RAM, Windows`:

| Mode / Benchmark | Latency | Peak VRAM | Repair Rounds | Notes |
| --- | ---: | ---: | ---: | --- |
| `single_shot_baseline` (`qwen3.5:9b`) | `21.67 s`<!-- src: benchmarks/measured_results.json --> | `6768 MiB`<!-- src: benchmarks/measured_results.json --> | `0`<!-- src: benchmarks/measured_results.json --> | Baseline without staged checks |
| `staged_fast` (`qwen3.5:9b`) | `64.51 s`<!-- src: benchmarks/measured_results.json --> | `6804 MiB`<!-- src: benchmarks/measured_results.json --> | `0`<!-- src: benchmarks/measured_results.json --> | Verify & Polish off |
| `staged_balanced` (`qwen3.5:9b`) | `66.84 s`<!-- src: benchmarks/measured_results.json --> | `6804 MiB`<!-- src: benchmarks/measured_results.json --> | `1`<!-- src: benchmarks/measured_results.json --> | Verify on, Polish off |
| PDF export (`codex`, 2p, `--disable-gpu`) | `0.358 s/page`<!-- src: benchmarks/measured_results.json --> | `0 MiB` | — | `110.4 KB`<!-- src: benchmarks/measured_results.json --> |
| PDF export (`blueprint`, 2p, `--disable-gpu`) | `0.31 s/page`<!-- src: benchmarks/measured_results.json --> | `0 MiB` | — | `137.7 KB`<!-- src: benchmarks/measured_results.json --> |

**Idle container memory (`338.65 MiB` total)**<!-- src: benchmarks/docker_resources.json --> and image sizes: `noteforge-pro:local` (`2.59GB`<!-- src: benchmarks/docker_resources.json -->), `pgvector/pgvector:pg17` (`686MB`<!-- src: benchmarks/docker_resources.json -->), `noteforge-backup:local` (`468MB`<!-- src: benchmarks/docker_resources.json -->), `pgsty/minio:latest` (`216MB`<!-- src: benchmarks/docker_resources.json -->), `caddy:2-alpine` (`92MB`<!-- src: benchmarks/docker_resources.json -->), `redis:7-alpine` (`58.5MB`<!-- src: benchmarks/docker_resources.json -->).

<p align="center">
  <img alt="Terminal snapshot of docker compose ps and docker stats --no-stream" src="docs/assets/docker-ps.png" width="820">
</p>

---

## Quality and evaluation

> **Synthetic check only:** The table below runs a deterministic mock generator (`mock_generate_for_case`) across `40`<!-- src: evals/results/phase6_after.md --> golden cases. Mock runs are **synthetic, pipeline checks only** — they test schema/Mermaid/code/retrieval plumbing, not LLM writing quality. Real `qwen3.5:9b` quality results appear under **Live A/B** below and in [`docs/evaluation.md`](docs/evaluation.md).

| Run ID | Prompt | Model | Cases | MD Valid | Mermaid | Code Verify | Page Acc | Grounded | Hit@3 | Rules/p | C3 OK | Quiz OK |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `mock_20261221_041149` | `v2.6.0-p6-evals` | `qwen3.5:9b (mock — synthetic)` | 40<!-- src: evals/results/phase6_after.md --> | 1.00<!-- src: evals/results/phase6_after.md --> | 1.00<!-- src: evals/results/phase6_after.md --> | 1.00<!-- src: evals/results/phase6_after.md --> | 0.52<!-- src: evals/results/phase6_after.md --> | 0.70<!-- src: evals/results/phase6_after.md --> | 1.00<!-- src: evals/results/phase6_after.md --> | 2.73<!-- src: evals/results/phase6_after.md --> | 1.00<!-- src: evals/results/phase6_after.md --> | 1.00<!-- src: evals/results/phase6_after.md --> |

**Live 40-case frozen eval + 11-case unseen hold-out (`qwen3.5:9b`, commit `b7e00b9`, [`docs/phase7_report.md`](docs/phase7_report.md)):** across `40` identical frozen golden cases (`evals/results/live_p8_frozen40/paired_full40.json`), `staged_balanced` **passed the strict zero-tolerance publish gate** vs `single_shot_baseline` (95% paired CI excludes 0 on `format_valid` `0.775`<!-- src: evals/results/live_p8_frozen40/paired_full40.json --> → `0.975`<!-- src: evals/results/live_p8_frozen40/paired_full40.json -->, `required_section_coverage` `0.975`<!-- src: evals/results/live_p8_frozen40/paired_full40.json --> → `1.000`<!-- src: evals/results/live_p8_frozen40/paired_full40.json -->, `groundedness` `0.176`<!-- src: evals/results/live_p8_frozen40/paired_full40.json --> → `0.412`<!-- src: evals/results/live_p8_frozen40/paired_full40.json -->, `faithfulness` `0.176`<!-- src: evals/results/live_p8_frozen40/paired_full40.json --> → `0.432`<!-- src: evals/results/live_p8_frozen40/paired_full40.json -->, `redundancy` `0.010`<!-- src: evals/results/live_p8_frozen40/paired_full40.json --> → `0.000`<!-- src: evals/results/live_p8_frozen40/paired_full40.json -->, `filler_per_100w` `0.088`<!-- src: evals/results/live_p8_frozen40/paired_full40.json --> → `0.000`<!-- src: evals/results/live_p8_frozen40/paired_full40.json -->, and `rule_violations_per_page` `1.284`<!-- src: evals/results/live_p8_frozen40/paired_full40.json --> → `0.888`<!-- src: evals/results/live_p8_frozen40/paired_full40.json -->; `fact_coverage` `1.000`<!-- src: evals/results/live_p8_frozen40/paired_full40.json -->). **Unseen hold-out page accuracy (±15%, `N = 11`: 7 new topics + 4 real notes, `evals/results/live_p8_holdout_all/paired_holdout11.json`):** `0 of 11` (`0.000`<!-- src: evals/results/live_p8_holdout_all/paired_holdout11.json -->) baseline → **`9 of 11`** (`0.818`<!-- src: evals/results/live_p8_holdout_all/paired_holdout11.json -->) `staged_balanced` (synthetic `6 of 7`, real `3 of 4`). Trade-off: `s_per_page` rose `9.540`<!-- src: evals/results/live_p8_holdout_all/paired_holdout11.json --> → `27.342`<!-- src: evals/results/live_p8_holdout_all/paired_holdout11.json --> on hold-out (`10.313`<!-- src: evals/results/live_p8_frozen40/paired_full40.json --> → `25.845`<!-- src: evals/results/live_p8_frozen40/paired_full40.json --> on golden). **`staged_thorough` is Experimental** (slow `~3.5 min/case`, lower diagnostic scores; `staged_balanced` is recommended).

**Known gate exceptions (`v0.2.0-rc1`, hold-out `N = 11`, gate unchanged):** while the 40-case golden gate passed, the unseen 11-case hold-out strict gate **failed** on `layout_lint_score` (`0.968`<!-- src: evals/results/live_p8_holdout_all/paired_holdout11.json --> → `0.955`<!-- src: evals/results/live_p8_holdout_all/paired_holdout11.json -->, `-0.013`), `redundancy` (`0.006`<!-- src: evals/results/live_p8_holdout_all/paired_holdout11.json --> → `0.010`<!-- src: evals/results/live_p8_holdout_all/paired_holdout11.json -->, `+0.004`), and `rule_violations_per_page` (`0.561`<!-- src: evals/results/live_p8_holdout_all/paired_holdout11.json --> → `0.720`<!-- src: evals/results/live_p8_holdout_all/paired_holdout11.json -->, `+0.159`). Full report & audit: [`docs/phase7_report.md`](docs/phase7_report.md) &middot; [`docs/evaluation.md`](docs/evaluation.md).

**Live in UI (`DocumentPanel`):** `Quality` report (34 rules, Accept/Ignore, auto-fix), `Figures` panel controls (ledger, lock, resize, replace), `Study` tab (Study Pack, Practice Quiz, SM-2 Review + Anki CSV, Merge with locked-block diff, Fact-Check, Compare & Batch, Style Presets), and `Export PDF` → `Slides (.pptx)`. **Not yet available in UI:** Cross-Doc Q&A panel, Learning Path view, handwriting OCR crop-correction UI, and local TTS audio summary.

Quality & study subsystem docs: [`docs/rules.md`](docs/rules.md) &middot; [`docs/summarization.md`](docs/summarization.md) &middot; [`docs/typography.md`](docs/typography.md) &middot; [`docs/images.md`](docs/images.md) &middot; [`docs/study_features.md`](docs/study_features.md).

---

<a id="security-and-privacy"></a>
## Security and privacy

| Control | Implementation | Verified By |
| --- | --- | --- |
| Separate user/admin planes | Distinct `users`/`admins` tables, `nf_user` (`Path=/`) & `nf_admin` (`Path=/admin`), separate CSRF secrets | `tests/unit/test_admin_isolation.py` |
| Passwords & MFA | Argon2id hashing, 10-char policy, user recovery codes, mandatory admin TOTP + step-up | `tests/unit/test_phase_a_security.py` |
| PostgreSQL `FORCE RLS` | 19 per-user tables scoped to `app.current_user_id`; non-owner `NOBYPASSRLS` role | `tests/integration/test_phase1_pg_rls_minio.py` |
| Admin metadata boundary | `noteforge_admin_meta` reads `admin_meta_*` views only (no titles, prompts, or notes) | `tests/unit/test_admin_isolation.py` |
| Hash-chained audit log | Trigger blocks `UPDATE`/`DELETE`; chain verifier checks `prev_hash -> entry_hash` | `tests/unit/test_reset_keep_admin.py` |
| Upload & injection hardening | Size, magic-byte, page-limit, zip-bomb checks; `<source_facts>` delimiter escaping | `tests/unit/test_phase_c_d_e.py` |
| Python snippet sandbox | Restricted subprocess in temp dir with timeout (**"for your own notes only"**) | `backend/verify/sandbox.py` |
| Secrets & telemetry | Env-only keys (zero `.admin_*` disk files); `gitleaks` verified; zero telemetry | `SECURITY.md` |

**Not protected against:** host OS compromise, root/Docker-socket access, malicious owner with direct PostgreSQL `noteforge_owner` credentials, or untrusted multi-tenant Python code execution. See [`docs/threat-model.md`](docs/threat-model.md) and [`SECURITY.md`](SECURITY.md).

---

## Tech stack

| Layer | Technologies |
| --- | --- |
| UI | React 18, Vite 6, TypeScript 5.9, Tailwind CSS, CodeMirror 6, Framer Motion, Lenis, Lucide icons |
| API & Worker | Python 3.12, FastAPI, Uvicorn, Pydantic v2, HTTPX, async SQLAlchemy 2.x |
| Data & Storage | PostgreSQL 17 + `pgvector`, Alembic, Redis 7, MinIO (private S3 bucket) |
| AI Runtimes | Host Ollama (`qwen3.5:9b`, `nomic-embed-text`), optional host ComfyUI (`FLUX.2 [klein] 4B`) |
| Document & PDF | Playwright Chromium (`--disable-gpu`), KaTeX, Mermaid 13, Chart.js, Paged.js, `pypdf`, `pypdfium2`, `pdfminer.six` |
| Tooling & CI | Docker Compose v2, Caddy 2, `pytest`, `ruff`, `mypy`, `gitleaks`, GitHub Actions |

---

## Project structure

```text
NoteForge_Pro/
├── backend/       # FastAPI app, RLS repos, PDF/lint/theme renderers, extractors, verifiers
├── worker/        # Background pipeline runner and GPU scheduler
├── frontend/      # React + Vite SPAs (studio, landing, separate admin console)
├── migrations/    # Alembic migrations 0001_initial -> 0003_sessions_rls_policy
├── prompts/       # Versioned Markdown prompts (_core, stages, cs, examples)
├── config/        # Tunable YAML configs (length, design_rules, image_policy, sampling, site)
├── themes/        # Base PDF stylesheet tokens
├── evals/         # 40 golden eval cases, failure catalog, and comparison runner
├── benchmarks/    # Measured hardware, PDF render, LLM latency, and Docker idle snapshots
├── docker/        # Caddyfile, postgres role init, backup script, observability stack
├── scripts/       # init_env, reset_all, make_diagrams, make_readme_assets, check_readme
├── tests/         # Isolated unit, integration, smoke, and visual regression tests
└── docs/          # Architecture, ADRs, guides, SVG diagrams, icons, assets, sample PDFs
```

---

## Testing and CI

Run the full isolated test suite (creates and drops `noteforge_test`, `noteforge-test-files`, and flushes Redis DB 14–15; aborts with exit code `2` if pointed at live `noteforge`):

```bash
docker compose --profile test run --rm test-runner
```

Latest verified isolated run: **`2` integration tests passed** and **`169` unit tests passed, `1` skipped, `0` failed** (`test_sanitizer_fixes_all_real_db_mermaid_blocks` skips when `documents` has no Mermaid blocks). CI workflow lives in [`.github/workflows/ci.yml`](.github/workflows/ci.yml); README integrity check runs via `python scripts/check_readme.py`.

---

## Roadmap

- [x] PostgreSQL 17 + `pgvector` + `FORCE RLS` + Redis + MinIO Docker stack
- [x] Isolated Admin Console with TOTP, step-up re-auth, dual-control invites, and hash-chained audit log
- [x] Permissive Python PDF/EPUB stack (`pypdf`, `pypdfium2`, `pdfminer.six`, stdlib `zipfile`)
- [x] Keep-admin `reset_all.py` with mandatory `pg_dump` + MinIO manifest backups
- [x] Isolated `test-runner` Compose profile with live-DB abort guard
- [x] GitHub Actions CI green on `main` (Ruff, Mypy, offline unit tests + Chromium, mock evals, frontend builds, Hadolint, Gitleaks, Trivy, SBOM)
- [ ] Expand live Ollama A/B evaluations from 1 case to all 40 golden cases and measure `thorough` preset live latency
- [ ] Capture Admin Console `Admins`, `Logs`, `Models`, and `Queue` demo screenshots after fixing route nav selectors
- [ ] Optional `faster-whisper` local lecture transcription integration (currently disabled stub)

---

## Limitations and known issues

- Requires a local GPU for acceptable LLM speed (`qwen3.5:9b` uses ~`6.8 GB` VRAM<!-- src: benchmarks/measured_results.json -->).
- `faster-whisper` audio transcription and URL fetching are disabled by default.
- Live A/B eval data currently covers only 1 case (`dsa_binary_search`), and the publish gate failed on that sample (`groundedness -0.023`<!-- src: evals/results/ab_20261220_115657.json -->).
- `demo.gif` (`555.2 KB`) previews inline; [`docs/assets/demo.mp4`](docs/assets/demo.mp4) (`874.6 KB`, 1280&times;720 H.264) is downloadable directly (drag it into the GitHub README editor manually if you want an inline hosted video player).
- `pgsty/minio` runs MinIO server (AGPL-3.0) as an unmodified external container; `psycopg` is LGPL-3.0-only. See [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).

---

## FAQ

<details><summary><b>Does NoteForge Pro send notes to the cloud?</b></summary><p>No. Everything runs locally on Docker + host Ollama (and optional ComfyUI). Only manual model pulls access the network.</p></details>
<details><summary><b>Are model weights bundled in this repo?</b></summary><p>No. Download <code>qwen3.5:9b</code> and <code>nomic-embed-text</code> via Ollama, and <code>FLUX.2 [klein] 4B</code> separately for ComfyUI. All three are Apache-2.0 licensed and governed by their own license terms.</p></details>
<details><summary><b>Why keep Ollama on the host?</b></summary><p>It reuses native Windows GPU drivers, avoids duplicating multi-GB model volumes, and simplifies updates via <code>ollama pull</code>. An opt-in <code>ollama</code> profile is also included.</p></details>
<details><summary><b>Why separate user and admin accounts?</b></summary><p>Separate tables, cookies, paths, CSRF secrets, and DB roles prevent privilege escalation and keep user note content physically unreachable from admin views.</p></details>
<details><summary><b>Is the Python verification sandbox safe for untrusted code?</b></summary><p>No. It is a restricted subprocess intended <b>for your own notes only</b>.</p></details>
<details><summary><b>More questions?</b></summary><p>Read <a href="docs/faq.md"><code>docs/faq.md</code></a> and <a href="docs/install.md"><code>docs/install.md</code></a>.</p></details>

---

<a id="contributing"></a>
## Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md), [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md), and [`SECURITY.md`](SECURITY.md).

## License

Licensed under the [**MIT License**](LICENSE) (`Copyright (c) 2026 Akshat Awasthi`).

## Third-party notices

Full dependency, font, icon, container, and unbundled model license disclosures: [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).

## Acknowledgements

Built with open-source software: FastAPI, PostgreSQL, pgvector, SQLAlchemy, Alembic, Redis, MinIO, Caddy, React, Vite, Tailwind CSS, CodeMirror, Playwright, KaTeX, Mermaid, Chart.js, Paged.js, `pypdf`, `pypdfium2`, `pdfminer.six`, Lucide Icons (ISC), and SIL OFL-1.1 fonts (`@fontsource/*`). Optional local AI runtimes: Ollama (`Qwen3.5-9B`, `nomic-embed-text`, Apache-2.0) and ComfyUI (`FLUX.2 [klein] 4B`, Apache-2.0).

## Author

**Akshat Awasthi** &middot; GitHub: [@Akshat29-creator](https://github.com/Akshat29-creator) &middot; LinkedIn: [akshat-awasthi](https://linkedin.com/in/akshat-awasthi-0774a0211) &middot; Email: [akshatawasthi207@gmail.com](mailto:akshatawasthi207@gmail.com) &middot; Repository: [`Akshat29-creator/NoteForge_Pro`](https://github.com/Akshat29-creator/NoteForge_Pro).

---

<div align="center">
  <p>Built by Akshat Awasthi &middot; <a href="#top">Back to top</a></p>
</div>
