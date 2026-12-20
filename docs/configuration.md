# Configuration Reference

## Environment Variables (`.env.example`)
Generate `.env` with `python scripts/init_env.py`. Never commit `.env`.

| Group | Variables | Purpose |
| --- | --- | --- |
| App & network | `APP_ENV`, `APP_HOST`, `APP_PORT`, `PROXY_BIND_ADDR`, `PROXY_PORT`, `LOG_LEVEL`, `ALLOWED_ORIGINS` | Runtime mode, loopback bind (`127.0.0.1:8080`), CORS allowlist |
| Security secrets | `SECRET_KEY`, `SESSION_PEPPER`, `ADMIN_CSRF_SECRET`, `ADMIN_FERNET_KEY`, `CONFIG_ENCRYPTION_KEY` | Env-only signing, hashing, and TOTP encryption keys (zero `.admin_*` disk files) |
| Bootstrap owner | `ADMIN_BOOTSTRAP_USERNAME`, `ADMIN_BOOTSTRAP_PASSWORD` | Seeds exactly one owner admin if zero admins exist; scrub password after first login |
| PostgreSQL 17 | `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_APP_USER`, `POSTGRES_APP_PASSWORD`, `POSTGRES_ADMIN_META_USER`, `POSTGRES_ADMIN_META_PASSWORD`, `DATABASE_URL`, `MIGRATION_DATABASE_URL`, `ADMIN_META_DATABASE_URL`, `DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `DB_STATEMENT_TIMEOUT_MS` | Separate owner, non-owner `NOBYPASSRLS` app role, and metadata-only admin role |
| Redis | `REDIS_PASSWORD`, `REDIS_CACHE_URL` (DB 0), `REDIS_QUEUE_URL` (DB 1) | Cache LRU separated from queue/SSE/locks |
| MinIO | `MINIO_ROOT_USER`, `MINIO_ROOT_PASSWORD`, `MINIO_ENDPOINT`, `MINIO_PUBLIC_ENDPOINT`, `MINIO_BUCKET`, `MINIO_TEMP_EXPIRY_DAYS`, `MINIO_PRESIGN_TTL_SECONDS`, `MINIO_CONSOLE_PORT` | Private bucket, lifecycle cleanup for `tmp/`, 60s presigned URLs |
| Host AI | `OLLAMA_URL`, `COMFY_URL`, `DEFAULT_MODEL`, `EMBED_MODEL`, `COMFYUI_ENABLED`, `COMFYUI_INSTALL_DIR` | Host Ollama (`:11434`), optional ComfyUI (`:8188`), default model names |
| Profiles | `PGADMIN_*`, `GRAFANA_*`, `PROMETHEUS_PORT`, `OTEL_EXPORTER_OTLP_ENDPOINT`, `OTEL_ENABLED` | Optional `tools` and `obs` profiles |
| Backups | `BACKUP_RETENTION_DAILY`, `BACKUP_RETENTION_WEEKLY`, `BACKUP_AGE_RECIPIENT`, `BACKUP_INTERVAL_SECONDS` | Retention policy and optional `age` encryption |

## YAML Configuration Files (`config/`)
| File | What It Controls |
| --- | --- |
| `config/length.yaml` | Length Advisor formulas (cheat sheet / standard / deep dive pages per topic, code/image/table additives, target tolerance %, auto-adjustment rules) |
| `config/design_rules.yaml` | Deterministic Auto Design Director rules mapping domain, ratios, medium (`screen`/`print`/`low-ink`), and layout to the 13 theme variants |
| `config/image_policy.yaml` | Image modes (`off`, `cover_only`, `balanced`, `rich`), budget formula, eligible vs forbidden section titles, minimum page spacing |
| `config/image_style.yaml` | Theme-derived style lock prompt template, positive no-text/no-logo constraints, dimension multiples, candidate count |
| `config/sampling.yaml` | Non-thinking writing defaults (`temperature >= 0.35`, `top_p`, `top_k`, `presence_penalty`), deep-think allowed stages, repetition limits |
| `config/style_rules.yaml` | Banned filler phrases, typography/callout rules, and terminology normalization defaults |
| `config/site.yaml` | Author identity, repository links, creator profile, and license string for the landing page |
