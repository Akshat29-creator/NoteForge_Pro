# ADR 0002: FastAPI + Server-Sent Events (SSE) Over WebSockets

## Status
Accepted

## Context
NoteForge Pro streams tokens, pipeline stage transitions, queue wait updates, and durable event replay from Python (FastAPI) to React across localhost (and optional LAN HTTP). Bidirectional messaging is unnecessary because user edits, cancels, and settings mutations are discrete HTTP requests with CSRF protection.

## Decision
Use **FastAPI + SSE (`text/event-stream`)** with `Last-Event-ID` replay backed by `job_events` in SQLite.

## Consequences
- **Positive:** Native browser `EventSource` reconnection with `Last-Event-ID`, clean CSRF/cookie semantics, trivial proxy/dev-server behavior, easy curl/pytest verification.
- **Negative:** One HTTP stream per active job (negligible for local/small-team concurrency); cancellation goes over a separate `POST /cancel` call.
