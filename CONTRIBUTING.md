# Contributing to NoteForge Pro

Thanks for helping improve NoteForge Pro.

## Ground Rules
- Never commit `.env`, database files, backups, API keys, passwords, or personal notes.
- Keep NoteForge Pro 100% local-first: do not introduce cloud API calls, CDNs, or telemetry.
- Prefer deterministic checks (parsers, validators, schema checks) over prompt wording where a rule can be enforced in code.
- Keep PDF/Playwright rendering CPU-only (`--disable-gpu`) so browser rendering never competes with local GPU inference.

## Local Setup & Workflow
1. Copy/generate environment: `python scripts/init_env.py`
2. Start the stack: `docker compose up -d --build --wait`
3. Create a branch from `main` (for example `feat/short-name` or `fix/short-name`).
4. Make focused changes with tests.

## Required Checks Before Opening a Pull Request
- Isolated test suite (never touches live DB/bucket/Redis DB 0–1):
  ```bash
  docker compose --profile test run --rm test-runner
  ```
- README & docs integrity checker (when modifying docs, configs, or assets):
  ```bash
  python scripts/check_readme.py
  ```
- Secret scan: run `gitleaks` or confirm no `.env` values appear in staged diffs.

## Pull Request Notes
- Describe what changed, why, and how it was tested.
- Include before/after screenshots for UI or PDF rendering changes.
- Update `docs/` and `THIRD_PARTY_NOTICES.md` when adding dependencies or changing configuration.
