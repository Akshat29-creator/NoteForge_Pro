# NoteForge Pro — Evaluation Report

Comparing stored runs across prompt versions, models, and speed presets.

| Run ID | Prompt | Model | Preset | Cases | MD Valid | Mermaid | Code Verify | Page Acc | Grounded | Hit@3 | Avg Latency | tok/s |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `mock_20261220_122114` | `v2.0.0` | `qwen3.5:9b (mock)` | `balanced` | 24 | 1.00 | 1.00 | 1.00 | 0.58 | 0.69 | 0.96 | 0.00s | 19150.0 |

> Note: Groundedness uses a deterministic lexical/fact matcher by default. When `--judge` is enabled, the local 9B LLM judge is flagged as weaker evidence than deterministic checks.
