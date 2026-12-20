"""Validate all 7 GitHub-compatible Mermaid architecture diagrams offline and export SVGs to docs/diagrams/."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIAG_DIR = ROOT / "docs" / "diagrams"

DIAGRAMS: dict[str, str] = {
    "a-system-context": """flowchart LR
    U["User Browser (/app)"] --> P["Caddy Proxy (127.0.0.1:8080)"]
    A["Admin Browser (/admin)"] --> P
    P --> APP["FastAPI App (app)"]
    APP --> PG["PostgreSQL 17 + pgvector (FORCE RLS)"]
    APP --> RD["Redis (DB 0 Cache / DB 1 Queue)"]
    APP --> MO["MinIO (Private S3 Bucket)"]
    APP --> WK["Pipeline Worker (worker)"]
    APP --> PW["Playwright Chromium (--disable-gpu)"]
    WK --> PG
    WK --> RD
    WK --> MO
    WK --> OL["Host Ollama (qwen3.5:9b + nomic-embed-text)"]
    WK --> CF["Host ComfyUI (Optional FLUX.2 Klein 4B)"]
    APP --> OL
""",
    "b-container-view": """flowchart TB
    subgraph HOST["Host Machine (Windows / WSL2)"]
      OL["Ollama :11434"]
      CF["ComfyUI :8188 (optional)"]
    end
    subgraph EDGE["edge network (127.0.0.1 only)"]
      PX["proxy (Caddy :8080)"]
      TLS["caddy-tls (profile: tls)"]
      PGA["pgadmin (profile: tools)"]
      GRF["grafana (profile: obs)"]
    end
    subgraph BACKEND["backend network (internal: true)"]
      DB["db (pgvector/pgvector:pg17) - vol: pg_data"]
      RD["redis (DB 0 LRU / DB 1 queue) - vol: redis_data"]
      MO["minio (private bucket) - vol: minio_data"]
      MIG["migrate (one-shot Alembic)"]
      BK["backup (pg_dump + MinIO mirror)"]
      PROM["prometheus / loki / otel (profile: obs)"]
      APP["app (FastAPI + static SPAs)"]
      WK["worker (GPU scheduler)"]
      TR["test-runner (profile: test, noteforge_test)"]
    end
    PX --> APP
    APP --> DB
    APP --> RD
    APP --> MO
    WK --> DB
    WK --> RD
    WK --> MO
    MIG --> DB
    MIG --> MO
    BK --> DB
    BK --> MO
    APP -. "host_ai bridge" .-> OL
    WK -. "host_ai bridge" .-> OL
    WK -. "host_ai bridge" .-> CF
""",
    "c-generation-sequence": """sequenceDiagram
    participant U as User UI
    participant A as FastAPI App
    participant G as GPU Scheduler
    participant O as Host Ollama
    participant C as Host ComfyUI
    participant P as Playwright CPU
    participant M as MinIO + Postgres

    U->>A: POST /api/pipeline/run (request_id)
    A->>A: Analyze + Advisor (clarify if <15 words)
    A->>G: Request inference slot
    G->>O: Extract facts & Plan outline
    O-->>A: JSON facts + sections + image slots
    loop Each section (SSE stream)
      A->>O: Write section (non-thinking, temp 0.7)
      O-->>U: stream tokens + stage timestamps
    end
    A->>A: Validate Mermaid, Python sandbox, provenance
    opt Image slots planned
      G->>O: Unload LLM (keep_alive=0)
      G->>C: Generate 3 candidates/slot + QA checks
      C-->>G: Free VRAM
      G->>O: Reload only if Thorough/later LLM stage
    end
    A->>P: Render PDF (--disable-gpu) + PDF Lint
    A->>M: Store PDF + metadata + job events (FORCE RLS)
    A-->>U: event: done (page_count, stages)
""",
    "d-gpu-scheduler-state": """stateDiagram-v2
    [*] --> Idle
    Idle --> LLMLoaded : Q&A (P0) > Edit (P1) > Generate (P2)
    LLMLoaded --> LLMLoaded : Serve queued LLM job by priority
    LLMLoaded --> UnloadingLLM : Image job (P3) & low free VRAM
    UnloadingLLM --> ImageGen : keep_alive=0 verified
    ImageGen --> FreeingComfy : Candidates scored & saved
    FreeingComfy --> Idle : Fast preset / queue empty
    FreeingComfy --> ReloadingLLM : Balanced/Thorough stage pending
    ReloadingLLM --> LLMLoaded : Model warm
    LLMLoaded --> Idle : Auto-offload complete
""",
    "e-er-diagram": """erDiagram
    USERS ||--o{ SESSIONS : "has (RLS)"
    USERS ||--o{ RECOVERY_CODES : "has (RLS)"
    USERS ||--o{ PROJECTS : "owns (RLS)"
    USERS ||--o{ PREFERENCES : "stores (RLS)"
    USERS ||--o| QUOTAS : "limited by (RLS)"
    PROJECTS ||--|| DOCUMENTS : "has (RLS)"
    PROJECTS ||--o{ VERSIONS : "tracks (RLS)"
    PROJECTS ||--o{ MESSAGES : "logs (RLS)"
    PROJECTS ||--o{ SOURCES : "attaches (RLS)"
    PROJECTS ||--o{ CHUNKS : "indexes tsv+vec (RLS)"
    PROJECTS ||--o{ FACTS : "extracts (RLS)"
    PROJECTS ||--o{ DOCUMENT_PAGES : "splits (RLS)"
    PROJECTS ||--o{ FIGURES : "records ledger (RLS)"
    PROJECTS ||--o{ JOBS : "runs (RLS)"
    PROJECTS ||--o{ OBJECTS : "stores keys (RLS)"
    JOBS ||--o{ JOB_EVENTS : "appends (RLS)"
    ADMINS ||--o{ SESSIONS : "separate nf_admin"
    ADMINS ||--o{ INVITES : "issues"
    ADMINS ||--o{ ADMIN_NOTIFICATIONS : "reads"
    AUDIT_LOG {
      bigserial id PK
      varchar actor_type
      varchar action
      varchar prev_hash
      varchar entry_hash
    }
    SETTINGS {
      uuid id PK
      varchar key
      int version
    }
    EVAL_RUNS {
      uuid id PK
      varchar suite_name
      jsonb metrics
      bool passed
    }
""",
    "f-auth-admin-lifecycle": """flowchart TB
    subgraph USER["User Plane (nf_user cookie, Path=/)"]
      US["/signup (always normal user)"] --> UL["/login (password + recovery codes)"]
      UL --> UAPP["/app (RLS app.current_user_id)"]
    end
    subgraph ADMIN["Admin Plane (nf_admin cookie, Path=/admin)"]
      EB["Env bootstrap (1 owner if 0 admins)"] --> FL["First login: force pw change + TOTP QR"]
      FL --> AC["/admin console (admin_meta_* views only)"]
      AC --> INV["Owner invites admin (step-up re-auth)"]
      INV --> PEN["Invitee sets pw + TOTP -> PENDING"]
      PEN --> APR["Second admin approves -> ACTIVE"]
      APR --> AC
    end
    US -. "fails generically" .-> AC
    EB -. "fails generically" .-> UL
""",
    "g-privacy-data-flow": """flowchart LR
    subgraph LOCAL["100% On-Machine Boundary"]
      SRC["User Uploads / Handwriting / Code"] --> APP["FastAPI + Worker"]
      APP --> PG["PostgreSQL 17 (RLS per user_id)"]
      APP --> MO["MinIO Private Bucket (60s presign)"]
      APP --> OL["Host Ollama (inference only)"]
      APP --> CF["Host ComfyUI (optional images)"]
      PG --> META["admin_meta_* views (IDs, counts, sizes only)"]
      META --> ADM["Admin Console (zero content columns)"]
    end
    OUT["Optional Outbound: Manual Model Pull"] -. "explicit opt-in only" .-> OL
""",
}


def export_and_validate() -> None:
    DIAG_DIR.mkdir(parents=True, exist_ok=True)
    for name, code in DIAGRAMS.items():
        (DIAG_DIR / f"{name}.mmd").write_text(code.strip() + "\n", encoding="utf-8")

    mermaid_js = ROOT / "frontend" / "node_modules" / "mermaid" / "dist" / "mermaid.min.js"
    if not mermaid_js.is_file():
        print("ERROR: mermaid.min.js not found at", mermaid_js, file=sys.stderr)
        sys.exit(2)

    from playwright.sync_api import sync_playwright

    items = [{"name": k, "code": v.strip()} for k, v in DIAGRAMS.items()]
    html = (
        "<!doctype html><html><head><meta charset='utf-8'></head>"
        "<body style='margin:0;background:#FBF9F4;font-family:Inter,sans-serif'>"
        "<div id='out'></div>"
        f"<script>{mermaid_js.read_text(encoding='utf-8')}</script>"
        "<script>mermaid.initialize({startOnLoad:false, theme:'base', securityLevel:'loose', "
        "themeVariables:{background:'#FBF9F4', primaryColor:'#EFECE4', primaryTextColor:'#1B2433', "
        "primaryBorderColor:'#2B3A67', lineColor:'#2B3A67', secondaryColor:'#E7EEF6', tertiaryColor:'#FAF4EE'}});</script>"
        "</body></html>"
    )
    failures: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--disable-gpu", "--no-sandbox"])
        try:
            page = browser.new_page(viewport={"width": 1400, "height": 900})
            page.set_content(html, wait_until="load")
            for item in items:
                res = page.evaluate(
                    """async ({name, code}) => {
                        try {
                            await mermaid.parse(code);
                            const { svg } = await mermaid.render('svg_' + name.replace(/[^a-z0-9]/gi, '_'), code);
                            return { ok: true, svg };
                        } catch (e) {
                            return { ok: false, error: String(e) };
                        }
                    }""",
                    item,
                )
                if not res["ok"]:
                    failures.append(f"{item['name']}: {res['error']}")
                else:
                    svg = res["svg"]
                    vm = re.search(r'viewBox="([^"]+)"', svg)
                    if vm:
                        parts = vm.group(1).split()
                        if len(parts) == 4:
                            vx, vy, vw, vh = parts
                            bg = f'<rect x="{vx}" y="{vy}" width="{vw}" height="{vh}" rx="12" fill="#FBF9F4"/>'
                            svg = re.sub(r"(<svg\b[^>]*>)", rf"\1{bg}", svg, count=1)
                    out_svg = DIAG_DIR / f"{item['name']}.svg"
                    out_svg.write_text(svg + "\n", encoding="utf-8")
                    print(f"OK {out_svg.relative_to(ROOT)} ({len(svg)} bytes)")
        finally:
            browser.close()

    if failures:
        print("MERMAID FAILURES:", json.dumps(failures, indent=2), file=sys.stderr)
        sys.exit(1)
    print(f"Validated & exported {len(DIAGRAMS)}/{len(DIAGRAMS)} diagrams.")


if __name__ == "__main__":
    export_and_validate()
