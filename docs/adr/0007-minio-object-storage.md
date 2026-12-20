# ADR 0007: MinIO Private S3 Object Storage

- **Status:** Accepted
- **Date:** 2026-12-20

## Context
Storing uploaded PDFs, extracted images, generated figures, and exported PDFs on local container disks breaks horizontal/worker separation, complicates backups, and makes cross-user path isolation brittle.

## Decision
Use a private MinIO bucket (`noteforge-files`) on the internal `backend` network. Every object key is prefixed `<user_id>/<project_id>/<uuid>`, metadata lives in PostgreSQL (`objects` under `FORCE RLS`), downloads require ownership checks, and browser links use short-lived presigned URLs (`60 s`). Temporary objects under `tmp/` expire via a bucket lifecycle rule.

## Consequences
- Clean separation between stateless `app`/`worker` containers and binary storage.
- `pgsty/minio` runs MinIO server (**AGPL-3.0**) as an unmodified external container over the S3 HTTP API; noted in `THIRD_PARTY_NOTICES.md`.
