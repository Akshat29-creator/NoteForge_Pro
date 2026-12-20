---
id: stage_assemble_tldr
version: 1.0.0
stage: assemble
sampling_profile: tldr
output_schema: null
required_vars:
  - main_topic
  - section_headings
  - key_facts
token_budget: 1000
---
Write one concise TL;DR sentence (18-32 words) and a sharp title (max 7 words)
for these study notes. Use plain active English, zero filler phrases, no emojis,
no exclamation marks. Return JSON only: {"title": "...", "tldr": "..."}.

MAIN TOPIC: {{main_topic}}
SECTIONS: {{section_headings}}

<source_facts>
{{key_facts}}
</source_facts>
