# Full-40 Paired Live Comparison (`N = 40` Identical Cases)

| Metric | Baseline | Balanced (v2) | Δ Mean | SD (Δ) | 95% CI (Δ) | Imp / Tie / Worse |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| `format_valid` | 0.775 | 0.950 | +0.175 * | 0.501 | [+0.020, +0.330] | 9 / 29 / 2 |
| `required_section_coverage` | 0.975 | 0.994 | +0.019 | 0.087 | [-0.008, +0.046] | 4 / 35 / 1 |
| `mermaid_render_rate` | 1.000 | 1.000 | +0.000 | 0.000 | [+0.000, +0.000] | 0 / 40 / 0 |
| `katex_valid` | 1.000 | 1.000 | +0.000 | 0.000 | [+0.000, +0.000] | 0 / 40 / 0 |
| `code_verify_pass_rate` | 0.800 | 0.883 | +0.083 | 0.370 | [-0.031, +0.198] | 6 / 32 / 2 |
| `fact_coverage` | 1.000 | 0.988 | -0.013 | 0.079 | [-0.037, +0.012] | 0 / 39 / 1 |
| `groundedness` | 0.176 | 0.437 | +0.260 * | 0.180 | [+0.205, +0.316] | 36 / 2 / 2 |
| `faithfulness` | 0.176 | 0.452 | +0.276 * | 0.180 | [+0.220, +0.331] | 36 / 2 / 2 |
| `numeric_consistency` | 1.000 | 1.000 | +0.000 | 0.000 | [+0.000, +0.000] | 0 / 40 / 0 |
| `redundancy` | 0.010 | 0.000 | -0.010 * | 0.023 | [-0.018, -0.003] | 10 / 30 / 0 |
| `filler_per_100w` | 0.088 | 0.006 | -0.082 * | 0.067 | [-0.103, -0.061] | 34 / 5 / 1 |
| `rule_violations_per_page` | 1.284 | 1.257 | -0.026 | 0.920 | [-0.311, +0.259] | 20 / 4 / 16 |
| `layout_lint_score` | 0.974 | 0.974 | -0.000 | 0.044 | [-0.014, +0.014] | 12 / 16 / 12 |
| `page_target_accuracy` | 0.158 | 0.971 | +0.812 * | 0.251 | [+0.735, +0.890] | 40 / 0 / 0 |
| `within_15pct` | 0.000 | 0.925 | +0.925 * | 0.267 | [+0.842, +1.008] | 37 / 3 / 0 |
| `compression_ratio` | 43.439 | 18.889 | -24.550 * | 32.486 | [-34.618, -14.483] | 39 / 0 / 1 |
| `latency_total_s` | 45.670 | 56.114 | +10.444 | 36.536 | [-0.879, +21.766] | 11 / 0 / 29 |
| `s_per_page` | 10.313 | 26.580 | +16.267 * | 7.089 | [+14.071, +18.464] | 0 / 0 / 40 |

> `*` indicates the 95% paired confidence interval excludes 0.

**Publish Gate (`staged_balanced v2` vs `single_shot_baseline`):** FAIL — fact_coverage: 1.0 -> 0.988 (-0.012)

**Code Diagnostics (`new`):** `needs_library` cases = 3 (long_02_ml_curriculum_30p, ml_01_logistic_regression, ml_03_decision_trees); `undefined_names` cases = 2 (long_02_ml_curriculum_30p, th_01_os_deadlock).

## Page-Target Accuracy by Mode (Rendered PDF Pages, ±15% Goal ≥ 80%)
| Mode | N | Baseline ±15% | Balanced v2 ±15% | Over / Under (Δp) |
| --- | ---: | ---: | ---: | ---: |
| `cs_aiml` | 7 | 0.0% | **85.7%** | 0 / 1 (-0.14) |
| `cs_concept_explainer` | 2 | 0.0% | **100.0%** | 0 / 0 (+0.00) |
| `cs_core` | 8 | 0.0% | **100.0%** | 0 / 0 (+0.00) |
| `cs_dsa` | 10 | 0.0% | **90.0%** | 1 / 0 (+0.10) |
| `cs_hld` | 9 | 0.0% | **88.9%** | 0 / 1 (-0.11) |
| `cs_math_ml` | 2 | 0.0% | **100.0%** | 0 / 0 (+0.00) |
| `cs_sql` | 2 | 0.0% | **100.0%** | 0 / 0 (+0.00) |
