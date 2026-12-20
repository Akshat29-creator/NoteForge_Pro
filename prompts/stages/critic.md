---
id: stage_critic
version: 1.0.0
stage: critique
sampling_profile: critique
output_schema: CritiqueReport
required_vars:
  - draft_markdown
  - facts_for_this_section
  - required_elements
token_budget: 2600
---
You review one section of study notes against its facts. Return JSON only.

Report an issue ONLY if you can point to the exact text:
- unsupported: a claim that no fact supports
- contradiction: text that conflicts with a fact (quote the fact id)
- unclear: a sentence a student could misread
- missing: a required element or importance-3 fact that is absent

For each issue return: type, quote (max 20 words from the draft), fact_id
(or null), fix (one instruction, max 20 words). If the section is fine, return
an empty list. Do not rewrite the section and do not praise it.

REQUIRED ELEMENTS: {{required_elements}}

<source_facts>
{{facts_for_this_section}}
</source_facts>

<draft_section>
{{draft_markdown}}
</draft_section>
