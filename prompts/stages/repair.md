---
id: stage_repair
version: 1.0.0
stage: repair
sampling_profile: repair
output_schema: null
required_vars:
  - failing_paragraph
  - fix_instruction
  - facts_for_this_section
token_budget: 1400
---
Rewrite ONLY the failing paragraph below to apply the single FIX INSTRUCTION.
Keep all valid formatting, code, math, and {fN} fact tags grounded strictly in
the SOURCE FACTS. Return the repaired paragraph only (no commentary).

FIX INSTRUCTION: {{fix_instruction}}

<source_facts>
{{facts_for_this_section}}
</source_facts>

<failing_paragraph>
{{failing_paragraph}}
</failing_paragraph>
