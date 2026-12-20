# Frequently Asked Questions

**Does NoteForge Pro send any notes to the cloud?**
No. Inference runs against host Ollama (and optional ComfyUI), PDF export runs locally in headless Chromium (`--disable-gpu`), and all assets/fonts/JS are bundled offline. The only outbound request is a manual model pull.

**Why does Docker Desktop show high memory usage?**
WSL2 dynamically caches Linux page cache up to its configured VM limit. Set `memory=12GB` under `[wsl2]` in `%UserProfile%\.wslconfig` and run `wsl --shutdown` so Docker leaves memory headroom for host Ollama.

**Why run Ollama on the host instead of inside Docker?**
Host Ollama shares Windows GPU drivers cleanly, avoids duplicate multi-GB model volumes, and lets users manage models directly with `ollama pull`. An opt-in `ollama` Compose profile is still provided.

**Why are user and admin accounts completely separate?**
Separating `users` and `admins` (tables, cookies, paths, CSRF secrets, and DB roles) ensures a compromised user session or cookie bug can never escalate to `/admin`, and the admin DB role physically cannot query content tables.

**Can I run NoteForge Pro without ComfyUI?**
Yes. Set image mode to `off` (default Balanced skips images when ComfyUI is offline) and everything else works with zero degradation.

**Are AI models bundled in this repository?**
No. Download `qwen3.5:9b` and `nomic-embed-text` via Ollama, and `FLUX.2 [klein] 4B` separately if using ComfyUI. All three are Apache-2.0 licensed.

**Is the Python verification sandbox safe for untrusted code?**
No. It is a restricted subprocess (temp dir, timeout, no intentional network) intended **for your own notes only**.

**Can I migrate back to SQLite?**
No — legacy SQLite modules were removed after migrating the suite to PostgreSQL 17 + `FORCE RLS`.
