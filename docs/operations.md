# Operations & Runbook

## Common Commands
| Action | Make | PowerShell / Docker |
| --- | --- | --- |
| Start stack | `make up` | `docker compose up -d --build --wait` |
| Stop stack (keep volumes) | `make down` | `docker compose down` |
| Tail logs | `make logs` | `docker compose logs -f --tail=100 app worker proxy` |
| Run migrations | `make migrate` | `docker compose run --rm migrate` |
| Seed demo data | `make seed-demo` | `docker compose exec app python scripts/seed_demo.py --demo` |
| Dry-run reset (keep admins) | `make reset` | `docker compose run --rm --no-deps --entrypoint python -e PYTHONPATH=/app -v ./scripts:/app/scripts:ro migrate scripts/reset_all.py` |
| Run isolated tests | — | `docker compose --profile test run --rm test-runner` |
| Backup now | `make backup` | `docker compose exec backup /usr/local/bin/backup.sh --once` |
| Verify backup restore | `make restore` | `python scripts/backup_restore_test.py` |
| Scrub bootstrap password | `make scrub-admin-password` | `python scripts/scrub_admin_password.py` |
| Start observability profile | `make obs-up` | `docker compose --profile obs up -d` |
| Clean repo caches | `make clean-repo` | `python scripts/clean_repo.py` |

## Backup & Restore
- The `backup` container writes custom-format `pg_dump` archives and MinIO mirrors to `backups/` (retention: `7` daily, `4` weekly; optional `age` encryption via `BACKUP_AGE_RECIPIENT`).
- Manual `pg_dump`:
  ```bash
  docker compose exec -T db pg_dump -Fc -U noteforge_owner -d noteforge > backups/manual.dump
  ```
- Restore into a clean DB:
  ```bash
  docker compose exec -T db pg_restore --clean --if-exists -U noteforge_owner -d noteforge < backups/manual.dump
  ```

## Safe Reset (`keep admins` by default)
- `scripts/reset_all.py` **always defaults to DRY RUN**, preserves `admins`, admin `sessions`, and `audit_log` (appends `"system.reset"` and validates the hash chain), takes a `pg_dump` + MinIO manifest backup with SHA-256, and wipes users, projects, documents, jobs, job events, figures, objects, MinIO objects, and Redis DB `1`.
- Passing `--include-admins` is **refused** whenever `ADMIN_BOOTSTRAP_PASSWORD` is empty.
