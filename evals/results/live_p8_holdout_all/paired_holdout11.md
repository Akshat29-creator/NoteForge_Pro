# Full-40 Paired Live Comparison (`N = 11` Identical Cases)

| Metric | Baseline | Balanced (v2) | Δ Mean | SD (Δ) | 95% CI (Δ) | Imp / Tie / Worse |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| `format_valid` | 0.818 | 1.000 | +0.182 | 0.405 | [-0.057, +0.421] | 2 / 9 / 0 |
| `required_section_coverage` | 0.977 | 1.000 | +0.023 | 0.075 | [-0.022, +0.067] | 1 / 10 / 0 |
| `mermaid_render_rate` | 1.000 | 1.000 | +0.000 | 0.000 | [+0.000, +0.000] | 0 / 11 / 0 |
| `katex_valid` | 1.000 | 1.000 | +0.000 | 0.000 | [+0.000, +0.000] | 0 / 11 / 0 |
| `code_verify_pass_rate` | 0.727 | 0.727 | +0.000 | 0.500 | [-0.295, +0.295] | 2 / 7 / 2 |
| `fact_coverage` | 1.000 | 1.000 | +0.000 | 0.000 | [+0.000, +0.000] | 0 / 11 / 0 |
| `groundedness` | 0.439 | 0.628 | +0.189 * | 0.264 | [+0.033, +0.345] | 7 / 1 / 3 |
| `faithfulness` | 0.439 | 0.634 | +0.194 * | 0.244 | [+0.050, +0.338] | 9 / 1 / 1 |
| `numeric_consistency` | 1.000 | 1.000 | +0.000 | 0.000 | [+0.000, +0.000] | 0 / 11 / 0 |
| `redundancy` | 0.006 | 0.010 | +0.005 | 0.037 | [-0.017, +0.026] | 3 / 7 / 1 |
| `filler_per_100w` | 0.031 | 0.000 | -0.031 * | 0.045 | [-0.058, -0.004] | 4 / 7 / 0 |
| `rule_violations_per_page` | 0.561 | 0.720 | +0.159 | 0.524 | [-0.150, +0.469] | 5 / 2 / 4 |
| `layout_lint_score` | 0.968 | 0.955 | -0.014 | 0.032 | [-0.033, +0.005] | 1 / 6 / 4 |
| `page_target_accuracy` | 0.091 | 0.924 | +0.833 * | 0.236 | [+0.694, +0.973] | 11 / 0 / 0 |
| `within_15pct` | 0.000 | 0.818 | +0.818 * | 0.405 | [+0.579, +1.057] | 9 / 2 / 0 |
| `compression_ratio` | 36.239 | 19.227 | -17.012 | 36.791 | [-38.755, +4.730] | 11 / 0 / 0 |
| `latency_total_s` | 47.709 | 65.470 | +17.761 * | 21.977 | [+4.773, +30.749] | 2 / 0 / 9 |
| `s_per_page` | 9.540 | 27.342 | +17.802 * | 8.077 | [+13.029, +22.575] | 0 / 0 / 11 |

> `*` indicates the 95% paired confidence interval excludes 0.

**Publish Gate (`staged_balanced v2` vs `single_shot_baseline`):** FAIL — layout_lint_score: 0.968 -> 0.955 (-0.013), redundancy: 0.006 -> 0.01 (+0.004), rule_violations_per_page: 0.561 -> 0.72 (+0.159)

**Code Diagnostics (`new`):** `needs_library` cases = 2 (ho_04_dbscan_density, real_02_l1_l2_regularization); `undefined_names` cases = 2 (ho_01_fenwick_tree_bit, real_01_topological_sort).

## Page-Target Accuracy by Mode (Rendered PDF Pages, ±15% Goal ≥ 80%)
| Mode | N | Baseline ±15% | Balanced v2 ±15% | Over / Under (Δp) |
| --- | ---: | ---: | ---: | ---: |
| `cs_aiml` | 3 | 0.0% | **100.0%** | 0 / 0 (+0.00) |
| `cs_core` | 3 | 0.0% | **100.0%** | 0 / 0 (+0.00) |
| `cs_dsa` | 3 | 0.0% | **33.3%** | 2 / 0 (+0.67) |
| `cs_hld` | 2 | 0.0% | **100.0%** | 0 / 0 (+0.00) |
