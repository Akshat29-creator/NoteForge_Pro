# NoteForge Pro — System Architecture

NoteForge Pro is a 100% local, offline, multi-user AI study-notes studio designed for consumer Windows hardware (8 GB VRAM GPU, 16–32 GB RAM).

```mermaid
flowchart TB
  subgraph Client["Browser (Offline Bundles — Zero CDNs)"]
    LAND["Landing / About (/ , /about)"]
    APP["User Studio (/app, /app/account)"]
    ADM["Isolated Admin Console (/admin/* — dist-admin)"]
    RUNS["Trace Waterfall (/runs)"]
  end

  subgraph API["FastAPI Server (127.0.0.1:8000)"]
    MW["SecurityHeadersMiddleware (CSP, CSRF, X-Request-ID, JSON logs, /metrics)"]
    AUTH["User Auth (nf_user Path=/) vs Admin Auth (nf_admin Path=/admin)"]
    UPLOAD["Upload Guard (size, pages, magic bytes, zip bomb, safe names)"]
    RET["Hybrid Retrieval (FTS5 BM25 + sqlite-vec/numpy + RRF)"]
    DUR["Durable Job Log (SQLite events, Last-Event-ID replay, stage cache)"]
    PIPE["Prompt Engine + Pipeline (EXTRACT→PLAN→WRITE→VALIDATE→CRITIQUE→REPAIR→ASSEMBLE)"]
    SCHED["GpuScheduler (1 slot, Q&A > Edit > Generate > Image, VRAM hand-off)"]
    OBS["Observability (SpanRecorder, Prometheus /metrics)"]
  end

  subgraph LocalEngines["Local Subprocesses & Storage"]
    DB[("SQLite WAL + FTS5 + sqlite-vec\n(data/noteforge.db)")]
    FILES[("data/users/<user_id>/")]
    OLL["Ollama (127.0.0.1:11434)\nqwen3.5:9b + nomic-embed-text"]
    COMFY["ComfyUI (Optional, 8188)\nFLUX.2 Klein"]
    PW["Playwright Chromium (--disable-gpu)\nKaTeX + Mermaid + PDF Export"]
    SB["Restricted Python Sandbox (5s, 256MB)"]
  end

  LAND --> API
  APP --> MW
  ADM --> AUTH
  RUNS --> OBS
  MW --> AUTH --> UPLOAD --> DB
  AUTH --> RET --> DB
  RET --> OLL
  AUTH --> DUR --> PIPE --> SCHED
  PIPE --> OBS --> DB
  PIPE --> SB
  SCHED --> OLL
  SCHED --> COMFY
  PIPE --> PW
  UPLOAD --> FILES
```

## Key Documents
- [Threat Model](threat-model.md)
- [Prompt Engine Architecture](PROMPT_ENGINE_ARCHITECTURE.md)
- [Benchmarks](BENCHMARKS.md)
- Architecture Decision Records: [0001](adr/0001-staged-generation-over-single-shot.md) · [0002](adr/0002-fastapi-sse-over-websockets.md) · [0003](adr/0003-sqlite-wal-fts5-and-vec.md) · [0004](adr/0004-playwright-chromium-for-pdf.md) · [0005](adr/0005-deterministic-design-director-and-validators.md) · [0006](adr/0006-isolated-admin-auth-and-dual-control.md)
