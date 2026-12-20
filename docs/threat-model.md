# NoteForge Pro — Threat Model

**Scope:** Local Windows multi-user AI study-notes studio (`127.0.0.1:8000` default; optional LAN mode).  
**Last updated:** 2026-12-20

## 1. Assets
- User accounts, passwords (`argon2id`), recovery codes, and session cookies (`nf_user`).
- Isolated admin accounts, TOTP secrets (Fernet-encrypted), backup codes, invite codes, and admin sessions (`nf_admin`, `Path=/admin`).
- Per-user uploaded source files, OCR transcripts, notes, generated PDFs, and caches under `data/users/<user_id>/`.
- Append-only SHA-256 hash-chained admin audit log (`admin_audit_log`).
- Host GPU/CPU/filesystem integrity (especially when running Python code verification).

## 2. Trust Boundaries
1. **Browser → FastAPI (`127.0.0.1` or optional LAN):** Untrusted HTTP input, CSRF tokens, cookies.
2. **Public User App → Admin Console:** Strict separate tables, cookies (`nf_user` vs `nf_admin`), CSRF secrets, rate-limit buckets, and protected `dist-admin/` static bundle.
3. **Uploaded Documents / Images / OCR → Local LLM Prompt:** Completely untrusted data. Never merged into system prompts; sanitized and wrapped inside `<source_data>` / `<source_facts>` delimiters.
4. **LLM-Generated Python Code → Sandbox Subprocess:** Host execution boundary.
5. **App → External Network:** Offline by default (URL fetcher OFF, model pulls owner-gated).

## 3. Threats & Mitigations
| Threat | Mitigation |
|---|---|
| Cross-user data access (IDOR) | Every query goes through `UserRepository(db, user_id)`; FTS5, vector tables, SSE streams, and file paths all enforce `user_id`. |
| Auth mixing / privilege escalation | Separate tables/cookies/sessions/CSRF for users vs admins; loopback-only `/admin/setup` bootstrap; dual-control invite approval; last-owner protection; step-up re-auth for destructive ops. |
| CSRF & clickjacking | `X-CSRF-Token` / `X-Admin-CSRF`, `Origin` check, `SameSite=Lax`, `HttpOnly`, `CSP` (`frame-ancestors 'none'`), `X-Frame-Options: DENY`. |
| Prompt injection (text, hidden PDF text, OCR text) | Control/bidi char stripping, tag escaping, explicit `<source_data>` delimiters, hard-rule echo at end of prompt, regression fixtures in `tests/fixtures/injection/`. |
| Malicious uploads (exe spoof, path traversal, zip bomb, huge PDF) | Magic-byte sniffing, PE/ELF block, filename sanitizer, `resolve_user_path` traversal guard, ZIP uncompressed/ratio/entry checks, 50 MB / 150-page limits. |
| SSRF (if URL fetcher enabled) | Disabled by default; `validate_fetch_url` restricts schemes to `http`/`https`, enforces host allowlist, and blocks loopback/RFC1918/link-local/metadata IPs after DNS resolution. |
| Brute force / credential stuffing | Per-account + per-IP rate limiting and temporary lockout (stricter for admins); constant-time comparisons; generic errors. |
| Audit log tampering | Append-only SHA-256 hash chain with `/admin/api/audit/verify`. |
| GPU exhaustion / DoS | Single-slot `GpuScheduler` with priority queue, per-user pending limit, VRAM safety margin, OOM backoff ladder, and pause/lockdown controls. |

## 4. Known Gaps (Honest Assessment)
- **Python code sandbox is NOT a full VM/container:** Runs in a restricted subprocess (temp dir, 5 s timeout, Windows Job Object 256 MB cap, AST import guard, disabled `open()`). Labelled honestly in UI as `"restricted sandbox, for your own notes only"`.
- **LAN mode HTTP:** Default LAN binding uses plain HTTP unless the user fronts it with a reverse proxy providing TLS; cookies only carry `Secure` over HTTPS.
- **No OS keyring by default:** Admin TOTP encryption key lives in local app state/env unless configured via environment variable; local filesystem compromise equals host compromise.
- **Small local LLM injection resilience:** Delimiter wrapping reduces prompt injection risk, but 9B models cannot mathematically guarantee immunity against adversarial inputs.
- **PDF/HTML preview CSP:** `/api/export/pdf/preview-html` requires `'unsafe-inline'` scripts inside its sandboxed same-origin iframe to execute bundled Mermaid/KaTeX rendering.
