# Full-40 Paired Live Comparison (`N = 39` Identical Cases)

| Metric | Baseline | Balanced (v2) | Δ Mean | SD (Δ) | 95% CI (Δ) | Imp / Tie / Worse |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| `format_valid` | 0.769 | 0.949 | +0.179 * | 0.506 | [+0.021, +0.338] | 9 / 28 / 2 |
| `required_section_coverage` | 0.974 | 0.955 | -0.019 | 0.089 | [-0.047, +0.009] | 1 / 34 / 4 |
| `mermaid_render_rate` | 1.000 | 1.000 | +0.000 | 0.000 | [+0.000, +0.000] | 0 / 39 / 0 |
| `katex_valid` | 1.000 | 1.000 | +0.000 | 0.000 | [+0.000, +0.000] | 0 / 39 / 0 |
| `code_verify_pass_rate` | 0.821 | 0.718 | -0.103 * | 0.307 | [-0.199, -0.006] | 0 / 35 / 4 |
| `fact_coverage` | 1.000 | 1.000 | +0.000 | 0.000 | [+0.000, +0.000] | 0 / 39 / 0 |
| `groundedness` | 0.175 | 0.133 | -0.042 * | 0.112 | [-0.078, -0.007] | 13 / 3 / 23 |
| `faithfulness` | 0.175 | 0.133 | -0.042 * | 0.112 | [-0.078, -0.007] | 13 / 3 / 23 |
| `numeric_consistency` | 1.000 | 1.000 | +0.000 | 0.000 | [+0.000, +0.000] | 0 / 39 / 0 |
| `redundancy` | 0.010 | 0.001 | -0.009 * | 0.023 | [-0.016, -0.002] | 9 / 29 / 1 |
| `filler_per_100w` | 0.089 | 0.032 | -0.056 * | 0.070 | [-0.079, -0.034] | 25 / 6 / 8 |
| `rule_violations_per_page` | 1.297 | 0.765 | -0.531 * | 0.782 | [-0.777, -0.286] | 30 / 2 / 7 |
| `layout_lint_score` | 0.973 | 0.955 | -0.018 * | 0.035 | [-0.029, -0.007] | 3 / 18 / 18 |
| `page_target_accuracy` | 0.150 | 0.880 | +0.731 * | 0.328 | [+0.628, +0.834] | 36 / 3 / 0 |
| `within_15pct` | 0.000 | 0.821 | +0.821 * | 0.389 | [+0.698, +0.943] | 32 / 7 / 0 |
| `compression_ratio` | 44.509 | 38.888 | -5.621 | 22.156 | [-12.575, +1.333] | 32 / 0 / 7 |
| `latency_total_s` | 44.880 | 32.857 | -12.023 * | 15.322 | [-16.832, -7.214] | 33 / 0 / 6 |
| `s_per_page` | 10.357 | 17.982 | +7.626 * | 4.183 | [+6.313, +8.939] | 0 / 0 / 39 |

> `*` indicates the 95% paired confidence interval excludes 0.

**Publish Gate (`staged_balanced v2` vs `single_shot_baseline`):** FAIL — required_section_coverage: 0.974 -> 0.955 (-0.019), code_verify_pass_rate: 0.821 -> 0.718 (-0.103), groundedness: 0.175 -> 0.133 (-0.042), faithfulness: 0.175 -> 0.133 (-0.042), layout_lint_score: 0.973 -> 0.955 (-0.018)

**Code Diagnostics (`new`):** `needs_library` cases = 7 (hi_02_overfitting_hinglish, ml_01_logistic_regression, ml_02_gradient_descent, ml_03_decision_trees, ml_04_attention_transformer, ml_05_bias_variance, mml_01_eigenvalues_pca); `undefined_names` cases = 5 (edge_02_conflicting_multisource, hi_02_overfitting_hinglish, ml_01_logistic_regression, ml_02_gradient_descent, mml_01_eigenvalues_pca).

## Page-Target Accuracy by Mode (Rendered PDF Pages, ±15% Goal ≥ 80%)
| Mode | N | Baseline ±15% | Balanced v2 ±15% | Over / Under (Δp) |
| --- | ---: | ---: | ---: | ---: |
| `cs_aiml` | 6 | 0.0% | **66.7%** | 2 / 0 (+0.50) |
| `cs_concept_explainer` | 2 | 0.0% | **100.0%** | 0 / 0 (+0.00) |
| `cs_core` | 8 | 0.0% | **75.0%** | 2 / 0 (+0.25) |
| `cs_dsa` | 10 | 0.0% | **90.0%** | 1 / 0 (+0.10) |
| `cs_hld` | 9 | 0.0% | **77.8%** | 1 / 1 (+0.00) |
| `cs_math_ml` | 2 | 0.0% | **100.0%** | 0 / 0 (+0.00) |
| `cs_sql` | 2 | 0.0% | **100.0%** | 0 / 0 (+0.00) |
