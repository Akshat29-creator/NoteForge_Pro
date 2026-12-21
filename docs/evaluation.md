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

## Latest Live Results (`qwen3.5:9b`, Commit `b7e00b9`, Full Report: [`docs/phase7_report.md`](phase7_report.md))

### Frozen 40-Case Golden Sweep (`evals/results/live_p8_frozen40/paired_full40.json`, `N = 40`)
**Strict zero-tolerance publish gate:** **`PASS`** (zero regressions vs `single_shot_baseline`).

| Metric | Baseline | Balanced (Frozen P8) | Δ Mean | 95% CI (Δ) | Imp / Tie / Worse |
| --- | ---: | ---: | ---: | ---: | :---: |
| `format_valid` | 0.775 | **0.975** | `+0.200 *` | `[+0.056, +0.344]` | 9 / 30 / 1 |
| `required_section_coverage` | 0.975 | **1.000** | `+0.025 *` | `[+0.001, +0.049]` | 4 / 36 / 0 |
| `code_verify_pass_rate` | 0.800 | **0.887** | `+0.087` | `[-0.017, +0.192]` | 5 / 33 / 2 |
| `fact_coverage` | 1.000 | **1.000** | `+0.000` | `[+0.000, +0.000]` | 0 / 40 / 0 |
| `groundedness` | 0.176 | **0.412** | `+0.236 *` | `[+0.171, +0.300]` | 34 / 2 / 4 |
| `faithfulness` | 0.176 | **0.432** | `+0.256 *` | `[+0.190, +0.322]` | 34 / 1 / 5 |
| `redundancy` | 0.010 | **0.000** | `-0.010 *` | `[-0.018, -0.003]` | 10 / 30 / 0 |
| `filler_per_100w` | 0.088 | **0.000** | `-0.088 *` | `[-0.105, -0.071]` | 35 / 5 / 0 |
| `rule_violations_per_page` | 1.284 | **0.888** | `-0.396 *` | `[-0.688, -0.103]` | 25 / 2 / 13 |
| `layout_lint_score` | 0.974 | **0.976** | `+0.002` | `[-0.011, +0.016]` | 12 / 18 / 10 |
| `page_target_accuracy` | 0.158 | **0.896** | `+0.738 *` | `[+0.630, +0.845]` | 36 / 4 / 0 |
| `within_15pct` (golden) | 0.000 | **0.800** | `+0.800 *` | `[+0.674, +0.926]` | 32 / 8 / 0 |
| `latency_total_s` | **45.670** | 55.326 | `+9.656` | `[-0.046, +19.358]` | 14 / 0 / 26 |
| `s_per_page` | **10.313** | 25.845 | `+15.532 *` | `[+13.301, +17.762]` | 0 / 0 / 40 |

### Unseen 11-Case Hold-Out Set (`evals/results/live_p8_holdout_all/paired_holdout11.json`, `N = 11`)
- **7 synthetic disjoint topics + 4 real notes** (disjoint from golden; `real_01_dijkstra` swapped to `real_01_topological_sort`).
- **Page accuracy (`±15%`, README figure):** `0 of 11` (`0.0%`) baseline → **`9 of 11` (`81.8%`)** `staged_balanced` (synthetic `6 of 7` / `85.7%`, real `3 of 4` / `75.0%`).
- **`real_01..real_04` `must_include`:** `29 of 35` found; `must_not_include`: `0 of 7` violations.
- **`staged_thorough` is marked Experimental** (`~211 s/case`, `code_verify=0.25`, `redundancy=0.182` on 2 diagnostic cases; do not use as default).

### Known gate exceptions
The strict zero-tolerance publish gate (`check_publish_gate()`) is **unchanged**. While the frozen 40-case golden sweep passed, the `v0.2.0-rc1` unseen hold-out run (`N = 11`, `evals/results/live_p8_holdout_all/paired_holdout11.json`) **failed** on three small regressions accepted temporarily for local RC merge:
- `layout_lint_score`: `0.968 → 0.955` (`-0.013`, `N = 11`)
- `redundancy`: `0.006 → 0.010` (`+0.004`, `N = 11`)
- `rule_violations_per_page`: `0.561 → 0.720` (`+0.159`, `N = 11`; re-scoring both under identical `v0.2.0-rc1` rules below shows the gap was largely version skew)

### Round 2 (`fix/quality-round2`): 3-Way Comparison & Identical Rules Re-Score
Separates the gain from **word budget + fit loop** (`single_shot_budgeted − single_shot_baseline`) from the gain from **staged extraction/writing** (`staged_balanced − single_shot_budgeted`). Golden `N = 39` (`long_02_ml_curriculum_30p` timed out at 120s in `single_shot_budgeted`); hold-out `N = 11` (all 11 used hold-out cases are retired from tuning — awaiting fresh hold-out cases).

- **Identical `39`-rule `validate`-stage rescore (`rules/page`):**
  - Golden: `baseline` `0.771` (`35` errs) | `budgeted` `0.765` (`18` errs) | **`staged_balanced` `0.417`** (`22` errs)
  - Hold-out: `baseline` `0.598` (`8` errs) | `budgeted` `0.606` (`4` errs) | **`staged_balanced` `0.432`** (`5` errs)
- **Word budget + fit loop alone (`bud − base`):** drives page accuracy (`0.0% → 82.1%*` golden, `0 of 11 → 10 of 11` / `90.9%*` hold-out) and cuts latency (`-12.0s*` golden), **but lowers** `groundedness` (`-0.042*`), `code_verify_pass_rate` (`-0.103*`), and `layout_lint_score` (`-0.018*`).
- **Staged writing on top of the same fit loop (`stg − bud`):** adds **`groundedness +0.284*` / `+0.214*`**, **`faithfulness +0.306*` / `+0.220*`**, **`code_verify +0.192*` golden**, **`required_section_coverage +0.045*` golden**, **`filler_per_100w -0.032*` golden**, and **`layout_lint_score +0.022*` golden**, at `+18.7s*` / `+27.2s*` latency per case.
- **Short-prompt clarify + `expand_gk=True` (`real_04`):** `POST /api/advisor/analyze` triggers `clarify_required=True` with `'Concept notes (recommended)'`; live rerun hit `2/2p OK`, `_Provenance: sourced 20%, general knowledge 80%_`, `5/8` clear + `1` partial/conflated (`binary semaphore` vs `mutex` ownership).
- **New rules (`39` total):** `C8` (invented Practice IDs), `C9` (leaked metadata/tags & `!(file.png)`), `Y2` (duplicated adjacent phrases), `M3` (`inspect.signature` kwargs for `numpy`/`sklearn`), `M4` (worked-example execution mismatch). See [`docs/sandbox.md`](sandbox.md) for sandbox isolation and planned dedicated container design.

### Earlier Full-40 Paired v2 (`evals/results/live_p7_full40_v2/paired_full40.json`, Historical)
- Pre-freeze v2 hit `within_15pct = 92.5%` (`37/40`), `format_valid = 0.950`, `fact_coverage = 0.988` (strict gate failed on 1 case: `tbl_02_sorting_comparison_table`).

### Earlier Pre-Fix Full-40 & Subset Notes (Historical)
- Pre-fix `staged_balanced` (`evals/results/live_p7/summary_full40.json`): `format_valid=0.50`, `groundedness=0.49`, `within±15%=70.0%`.
- `staged_fast` 8-case subset (`tldr_cands=1`, live): `34.2 s/case`, `within±15%=75.0%` (not directly comparable to full-40 means).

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
