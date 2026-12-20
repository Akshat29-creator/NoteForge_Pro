# Installation & Troubleshooting

## Prerequisites
| Component | Requirement | Notes |
| --- | --- | --- |
| OS | Windows 10/11 with WSL2 (or Linux/macOS) | Default bind is `127.0.0.1:8080` |
| Container runtime | Docker Desktop (Compose v2) | Enable WSL2 backend |
| GPU | NVIDIA GPU, 8 GB VRAM recommended | Shared between Ollama and optional ComfyUI |
| RAM | 32 GB recommended | Set WSL2 cap to 12–16 GB in `.wslconfig` |
| Host LLM | Ollama running on host `:11434` | Pull `qwen3.5:9b` and `nomic-embed-text` |
| Host Images *(optional)* | ComfyUI on host `:8188` | Only needed for Illustrated mode / `FLUX.2 [klein] 4B` |

## Step-by-Step Setup
```bash
git clone https://github.com/Akshat29-creator/NoteForge_Pro.git
cd NoteForge_Pro
python scripts/init_env.py
docker compose up -d --build --wait
ollama pull qwen3.5:9b
ollama pull nomic-embed-text
```

1. Open `http://127.0.0.1:8080/admin/login` and sign in using `ADMIN_BOOTSTRAP_USERNAME` and `ADMIN_BOOTSTRAP_PASSWORD` from `.env`.
2. Complete the mandatory password change, TOTP QR enrollment, and save the 10 backup codes offline.
3. Scrub the bootstrap password: `python scripts/scrub_admin_password.py` (or `make scrub-admin-password`).
4. Open `http://127.0.0.1:8080/signup` to create a normal user account.

## Troubleshooting
| Symptom | Likely Cause | Fix |
| --- | --- | --- |
| Docker Desktop consumes most host RAM | Uncapped WSL2 VM | Add `memory=12GB` under `[wsl2]` in `%UserProfile%\.wslconfig`, then run `wsl --shutdown`. |
| Ollama unreachable from container | Ollama bound only to `127.0.0.1` | Set `OLLAMA_HOST=0.0.0.0:11434` and restrict port `11434` with Windows Firewall to the Docker subnet (see [`WSL2_OLLAMA_NETWORKING.md`](WSL2_OLLAMA_NETWORKING.md)). Do not expose to LAN. |
| CUDA out-of-memory during writing | Context too large for 8 GB VRAM | Lower `num_ctx` (4096–6144), set `OLLAMA_FLASH_ATTENTION=1` and `OLLAMA_KV_CACHE_TYPE=q8_0`, or let auto-backoff retry. |
| Port `8080` already in use | Another local service | Change `PROXY_PORT` in `.env` and restart `proxy`. |
| Missing glyphs / Devanagari tofu boxes | Font assets not rebuilt | Rebuild with `docker compose build --no-cache app` (bundles all 9 `@fontsource/*` packages + `fonts-noto-core`). |
| ComfyUI fails after LLM generation | Insufficient free VRAM | Enable auto-offload (`keep_alive=0` hand-off runs before ComfyUI batch); lower `candidates_per_slot` if needed. |
| Forgotten admin password | Lost password + backup codes | Run `docker compose run --rm app python -m noteforge.admin_cli reset-owner` on the host machine (audit-logged). |
| `pg_runtime` fails startup immediately | Postgres/Redis/MinIO down or `BYPASSRLS` role | Check `docker compose ps`, `docker compose logs migrate app`, and confirm `noteforge_app` is non-owner `NOBYPASSRLS`. |
