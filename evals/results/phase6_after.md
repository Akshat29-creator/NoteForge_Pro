# NoteForge Pro — Evaluation Report

Comparing stored runs across prompt versions, models, and speed presets.

| Run ID | Prompt | Model | Preset | Cases | MD Valid | Mermaid | Code Verify | Page Acc | Grounded | Hit@3 | Rules/p | C3 OK | Comp | Quiz OK | Avg Latency | tok/s |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `mock_20261221_041149` | `v2.6.0-p6-evals` | `qwen3.5:9b (mock)` | `balanced` | 40 | 1.00 | 1.00 | 1.00 | 0.52 | 0.70 | 1.00 | 2.73 | 1.00 | 3.94 | 1.00 | 0.00s | 28040.0 |
| `mock_20261221_035112` | `v2.2.0-p2-summarizer` | `qwen3.5:9b (mock)` | `balanced` | 40 | 1.00 | 1.00 | 1.00 | 0.52 | 0.70 | 1.00 | — | — | — | — | 0.00s | 28040.0 |
| `mock_20261221_034731` | `v2.1.0-p1-rules` | `qwen3.5:9b (mock)` | `balanced` | 40 | 1.00 | 1.00 | 1.00 | 0.52 | 0.70 | 0.85 | — | — | — | — | 0.00s | 28040.0 |
| `mock_20261221_034218` | `v2.0.0-p0-baseline` | `qwen3.5:9b (mock)` | `balanced` | 40 | 1.00 | 1.00 | 0.95 | 0.52 | 0.70 | 0.85 | — | — | — | — | 0.00s | 28040.0 |
| `mock_20261220_122114` | `v2.0.0` | `qwen3.5:9b (mock)` | `balanced` | 24 | 1.00 | 1.00 | 1.00 | 0.58 | 0.69 | 0.96 | — | — | — | — | 0.00s | 19150.0 |

> Note: Groundedness uses a deterministic lexical/fact matcher by default. When `--judge` is enabled, the local 9B LLM judge is flagged as weaker evidence than deterministic checks.
