# ADR 0003: SQLite (WAL + FTS5 + sqlite-vec) as Single Embedded Store

## Status
Accepted

## Context
NoteForge Pro must run 100% offline on a single Windows machine with zero external database services, Docker containers, or admin setup overhead, while supporting multi-user isolation, keyword search, dense vector similarity, durable event logs, trace spans, and hash-chained audit logs.

## Decision
Use **SQLite in WAL mode** with **FTS5** (`porter unicode61` BM25) and **`sqlite-vec`** (automatic fallback to stored float32 arrays + NumPy cosine similarity). Scope every user row strictly by `user_id` via `UserRepository`.

## Consequences
- **Positive:** Zero external services, atomic single-file online backups, portable per-machine storage, fast BM25 + vector hybrid retrieval via RRF.
- **Negative:** Single-writer serialization; nested transactions on the same thread must be avoided (enforced by short per-operation context managers). Not intended for internet-scale multi-node writes.
