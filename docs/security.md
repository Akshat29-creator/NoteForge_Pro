# Security Controls

This page summarizes implemented defenses and links to [`threat-model.md`](threat-model.md) and [`../SECURITY.md`](../SECURITY.md).

## Key Controls
1. **Separate user & admin planes:** distinct tables (`users` vs `admins`), endpoints (`/login` vs `/admin/login`), cookies (`nf_user` `Path=/` vs `nf_admin` `Path=/admin`), CSRF secrets, and rate-limit buckets.
2. **PostgreSQL Row-Level Security (`FORCE RLS`):** 19 per-user tables enforce `user_id = current_setting('app.current_user_id')::uuid`. The runtime role (`noteforge_app`) owns zero tables and has `NOSUPERUSER NOBYPASSRLS`.
3. **Metadata-only admin boundary:** admin console queries run through `noteforge_admin_meta`, which has access solely to `admin_meta_*` views (zero titles, filenames, prompts, messages, or note text).
4. **Password hashing & MFA:** Argon2id hashing, minimum 10-character policy with common-password rejection, one-time recovery codes for users, mandatory TOTP + 10 backup codes + step-up re-auth for admins.
5. **Append-only hash-chained audit log:** PostgreSQL triggers block `UPDATE` and `DELETE` on `audit_log`; `verify` recomputes `prev_hash -> entry_hash` chains.
6. **Upload hardening & prompt-injection isolation:** size/page/type-sniffing/zip-bomb limits, safe filenames, control-char stripping, delimited `<source_facts>` wrappers escaping spoofed closing tags, SSRF guard on disabled-by-default URL fetching.
7. **Python verification sandbox:** isolated subprocess in a temp directory with timeout and restricted scope — labeled explicitly as **"restricted sandbox, for your own notes only."**
8. **Env-only secrets:** `ADMIN_FERNET_KEY` and `ADMIN_CSRF_SECRET` load strictly from environment variables (zero `.admin_*` disk files).
9. **Security headers & local bind:** strict CSP (`script-src 'self'`, `frame-ancestors 'none'`), `X-Content-Type-Options: nosniff`, `Referrer-Policy`, default bind `127.0.0.1:8080`.
