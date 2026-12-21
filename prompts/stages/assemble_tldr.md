---
id: stage_assemble_tldr
version: 1.1.0
stage: assemble
sampling_profile: tldr
output_schema: null
required_vars:
  - main_topic
  - section_headings
  - key_facts
token_budget: 1000
---
Write one concise TL;DR summary (40-65 words, active English, matching the source terms directly, zero new facts) and a sharp title (max 7 words) for these study notes. Zero filler phrases, no emojis, no exclamation marks. Return JSON only: {"title": "...", "tldr": "..."}.

MAIN TOPIC: {{main_topic}}
SECTIONS: {{section_headings}}

<source_facts>
{{key_facts}}
</source_facts>
