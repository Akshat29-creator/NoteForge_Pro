# Architecture Overview

NoteForge Pro runs as a local, offline multi-user Docker Compose stack paired with host-side AI runtimes (Ollama and optional ComfyUI). Every persistent record lives in PostgreSQL 17 with `FORCE ROW LEVEL SECURITY`; every uploaded or generated binary lives in a private MinIO bucket.

## A. System Context
![System context diagram](diagrams/a-system-context.svg)

Users (`/app`) and administrators (`/admin`) connect exclusively through Caddy bound to `127.0.0.1:8080`. The FastAPI web service (`app`) handles authentication, RLS-scoped APIs, SSE streaming, and CPU-only Playwright PDF export (`--disable-gpu`). The background `worker` executes durable pipeline jobs and arbitrates the single local GPU inference slot shared between host Ollama and optional host ComfyUI.

## B. Container & Network Topology
![Container view diagram](diagrams/b-container-view.svg)

Services are separated across three Docker networks: `backend` (`internal: true` — database, Redis, MinIO, migrate, and backup have no external egress), `host_ai` (lets `app` and `worker` reach host Ollama and ComfyUI via `host.docker.internal`), and `edge` (publishes only Caddy on `127.0.0.1:8080` plus opt-in `tools` and `obs` UIs). Named volumes (`pg_data`, `redis_data`, `minio_data`) persist state across restarts and `docker compose down` / `up`. Optional profiles (`tools`, `obs`, `tls`, `ollama`, `test`) stay off by default.

## C. Generation Sequence
![Generation sequence diagram](diagrams/c-generation-sequence.svg)

When a user triggers `POST /api/pipeline/run`, the server claims the client `request_id` idempotently (returning HTTP `409` on duplicates), analyzes input metrics, optionally asks one clarification question for tiny prompts, extracts structured facts, and plans sections plus eligible image slots. Writing streams section by section over SSE with real `started_at`/`ended_at`/`ms` stage timestamps (`skipped` when bypassed by speed preset). Deterministic validation (Mermaid parse, Python sandbox, formula symbols, provenance) runs before optional image generation, CPU-only Playwright PDF rendering, PDF Lint, and private MinIO storage.

## D. GPU Scheduler State Machine
![GPU scheduler state diagram](diagrams/d-gpu-scheduler-state.svg)

Because Ollama (`qwen3.5:9b`) and ComfyUI (`FLUX.2 [klein] 4B`) share one 8 GB GPU, the scheduler exposes a single inference slot ordered by priority: interactive Q&A (`P0`) > block edit (`P1`) > document generation (`P2`) > image generation (`P3`). Before an image batch runs, the LLM is unloaded (`keep_alive=0`); ComfyUI VRAM is freed afterward; and the LLM reloads only when a subsequent stage needs it (`Fast` skips reload).

## E. Database Entity-Relationship Diagram
![ER diagram](diagrams/e-er-diagram.svg)

The schema is managed by Alembic migrations `0001_initial`, `0002_full_app_parity`, and `0003_sessions_rls_policy`. Nineteen per-user tables enable and force PostgreSQL Row-Level Security keyed on `app.current_user_id`. `chunks` carries both a generated `search_tsv` GIN-indexed `tsvector` column and a 768-dimension HNSW-indexed `pgvector` embedding column for Reciprocal Rank Fusion retrieval. `admins` and `audit_log` are isolated from user rows; `audit_log` enforces append-only immutability via PostgreSQL triggers.

## F. Authentication & Admin Lifecycle
![Auth and admin lifecycle diagram](diagrams/f-auth-admin-lifecycle.svg)

Users and admins are stored in separate tables (`users` vs `admins`), authenticate through separate endpoints (`/login` vs `/admin/login`), carry separate cookies (`nf_user` `Path=/` vs `nf_admin` `Path=/admin`), and validate separate CSRF secrets. First start creates exactly one owner admin from `.env` (which is scrubbed afterward with `make scrub-admin-password`); subsequent admins require invite → `PENDING` TOTP enrollment → approval by a second admin (dual control).

## G. Privacy & Data Flow Boundary
![Privacy data flow diagram](diagrams/g-privacy-data-flow.svg)

All uploads, extracted images, embeddings, generated Markdown, and PDFs remain on the local machine. Administrators connect through the restricted `noteforge_admin_meta` role that can only read `admin_meta_*` views (IDs, counts, sizes, timestamps, statuses — zero titles, filenames, prompts, or note text). The only outbound network action in the entire stack is an explicit manual model pull.

## Related Documents
- [Threat Model](threat-model.md)
- [Prompt Engine Architecture](PROMPT_ENGINE_ARCHITECTURE.md)
- [Benchmarks](BENCHMARKS.md)

## Architecture Decision Records
- [ADR 0001: Staged generation over single-shot](adr/0001-staged-generation-over-single-shot.md)
- [ADR 0002: FastAPI + SSE over WebSockets](adr/0002-fastapi-sse-over-websockets.md)
- [ADR 0003: Historical SQLite WAL/FTS5/sqlite-vec note](adr/0003-sqlite-wal-fts5-and-vec.md) *(superseded by ADR 0008)*
- [ADR 0004: Playwright Chromium for PDF export](adr/0004-playwright-chromium-for-pdf.md)
- [ADR 0005: Deterministic Design Director and validators](adr/0005-deterministic-design-director-and-validators.md)
- [ADR 0006: Isolated admin auth and dual control](adr/0006-isolated-admin-auth-and-dual-control.md)
- [ADR 0007: MinIO S3 object storage](adr/0007-minio-object-storage.md)
- [ADR 0008: PostgreSQL 17, pgvector, and FORCE RLS](adr/0008-postgresql-17-pgvector-and-rls.md)
