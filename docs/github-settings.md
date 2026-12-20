# GitHub Repository Settings (Paste Manually)

Set these in **GitHub → Repository → Settings** after pushing `docs/readme` and merging to `main`.

## Description (max 350 chars)
```text
Local, offline, multi-user AI study-notes studio powered by host Ollama & ComfyUI on a PostgreSQL 17 (FORCE RLS) + pgvector + Redis + MinIO Docker stack. Exports themed, print-ready PDFs with zero cloud APIs.
```

## Topics (10 suggested)
```text
local-llm
ollama
study-notes
pdf-generation
postgresql
pgvector
row-level-security
fastapi
docker-compose
privacy-first
```

## Social Preview Image
1. Open **Settings → General → Social preview → Edit → Upload an image**.
2. Upload [`docs/assets/social-preview.png`](assets/social-preview.png) (`1280×640`).

## Optional Video Upload (`demo.mp4`)
GitHub does not autoplay local `.mp4` files referenced by relative path inside `README.md`. To embed a high-quality video player manually:
1. Run `python scripts/make_readme_assets.py` (or grab `docs/assets/demo.mp4` locally).
2. Open the GitHub editor for `README.md` and drag `demo.mp4` into the Demo section so GitHub hosts it on its user-attachments CDN.

## Branch Protection
See [`BRANCH_PROTECTION.md`](BRANCH_PROTECTION.md) for recommended `main` protection rules.
