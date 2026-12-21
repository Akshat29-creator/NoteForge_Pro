# Visual Routing, Diagrams, Charts & Illustrations (Phase 4)

All visual decisions flow through `backend/visuals/` alongside existing `backend/images/` policies (`config/image_policy.yaml`, `config/image_style.yaml`).

## 1. Visual Tool Priority Router (`backend/visuals/router.py`)
1. **User-uploaded image** (always wins in its section).
2. **Grounded chart** (`backend/visuals/charts.py`) — tables with `>= 3` numeric rows from facts (Okabe-Ito colorblind-safe SVG, labeled axes with units, source note; refuses ungrounded numbers).
3. **Markdown table** — side-by-side comparisons and trade-off matrices.
4. **Deterministic SVG** (`backend/render/svg_ds.py`) — array, linked list, sliding window, DP table, stack/queue cells.
5. **JSON-spec Mermaid** (`backend/visuals/mermaid_spec.py`) — max `12` nodes, label cap `40` chars, automatic direction, 10 built-in templates (`architecture`, `request_flow`, `state_machine`, `cache`, `queue`, `replication`, `dfs_bfs_trace`, `recursion_tree`, `neural_net`, `pipeline`), up to `2` repair rounds, then clean Markdown list fallback.
6. **AI illustration** (`FLUX.2 [klein] 4B`, Apache-2.0, unbundled host ComfyUI `:8188`) — **only** for `cover`, `opener`, or concrete `analogy` concepts. Technical sections never route to the image model.

## 2. PNG Metadata & Document Consistency (`backend/visuals/metadata.py`)
- Every cached/saved candidate PNG can embed `noteforge:prompt`, `noteforge:seed`, `noteforge:model`, `noteforge:slot_id`, and `noteforge:style_lock` in PNG `tEXt` chunks alongside the PostgreSQL `figures` ledger.
- `check_document_visual_consistency()` verifies one style lock, consistent aspect ratios (`<= 2`), one frame style, and budget compliance per document.

## 3. Optional CLIP Similarity Note
No CLIP model is bundled or downloaded automatically. When evaluating candidate quality on CPU, deterministic checks (blankness, Laplacian sharpness, perceptual dHash dedup, palette fit, edge margins) always run; `Thorough` mode adds optional `qwen3.5:9b` vision verification after GPU hand-off.

## 4. Measured Candidate Benchmark (Host RTX 5060, `lvt_live_report.json`)
- **3 candidates + GPU hand-off (`keep_alive=0` → ComfyUI → free VRAM):** `31.11 s` total (`~10.4 s`/candidate incl. hand-off).
- **Deterministic QC acceptance rate:** `3 / 3` candidates passed (`scores: 70.81, 72.98, 66.89`; selected seed `30626`).
- **Peak VRAM:** single-slot serialization keeps Ollama (`~6.8 GB`) and ComfyUI (`FLUX.2 [klein] 4B`) mutually exclusive on an 8 GB GPU.

## 5. Figures Panel Controls
Existing `FiguresPanel.tsx` supports Accept, Regenerate (next seed), Replace with file, Remove, Resize, Move, and Lock; swap-tool (`illustration <-> diagram <-> none`) and edit-metaphor flows route through `backend/visuals/`.
