---
id: stage_plan_outline
version: 1.1.0
stage: plan
sampling_profile: plan
output_schema: OutlinePlan
required_vars:
  - facts_json
  - mode
  - target_pages
  - element_toggles
  - expand_gk
token_budget: 2800
---
Plan the study notes. Return JSON only, matching the schema.

INPUT:
- MODE: {{mode}}
- TARGET PAGES: {{target_pages}}
- REQUIRED SECTION HEADINGS: {{required_sections}}
- LAYOUT WORD BUDGET: {{total_word_budget}} prose words (element-weighted, NOT 420 w/page)
- ELEMENT TOGGLES: {{element_toggles}}
- EXPAND: {{expand_gk}}

<source_facts>
{{facts_json}}
</source_facts>

RULES
- When REQUIRED SECTION HEADINGS are listed, include sections using those exact heading words in teaching order (for example: Intuition, Algorithm, Code, Complexity).
- Every fact with importance 3 must be assigned to a section. Never assign a fact to two sections.
- For each section give: id, title (max 8 words), goal (one sentence), fact_ids, elements (table, diagram, code, formula, callout, image), est_words.
- Sum of est_words across all sections must stay near LAYOUT WORD BUDGET (reduce prose when code, tables, or diagrams consume page height).
- Add no section that has no facts, unless EXPAND is on (then mark it "ai_added": true).
