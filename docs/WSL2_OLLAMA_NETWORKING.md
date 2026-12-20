# WSL2 & Host Ollama Networking Guide (Windows)

## 1. WSL2 Memory Limit (`.wslconfig`)
Because Docker Desktop runs inside WSL2 and shares RAM with Windows + host Ollama (`32 GB` system RAM), set a sensible cap so Docker never starves Ollama or ComfyUI:

Create or edit `C:\Users\<you>\.wslconfig`:
```ini
[wsl2]
memory=12GB
processors=6
swap=4GB
```
*(12–16 GB is ideal on a 32 GB Windows machine. Apply with `wsl --shutdown` and restart Docker Desktop.)*

## 2. Host Ollama & ComfyUI Connectivity (`host.docker.internal`)
- Verified on this machine: containers on the `host_ai` bridge network reach `http://host.docker.internal:11434/api/tags` with **HTTP 200** while `db`, `redis`, and `minio` stay isolated on `backend` (`internal: true`).
- If a Windows update or firewall profile ever blocks `host.docker.internal:11434`:
  1. Do **NOT** expose port `11434` to your LAN.
  2. Set `OLLAMA_HOST=0.0.0.0:11434` only if paired with a **Windows Defender Firewall rule scoped strictly to the WSL/Docker subnet** (check via `ipconfig` for `vEthernet (WSL)`):
     ```powershell
     New-NetFirewallRule -DisplayName "Ollama Docker WSL Only" -Direction Inbound -Protocol TCP -LocalPort 11434 -RemoteAddress 172.16.0.0/12 -Action Allow
     New-NetFirewallRule -DisplayName "Ollama Block LAN" -Direction Inbound -Protocol TCP -LocalPort 11434 -RemoteAddress 192.168.0.0/16,10.0.0.0/8 -Action Block
     ```
  3. Restart Ollama. Keep ComfyUI (`8188`) on `127.0.0.1` or apply the same WSL-only rule.

## 3. Optional `obs` Profile Resource Cost
Enabling `--profile obs` adds Prometheus (`~256 MB`), Grafana (`~256 MB`), Loki (`~384 MB`), Alloy (`~192 MB`), and OTel Collector (`~128 MB`) — roughly **1.2 GB additional RAM**. Keep it OFF during heavy local LLM/image sessions unless actively diagnosing performance.
