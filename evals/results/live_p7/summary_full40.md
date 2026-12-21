# Live Evaluation — Full Paired Set (`N = 40` Identical Cases)

Model: `qwen3.5:9b` (`digest: 56671c2ab9385f9c...`), `num_ctx=8192`

| Config | N | Format | Req Sec | Mermaid | Code | Grounded | Faith | C3 OK | Redund | Filler/100w | Rules/p | Lint | Page Acc | Within ±15% | s/case | s/page |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `single_shot_baseline` | 40 | 0.78 | 0.97 | 1.00 | 0.80 | 0.18 | 0.18 | 1.00 | 0.010 | 0.088 | 1.28 | 0.97 | 0.16 | 0.0% | 45.7s | 10.3s |
| `staged_balanced` | 40 | 0.50 | 0.87 | 1.00 | 0.80 | 0.49 | 0.51 | 1.00 | 0.002 | 0.041 | 1.78 | 0.98 | 0.84 | 70.0% | 46.7s | 22.9s |

**Publish Gate (`staged_balanced` vs `single_shot_baseline`):** FAIL — format_valid: 0.775 -> 0.5 (-0.275), required_section_coverage: 0.975 -> 0.867 (-0.108), fact_coverage: 1.0 -> 0.99 (-0.01), rule_violations_per_page: 1.284 -> 1.782 (+0.498)

## Page-Target Accuracy by Mode (Actual Rendered PDF Pages, ±15% Goal >= 80%)
| Mode | N | Baseline ±15% | Baseline Over/Under (Δp) | Balanced ±15% | Balanced Over/Under (Δp) |
| --- | ---: | ---: | ---: | ---: | ---: |
| `cs_aiml` | 7 | 0.0% | 7/0 (+4.00) | 71.4% | 0/2 (-0.29) |
| `cs_concept_explainer` | 2 | 0.0% | 2/0 (+2.00) | 50.0% | 1/0 (+0.50) |
| `cs_core` | 8 | 0.0% | 8/0 (+1.00) | 75.0% | 2/0 (+0.38) |
| `cs_dsa` | 10 | 0.0% | 10/0 (+1.90) | 50.0% | 3/2 (+0.10) |
| `cs_hld` | 9 | 0.0% | 9/0 (+4.00) | 88.9% | 0/1 (-0.33) |
| `cs_math_ml` | 2 | 0.0% | 2/0 (+1.50) | 100.0% | 0/0 (+0.00) |
| `cs_sql` | 2 | 0.0% | 1/1 (+0.00) | 50.0% | 1/0 (+1.00) |
