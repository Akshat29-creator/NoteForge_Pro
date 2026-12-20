# NoteForge Pro — Local, Offline, Multi-User AI Study-Notes Studio

**Designed and built by Akshat Awasthi.**

![NoteForge Pro Demo](docs/demo.gif)

100% local Windows studio powered by **Ollama (`qwen3.5:9b`, `nomic-embed-text`)**, **FastAPI + SSE**, **SQLite (WAL + FTS5 + `sqlite-vec`)**, **Argon2id auth & isolated Admin Console**, **React + Vite + Tailwind**, **KaTeX / Mermaid / Chart.js / CodeMirror 6**, and **Playwright Chromium (`--disable-gpu`)** — zero cloud APIs, zero external CDNs, automatic GPU VRAM offload.

---

## Features
- **Universal Local Input:** Text, Markdown, code, JSON, CSV, XLSX, PDF (with scanned-page detection & vision OCR), DOCX, PPTX, EPUB, HTML, and pasted screenshots.
- **Length Advisor & CS Modes:** Deterministic metric estimator (`config/length.yaml`), no-padding guard, explicit opt-in `AI-added` expansion, plus DSA, AI/ML, System Design (HLD/LLD), Core CS, SQL, Math for ML, and DevOps modes.
- **Prompt Engine & Flagship Codex Theme:** Versioned Jinja2 prompt registry, 7-stage pipeline (`EXTRACT → PLAN → WRITE → VALIDATE → CRITIQUE → REPAIR → ASSEMBLE`), repetition guard, offline `lingua-py` EN/HI/Hinglish detection, and 13 PDF themes including **Codex** (`codex`, `codex_print`, `codex_dark`).
- **Hybrid Retrieval:** `nomic-embed-text` vectors (`sqlite-vec` with NumPy fallback) + FTS5 BM25 keyword search merged via Reciprocal Rank Fusion (RRF), strictly scoped per user/project with content-hash embedding cache.
- **Durable Pipeline & Fair GPU Queue:** SQLite event-sourced job log, idempotent content-hash stage caching, crash/reload resume, SSE `Last-Event-ID` replay, clean cancel, and single-slot priority queue (`Q&A > Edit > Generate > Image`) with VRAM hand-off.
- **Observability:** Span tracing per stage/LLM call, Prometheus `/metrics`, structured JSON logs with `X-Request-ID`, and a local `/runs` waterfall viewer (strict CSP, zero inline scripts).
- **Security & Isolated Admin Console:** Separate user (`nf_user`) and admin (`nf_admin`, `Path=/admin`) auth, loopback bootstrap, mandatory offline TOTP, dual-control approval, step-up re-auth, SHA-256 hash-chained audit logs, metadata-only privacy boundary, upload hardening (size/page limits, magic-byte sniffing, zip-bomb checks, safe filenames), SSRF guard, and prompt-injection fixtures.
- **Redesigned Ops Admin Console:** Neutral warm-gray + muted copper UI supporting system light/dark, 7-cell status strip, Needs attention list, dense sortable/keyboard-navigable tables, right-side drawers, explicit-save diff dialogs, and typed danger zones.

---

## Quick Start (Windows)
```bat
start.bat
```
Or run directly:
```powershell
C:\Users\aksha\anaconda3\envs\noteforge\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```
Open `http://127.0.0.1:8000`. Run evals anytime via `eval.bat` (or `make eval`).

### Routes
| Route | Purpose |
|---|---|
| `/` & `/about` | Offline marketing site & builder profile |
| `/signup` & `/login` | User authentication |
| `/app` & `/app/account` | Study-notes studio & account management |
| `/runs` & `/metrics` | Local trace waterfall viewer & Prometheus metrics |
| `/admin/login` & `/admin` | Isolated Admin Console (`dist-admin/` gated behind `nf_admin`) |

---

## Evaluation Results

### 1. Golden Suite (`evals/golden/` — 24 cases: DSA, ML, System Design, Theory, OCR, Hinglish)
Run with `python evals/run.py --mode mock` (zero GPU, stored in `evals/evals.db` and [eval_report.md](evals/results/eval_report.md)):

| Run ID | Prompt | Model | Cases | MD Valid | Mermaid | Code Verify | Page Acc | Grounded | Hit@3 | Avg Latency |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `mock_20261220_122114` | `v2.0.0` | `qwen3.5:9b (mock)` | 24 | 1.00 | 1.00 | 1.00 | 0.58 | 0.69 | 0.96 | 0.00s |

### 2. Live A/B Eval (`dsa_binary_search` on local `qwen3.5:9b`)
Measured directly against Ollama (`http://127.0.0.1:11434`):

| Metric | Baseline (Single-shot) | Staged (`fast`) | Staged (`balanced`) |
|---|---:|---:|---:|
| `format_valid` | 1.0 | 0.0 *(repair off)* | 1.0 *(1 repair round)* |
| `required_section_coverage` | 0.75 | 0.75 | 0.75 |
| `code_verify_pass_rate` | 1.0 | 1.0 | 1.0 |
| `fact_coverage` | 1.0 | 1.0 | 1.0 |
| `groundedness` | 0.818 / 0.833 | 0.800 | 0.810 |
| `redundancy` | 0.0 / 0.048 | 0.0 | 0.0 |
| `filler_per_100w` | 0.139 / 0.0 | 0.0 | 0.195 |
| `avg_sentence_len` | 18.58 / 14.48 | 13.4 | 12.12 |
| `latency_total_s` | 21.67s / 28.66s | 64.51s | 66.84s |

> Both live staged runs returned **Publish Gate: FAIL** due to tiny groundedness/filler deltas and ~2.3–3× latency; the staged pipeline remains opt-in at `/api/prompt-engine/staged/stream`.

---

## Measured Benchmarks
Hardware: `RTX 5060 Laptop GPU (8,151 MiB VRAM), 31.3 GB RAM, Windows`. Full details in [docs/BENCHMARKS.md](docs/BENCHMARKS.md).

### PDF Export (Playwright Chromium `--disable-gpu`, 0 MB VRAM)
| Theme | Pages | Total Time | Time / Page | PDF Size |
|---|---:|---:|---:|---:|
| `codex` | 2 | 0.716s | 0.358s | 110.4 KB |
| `codex_print` | 2 | 0.632s | 0.316s | 98.3 KB |
| `parchment` | 2 | 0.639s | 0.319s | 93.6 KB |
| `blueprint` | 2 | 0.620s | 0.310s | 137.7 KB |

### Local Model VRAM (`qwen3.5:9b`)
| State / Preset | Total Time | Steady VRAM | Repair Rounds |
|---|---:|---:|---:|
| Idle (unloaded) | — | 305 MiB / 8,151 MiB | — |
| Single-shot baseline | 21.67s | 6,768 MiB / 8,151 MiB | 0 |
| Staged (`fast`) | 64.51s | 6,804 MiB / 8,151 MiB | 0 |
| Staged (`balanced`) | 66.84s | 6,804 MiB / 8,151 MiB | 1 |

---

## Honest Limitations
- **Python sandbox is restricted, not a VM:** Runs in an isolated temp-dir subprocess (5 s timeout, 256 MB Job Object cap on Windows, AST import guard, disabled `open()`). Use only for your own notes.
- **9B local model quality & speed:** Smaller local models make occasional factual/formatting errors and run ~2.3–3× slower in staged multi-call mode than single-shot. Always verify important formulas/claims.
- **Mock vs live eval gap:** The 24-case CI suite uses `--mode mock` for determinism; live 24-case evaluation against Ollama takes several minutes on 8 GB VRAM.
- **LAN mode uses HTTP by default:** Put behind a TLS reverse proxy if accessed outside localhost.
- **Single-writer SQLite:** Great for local / small-group use, not internet-scale concurrent writes.

---

## Engineering Docs & Quality Checks
- Architecture: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · [docs/PROMPT_ENGINE_ARCHITECTURE.md](docs/PROMPT_ENGINE_ARCHITECTURE.md)
- Security: [docs/threat-model.md](docs/threat-model.md)
- Benchmarks: [docs/BENCHMARKS.md](docs/BENCHMARKS.md)
- ADRs: [0001](docs/adr/0001-staged-generation-over-single-shot.md) · [0002](docs/adr/0002-fastapi-sse-over-websockets.md) · [0003](docs/adr/0003-sqlite-wal-fts5-and-vec.md) · [0004](docs/adr/0004-playwright-chromium-for-pdf.md) · [0005](docs/adr/0005-deterministic-design-director-and-validators.md) · [0006](docs/adr/0006-isolated-admin-auth-and-dual-control.md)
- CI & Config: [ci.yml](.github/workflows/ci.yml) · [pyproject.toml](pyproject.toml) · [.pre-commit-config.yaml](.pre-commit-config.yaml) · [Makefile](Makefile)

```powershell
# Lint, type-check, tests, evals, visual regression
python -m ruff check backend/security backend/durable backend/observability backend/retrieval evals
python -m mypy --config-file pyproject.toml
python -m pytest tests/unit -q
python evals/run.py --mode mock
python tests/visual/test_visual_regression.py
```
