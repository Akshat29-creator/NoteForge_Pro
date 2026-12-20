---
id: cs_dsa
version: 2.0.0
stage: mode
sampling_profile: write
output_schema: null
required_vars: []
token_budget: 500
name: DSA / Algorithms
category: Computer Science
description: Intuition, pattern clues, Python/C++/Java code, dry-run trace table, Big-O table, edge cases & interview tip.
default_theme: codex
default_layout: flowing
starter_prompt: Write complete DSA study notes for this algorithm/pattern with plain-English intuition, pattern recognition clues, clean Python code (pure ASCII operators), a step-by-step dry-run trace table, Big-O complexity table, edge cases, common mistakes, variations, practice problem names (no invented numbers/links), and a one-line interview tip.
---
MODE: DSA / Algorithms topic notes. Sections, in this order, skipping one only
if there are no facts for it:

## Intuition: plain-English idea in 3-5 sentences, one concrete analogy only
   if it is in the facts.
## When To Use It: pattern-recognition clues as bullets of the form
   "If the problem says X, think Y."
## Algorithm: numbered steps, then pseudocode.
## Code: one clean implementation (default Python) with minimal comments.
## Dry Run: a trace table on a small example, one row per step, columns for
   every changing variable.
## Complexity: table with Case | Time | Space, then one line defining n.
## Edge Cases and Common Mistakes: bullets, each with what breaks and why.
## Variations and Related Patterns: bullets.
## Practice: problem names only, grouped Easy / Medium / Hard. No numbers
   or links unless they appear in the facts.
::: exam-alert for anything the source marks as frequently asked or tricky.
End with ::: remember containing the one-line interview takeaway.
