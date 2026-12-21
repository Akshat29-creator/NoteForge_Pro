# Full-40 Paired Live Comparison (`N = 11` Identical Cases)

| Metric | Baseline | Balanced (v2) | Δ Mean | SD (Δ) | 95% CI (Δ) | Imp / Tie / Worse |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| `format_valid` | 0.909 | 1.000 | +0.091 | 0.302 | [-0.087, +0.269] | 1 / 10 / 0 |
| `required_section_coverage` | 0.955 | 1.000 | +0.045 | 0.101 | [-0.014, +0.105] | 2 / 9 / 0 |
| `mermaid_render_rate` | 1.000 | 1.000 | +0.000 | 0.000 | [+0.000, +0.000] | 0 / 11 / 0 |
| `katex_valid` | 1.000 | 1.000 | +0.000 | 0.000 | [+0.000, +0.000] | 0 / 11 / 0 |
| `code_verify_pass_rate` | 0.727 | 0.727 | +0.000 | 0.500 | [-0.295, +0.295] | 2 / 7 / 2 |
| `fact_coverage` | 1.000 | 1.000 | +0.000 | 0.000 | [+0.000, +0.000] | 0 / 11 / 0 |
| `groundedness` | 0.414 | 0.628 | +0.214 * | 0.265 | [+0.057, +0.371] | 9 / 1 / 1 |
| `faithfulness` | 0.414 | 0.634 | +0.220 * | 0.261 | [+0.066, +0.374] | 9 / 1 / 1 |
| `numeric_consistency` | 1.000 | 1.000 | +0.000 | 0.000 | [+0.000, +0.000] | 0 / 11 / 0 |
| `redundancy` | 0.010 | 0.010 | -0.000 | 0.051 | [-0.030, +0.030] | 1 / 9 / 1 |
| `filler_per_100w` | 0.017 | 0.000 | -0.017 | 0.039 | [-0.040, +0.006] | 2 / 9 / 0 |
| `rule_violations_per_page` | 0.606 | 0.720 | +0.114 | 0.827 | [-0.375, +0.602] | 4 / 1 / 6 |
| `layout_lint_score` | 0.950 | 0.955 | +0.005 | 0.015 | [-0.004, +0.013] | 1 / 10 / 0 |
| `page_target_accuracy` | 0.970 | 0.924 | -0.045 | 0.212 | [-0.171, +0.080] | 1 / 8 / 2 |
| `within_15pct` | 0.909 | 0.818 | -0.091 | 0.539 | [-0.410, +0.228] | 1 / 8 / 2 |
| `compression_ratio` | 26.439 | 19.227 | -7.213 | 13.151 | [-14.984, +0.559] | 9 / 0 / 2 |
| `latency_total_s` | 38.291 | 65.470 | +27.179 * | 18.729 | [+16.111, +38.247] | 0 / 0 / 11 |
| `s_per_page` | 17.704 | 27.342 | +9.638 * | 10.101 | [+3.669, +15.607] | 1 / 0 / 10 |

> `*` indicates the 95% paired confidence interval excludes 0.

**Publish Gate (`staged_balanced v2` vs `single_shot_baseline`):** FAIL — rule_violations_per_page: 0.606 -> 0.72 (+0.114)

**Code Diagnostics (`new`):** `needs_library` cases = 2 (ho_04_dbscan_density, real_02_l1_l2_regularization); `undefined_names` cases = 2 (ho_01_fenwick_tree_bit, real_01_topological_sort).

## Page-Target Accuracy by Mode (Rendered PDF Pages, ±15% Goal ≥ 80%)
| Mode | N | Baseline ±15% | Balanced v2 ±15% | Over / Under (Δp) |
| --- | ---: | ---: | ---: | ---: |
| `cs_aiml` | 3 | 66.7% | **100.0%** | 0 / 0 (+0.00) |
| `cs_core` | 3 | 100.0% | **100.0%** | 0 / 0 (+0.00) |
| `cs_dsa` | 3 | 100.0% | **33.3%** | 2 / 0 (+0.67) |
| `cs_hld` | 2 | 100.0% | **100.0%** | 0 / 0 (+0.00) |
