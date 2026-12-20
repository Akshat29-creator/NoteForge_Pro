# NoteForge Pro — Measured Benchmarks

Hardware: `RTX 5060 Laptop GPU (8151 MiB VRAM), 31.3 GB RAM, Windows`

## PDF Rendering (Playwright Chromium `--disable-gpu`, 0 MB VRAM)
| Theme | Pages | Total Time | Time / Page | PDF Size |
|---|---:|---:|---:|---:|
| `codex` | 2 | 0.716s | 0.358s | 110.4 KB |
| `codex_print` | 2 | 0.632s | 0.316s | 98.3 KB |
| `parchment` | 2 | 0.639s | 0.319s | 93.6 KB |
| `blueprint` | 2 | 0.620s | 0.310s | 137.7 KB |

## LLM Generation (`qwen3.5:9b`, `dsa_binary_search` golden case)
| Mode / Preset | Total Time | Steady VRAM | Repair Rounds |
|---|---:|---:|---:|
| Single-shot baseline | 21.67 s | 6,768 MiB / 8,151 MiB | 0 |
| Staged (`fast`) | 64.51 s | 6,804 MiB / 8,151 MiB | 0 |
| Staged (`balanced`) | 66.84 s | 6,804 MiB / 8,151 MiB | 1 |

> Steady idle VRAM with Ollama model unloaded: `305 MiB / 8,151 MiB`. `tok/s` varies by prompt size and thermal state; run `python evals/run.py --mode live` to capture fresh per-run `tok/s`.
