# ADR 0008: PostgreSQL 17, pgvector, and FORCE RLS

- **Status:** Accepted (supersedes ADR 0003)
- **Date:** 2026-12-20

## Context
SQLite WAL + FTS5 worked for single-user prototyping, but multi-user concurrency across separate `app` and `worker` containers, durable job logging, and hard tenant isolation required database-enforced boundaries.

## Decision
Replace SQLite completely with PostgreSQL 17 + `pgvector` via async SQLAlchemy and Alembic (`0001`–`0003`):
- Enable and **FORCE** Row-Level Security on 19 per-user tables keyed on `app.current_user_id`.
- Run the app as non-owner `noteforge_app` (`NOSUPERUSER NOBYPASSRLS`) and the admin console metadata queries as `noteforge_admin_meta` (views only, zero content columns).
- Combine generated `search_tsv` GIN full-text search with HNSW `pgvector` cosine search via Reciprocal Rank Fusion.
- Fail startup immediately if PostgreSQL, Redis, MinIO, or env-only secrets are missing (no silent SQLite fallback).

## Consequences
- Cross-user reads fail even under raw SQL issued through the app role.
- Legacy SQLite modules were deleted cleanly once all unit/integration tests moved to isolated `noteforge_test`.
