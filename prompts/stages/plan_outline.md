---
id: stage_plan_outline
version: 1.0.0
stage: plan
sampling_profile: plan
output_schema: OutlinePlan
required_vars:
  - facts_json
  - mode
  - target_pages
  - element_toggles
  - expand_gk
token_budget: 2600
---
Plan the study notes. Return JSON only, matching the schema.

INPUT:
- MODE: {{mode}}
- TARGET PAGES: {{target_pages}}
- ELEMENT TOGGLES: {{element_toggles}}
- EXPAND: {{expand_gk}}

<source_facts>
{{facts_json}}
</source_facts>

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
