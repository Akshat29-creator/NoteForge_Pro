---
id: stage_extract_facts
version: 1.0.0
stage: extract
sampling_profile: extract
output_schema: ExtractedChunkFacts
required_vars:
  - chunk_id
  - chunk_text
token_budget: 2400
---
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
