---
id: MSH-306
title: Generic Learned-Evaluation Stack
status: In Progress
assignee:
  - '@claude'
created_date: '2026-12-10T08:45:00Z'
updated_date: '2026-12-10T09:08:00Z'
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

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Native generic module crates/mshogi-search/src/learned.rs: v2 format, i16 accumulators, load-time overflow proofs, bypass, CReLU/SCReLU, output and royal buckets. Done.
2. Chess on the module: chess_features layouts (piece-square, King-mirror-4), chess_model::Neural with stale-perspective rebuild after King bucket changes. Done.
3. Python template (tools/learning/template.py, chess_template.py) with exact integer reference; v2 synthetic fixture. Done.
4. Re-encode F1 exactly as v2 (b392c294…), bundle it, parity tests against the v1 reference. Done.
5. x86-64-v3 Cargo target and docs. Done.
6. Fixed-node self-play generator with nested packed shards, yield and diversity counts (native binding).
7. Trainer for the template on packed shards; v2 export; CPU/GPU benchmark hooks.
8. Node rate on C3 (stage 0 cloud step), docs in docs/m5, full checks, review, integrate.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
2026-12-10 (John): Rust safety is important. Use a newer x86-64 target (x86-64-v3) for vectorized inference rather than runtime dispatch, which would need unsafe code or a dependency that contains it. aarch64 targets keep their default (NEON is baseline).

Checkpoint on claude/msh-306-generic-learned-stack: steps 1-5 done. F1 re-encoded as v2 b392c294f3829c2a636484d7d9526e1c3ae99e256d7a41af317ec72e4fced8dc: identical integer scores to the original a2124a2b export on 21,597 opened-test positions (Python) and on 11 FENs natively (tools/learning/fixture/f1-vectors.json). Finished-campaign tests now use the bundled re-encoding; campaign code still names a2124a2b (MSH-305 scope). Apple laptop, one thread, 8 roots x 300k nodes, two runs (random weights for A1-A3): classical 1.35-1.42M nodes/s, F1 2.06-2.25M, A1 (w128 CReLU bypass 8 buckets) 1.70-1.87M, A2 (w256 SCReLU bypass 8 buckets) 1.35-1.56M, A2 + 4 mirrored King buckets 1.10-1.17M, w512 SCReLU 1.11-1.20M. Checks so far: mshogi-search lib 168 tests, console and desktop-session tests, learning suite 76 tests, workspace clippy -D warnings. Next: step 6 (generator).
<!-- SECTION:NOTES:END -->
