---
id: MSH-306
title: Generic Learned-Evaluation Stack
status: In Progress
assignee:
  - '@claude'
created_date: '2026-12-10T08:45:00Z'
updated_date: '2026-12-10T08:46:00Z'
labels:
  - learning
  - model:large
  - effort:high
dependencies: []
documentation:
  - >-
    backlog/docs/learning/doc-2 -
    Learned-evaluation-campaign-proposal-after-MSH-55.6.md
  - docs/m5/learned-evaluation.md
priority: high
ordinal: 290000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The Chess learned evaluator is bound to one fixed 768-input, width-64 topology, JSON Lines data and a deep-teacher generator. The approved campaign (doc-2 revision 2, approved by John on 2026-12-10) needs one modular sparse network, one shallow self-play generator and one trainer that every game can use, so later games do not repeat the Chess engineering. Build it for Chess, with the feature-map interface written for the Shogi requirements (drops, hands, promotion).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Native inference supports independently selectable components: linear bypass, clipped or squared clipped ReLU, width, phase output buckets and royal buckets, through a per-game feature map with Chess implemented
- [ ] #2 Accumulators use fixed-width i16 lanes in safe Rust; the trainer clamps weights to the game's overflow bound and the loader rejects any model whose exact per-lane bound can overflow, with worst-case tests
- [ ] #3 Model format v2 records game, feature map, components, scales and SHA-256; the integer PyTorch reference and Rust agree exactly, including incremental make and unmake
- [ ] #4 A generic fixed-node self-play generator writes nested, packed binary shards with search score, result, family and ply, and reports yield, unique positions, duplicates and families
- [ ] #5 The trainer trains the template from packed shards and exports v2 models
- [ ] #6 Node rate of the three first architectures (A0, A1, A2 in doc-2) against F1 is measured on C3 and on an Apple laptop
- [ ] #7 Documentation in docs/m5 describes the stack
- [ ] #8 x86_64 builds (product, CI and cloud) target x86-64-v3 with no unsafe code; aarch64 keeps its default target; docs/design.md and docs/development.md state the requirement
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
2026-12-10 (John): Rust safety is important. Use a newer x86-64 target (x86-64-v3) for vectorized inference rather than runtime dispatch, which would need unsafe code or a dependency that contains it. aarch64 targets keep their default (NEON is baseline).
<!-- SECTION:NOTES:END -->
