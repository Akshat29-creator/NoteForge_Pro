# ADR 0006: Isolated Admin Authentication & Dual-Control Lifecycle

## Status
Accepted

## Context
Supporting multiple local users introduces an admin surface (quotas, backups, queue control, lockdown). Sharing user sessions or exposing admin signup on public pages creates high privilege-escalation risk and blurs privacy boundaries.

## Decision
Isolate Admin auth completely: separate tables (`admin_accounts`, `admin_sessions`), cookies (`nf_admin` `Path=/admin` vs `nf_user` `Path=/`), CSRF secrets, rate-limit buckets, and protected static bundle (`dist-admin/` gated behind `nf_admin`). Enforce loopback-only first-run bootstrap, mandatory offline TOTP, dual-control approval, last-owner protection, step-up re-auth, append-only SHA-256 hash-chained audit logs, and metadata-only privacy boundaries.

## Consequences
- **Positive:** User sessions can never escalate to admin; admin pages cannot accidentally leak note content; tampering breaks the audit hash chain.
- **Negative:** A person who uses both portals must maintain two separate accounts and authenticate with TOTP in `/admin/login`.
