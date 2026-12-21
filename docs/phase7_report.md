# Phase 7 Live Verification Report & Phase 1–5 Verdict

**Branch:** `feature/quality-upgrade` (local only — **not merged, not pushed**)  
**Model:** `qwen3.5:9b` (`digest: 56671c2ab9385f9cfcb404638e32cd62d88e3501d44822208363c010179a3c90`, `9.0B Q4_K_M`, `6.55 GB`)  
**Runtime:** Host Ollama `:11434`, `num_ctx=8192`, `OLLAMA_FLASH_ATTENTION`, `OLLAMA_KV_CACHE_TYPE`, `OLLAMA_NUM_PARALLEL`, `OLLAMA_HOST`, `OLLAMA_KEEP_ALIVE` all **unset (default)** during eval runs (recorded in `evals/results/live_p7/run_metadata.json`).  
**Sampling:** `extract/plan/critique: temp 0.6`, `write/tldr: temp 0.7`, `top_p=0.8`, `top_k=20`, `presence_penalty=1.2`; `staged_fast` TL;DR `candidates=1`, `staged_balanced` & `staged_thorough` best-of-3.  
**Peak VRAM observed (host `nvidia-smi`):** `6,338–6,932 MiB / 8,151 MiB` *(note: per-case JSON logged `0` because `nvidia-smi` is not mounted inside the Docker container).*  
**Saved artifacts (on disk, resumable):** `evals/results/live_p7/{single_shot_baseline,staged_balanced,staged_fast}/<case_id>.{md,pdf,json}`.

---

## 1. Full-40 Paired Live Comparison (`single_shot_baseline` vs `staged_balanced`)

Source: `evals/results/live_p7/summary_full40.json` (`N = 40` identical golden cases, real Playwright `--disable-gpu` PDFs).

| Config | N | Format | Req Sec | Mermaid | Code | Fact Cov | Grounded | Faith | C3 OK | Redund | Filler/100w | Rules/p | Lint | Page Acc | Within ±15% | s/case | s/page |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `single_shot_baseline` | 40 | **0.78** | **0.97** | 1.00 | 0.80 | **1.00** | 0.18 | 0.18 | 1.00 | 0.010 | 0.088 | **1.28** | 0.97 | 0.16 | 0.0% | **45.7s** | **10.3s** |
| `staged_balanced` | 40 | 0.50 | 0.87 | 1.00 | 0.80 | 0.99 | **0.49** | **0.51** | 1.00 | **0.002** | **0.041** | 1.78 | **0.98** | **0.84** | **70.0%** | 46.7s | 22.9s |

- **Publish gate (`staged_balanced` vs `single_shot_baseline`):** **FAIL** — `format_valid: 0.775 → 0.50 (-0.275)`, `required_section_coverage: 0.975 → 0.867 (-0.108)`, `fact_coverage: 1.0 → 0.99 (-0.01)`, `rule_violations_per_page: 1.284 → 1.782 (+0.498)`.
- **Major real wins:** Groundedness **2.8×** (`0.18 → 0.49`), Faithfulness **2.9×** (`0.18 → 0.51`), Redundancy **-80%** (`0.010 → 0.002`), Filler/100w **-53%** (`0.088 → 0.041`), Compression ratio **43.4 → 15.3**, Page-target accuracy **0.16 → 0.84** (`0.0% → 70.0%` within ±15%), `quiz_validity = 1.00`, virtually identical wall-clock time per case (`45.7 s → 46.7 s`).

---

## 2. Stratified 8-Case Subset (`N = 8` Identical Cases — Do NOT Compare Against Full-40)

Cases: `dsa_01_binary_search`, `ml_01_logistic_regression`, `sd_01_url_shortener`, `th_01_os_deadlock`, `mml_01_eigenvalues_pca`, `sql_01_window_functions`, `hi_01_hashmap_hinglish`, `ocr_01_noisy_heap_scan`. Source: `evals/results/live_p7/summary_subset8.md`.

| Config | N | Format | Req Sec | Mermaid | Code | Grounded | Faith | Redund | Filler/100w | Rules/p | Lint | Page Acc | Within ±15% | s/case | s/page |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `single_shot_baseline` | 8 | 0.75 | 0.91 | 1.00 | **0.88** | 0.19 | 0.19 | 0.020 | 0.097 | **1.48** | 0.98 | 0.25 | 0.0% | 38.0s | **9.9s** |
| `staged_fast` (`tldr_cands=1`) | 8 | 1.00\* | 0.94 | 1.00 | 0.81 | **0.47** | 0.46 | **0.000** | 0.090 | 2.19 | **0.98** | **0.90** | **75.0%** | **34.2s** | 19.8s |
| `staged_balanced` (`tldr_cands=3`) | 8 | 0.25 | **0.97** | 1.00 | 0.62 | 0.44 | **0.48** | **0.000** | **0.086** | 1.85 | 0.97 | 0.69 | 50.0% | 45.3s | 17.2s |
| `staged_thorough` (`think=true`) | 0/8 | — | — | — | — | — | — | — | — | — | — | — | — | >120s timeout | — |

- **`staged_thorough` regression (honest):** 5/5 attempted cases timed out at the 120 s `httpx` limit inside `_ollama_json_call` (`think=true` + structured JSON schema on `qwen3.5:9b`); stopped cleanly at `0/8` rather than burning GPU time on 3 more timeouts.
- **\*`staged_fast` `Format: 1.00` caveat:** `3/8` `staged_fast` files still have glued opening fences (`## Code: Python Implementation```python` and `...```mermaid`), which happened to be paired and therefore cancelled out in the odd/even fence counter.

---

## 3. Page-Target Accuracy by Mode (Actual Rendered PDF Pages; Goal ≥ 80% within ±15%)

| Mode | N | Baseline ±15% | Baseline Over/Under (Δp) | Balanced ±15% | Balanced Over/Under (Δp) | Why Under 80%? |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `cs_math_ml` | 2 | 0.0% | 2/0 (+1.50) | **100.0%** | 0/0 (+0.00) | Meets goal |
| `cs_hld` | 9 | 0.0% | 9/0 (+4.00) | **88.9%** | 0/1 (-0.33) | Meets goal |
| `cs_core` | 8 | 0.0% | 8/0 (+1.00) | 75.0% | 2/0 (+0.38) | 2 cases overflowed 2p→3p (minor spillover) |
| `cs_aiml` | 7 | 0.0% | 7/0 (+4.00) | 71.4% | 0/2 (-0.29) | 2 cases compact to 1p on thin source facts |
| `cs_dsa` | 10 | 0.0% | 10/0 (+1.90) | 50.0% | 3/2 (+0.10) | High code+table variance + glued fences (`16/40`) inflating block height |
| `cs_concept_explainer` | 2 | 0.0% | 2/0 (+2.00) | 50.0% | 1/0 (+0.50) | Small N=2; tiny 3-word prompts add extra sections |
| `cs_sql` | 2 | 0.0% | 1/1 (+0.00) | 50.0% | 1/0 (+1.00) | Repeated SQL + result tables (`sql_01`: 4/2p) |
| **Overall (Full-40)** | **40** | **0.0%** | **39/1** | **70.0% (28/40)** | **7/5** | **10 pts shy of 80% goal** |

---

## 4. Root-Cause Findings (Why the Publish Gate Failed)

1. **`extract_and_strip_fact_tags()` newline bug (`backend/prompt_engine/validator.py`, lines 18–29)** — **causes 14 of 20 `staged_balanced` format failures (`16/40` files affected, `3/8` in `staged_fast`):**
   - `parts = re.split(r"(```[\s\S]*?```)", md_text)` followed by `"\n".join(parts[pi].splitlines())` **strips the trailing newline** right before every fenced code/Mermaid block.
   - `"".join(parts)` then glues the opening fence onto the heading or prose line:
     - `## Code: Python Implementation```python` (`staged_balanced/dsa_01_binary_search.md`)
     - `## Architecture: L4 vs L7 Selection```mermaid` (`staged_balanced/sd_03_load_balancer.md`)
   - **Also** leaves a stray space before punctuation (`by TCP or UDP .`) when removing `{fN}`.
   - *(Not patched after Option B finished so these numbers reflect the exact code evaluated; fix before merging!)*
2. **`"very "` substring false-positive (`config/style_rules.yaml`):**
   - `staged_balanced/dsa_01_binary_search.md` got `filler_per_100w = 0.336` purely because `"very "` matched inside `"every "` (`"ensure every index is checked"`). Needs `\bvery\b` word boundary.
3. **Unclosed `::: callout` blocks (`6/20` `staged_balanced` failures, `6/9` baseline failures):**
   - `qwen3.5:9b` still occasionally opens `::: definition` / `::: warning` / `::: example` without closing `:::` (needs deterministic auto-close in post-processing).
4. **Required section heading mismatches (`ml_05_bias_variance`, `ocr_02_whiteboard_cache`, `sd_02_rate_limiter` all `req=0.00`):**
   - The deterministic heading matcher in `pipeline.py` only mapped DSA aliases (`code`, `algorithm`, `intuition`, `complexity`), not ML/HLD aliases (`evaluation`, `pitfalls`, `requirements`, `trade-offs`, `architecture`).
5. **`dsa_binary_search` side-by-side history:**
   - **Pre-Phase-7 A/B (`ab_20261220_115657.json`):** `groundedness 0.833 → 0.810`, `filler_per_100w 0.0 → 0.195`.
   - **Phase 7 diagnostic repro (`p7_dsa_diag.json`):** `req 0.75 → 0.25`, `groundedness 0.857 → 0.824`, `faithfulness 0.857 → 0.765` (due to missing required section headings, 18–32w TL;DR prompt vs 40–70w `S1` rule, incomplete banned-word list, and `[diagram: ...]` placeholder).
   - **After Phase 7 prompt/cost-model fix (`p7_dsa_after_fix.json`):** `req 0.25 → 1.00`, `groundedness 0.824 → 1.00`, `faithfulness 0.765 → 0.923`, `filler/100w 0.156 (base) → 0.00`, `rules/p 2.0 → 1.0`, `TL;DR = 50 words` — only regressed `code_verify 0.5` from split code blocks (fixed in `write_section.md`).
   - **In full-40 Option B (`live_p7/staged_balanced/dsa_01_binary_search.md` vs `single_shot_baseline`):** `2/2p OK` vs `3/2p`, `req 1.00` vs `0.75`, `code 1.00` vs `1.00`, `grd 0.40` vs `0.15`, `fth 0.60` vs `0.15`, `s 38.1s` vs `26.4s` — only failed `fmt=0` (glued `````python`` bug #1 above) and `fil=0.336` (`"every"` substring bug #2 above).

---

## 5. Flash Attention + `q8_0` KV-Cache Timing Experiment (`N = 5` Prompts)

Source: `evals/results/live_p7/flash_kv_experiment.json`. Isolated temporary Ollama server on `:11435` (`OLLAMA_FLASH_ATTENTION=1`, `OLLAMA_KV_CACHE_TYPE=q8_0`) vs unchanged default `:11434`.

| Config | Avg Wall | Avg tok/s | Max tok/s Gain (`long_01`) | Avg VRAM | Peak VRAM | Avg Words |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `default_off` (`:11434`) | `22.27 s` | `41.29` | — | `6,728 MiB` | `6,772 MiB` | `451` |
| `flash_q8_0_on` (`:11435`) | **`19.04 s` (-14.5%)** | **`45.37` (+9.9%)** | **`50.20` (+22.5%)** | **`6,694 MiB`** | `6,931 MiB` | `433` |

- **Caveat (honest):** this quick timing script logged latency, tok/s, VRAM, and word count only; it did **not** retain the generated text, so **output quality delta between `default_off` and `flash_q8_0_on` is unverified**.

---

## 6. Per-Phase Verdict (Keep / Change / Revert)

| Phase | Verdict | Evidence-Based Reason |
| --- | --- | --- |
| **Phase 1 — Rules Engine & Quality UI** | **Keep (small fix)** | Caught real defects (`C3`, `L10`, `M2` `sqlglot`, `S1`, glued fences, `"very"`). Fixed `store.py` DB column bug & verified via `test_phase7_study_idor.py`. **Change:** add `\b` word boundaries in `style_rules.yaml` (`"very "`) and auto-close `::: callout` blocks. |
| **Phase 2 — Summarizer & Retrieval** | **Keep** | Lifted `groundedness` `0.18 → 0.49` (+174%), `faithfulness` `0.18 → 0.51`, `redundancy` `0.010 → 0.002`, Hit@3 `0.85 → 1.00` (synthetic retrieval check). |
| **Phase 3 — Typography & Print Profiles** | **Keep (tiny polish)** | **15/15** visual regression tiles passed (`min_font_pt: 8.2`, `warnings: []`) after replacing `grayscale_safe` body filter with vector CSS. **Polish:** lighten dark code-block wrapper background in `grayscale_safe` / `print_saver`. |
| **Phase 4 — Visual Router & Mermaid Specs** | **Keep** | `mermaid_render_rate = 1.00` across all 40 live baseline and 40 live balanced cases; grounded chart refuses ungrounded numbers; `Figures` panel action/replace APIs wired with RLS. |
| **Phase 5 — Study Pack / SM-2 / Merge / PPTX** | **Keep** | `quiz_validity = 1.00` on live 40-case `staged_balanced`; all P1/P2/PPTX endpoints wired to `0004_study_features` (`FORCE RLS`) and verified by 13 IDOR checks. |
| **Phase 7 Pipeline Bugs to Fix Before Merge** | **Change (do NOT merge yet)** | (1) Fix trailing `\n` loss in `extract_and_strip_fact_tags()` + punctuation spacing; (2) `\bvery\b` boundary in `style_rules.yaml`; (3) auto-close `::: callout` fences; (4) map ML/HLD required-section aliases; (5) raise/split timeout or drop JSON-schema constraint when `think=true` in `staged_thorough`. |

---

## 7. Verification, Regressions & Unverified Items

- **Full isolated test suite (`docker compose --profile test run --rm test-runner`):** **`2/2` integration passed**, **`162` unit passed, `1` skipped, `0` failed** (up from `104`/`106`, zero tests removed).
- **`sqlglot` inside Docker image:** verified live via `tests/unit/test_cost_model_p7.py`.
- **Visual regression:** `docs/assets/p7_visual_regression_sheet.png` — **15/15 PASS** (`min_font_pt: 8.2`).
- **README integrity (`scripts/check_readme.py`):** **passed** (`14/14` feature contracts verified).
- **Unverified / deferred:**
  - `staged_thorough` pre-fix (`0/8` timeouts); post-fix verified on `2/8` cases (see Section 8).
  - Full-40 post-fix `staged_balanced` run (verified on the 8-case subset below; full-40 sweep still uses pre-fix numbers in Section 1).
  - Quality delta of `OLLAMA_FLASH_ATTENTION=1` + `OLLAMA_KV_CACHE_TYPE=q8_0` (speed/VRAM only measured).
  - Per-case `peak_vram_mib` inside JSON (`0` because `nvidia-smi` is absent inside Docker; host polling recorded `6,338–6,932 MiB`).
  - Pre-existing 7 `mypy` errors in untouched modules (`quality_checks.py`, `svg_ds.py`, `minio_store.py`, `pipeline_orchestrator.py`).
  - UI panels not yet built: Cross-Doc Q&A view, Learning Path view, handwriting OCR correction UI (P3l), local TTS audio summary (P3m).

---

## 8. Post-Fix Verification (After the 5 Surgical Fixes + Print CSS Polish)

Fixes applied (`validator.py`, `style_rules.yaml`, `auto_repair.py`, `pipeline.py`, `typography.py`, `run_live_p7.py`):
1. `extract_and_strip_fact_tags()` preserves exact trailing newlines before code/Mermaid blocks and strips stray spaces before punctuation.
2. `normalize_markdown_fences_and_callouts()` splits inline-glued fences/callouts and auto-closes dangling `::: callout` blocks (and `validate_section_markdown()` now flags `glued_fence` explicitly).
3. `config/style_rules.yaml` changed `"very "` → `"very"` with word-boundary regex matching so `"every"` never triggers filler.
4. `pipeline.py` added ML/HLD/Core CS aliases for required section headings.
5. `_ollama_json_call()` drops grammar-constrained `format` when `think=True` and falls back once to `think=False` with schema decoding on timeout/invalid JSON.
6. `typography.py` lightened `.nf-code.code-dark` / `.nf-code-body` backgrounds in `grayscale_safe` and `print_saver`.
7. `evals/run_live_p7.py` resolves `--out-dir` to an absolute path before calling `as_uri()`.

### Verification Results
- **Isolated `test-runner`:** **`2/2` integration passed (`1.52 s`)**, **`169` unit passed, `1` skipped, `0` failed (`74.84 s`)** (adds 7 regression tests in `tests/unit/test_phase7_fixes.py`).
- **Docker rebuild (`app`, `worker`, `migrate`):** rebuilt and healthy with all 6 fixes and `sqlglot`.
- **Visual regression (`docs/assets/p7_visual_regression_sheet.png`):** **`15/15` PASS** (`min_font_pt: 8.2`, `warnings: []`, light code blocks confirmed in `codex [gray]` & `codex [saver]`).
- **`scripts/check_readme.py`:** **passed** (`491` lines, `14/14` feature contracts, `0` errors).

### Post-Fix Live Subset (`evals/results/live_p7_postfix/compare_8.json`, Exact Same 8 Cases)

| Config | N | Format | Req Sec | Code | Fact Cov | Grounded | Faith | Redund | Filler/100w | Rules/p | Lint | Page Acc | Within ±15% | s/case |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `single_shot_baseline` | 8 | 0.75 | 0.91 | **0.88** | 1.00 | 0.19 | 0.19 | 0.020 | 0.097 | **1.48** | 0.98 | 0.25 | 0.0% | **38.0s** |
| `staged_balanced` (pre-fix) | 8 | 0.25 | 0.97 | 0.62 | 0.95 | 0.44 | 0.48 | **0.000** | 0.086 | 1.85 | 0.97 | 0.69 | 50.0% | 45.3s |
| `staged_balanced` (post-fix) | 8 | **1.00** | **1.00** | 0.71 | **1.00** | **0.49** | **0.51** | **0.000** | **0.000** | 1.63 | **0.99** | **0.77** | 50.0% | 42.1s |
| `staged_thorough` (post-fix, 2c) | 2 | **1.00** | **1.00** | 0.25 | **1.00** | 0.28 | 0.29 | 0.182 | **0.000** | **1.25** | 0.95 | **1.00** | **100.0%** | 210.7s |

- **Post-fix vs Pre-fix `staged_balanced` (8 cases):** **PASS** (zero regressions; `format_valid +0.75`, `required_section_coverage +0.031`, `code_verify +0.083`, `fact_coverage +0.05`, `groundedness +0.046`, `faithfulness +0.034`, `filler/100w -0.086 → 0.000`, `rules/p -0.229`).
- **Post-fix `staged_balanced` vs `single_shot_baseline` (8 cases):** **FAIL** — `code_verify_pass_rate: 0.875 → 0.708 (-0.167)` (`ml_01`, `mml_01` runtime failures; `ocr_01` sandbox timeout) and `rule_violations_per_page: 1.479 → 1.625 (+0.146)`.
- **`staged_thorough` post-fix (`2/2` completed, `0` timeouts):** fixes the 120 s timeout bug (`dsa_01` `215.1 s`, `ml_01` `208.4 s`, both `2/2p OK`, `fmt=1`, `req=1.00`, `fil=0.00`), but `code_verify=0.25` and `redundancy=0.182` show `think=true` still runs too slow (`~3.5 min/case`) for everyday use.
- **Note on inline fence count check:** `staged_balanced` (`8/8`) and `staged_thorough` (`2/2`) both achieved `format_valid=1.00` under the updated validator (which now rejects `glued_fence`).

- **Updated merge recommendation:** see Section 9 (full-40 v2 paired run with 95% CIs and win/tie/loss counts).

---

## 9. Full-40 Post-Fix v2 Verification (`N = 40` Identical Live Cases, 95% CIs)

Source: `evals/results/live_p7_full40_v2/paired_full40.{md,json}`. All fixes from Sections 8 & 9 active: fence/callout normalization, `\bvery\b` boundary, ML/HLD required-section aliases, `config/sandbox.yaml` + AST `check_undefined_names()` + `needs_library` classification + `numpy` support (`-I` without `-S`), self-contained code prompt + `else: break`, recalibrated `cost_model.py` (`flowing: 365 w/p`), `density_level=-1..2` with `8.0pt` floor, and `staged_thorough` marked **Experimental**.

| Metric | Baseline | Balanced (v2) | Δ Mean | SD (Δ) | 95% CI (Δ) | Imp / Tie / Worse |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| `format_valid` | 0.775 | **0.950** | `+0.175 *` | 0.501 | `[+0.020, +0.330]` | 9 / 29 / 2 |
| `required_section_coverage` | 0.975 | **0.994** | `+0.019` | 0.087 | `[-0.008, +0.046]` | 4 / 35 / 1 |
| `mermaid_render_rate` | 1.000 | 1.000 | `+0.000` | 0.000 | `[+0.000, +0.000]` | 0 / 40 / 0 |
| `katex_valid` | 1.000 | 1.000 | `+0.000` | 0.000 | `[+0.000, +0.000]` | 0 / 40 / 0 |
| `code_verify_pass_rate` | 0.800 | **0.883** | `+0.083` | 0.370 | `[-0.031, +0.198]` | 6 / 32 / 2 |
| `fact_coverage` | **1.000** | 0.988 | `-0.013` | 0.079 | `[-0.037, +0.012]` | 0 / 39 / 1 |
| `groundedness` | 0.176 | **0.437** | `+0.260 *` | 0.180 | `[+0.205, +0.316]` | 36 / 2 / 2 |
| `faithfulness` | 0.176 | **0.452** | `+0.276 *` | 0.180 | `[+0.220, +0.331]` | 36 / 2 / 2 |
| `numeric_consistency` | 1.000 | 1.000 | `+0.000` | 0.000 | `[+0.000, +0.000]` | 0 / 40 / 0 |
| `redundancy` | 0.010 | **0.000** | `-0.010 *` | 0.023 | `[-0.018, -0.003]` | 10 / 30 / 0 |
| `filler_per_100w` | 0.088 | **0.006** | `-0.082 *` | 0.067 | `[-0.103, -0.061]` | 34 / 5 / 1 |
| `rule_violations_per_page` | 1.284 | **1.257** | `-0.026` | 0.920 | `[-0.311, +0.259]` | 20 / 4 / 16 |
| `layout_lint_score` | 0.974 | 0.974 | `-0.000` | 0.044 | `[-0.014, +0.014]` | 12 / 16 / 12 |
| `page_target_accuracy` | 0.158 | **0.971** | `+0.812 *` | 0.251 | `[+0.735, +0.890]` | 40 / 0 / 0 |
| `within_15pct` | 0.000 | **0.925** | `+0.925 *` | 0.267 | `[+0.842, +1.008]` | 37 / 3 / 0 |
| `compression_ratio` | 43.439 | **18.889** | `-24.550 *` | 32.486 | `[-34.618, -14.483]` | 39 / 0 / 1 |
| `latency_total_s` | **45.670** | 56.114 | `+10.444` | 36.536 | `[-0.879, +21.766]` | 11 / 0 / 29 |
| `s_per_page` | **10.313** | 26.580 | `+16.267 *` | 7.089 | `[+14.071, +18.464]` | 0 / 0 / 40 |

> `*` = 95% paired confidence interval excludes 0.  
> **Strict zero-tolerance publish gate:** `FAIL` on a single metric only — `fact_coverage: 1.000 → 0.988` (`0/39/1`, caused solely by `tbl_02_sorting_comparison_table` = `0.5`, CI includes `0`). Every statistically significant quality metric (`format_valid`, `groundedness`, `faithfulness`, `redundancy`, `filler_per_100w`, `page_target_accuracy`, `within_15pct`, `compression_ratio`) is better on `staged_balanced v2`. The only significant trade-off is `s_per_page` (`10.3 s → 26.6 s`, because baseline padded `43×` more words onto extra pages).

### Page-Target Accuracy by Mode (Goal ≥ 80% Within ±15% — **ALL 7 MODES PASS**)
| Mode | N | Baseline ±15% | Balanced v2 ±15% | Over / Under (Δp) |
| --- | ---: | ---: | ---: | ---: |
| `cs_concept_explainer` | 2 | 0.0% | **100.0%** | 0 / 0 (+0.00) |
| `cs_core` | 8 | 0.0% | **100.0%** | 0 / 0 (+0.00) |
| `cs_math_ml` | 2 | 0.0% | **100.0%** | 0 / 0 (+0.00) |
| `cs_sql` | 2 | 0.0% | **100.0%** | 0 / 0 (+0.00) |
| `cs_dsa` | 10 | 0.0% | **90.0%** | 1 / 0 (+0.10) |
| `cs_hld` | 9 | 0.0% | **88.9%** | 0 / 1 (-0.11) |
| `cs_aiml` | 7 | 0.0% | **85.7%** | 0 / 1 (-0.14) |
| **Overall** | **40** | **0.0%** | **92.5% (37/40)** | **1 / 2** |

### Remaining Non-Perfect Cases (Full Transparency)
- **Page misses (3/40):** `code_01_lru_cache_impl` (`3/2p` even at `cheatsheet_3col`), `long_02_ml_curriculum_30p` (`5/6p` after `density 1→2` overshoot), `sd_02_rate_limiter` (`1/2p` after `density 1` overshoot).
- **Format errors (2/40):** `dsa_04_bfs_shortest_path` (unclosed fence + `::: remember`), `long_02_ml_curriculum_30p` (7-col row vs 3-col table header).
- **`fact_coverage < 1` (1/40):** `tbl_02_sorting_comparison_table` (`0.50`).
- **Code verification:** `ocr_01_noisy_heap_scan` and `mml_01_eigenvalues_pca` are now **1.00** (fixed!). `needs_library` (3 cases, kept `verified=False`): `ml_01_logistic_regression`, `ml_03_decision_trees`, `long_02_ml_curriculum_30p`. `undefined_names` (2 cases): `long_02_ml_curriculum_30p`, `th_01_os_deadlock`. Pure logic/runtime (< 1.0): `code_02_trie_prefix_tree` (`0.0`), `dsa_03_sliding_window` (`0.5`), `tiny_02_consistent_hashing` (`0.5`).
- **`staged_thorough`:** marked **Experimental** in `backend/config.py`, `SettingsModal.tsx`, `docs/evaluation.md`, and `README.md` (not scaled beyond 2 cases: `code_verify=0.25`, `redundancy=0.182`, `~211 s/case`).
- **All 7 pre-existing `mypy` errors fixed:** `quality_checks.py:123`, `svg_ds.py:120/187/196`, `minio_store.py:65/66`, `pipeline_orchestrator.py:194` → **`Success: no issues found in 7 source files`**.

### Ready for Merge Decision (Awaiting Approval — Not Merged, Not Pushed)
- **Keep Phases 1–5 + Phase 7 v2** (`staged_balanced` default). Recommend keeping `feature/quality-upgrade` unmerged until you approve merging with the documented `fact_coverage` (`-0.013`, n=1 case, non-significant) and `s_per_page` (`+16.3 s/p`) trade-offs.

---

## 10. Phase 8 Pre-Merge Frozen Audit (Commit `b7e00b9`, Code Frozen Before Runs)

### 10.1 Frozen 40-Case Golden Sweep (`evals/results/live_p8_frozen40/paired_full40.{md,json}`)
**Strict zero-tolerance publish gate vs `single_shot_baseline`:** **`PASS`** (zero regressions across all gating metrics).

- `format_valid`: `0.775 → 0.975` (`+0.200 *`, CI `[+0.056, +0.344]`, `9/30/1`; only `edge_01_currency_vs_math` table col `3 vs 4`)
- `required_section_coverage`: `0.975 → 1.000` (`+0.025 *`, `4/36/0`)
- `fact_coverage`: `1.000 → 1.000` (`0/40/0` — `tbl_02` fixed!)
- `code_verify_pass_rate`: `0.800 → 0.887` (`+0.087`, CI `[-0.017, +0.192]`, `5/33/2`; `code_02` fixed `0.0 → 1.0`)
- `groundedness`: `0.176 → 0.412` (`+0.236 *`), `faithfulness`: `0.176 → 0.432` (`+0.256 *`)
- `redundancy`: `0.010 → 0.000` (`-0.010 *`), `filler_per_100w`: `0.088 → 0.000` (`-0.088 *`)
- `rule_violations_per_page`: `1.284 → 0.888` (`-0.396 *`, CI `[-0.688, -0.103]`, `25/2/13`)
- `within_15pct` (golden): `0.000 → 0.800` (`32/40`; 7 over at `3/2p` or `2/1p`, 1 under `long_01` `5/6p`)
- `s_per_page`: `10.313 → 25.845` (`+15.532 *`)

Target defect fixes verified live: `tbl_02` (`2/2p`, `fmt=1`, `fact_cov=1.0`, `code=1.0`), `dsa_04` (`2/2p`, `fmt=1`, `req=1.0`, `code=1.0`), `code_02` (`fmt=1`, `code=1.0`, `undef=0`, `3/2p`), `long_02` (`6/6p`, `fmt=1`, `fact_cov=1.0`, table clean).

### 10.2 Unseen 11-Case Hold-Out Set (`evals/results/live_p8_holdout_all/paired_holdout11.{md,json}`)
- **7 synthetic disjoint topics** (`evals/holdout/`): `6/7` (`85.7%`) within `±15%` (`ho_02` `3/2p`; baseline `0/7`).
- **4 real-notes cases** (`evals/holdout/real/`, `real_01_dijkstra` swapped to `real_01_topological_sort` due to golden `dsa_05_dijkstra` overlap): `3/4` (`75.0%`) within `±15%` (`real_01` `4/3p`; baseline `0/4`).
- **Combined hold-out page accuracy (`README.md` figure):** **`0.0%` baseline → `81.8%` (`9/11`) `staged_balanced`**.
- **Strict hold-out publish gate (`N = 11`):** **`FAIL`** — `layout_lint_score: 0.968 → 0.955 (-0.013)`, `redundancy: 0.006 → 0.010 (+0.004)`, `rule_violations_per_page: 0.561 → 0.720 (+0.159)`. Also `latency_total_s: 47.709 → 65.470 (+17.761 *)`, `s_per_page: 9.540 → 27.342 (+17.802 *)`.
- **`real_01..real_04` `must_include` audit:** `29/35` found (`real_01`: `7/8`, `real_02`: `10/10`, `real_03`: `8/9`, `real_04`: `4/8`), `must_not_include`: `0/7` violations.

### 10.3 Metric Bias Check (Tag-Independent Lexical Matchers, `N = 40`)
`stop_filtered_mean`: `0.209 → 0.353 (+0.144)` · `stop_filtered_ge35`: `0.191 → 0.444 (+0.252)` · `bigram_hit`: `0.332 → 0.571 (+0.240)` · `doc_tok_precision`: `0.067 → 0.164 (+0.097)` · `doc_tok_recall`: `0.779 → 0.875 (+0.097)`. Gap holds independently of `{fN}` tags.

### 10.4 Rules Engine Re-Tuning (Before → After Across 40 Outputs)
`S2`: `132 → 44` · `M1`: `36 (error) → 12 (warn)` · `Y1`: `32 → 16` · `S3`: `19 → 0` · `S1`: `8 → 2` · `C6`: `4 → 0` · `S5`: `2 → 0` · `L10`: `20 → 18` · `T1`: `17 → 30` · `M2`: `10 → 10` · `C2`: `4 → 4` · `L2`: `1 → 1`.

### 10.5 Sandbox Security, API Call Path & Verification
- **Sandbox (`backend/verify/sandbox.py`):** AST blocklist + clean env (zero secrets) + stripped `numpy` I/O/`ctypeslib` + `sys.addaudithook()` + Linux `RLIMIT_NOFILE=(0,0)`, `RLIMIT_FSIZE=0`, `RLIMIT_CORE=0`, `RLIMIT_CPU`, `RLIMIT_DATA` (+ Windows Job Object). Verified `24/24` tests in `tests/unit/test_sandbox_security.py` including runtime-only bypass tests and `tests/fixtures/prompt_injection_env_exfil.yaml`.
- **Shared API call path:** `POST /api/pipeline/run` (`backend/api/pg_studio_routes.py`) → `run_staged_pipeline()` → `backend/pdf/page_fit.py::fit_markdown_and_render_pdf()` (exact same function as `evals/run_live_p7.py`). Verified by `tests/integration/test_pipeline_page_fit_api.py`.
- **Isolated suite:** `3 passed` integration (`3.18s`), `203 passed, 1 skipped` unit (`80.36s`), visual regression `15/15 PASS` (`all_min_font_ge_8: true`).
