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
6. **License note**: `pymupdf` (used in `backend/pdf/lint.py`) is **AGPL-3.0**. Keep this flagged in CI (`pip-licenses`). If distributing a closed-source commercial binary later, either obtain a commercial Artifex license or replace PyMuPDF rendering/bbox checks with `pypdf` + `pdfplumber`/Playwright.
