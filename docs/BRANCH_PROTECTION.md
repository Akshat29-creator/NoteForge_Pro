# Branch Protection & Supply-Chain Notes

Recommended GitHub repository settings for `main`:

1. **Require pull request before merging** (1+ approving review, dismiss stale approvals on new commits).
2. **Require status checks to pass before merging**:
   - `backend-lint-type-test`
   - `frontend-build-audit`
   - `docker-security-and-sbom`
3. **Require linear history** and **block force pushes / deletions**.
4. **Secret scanning & push protection** enabled.
5. **Dependabot alerts + grouped weekly updates** (`.github/dependabot.yml`).
6. **License check**: Keep `pip-licenses` in CI (`pymupdf` and `ebooklib` have been removed; only `psycopg` is weak-copyleft `LGPL-3.0-only`). See `THIRD_PARTY_NOTICES.md`.
