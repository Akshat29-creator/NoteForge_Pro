# Full-40 Paired Live Comparison (`N = 39` Identical Cases)

| Metric | Baseline | Balanced (v2) | Δ Mean | SD (Δ) | 95% CI (Δ) | Imp / Tie / Worse |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| `format_valid` | 0.949 | 0.974 | +0.026 | 0.160 | [-0.025, +0.076] | 1 / 38 / 0 |
| `required_section_coverage` | 0.955 | 1.000 | +0.045 * | 0.097 | [+0.014, +0.075] | 7 / 32 / 0 |
| `mermaid_render_rate` | 1.000 | 1.000 | +0.000 | 0.000 | [+0.000, +0.000] | 0 / 39 / 0 |
| `katex_valid` | 1.000 | 1.000 | +0.000 | 0.000 | [+0.000, +0.000] | 0 / 39 / 0 |
| `code_verify_pass_rate` | 0.718 | 0.910 | +0.192 * | 0.407 | [+0.064, +0.320] | 9 / 29 / 1 |
| `fact_coverage` | 1.000 | 1.000 | +0.000 | 0.000 | [+0.000, +0.000] | 0 / 39 / 0 |
| `groundedness` | 0.133 | 0.417 | +0.284 * | 0.241 | [+0.209, +0.360] | 36 / 1 / 2 |
| `faithfulness` | 0.133 | 0.438 | +0.306 * | 0.244 | [+0.229, +0.382] | 35 / 2 / 2 |
| `numeric_consistency` | 1.000 | 1.000 | +0.000 | 0.000 | [+0.000, +0.000] | 0 / 39 / 0 |
| `redundancy` | 0.001 | 0.000 | -0.001 | 0.005 | [-0.003, +0.000] | 2 / 37 / 0 |
| `filler_per_100w` | 0.032 | 0.000 | -0.032 * | 0.060 | [-0.051, -0.014] | 10 / 29 / 0 |
| `rule_violations_per_page` | 0.765 | 0.903 | +0.137 | 0.723 | [-0.090, +0.364] | 13 / 9 / 17 |
| `layout_lint_score` | 0.955 | 0.977 | +0.022 * | 0.030 | [+0.012, +0.031] | 19 / 18 / 2 |
| `page_target_accuracy` | 0.880 | 0.893 | +0.013 | 0.314 | [-0.086, +0.111] | 4 / 30 / 5 |
| `within_15pct` | 0.821 | 0.795 | -0.026 | 0.486 | [-0.178, +0.127] | 4 / 30 / 5 |
| `compression_ratio` | 38.888 | 21.630 | -17.258 * | 40.469 | [-29.959, -4.557] | 36 / 0 / 3 |
| `latency_total_s` | 32.857 | 51.535 | +18.678 * | 16.657 | [+13.450, +23.906] | 3 / 0 / 36 |
| `s_per_page` | 17.982 | 25.615 | +7.633 * | 8.016 | [+5.117, +10.149] | 6 / 0 / 33 |

> `*` indicates the 95% paired confidence interval excludes 0.

**Publish Gate (`staged_balanced v2` vs `single_shot_baseline`):** FAIL — rule_violations_per_page: 0.765 -> 0.903 (+0.138)

**Code Diagnostics (`new`):** `needs_library` cases = 3 (ml_01_logistic_regression, ml_03_decision_trees, ml_05_bias_variance); `undefined_names` cases = 3 (dsa_03_sliding_window, ml_01_logistic_regression, mml_01_eigenvalues_pca).

## Page-Target Accuracy by Mode (Rendered PDF Pages, ±15% Goal ≥ 80%)
| Mode | N | Baseline ±15% | Balanced v2 ±15% | Over / Under (Δp) |
| --- | ---: | ---: | ---: | ---: |
| `cs_aiml` | 6 | 66.7% | **100.0%** | 0 / 0 (+0.00) |
| `cs_concept_explainer` | 2 | 100.0% | **100.0%** | 0 / 0 (+0.00) |
| `cs_core` | 8 | 75.0% | **75.0%** | 2 / 0 (+0.25) |
| `cs_dsa` | 10 | 90.0% | **60.0%** | 4 / 0 (+0.40) |
| `cs_hld` | 9 | 77.8% | **88.9%** | 0 / 1 (-0.11) |
| `cs_math_ml` | 2 | 100.0% | **100.0%** | 0 / 0 (+0.00) |
| `cs_sql` | 2 | 100.0% | **50.0%** | 1 / 0 (+0.50) |
