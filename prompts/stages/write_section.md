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
fact ids in prose only — NEVER place `{fN}` tags inside fenced code blocks
(`` ```python ```` etc.). Keep every fenced Python block completely
self-contained (include needed imports and minimal toy data; never leave
undefined variables like C, w, X_train, or bare `return` outside `def`).
Always terminate `while` loops on every branch (for example `else: break` in
sift_up/sift_down). Keep each function and its sample call together in ONE
runnable block. Stop when the section is complete.
