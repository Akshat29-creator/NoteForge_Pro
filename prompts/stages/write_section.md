---
id: stage_write_section
version: 1.0.0
stage: write
sampling_profile: write
output_schema: null
required_vars:
  - title
  - goal
  - elements
  - est_words
  - previous_title
  - facts_for_this_section
  - glossary
  - images_for_this_section
token_budget: 3200
---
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
fact ids. Keep each code function and its sample call / print(...) together
inside ONE complete runnable fenced block — never split a definition from its
call. Stop when the section is complete.
