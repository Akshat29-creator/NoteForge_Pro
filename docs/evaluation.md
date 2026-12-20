# Evaluation Suite

NoteForge Pro evaluates output quality across **24 golden cases** (`evals/golden/`) spanning DSA, AI/ML, system design, CS theory, noisy OCR text, and Hinglish.

## Running Evals
```bash
make eval       # deterministic mock suite (offline, fast)
make eval-live  # live local Ollama run (6-case subset)
```

## Latest Measured Results

### Mock Suite (`evals/results/eval_report.md`)
| Run ID | Prompt | Model | Preset | Cases | MD Valid | Mermaid | Code Verify | Page Acc | Grounded | Hit@3 | tok/s |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `mock_20261220_122114` | `v2.0.0` | `qwen3.5:9b (mock)` | `balanced` | 24 | 1.00 | 1.00 | 1.00 | 0.58 | 0.69 | 0.96 | 19150.0 |

### Live A/B Run (`evals/results/ab_20261220_115657.json`, `qwen3.5:9b`, `dsa_binary_search`)
| Metric | Single-Shot Baseline | Staged Pipeline | Delta |
| --- | ---: | ---: | ---: |
| `format_valid` | 1.0 | 1.0 | 0.0 |
| `required_section_coverage` | 0.75 | 0.75 | 0.0 |
| `mermaid_render_rate` | 1.0 | 1.0 | 0.0 |
| `katex_valid` | 1.0 | 1.0 | 0.0 |
| `code_verify_pass_rate` | 1.0 | 1.0 | 0.0 |
| `fact_coverage` | 1.0 | 1.0 | 0.0 |
| `groundedness` | 0.833 | 0.81 | -0.023 |
| `redundancy` | 0.048 | 0.0 | -0.048 |
| `filler_per_100w` | 0.0 | 0.195 | +0.195 |
| `latency_total_s` | 28.658 | 66.836 | +38.178 |

**Publish gate:** `FAIL` on that single-case run due to `groundedness -0.023` and `filler_per_100w +0.195`. Staged generation eliminated redundancy (`0.048 → 0.0`) at the cost of higher latency. The pairwise 9B LLM judge is flagged as weak evidence; hard deterministic checks take precedence.

## Known Weak Spots
- Page-count accuracy on mock runs (`0.58`) reflects synthetic word lengths without real LLM pacing.
- Live A/B sample currently covers 1 case (`dsa_binary_search`); expand live runs across all 24 cases before tuning thresholds.
