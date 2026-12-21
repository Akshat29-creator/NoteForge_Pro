# Full-40 Paired Live Comparison (`N = 11` Identical Cases)

| Metric | Baseline | Balanced (v2) | Δ Mean | SD (Δ) | 95% CI (Δ) | Imp / Tie / Worse |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| `format_valid` | 0.818 | 0.909 | +0.091 | 0.539 | [-0.228, +0.410] | 2 / 8 / 1 |
| `required_section_coverage` | 0.977 | 0.955 | -0.023 | 0.075 | [-0.067, +0.022] | 0 / 10 / 1 |
| `mermaid_render_rate` | 1.000 | 1.000 | +0.000 | 0.000 | [+0.000, +0.000] | 0 / 11 / 0 |
| `katex_valid` | 1.000 | 1.000 | +0.000 | 0.000 | [+0.000, +0.000] | 0 / 11 / 0 |
| `code_verify_pass_rate` | 0.727 | 0.727 | +0.000 | 0.000 | [+0.000, +0.000] | 0 / 11 / 0 |
| `fact_coverage` | 1.000 | 1.000 | +0.000 | 0.000 | [+0.000, +0.000] | 0 / 11 / 0 |
| `groundedness` | 0.439 | 0.414 | -0.025 | 0.113 | [-0.092, +0.042] | 3 / 2 / 6 |
| `faithfulness` | 0.439 | 0.414 | -0.025 | 0.113 | [-0.092, +0.042] | 3 / 2 / 6 |
| `numeric_consistency` | 1.000 | 1.000 | +0.000 | 0.000 | [+0.000, +0.000] | 0 / 11 / 0 |
| `redundancy` | 0.006 | 0.010 | +0.005 | 0.038 | [-0.018, +0.027] | 3 / 7 / 1 |
| `filler_per_100w` | 0.031 | 0.017 | -0.014 | 0.058 | [-0.048, +0.020] | 3 / 6 / 2 |
| `rule_violations_per_page` | 0.561 | 0.606 | +0.046 | 0.543 | [-0.276, +0.367] | 4 / 2 / 5 |
| `layout_lint_score` | 0.968 | 0.950 | -0.018 * | 0.025 | [-0.033, -0.003] | 0 / 7 / 4 |
| `page_target_accuracy` | 0.091 | 0.970 | +0.879 * | 0.212 | [+0.754, +1.004] | 11 / 0 / 0 |
| `within_15pct` | 0.000 | 0.909 | +0.909 * | 0.302 | [+0.731, +1.087] | 10 / 1 / 0 |
| `compression_ratio` | 36.239 | 26.439 | -9.800 | 23.904 | [-23.926, +4.327] | 9 / 0 / 2 |
| `latency_total_s` | 47.709 | 38.291 | -9.418 * | 13.117 | [-17.170, -1.667] | 8 / 0 / 3 |
| `s_per_page` | 9.540 | 17.704 | +8.165 * | 4.803 | [+5.326, +11.003] | 1 / 0 / 10 |

> `*` indicates the 95% paired confidence interval excludes 0.

**Publish Gate (`staged_balanced v2` vs `single_shot_baseline`):** FAIL — required_section_coverage: 0.977 -> 0.955 (-0.022), groundedness: 0.439 -> 0.414 (-0.025), faithfulness: 0.439 -> 0.414 (-0.025), layout_lint_score: 0.968 -> 0.95 (-0.018), redundancy: 0.006 -> 0.01 (+0.004), rule_violations_per_page: 0.561 -> 0.606 (+0.045)

**Code Diagnostics (`new`):** `needs_library` cases = 3 (ho_03_kmeans_clustering, ho_04_dbscan_density, real_02_l1_l2_regularization); `undefined_names` cases = 0 (none).

## Page-Target Accuracy by Mode (Rendered PDF Pages, ±15% Goal ≥ 80%)
| Mode | N | Baseline ±15% | Balanced v2 ±15% | Over / Under (Δp) |
| --- | ---: | ---: | ---: | ---: |
| `cs_aiml` | 3 | 0.0% | **66.7%** | 1 / 0 (+0.33) |
| `cs_core` | 3 | 0.0% | **100.0%** | 0 / 0 (+0.00) |
| `cs_dsa` | 3 | 0.0% | **100.0%** | 0 / 0 (+0.00) |
| `cs_hld` | 2 | 0.0% | **100.0%** | 0 / 0 (+0.00) |
