# Changelog

All notable changes to NoteForge Pro are documented in this file.

## [Unreleased] — `docs/readme`
- Added MIT `LICENSE` (`Copyright (c) 2026 Akshat Awasthi`).
- Added full GitHub presentation: `README.md`, `docs/`, Mermaid diagrams (exported as SVGs), Lucide icon system, reproducible asset capture script, `THIRD_PARTY_NOTICES.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md`, `CITATION.cff`, issue/PR templates, and `scripts/check_readme.py`.

## [1.0.0] — 2026-12-20
- **PostgreSQL 17 + pgvector + Redis + MinIO Docker stack** (`4327db8`): replaced SQLite completely with async SQLAlchemy + Alembic (`0001`–`0003`), `FORCE ROW LEVEL SECURITY` on per-user tables, non-owner `NOBYPASSRLS` runtime role, zero-content `admin_meta_*` views, private MinIO bucket with 60s presigned URLs, Redis cache/queue separation, Caddy reverse proxy on `127.0.0.1:8080`, scheduled `pg_dump` backup service, and optional `tools`/`obs`/`tls`/`ollama` profiles.
- **Separate Admin Console & auth isolation**: independent `admins` table, `nf_admin` cookie (`Path=/admin`), env-only secrets (`ADMIN_FERNET_KEY`, `ADMIN_CSRF_SECRET`), mandatory TOTP + backup codes, step-up re-auth, append-only hash-chained `audit_log`, dual-control invites/approvals, and metadata-only privacy boundary.
- **Permissive PDF/EPUB dependency stack** (`f66495f`): replaced `pymupdf` (AGPL-3.0) with `pypdfium2` + `pdfminer.six` + `pypdf`, and replaced `ebooklib` (AGPL-3.0+) with stdlib `zipfile` + `xml.etree.ElementTree` + `beautifulsoup4`.
- **Safe keep-admin reset & isolated test profile** (`c2a25be`, `test-runner`): `scripts/reset_all.py` keeps admins by default, refuses `--include-admins` when `ADMIN_BOOTSTRAP_PASSWORD` is empty, creates `pg_dump` + MinIO manifest backups with SHA-256, preserves and verifies `audit_log`; isolated `noteforge_test` DB / `noteforge-test-files` bucket / Redis DB 14–15 with live-DB abort guard.
- **Core studio features**: Universal input extraction, Length Advisor, staged writing pipeline with SSE, Auto Design Director & 13 PDF theme variants (10 base + 3 Codex variants), policy-gated ComfyUI illustrations with GPU hand-off, CS modes + Mermaid validation + Python verification sandbox, hybrid RRF retrieval, multi-format exports, and 24-case golden eval suite.
