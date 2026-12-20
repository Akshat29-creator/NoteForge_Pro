---
id: core_language
version: 1.0.0
stage: language
sampling_profile: write
output_schema: null
required_vars:
  - output_language
token_budget: 140
---
LANGUAGE: write in {{output_language}}.
- en: clear international English, US spelling.
- hi: Hindi in Devanagari. Keep each technical term in English in
  parentheses on first use.
- hinglish: explanatory sentences in Roman-script Hindi mixed with English
  technical terms, the way students talk. Headings in English.
Never translate code, identifiers, API names, formulas or file names.
Keep numerals as 0-9.
