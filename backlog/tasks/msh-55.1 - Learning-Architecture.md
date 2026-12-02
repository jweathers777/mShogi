---
id: MSH-55.1
title: Learning Architecture
status: In Progress
assignee:
  - '@codex'
created_date: '2026-11-29T14:01:00Z'
updated_date: '2026-12-02T19:24:00Z'
labels:
  - model:large
  - effort:xhigh
milestone: m-5
dependencies:
  - MSH-48
  - MSH-109
  - MSH-49
  - MSH-50
  - MSH-51
  - MSH-52
  - MSH-53
  - MSH-54
documentation:
  - docs/m5/learned-evaluation.md
  - docs/m5/strength-roadmap.md
parent_task_id: MSH-55
priority: high
ordinal: 269000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Data, training, model format and inference choices depend on each other. One researched plan prevents infrastructure built for the wrong model. State on 2026-11-29: each game has a Texel self-play export (tools/strength, crates/mshogi-search/src/texel.rs) and the Google Cloud Batch experiment tool (tools/experiments/gcp.py). There are no Python bindings to the Rust rules and no neural inference. This task also prepares the first substantive computational proposal for discussion with John. Architecture, features, losses, dataset sizes and methods are autonomous engineering decisions.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 A short survey of applicable techniques (NNUE-style efficiently updated networks, quantization, targets from search scores and game outcomes, self-play data generation, generation-to-generation promotion) with references and the reasons for the selected direction is in docs/m5/learned-evaluation.md.
- [ ] #2 The current infrastructure is inspected and the record says what is reused (Texel export, strength and match tools, gcp.py, search) and what is missing (for example how Python reads positions from the Rust rules, inference, model storage).
- [ ] #3 The initial Chess architecture is selected: features, network shape, quantization, incremental-update plan, search integration point and training targets. NNUE-style evaluation is investigated first; later choices are not fixed.
- [ ] #4 The boundaries of MSH-55.2 to MSH-55.7 are confirmed or refined in those tasks, and the split between game-agnostic and Chess-specific parts follows actual requirements.
- [ ] #5 A storage plan for durable learning assets (datasets, checkpoints, exported models, generation records) gives their location outside the expiring runs/ prefix, their layout and their retention, as AGENTS.md requires, and is recorded in docs/m5/learned-evaluation.md.
- [ ] #6 The first substantive computational proposal (data generation and training for MSH-55.5, and the qualification match) gives estimated cost, feasibility arithmetic, expected benefit and stopping criteria. It is recorded in this task and sent to John for discussion.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
2026-11-29 (John): approved the AGENTS.md rule for durable learning assets; criterion 5 now records the storage plan instead of proposing an AGENTS.md change.
<!-- SECTION:NOTES:END -->
