# Evaluation Suite & Release Governance

NoteForge Pro evaluates output quality across **40 golden cases** (`evals/golden/`) spanning DSA, AI/ML, system design, OS/DBMS/networks, math for ML, SQL, messy OCR text, tiny 3-word prompts, Hinglish, long 30-page sources, table-heavy, and code-heavy inputs.

Defects audited across 22 previously generated PDFs are cataloged in [`evals/failures.yaml`](../evals/failures.yaml) (`37` defects: `32` automatable by deterministic rules/tests, `5` requiring human review or vision inspection).

## Running Evals & Blind Rating Sheets
```bash
make eval       # deterministic 40-case mock suite (offline, fast)
make eval-live  # live local Ollama run

# Generate a 12-pair blind randomized A/B rating sheet (CSV + offline HTML)
python scripts/make_rating_sheet.py --out-dir evals/rating_sheets/phase6 --count 12 --seed 42

# Unblind submitted reviewer ratings back into Markdown
python scripts/make_rating_sheet.py --ingest rated.csv --key evals/rating_sheets/phase6/rating_key.json --out evals/rating_sheets/phase6/summary.md
```

## Metrics Tracked
`evals/metrics.py` and `evals/run.py` track:
- **Hard deterministic metrics:** `format_valid`, `required_section_coverage`, `mermaid_render_rate` (`diagram_render_success`), `katex_valid`, `code_verify_pass_rate`, `fact_coverage`, `groundedness`, `faithfulness`, `numeric_consistency` (`C3`), `redundancy`, `filler_per_100w`, `terminology_consistency`, `compression_ratio`, `rule_violations_per_page`, `layout_lint_score` (when PDF/HTML is provided), `image_acceptance_rate` (when a figures ledger is provided), and `quiz_validity`.
- **Resource & timing metrics:** `latency_total_s`, `stage_timings` (per-stage latency), `tokens_per_sec`, and `peak_vram_mib`.
- **Weak-evidence LLM judge:** `pairwise_judge_swapped()` in `evals/harness.py` runs both AB and BA orders with the local `qwen3.5:9b` model to detect position bias. Its output is explicitly marked weak evidence and never overrides deterministic hard metrics.

## Latest Live Results (`qwen3.5:9b`, Full Report: [`docs/phase7_report.md`](phase7_report.md))

### Full-40 Paired v2 (`evals/results/live_p7_full40_v2/paired_full40.json`, `N = 40` Identical Cases, Real PDFs)
| Metric | Baseline | Balanced (v2) | Δ Mean | 95% CI (Δ) | Imp / Tie / Worse |
| --- | ---: | ---: | ---: | ---: | :---: |
| `format_valid` | 0.775 | **0.950** | `+0.175 *` | `[+0.020, +0.330]` | 9 / 29 / 2 |
| `required_section_coverage` | 0.975 | **0.994** | `+0.019` | `[-0.008, +0.046]` | 4 / 35 / 1 |
| `code_verify_pass_rate` | 0.800 | **0.883** | `+0.083` | `[-0.031, +0.198]` | 6 / 32 / 2 |
| `fact_coverage` | **1.000** | 0.988 | `-0.013` | `[-0.037, +0.012]` | 0 / 39 / 1 |
| `groundedness` | 0.176 | **0.437** | `+0.260 *` | `[+0.205, +0.316]` | 36 / 2 / 2 |
| `faithfulness` | 0.176 | **0.452** | `+0.276 *` | `[+0.220, +0.331]` | 36 / 2 / 2 |
| `redundancy` | 0.010 | **0.000** | `-0.010 *` | `[-0.018, -0.003]` | 10 / 30 / 0 |
| `filler_per_100w` | 0.088 | **0.006** | `-0.082 *` | `[-0.103, -0.061]` | 34 / 5 / 1 |
| `rule_violations_per_page` | 1.284 | **1.257** | `-0.026` | `[-0.311, +0.259]` | 20 / 4 / 16 |
| `page_target_accuracy` | 0.158 | **0.971** | `+0.812 *` | `[+0.735, +0.890]` | 40 / 0 / 0 |
| `within_15pct` | 0.000 | **0.925** | `+0.925 *` | `[+0.842, +1.008]` | 37 / 3 / 0 |
| `latency_total_s` | **45.670** | 56.114 | `+10.444` | `[-0.879, +21.766]` | 11 / 0 / 29 |
| `s_per_page` | **10.313** | 26.580 | `+16.267 *` | `[+14.071, +18.464]` | 0 / 0 / 40 |

> `*` = 95% paired confidence interval excludes 0. **Strict publish gate:** `FAIL` solely on `fact_coverage: 1.000 → 0.988` (1 case: `tbl_02_sorting_comparison_table`). All 7 CS modes met the ≥80% page-target goal (`85.7%`–`100.0%`). **`staged_thorough` is marked Experimental** (`~211 s/case`, `code_verify=0.25`, `redundancy=0.182` on 2 diagnostic cases; do not use as default).

### Earlier Pre-Fix Full-40 & Subset Notes (Historical)
- Pre-fix `staged_balanced` (`evals/results/live_p7/summary_full40.json`): `format_valid=0.50`, `groundedness=0.49`, `within±15%=70.0%`.
- `staged_fast` 8-case subset (`tldr_cands=1`, synthetic-free live): `34.2 s/case`, `within±15%=75.0%` (not directly comparable to full-40 means).

## 40-Case Golden Mock Progression — Synthetic, Pipeline Checks Only (`evals/results/phase6_after.md`)
> **Note:** Mock runs use `mock_generate_for_case()` and are **synthetic, pipeline checks only** — they do not measure LLM prose quality. Judge quality only from live `qwen3.5:9b` runs below.
| Run ID | Prompt | Model | Cases | MD Valid | Mermaid | Code Verify | Page Acc | Grounded | Hit@3 | Rules/p | C3 OK | Comp | Quiz OK |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `mock_20261221_041149` | `v2.6.0-p6-evals` | `qwen3.5:9b (mock)` | 40 | 1.00 | 1.00 | 1.00 | 0.52 | 0.70 | 1.00 | 2.73 | 1.00 | 3.94 | 1.00 |
| `mock_20261221_035112` | `v2.2.0-p2-summarizer` | `qwen3.5:9b (mock)` | 40 | 1.00 | 1.00 | 1.00 | 0.52 | 0.70 | 1.00 | — | — | — | — |
| `mock_20261221_034731` | `v2.1.0-p1-rules` | `qwen3.5:9b (mock)` | 40 | 1.00 | 1.00 | 1.00 | 0.52 | 0.70 | 0.85 | — | — | — | — |
| `mock_20261221_034218` | `v2.0.0-p0-baseline` | `qwen3.5:9b (mock)` | 40 | 1.00 | 1.00 | 0.95 | 0.52 | 0.70 | 0.85 | — | — | — | — |
| `mock_20261220_122114` | `v2.0.0` | `qwen3.5:9b (mock)` | 24 | 1.00 | 1.00 | 1.00 | 0.58 | 0.69 | 0.96 | — | — | — | — |

Key measured deltas across the 40-case mock suite:
- **Code Verify:** `0.95` → **`1.00`** (fixed multi-line `# Expected Output:` parsing in `backend/verify/sandbox.py`).
- **Retrieval Hit@3:** `0.85` → **`1.00`** (structure-aware atomic chunking + lightweight stemming in `backend/retrieval/rrf.py`).
- **New diagnostic visibility (`Rules/p: 2.73`, `Comp: 3.94`):** exposes where `mock_generate_for_case` omits TL;DR bounds/fact tags and repeats source snippets across expected sections.

## Live Speed-Preset Measurements (`benchmarks/measured_results.json`)
Measured on `RTX 5060 Laptop GPU (8151 MiB VRAM), 31.3 GB RAM, Windows`, `qwen3.5:9b`, `dsa_binary_search`:

| Preset | Stages Enabled (`config/sampling.yaml`) | Total Latency | Peak VRAM | Repair Rounds |
| --- | --- | ---: | ---: | ---: |
| `single_shot_baseline` | Single-shot prompt | `21.67 s` | `6,768 MiB` | `0` |
| `staged_fast` | `extract`, `plan`, `write`, `validate`, `assemble` (`critique: none`) | `64.51 s` | `6,804 MiB` | `0` |
| `staged_balanced` | Adds `critique (on_warning)` + up to `2` `repair` rounds | `66.84 s` | `6,804 MiB` | `1` |
| `staged_thorough` | Adds `critique (always)` + `think_plan_critique: true` | _not yet measured live_ | _not yet measured live_ | — |

### Live A/B Run (`evals/results/ab_20261220_115657.json`, `dsa_binary_search`)
| Metric | Single-Shot Baseline | Staged Pipeline (`balanced`) | Delta |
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

**Publish gate on that 1-case run:** `FAIL` (`groundedness -0.023`, `filler_per_100w +0.195`).

## Release Gate Policy
Before promoting a prompt, sampling, rule, or renderer change to `main`:
1. **Hard-metric gate (`check_publish_gate()`):** zero regression across `format_valid`, `required_section_coverage`, `mermaid_render_rate`, `katex_valid`, `code_verify_pass_rate`, `fact_coverage`, `groundedness`, `terminology_consistency`, `redundancy`, `filler_per_100w` (plus optional `faithfulness`, `numeric_consistency`, `layout_lint_score`, `quiz_validity`, and `rule_violations_per_page` when present in both baseline and candidate).
2. **Rules & lint check:** zero `error`-severity rule findings (export blocked by `C3`, `L10`, etc.) on target fixtures.
3. **Visual regression approval:** review rendered theme/profile contact sheets and confirm `L10` (`>= 8.0 pt` minimum font) and grayscale contrast pass.
4. **Human review (optional supplement):** generate and ingest a 12-pair blind sheet (`scripts/make_rating_sheet.py`) whenever tuning summarization or writing prompts.
5. **CI green:** `backend-lint-type-test`, `frontend-build-audit`, and `docker-security-and-sbom` all pass on GitHub Actions.

## Known Weak Spots
- `mock` `page_target_accuracy` (`0.52`) and `compression_ratio` (`3.94`) reflect synthetic word pacing in `mock_generate_for_case`, not real LLM length control.
- Live Ollama A/B coverage is still `1` case (`dsa_binary_search`), and `thorough` preset live latency has not been measured yet.
- 9B local LLM judge output is weak evidence and should not substitute for deterministic checks or blind human ratings.
