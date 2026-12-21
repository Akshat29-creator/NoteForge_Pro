# Live Evaluation — Stratified 8-Case Subset (`N = 8` Identical Cases)

Cases: `dsa_01_binary_search`, `ml_01_logistic_regression`, `sd_01_url_shortener`, `th_01_os_deadlock`, `mml_01_eigenvalues_pca`, `sql_01_window_functions`, `hi_01_hashmap_hinglish`, `ocr_01_noisy_heap_scan`

> Do NOT compare these subset means directly with the full-40 means in `summary_full40.md`.
> `staged_thorough` attempted 5/8 cases and hit the 120 s `ReadTimeout` on all 5 (`think=true` + JSON schema in `_ollama_json_call`); stopped cleanly with `0/8` saved outputs.

| Config | N | Format | Req Sec | Mermaid | Code | Grounded | Faith | C3 OK | Redund | Filler/100w | Rules/p | Lint | Page Acc | Within ±15% | s/case | s/page |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `single_shot_baseline` | 8 | 0.75 | 0.91 | 1.00 | 0.88 | 0.19 | 0.19 | 1.00 | 0.020 | 0.097 | 1.48 | 0.98 | 0.25 | 0.0% | 38.0s | 9.9s |
| `staged_fast` (`tldr_cands=1`) | 8 | 1.00\* | 0.94 | 1.00 | 0.81 | 0.47 | 0.46 | 1.00 | 0.000 | 0.090 | 2.19 | 0.98 | 0.90 | 75.0% | 34.2s | 19.8s |
| `staged_balanced` (`tldr_cands=3`) | 8 | 0.25 | 0.97 | 1.00 | 0.62 | 0.44 | 0.48 | 1.00 | 0.000 | 0.086 | 1.85 | 0.97 | 0.69 | 50.0% | 45.3s | 17.2s |
| `staged_thorough` (`think=true`) | 0/8 | — | — | — | — | — | — | — | — | — | — | — | — | — | >120s timeout | — |

\*`staged_fast` `Format: 1.00` is inflated by a validator parity quirk: `3/8` files contain **paired** glued code fences (e.g., ``## Code: ...```python`` and ``...```mermaid``) where `extract_and_strip_fact_tags()` dropped the trailing `\n` before both opening fences, making the line-start fence count even.

## Publish Gates on 8-Case Subset (vs `single_shot_baseline`)
- **`staged_fast`:** **FAIL** — `code_verify_pass_rate: 0.875 -> 0.812 (-0.063)`, `rule_violations_per_page: 1.479 -> 2.188 (+0.709)`
- **`staged_balanced`:** **FAIL** — `format_valid: 0.75 -> 0.25 (-0.50)`, `code_verify_pass_rate: 0.875 -> 0.625 (-0.25)`, `fact_coverage: 1.0 -> 0.95 (-0.05)`, `layout_lint_score: 0.975 -> 0.969 (-0.006)`, `rule_violations_per_page: 1.479 -> 1.854 (+0.375)`
- **`staged_thorough`:** **UNVERIFIED** (`0/8` completed due to 120 s `ReadTimeout`)
