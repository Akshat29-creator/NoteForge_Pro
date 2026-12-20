<# NoteForge Pro — Windows PowerShell task runner (mirrors Makefile) #>
param(
    [Parameter(Position = 0)]
    [ValidateSet("up", "down", "logs", "migrate", "seed-demo", "reset", "reset-demo", "backup", "restore", "test", "lint", "typecheck", "eval", "scrub-admin-password", "obs-up", "clean-repo")]
    [string]$Task = "up"
)

$ErrorActionPreference = "Stop"

switch ($Task) {
    "up"                   { docker compose up -d --build }
    "down"                 { docker compose down }
    "logs"                 { docker compose logs -f --tail=100 app worker proxy }
    "migrate"              { docker compose run --rm migrate }
    "seed-demo"            { docker compose exec app python scripts/seed_demo.py --demo }
    "reset"                { python scripts/reset_all.py }
    "reset-demo"           { python scripts/reset_all.py --demo }
    "backup"               { docker compose exec backup /usr/local/bin/backup.sh --once }
    "restore"              { python scripts/backup_restore_test.py }
    "test"                 { python -m pytest tests/unit -q }
    "lint"                 { python -m ruff check backend worker evals tests/unit scripts }
    "typecheck"            { python -m mypy backend }
    "eval"                 { python evals/run.py --mode mock }
    "scrub-admin-password" { python scripts/scrub_admin_password.py }
    "obs-up"               { docker compose --profile obs up -d }
    "clean-repo"           { python scripts/clean_repo.py }
}
