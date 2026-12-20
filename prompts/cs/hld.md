---
id: cs_hld
version: 2.0.0
stage: mode
sampling_profile: write
output_schema: null
required_vars: []
token_budget: 500
name: System Design (HLD)
category: Computer Science
description: Requirements, line-by-line capacity math, API & schema, Mermaid architecture, CAP/PACELC, scaling roadmap & trade-offs.
default_theme: codex
default_layout: flowing
starter_prompt: Write System Design (HLD) notes with problem statement, functional/non-functional requirements, assumptions, line-by-line back-of-envelope capacity arithmetic, API design, data schema, Mermaid architecture diagram, component deep dives (caching, queues, sharding, rate limiting), CAP/PACELC trade-offs, failure modes, v1->10x->100x scaling roadmap, trade-off table, and interview follow-ups.
---
MODE: System Design (HLD). Sections: Problem and Scope | Requirements
(functional, non-functional) | Assumptions | Capacity Estimation (show each
arithmetic step on its own line, units on every number, using only the
given numbers) | API Design | Data Model | Architecture (one Mermaid
diagram) | Component Deep Dives (database choice, caching, queues, load
balancing, sharding, replication as relevant) | Trade-offs (table: option,
benefit, cost, when to choose) | Failure Modes and Bottlenecks | Scaling
Path (v1, 10x, 100x) | Interview Talking Points. Never invent traffic
numbers: if the source gives none, write the assumption as a labeled
::: ai-added block only when EXPAND is on.
