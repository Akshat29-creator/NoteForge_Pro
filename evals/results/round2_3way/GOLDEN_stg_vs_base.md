# Full-40 Paired Live Comparison (`N = 40` Identical Cases)

| Metric | Baseline | Balanced (v2) | Δ Mean | SD (Δ) | 95% CI (Δ) | Imp / Tie / Worse |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| `format_valid` | 0.775 | 0.975 | +0.200 * | 0.464 | [+0.056, +0.344] | 9 / 30 / 1 |
| `required_section_coverage` | 0.975 | 1.000 | +0.025 * | 0.076 | [+0.001, +0.049] | 4 / 36 / 0 |
| `mermaid_render_rate` | 1.000 | 1.000 | +0.000 | 0.000 | [+0.000, +0.000] | 0 / 40 / 0 |
| `katex_valid` | 1.000 | 1.000 | +0.000 | 0.000 | [+0.000, +0.000] | 0 / 40 / 0 |
| `code_verify_pass_rate` | 0.800 | 0.887 | +0.087 | 0.338 | [-0.017, +0.192] | 5 / 33 / 2 |
| `fact_coverage` | 1.000 | 1.000 | +0.000 | 0.000 | [+0.000, +0.000] | 0 / 40 / 0 |
| `groundedness` | 0.176 | 0.412 | +0.236 * | 0.209 | [+0.171, +0.300] | 34 / 2 / 4 |
| `faithfulness` | 0.176 | 0.432 | +0.256 * | 0.212 | [+0.190, +0.322] | 34 / 1 / 5 |
| `numeric_consistency` | 1.000 | 1.000 | +0.000 | 0.000 | [+0.000, +0.000] | 0 / 40 / 0 |
| `redundancy` | 0.010 | 0.000 | -0.010 * | 0.023 | [-0.018, -0.003] | 10 / 30 / 0 |
| `filler_per_100w` | 0.088 | 0.000 | -0.088 * | 0.055 | [-0.105, -0.071] | 35 / 5 / 0 |
| `rule_violations_per_page` | 1.284 | 0.888 | -0.396 * | 0.945 | [-0.688, -0.103] | 25 / 2 / 13 |
| `layout_lint_score` | 0.974 | 0.976 | +0.002 | 0.042 | [-0.011, +0.016] | 12 / 18 / 10 |
| `page_target_accuracy` | 0.158 | 0.896 | +0.738 * | 0.346 | [+0.630, +0.845] | 36 / 4 / 0 |
| `within_15pct` | 0.000 | 0.800 | +0.800 * | 0.405 | [+0.674, +0.926] | 32 / 8 / 0 |
| `compression_ratio` | 43.439 | 21.124 | -22.315 * | 24.309 | [-29.848, -14.781] | 40 / 0 / 0 |
| `latency_total_s` | 45.670 | 55.326 | +9.656 | 31.307 | [-0.046, +19.358] | 14 / 0 / 26 |
| `s_per_page` | 10.313 | 25.845 | +15.532 * | 7.198 | [+13.301, +17.762] | 0 / 0 / 40 |

> `*` indicates the 95% paired confidence interval excludes 0.

**Publish Gate (`staged_balanced v2` vs `single_shot_baseline`):** PASS

**Code Diagnostics (`new`):** `needs_library` cases = 4 (long_02_ml_curriculum_30p, ml_01_logistic_regression, ml_03_decision_trees, ml_05_bias_variance); `undefined_names` cases = 4 (dsa_03_sliding_window, long_02_ml_curriculum_30p, ml_01_logistic_regression, mml_01_eigenvalues_pca).

## Page-Target Accuracy by Mode (Rendered PDF Pages, ±15% Goal ≥ 80%)
| Mode | N | Baseline ±15% | Balanced v2 ±15% | Over / Under (Δp) |
| --- | ---: | ---: | ---: | ---: |
| `cs_aiml` | 7 | 0.0% | **100.0%** | 0 / 0 (+0.00) |
| `cs_concept_explainer` | 2 | 0.0% | **100.0%** | 0 / 0 (+0.00) |
| `cs_core` | 8 | 0.0% | **75.0%** | 2 / 0 (+0.25) |
| `cs_dsa` | 10 | 0.0% | **60.0%** | 4 / 0 (+0.40) |
| `cs_hld` | 9 | 0.0% | **88.9%** | 0 / 1 (-0.11) |
| `cs_math_ml` | 2 | 0.0% | **100.0%** | 0 / 0 (+0.00) |
| `cs_sql` | 2 | 0.0% | **50.0%** | 1 / 0 (+0.50) |
