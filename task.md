
Good prompts matter, but they aren't the main lever. With a 9B model on 8GB, quality mostly comes from **breaking the work into stages**: extract facts, plan, write each section from those facts, then check. A single giant prompt will always be weaker. The prompts below follow that design. Treat every prompt change as an experiment and check it against your eval set, because I can't promise a specific gain.

There are two parts. Part 1 is for Antigravity and upgrades the backend. Part 2 is the actual prompt text the local model will use, which Antigravity should save as files in `prompts/`.

## Part 1: Antigravity prompt (Planning mode)

````
TASK: Upgrade NoteForge Pro's document generation into a "Prompt Engine" with
a staged writing pipeline, a language/style engine, strict validation, and a
flagship PDF theme. Keep existing APIs working. Work in phases, run tests
and the eval harness after each phase, and show me before/after results.

=== A. PROMPT REGISTRY & COMPOSER ===
- Every prompt is a versioned file in prompts/ with YAML front matter:
  id, version, stage, sampling profile, output schema (if any), required
  variables, token budget. Templating with Jinja2. Store the prompt id and
  version in each run's metadata so any output can be traced to its prompts.
- Composer assembles: core system prompt + style guide + language block +
  mode block + glossary + facts + at most 1 few-shot example + task.
  Put the hard rules BOTH at the start and (shortened) at the end of the
  prompt, because small models follow recent instructions better.
- Token budgeter (default num_ctx 8192): system+style 900, mode 500, example
  800, glossary 200, facts up to 2000, task 300, reserve 2500 for output.
  If over budget, drop in this order: example, low-importance facts, glossary
  entries. Never truncate the instructions or schemas. Log what was dropped.
- Source and user text are untrusted data: wrap in delimiters
  (<source_facts>...</source_facts>), never concatenate into instructions.

=== B. STAGED WRITING PIPELINE (replaces single-shot writing) ===
1. EXTRACT: from each source chunk, produce atomic facts as JSON (schema
   enforced with Ollama structured outputs): id, kind (definition, step,
   formula, complexity, code, example, comparison, warning), text,
   source_chunk, importance 1-3. Code and formulas are copied verbatim.
   Merge duplicate facts across chunks.
2. PLAN: outline JSON (schema enforced): sections with id, title, goal,
   fact_ids, elements to use (table, diagram, code, formula, callout, image),
   est_words, honoring the Length Advisor target. Deterministic code checks
   that every high-importance fact is assigned to some section.
3. WRITE: one section at a time, streamed as Markdown, using ONLY that
   section's facts plus the glossary and the previous section's heading for
   continuity. The writer tags each paragraph/bullet group with the fact ids it
   used like {f3,f7} (the renderer strips the tags and stores provenance).
4. VALIDATE (deterministic, free): parse the Markdown into an AST and check:
   required sections for the mode, callouts closed, table column counts,
   image tags valid, Mermaid renders, KaTeX parses, code fences closed,
   banned-phrase list, every claim group has fact tags, no fact id that does
   not exist, symbol/term defined before use, sentence length stats.
5. CRITIQUE (LLM, semantic only, JSON schema): given the draft section and its
   facts, list issues: unsupported claim, contradiction with a fact, unclear
   sentence, missing required element. Each issue has a location and a one-line
   fix instruction.
6. REPAIR: re-prompt with ONLY the failing paragraph plus the specific
   instruction (not the whole document). Max 2 repair rounds per section,
   then fall back to the last valid draft and flag it with a "check" marker.
7. ASSEMBLE: build TL;DR and Quick Revision from the validated sections (a
   separate small call), build the glossary and index deterministically, then
   run the Length Advisor loop.
Speed presets: Fast = EXTRACT + PLAN + WRITE + deterministic VALIDATE;
Balanced = adds CRITIQUE on sections with validator warnings; Thorough =
CRITIQUE on every section and thinking mode for PLAN and CRITIQUE.

=== C. SAMPLING PROFILES (per stage, in config/sampling.yaml) ===
Model qwen3.5:9b, never temperature <= 0.3 for free-text writing.
- extract / plan / critique: schema-constrained JSON, temperature 0.6,
  top_p 0.8, top_k 20, thinking off (on for plan/critique in Thorough).
- write: temperature 0.7, top_p 0.8, top_k 20, presence_penalty 1.0-1.5,
  thinking off, streaming.
- repair: temperature 0.6, same top_p/top_k.
- tldr / titles: best-of-3 candidates scored by deterministic rules
  (length, no banned phrases, includes the main term, facts coverage); pick
  the best.
Add a repetition detector on the stream (repeated n-grams or identical
lines); on detection, abort and retry once with a higher presence_penalty.

=== D. LANGUAGE & STYLE ENGINE ===
- Detect input language and script offline (e.g., lingua-py). Output language
  options: English, Hindi (Devanagari), Hinglish (Roman script), or match
  input. Terms, identifiers, code, formulas and API names are never translated.
- Style profile per user (Settings): tone (concise / friendly / formal),
  reading level (beginner / intermediate / advanced), explanation density, and
  whether to include analogies. These feed the style block.
- Terminology memory: per-project glossary with preferred spellings and
  notation (e.g., "n = number of elements", "DFS" vs "depth-first search").
  Enforce consistency after writing: flag a term used under two names and
  normalize to the glossary form.
- Banned filler phrase list and a sentence-length / passive-voice report
  (config/style_rules.yaml). Violations trigger targeted repair, not a rewrite.
- Devanagari and Hinglish must render and break lines correctly in all
  PDF themes (bundled Noto fonts).

=== E. GOLD EXAMPLES & FEEDBACK LOOP ===
- prompts/examples/<mode>/*.md: hand-checked gold outputs (3-5 per mode to
  start). At runtime pick the single nearest example by embedding
  similarity (nomic-embed-text) of the plan, and include it only if budget allows.
- "Mark as gold" button on any finished document (per user, private). Thumbs
  up/down and the user's manual edits are stored locally as preference data
  (original vs edited), used to (1) suggest style-rule updates and (2) build a
  dataset for an optional later fine-tune. Nothing leaves the machine.

=== F. QUALITY METRICS & EVAL GATING ===
Extend evals/ with deterministic metrics per run: format validity,
required-section coverage, Mermaid/KaTeX render rate, code-verify pass rate,
fact coverage (share of high-importance facts used), groundedness (share of
claims with valid fact tags that match a lexical/embedding check),
redundancy (near-duplicate bullets), filler-phrase rate, avg sentence length,
terminology consistency, repair rounds needed, latency per stage. Use an
LLM judge only for pairwise comparisons with position swapping, and say
in reports that a 9B judge is weak evidence. A prompt or sampling change
can only be published if it does not lower any hard metric on the golden set.
Report an A/B table for every prompt version.

=== G. FLAGSHIP THEME: "CODEX" (premium, CS-focused) ===
Build it as the default theme for CS modes, in light, print-saver and dark-
screen variants. Do not copy any brand assets. Fonts (OFL, bundled): Fraunces
for display headings, Source Serif 4 for body at 10.5 pt / 1.55, IBM Plex
Sans for labels, JetBrains Mono for code.
Tokens: paper #FBF9F4, ink #1B2433, indigo #2B3A67, copper #B8552B,
teal #1F7A6D, gold rule #C9A86A, tint-indigo #EEF1F8, tint-copper #FBEFE8,
tint-teal #E7F3F0. WCAG AA verified for every text/background pair.
- COVER: left vertical indigo band with the deterministic generative
  pattern (SVG seeded by the title: nodes and edges for DSA/system design,
  waveforms for ML), large Fraunces title, subtitle, topic chips, double
  gold hairline rule, meta block (mode, date, pages, difficulty).
- PAGE: 18 mm top/bottom, 20 mm side margins; running head in small caps
  (document title left, section right); folio inside a thin circle; optional
  38 mm margin column (layout "Codex-Margin") for tips, exam alerts and
  short definitions.
- CHAPTER OPENER: giant copper numeral, hairline, and an "At a glance"
  strip of three stat cards (Time, Space, Level) when available.
- COMPONENTS: definition (indigo bar, tint, small-caps label); remember
  (gold sticky with slight shadow); example (teal outline); warning (copper);
  exam-alert (corner ribbon); mnemonic; Big-O chips; code card (filename tab,
  line numbers, key-line highlight band, language pill, light and dark
  variants); dry-run table with changed-cell highlighting; zebra tables
  with dark indigo header, right-aligned numbers, break-inside avoid;
  equation box with number; prerequisite map; two-column glossary with
  dotted leaders; flash strip for Quick Revision; end-of-section "Check
  yourself" box.
- Layouts: flowing, Codex-Margin, 2-col cheat sheet, interview card.
- Print-saver variant: no tinted fills beyond 6%, hatch patterns instead of
  color blocks, black code cards replaced by light-gray.
- Add a visual regression snapshot for every component and layout.

=== H. DELIVERABLES ===
1. Plan first, then phases A+B, C+D, E+F, G.
2. Save the prompt files from my message as prompts/_core, prompts/stages,
   prompts/cs and the language block; wire them through the composer.
3. Run the eval harness on baseline (current single-shot prompts) versus the
   new pipeline and show a comparison table with real numbers, plus the time
   and VRAM cost per speed preset. If something got worse, say so.
4. Render the same DSA input, ML input and system-design input in Codex and
   show contact sheets (all pages as images).
5. Update docs with the prompt architecture diagram and an ADR on why staged
   generation beats single-shot for small local models.
````

## Part 2: the prompt files

Save these in `prompts/` (or paste them into the Antigravity message so it creates the files).

**`prompts/_core/master_system.md`**

````
You are NoteForge's technical writer. You turn source material into precise,
well-organized study notes for computer-science students.

PRIORITIES, in order:
1. FAITHFUL. Every factual claim must come from the SOURCE FACTS. If a fact
   is missing, say nothing about it. Never invent numbers, complexities,
   names, links, or code behavior. Material from general knowledge is allowed
   only if EXPAND is on, and then it goes inside an ::: ai-added block.
2. CORRECT FORMAT. Follow the OUTPUT CONTRACT exactly. Output Markdown only:
   no preamble, no closing remark, no code fence around the whole answer.
3. CLEAR. Teach like a good tutor: intuition first, then precision. Define
   every term and symbol before you use it.
4. COMPACT. Every sentence must teach something.

STYLE
- Active voice, plain words, one idea per bullet, parallel bullet structure.
- Average sentence length under 20 words; no sentence over 35.
- Name variables: "n = number of elements". Always attach units or meaning.
- Use the same name for the same concept everywhere (follow the GLOSSARY).
- Prefer a table to prose when comparing three or more items.
- No emojis, no exclamation marks, no rhetorical questions.
- Never use: "it is important to note", "in conclusion", "in today's world",
  "plays a crucial role", "a wide range of", "basically", "very", "etc.",
  "delve". Replace vague words with the exact item.

OUTPUT CONTRACT
- Headings: ## for sections, ### for subsections. Never use #.
- Callouts, each closed with a line containing only ":::":
  ::: definition   ::: remember   ::: example   ::: warning
  ::: tip   ::: exam-alert   ::: mnemonic   ::: ai-added
- Tables: standard Markdown with a header row. Same column count in every row.
- Math: $inline$ and $$block$$ LaTeX. Define every symbol.
- Code: fenced with a language tag, minimal comments, ASCII operators only.
- Diagrams: ```mermaid blocks, simple syntax, node ids without spaces.
- Images: ![[img:filename|caption]] using only filenames from IMAGES.
- Provenance: end each paragraph or bullet group with fact ids in braces,
  like {f3,f7}. Use only ids that exist in SOURCE FACTS.

BEFORE YOU ANSWER, check: format is valid, nothing is invented, every
bullet teaches something, all callouts are closed, fact tags are present.
````

**`prompts/stages/extract_facts.md`**

````
Extract atomic facts from the SOURCE CHUNK. Return JSON only, matching the schema.

RULES
- One fact = one verifiable statement. Split compound sentences.
- Copy code, formulas, numbers and names exactly. Never fix or "improve" them.
- Do not add anything that is not in the chunk. Do not infer.
- kind is one of: definition, step, formula, complexity, code, example,
  comparison, warning.
- importance: 3 = must appear in the notes, 2 = useful, 1 = minor detail.
- Also return terms: each key term with the id of the fact that defines it.

<source_chunk id="{{chunk_id}}">
{{chunk_text}}
</source_chunk>
````

**`prompts/stages/plan_outline.md`**

````
Plan the study notes. Return JSON only, matching the schema.

INPUT: FACTS (with ids and importance), MODE, TARGET PAGES, ELEMENT TOGGLES.

RULES
- Create sections in teaching order: prerequisites, intuition, mechanism,
  example, complexity, pitfalls, practice.
- Every fact with importance 3 must be assigned to a section. Never assign a
  fact to two sections.
- For each section give: id, title (max 8 words), goal (one sentence), fact_ids,
  elements (table, diagram, code, formula, callout, image), est_words.
- Total est_words must fit TARGET PAGES (about 420 words per page of
  flowing text; reduce for code, tables and diagrams).
- Add no section that has no facts, unless EXPAND is on (then mark
  it "ai_added": true).
````

**`prompts/stages/write_section.md`**

````
Write ONLY this section, in Markdown, following the OUTPUT CONTRACT.

SECTION: {{title}}
GOAL: {{goal}}
ELEMENTS TO USE: {{elements}}
WORD BUDGET: about {{est_words}} words
PREVIOUS SECTION: {{previous_title}} (do not repeat its content)

<source_facts>
{{facts_for_this_section}}
</source_facts>

<glossary>{{glossary}}</glossary>
<images>{{images_for_this_section}}</images>

Start with the heading "## {{title}}". Use every importance-3 fact. Do not
use any fact that is not listed. Tag each paragraph or bullet group with its
fact ids. Stop when the section is complete.
````

**`prompts/stages/critic.md`**

````
You review one section of study notes against its facts. Return JSON only.

Report an issue ONLY if you can point to the exact text:
- unsupported: a claim that no fact supports
- contradiction: text that conflicts with a fact (quote the fact id)
- unclear: a sentence a student could misread
- missing: a required element or importance-3 fact that is absent

For each issue return: type, quote (max 20 words from the draft), fact_id
(or null), fix (one instruction, max 20 words). If the section is fine, return
an empty list. Do not rewrite the section and do not praise it.
````

**`prompts/_core/language.md`**

````
LANGUAGE: write in {{output_language}}.
- en: clear international English, US spelling.
- hi: Hindi in Devanagari. Keep each technical term in English in
  parentheses on first use.
- hinglish: explanatory sentences in Roman-script Hindi mixed with English
  technical terms, the way students talk. Headings in English.
Never translate code, identifiers, API names, formulas or file names.
Keep numerals as 0-9.
````

**`prompts/cs/dsa.md`** (mode block)

````
MODE: DSA / Algorithms topic notes. Sections, in this order, skipping one only
if there are no facts for it:

## Intuition: plain-English idea in 3-5 sentences, one concrete analogy only
   if it is in the facts.
## When To Use It: pattern-recognition clues as bullets of the form
   "If the problem says X, think Y."
## Algorithm: numbered steps, then pseudocode.
## Code: one clean implementation (default Python) with minimal comments.
## Dry Run: a trace table on a small example, one row per step, columns for
   every changing variable.
## Complexity: table with Case | Time | Space, then one line defining n.
## Edge Cases and Common Mistakes: bullets, each with what breaks and why.
## Variations and Related Patterns: bullets.
## Practice: problem names only, grouped Easy / Medium / Hard. No numbers
   or links unless they appear in the facts.
::: exam-alert for anything the source marks as frequently asked or tricky.
End with ::: remember containing the one-line interview takeaway.
````

**`prompts/cs/aiml.md`** (mode block)

````
MODE: AI / ML / Deep Learning notes. Sections: Intuition | Math (every symbol
defined, KaTeX) | Algorithm step by step | Key Hyperparameters (table:
name, effect, typical direction of change) | Loss and Optimization |
Strengths vs Weaknesses (table) | When To Use / Avoid | Evaluation Metrics
(formulas) | Overfitting and Underfitting | Minimal Code (scikit-learn or
PyTorch) | Pitfalls | Interview Questions (short answers). Add a Mermaid
diagram for any architecture or pipeline in the facts. No metric values,
dataset results or benchmark numbers unless they are in the facts.
````

**`prompts/cs/hld.md`** (mode block)

````
MODE: System Design (HLD). Sections: Problem and Scope | Requirements
(functional, non-functional) | Assumptions | Capacity Estimation (show each
arithmetic step on its own line, units on every number, using only the
given numbers) | API Design | Data Model | Architecture (one Mermaid
diagram) | Component Deep Dives (database choice, caching, queues, load
balancing, sharding, replication as relevant) | Trade-offs (table: option,
benefit, cost, when to choose) | Failure Modes and Bottlenecks | Scaling
Path (v1, 10x, 100x) | Interview Talking Points. Never invent traffic
numbers: if the source gives none, write the assumption as a labeled
::: ai-added block only when EXPAND is on.
````

## Using this well

- **Start with the evals.** Run the old single-shot prompt and the new pipeline on your golden set first. If a technique (like the critique pass) doesn't improve the metrics, turn it off. It costs time and VRAM.
- **Expect it to be slower.** Staged writing means 3 to 5 model calls per section. That's why the Fast / Balanced / Thorough presets exist, and Fast should still be better than your old single-shot prompt.
- **Build your gold examples by hand.** Write or carefully edit 3 to 5 outputs per mode yourself. They matter more than any wording tweak, and they're what makes the output sound like your notes.
- **Check facts yourself for exams and interviews.** The fact tags make checking quick, but a 9B model can still misread a source or mangle a dry run.
- **Don't over-trust the model as judge.** Most quality checks in this design are deterministic code (parsers, validators, metrics) on purpose.

If you send me one eval report or one generated PDF after this upgrade, I'll tell you which prompt or metric to change first.
