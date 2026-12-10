---
id: MSH-306
title: Generic Learned-Evaluation Stack
status: Done
assignee:
  - '@claude'
created_date: '2026-12-10T08:45:00Z'
updated_date: '2026-12-10T09:56:00Z'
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
- [x] #1 Native inference supports independently selectable components: linear bypass, clipped or squared clipped ReLU, width, phase output buckets and royal buckets, through a per-game feature map with Chess implemented
- [x] #2 Accumulators use fixed-width i16 lanes in safe Rust; the trainer clamps weights to the game's overflow bound and the loader rejects any model whose exact per-lane bound can overflow, with worst-case tests
- [x] #3 Model format v2 records game, feature map, components, scales and SHA-256; the integer PyTorch reference and Rust agree exactly, including incremental make and unmake
- [x] #4 A generic fixed-node self-play generator writes nested, packed binary shards with search score, result, family and ply, and reports yield, unique positions, duplicates and families
- [x] #5 The trainer trains the template from packed shards and exports v2 models
- [x] #6 Node rate of the three first architectures (A0, A1, A2 in doc-2) against F1 is measured on C3 and on an Apple laptop
- [x] #7 Documentation in docs/m5 describes the stack
- [x] #8 x86_64 builds (product, CI and cloud) target x86-64-v3 with no unsafe code; aarch64 keeps its default target; docs/design.md and docs/development.md state the requirement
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

Speed on C3 (job msh306-speed-c3-1, c3-standard-8, Xeon Platinum 8481C, image stack@sha256:e3f66df9…, commit d7d94ad, one thread, 8 roots x 1M nodes, 3 repeats, random weights for A1/A2): classical 0.95M nodes/s, F1 = A0 topology 1.70M, A1 (w128 CReLU, bypass, 8 output buckets) 1.59M (-7% vs F1), A2 (w256 SCReLU, bypass, 8 buckets) 1.29M (-24%), A2 + 4 mirrored King buckets 0.97M (-43%). Run 97 s; Cloud Build about 7 min on e2-highcpu-8; spend below US$0.25. VM deleted. Evidence: gs://mshogi-experiments-216675633801/runs/MSH-306/msh306-speed-c3-1/. Note: tools.learning.stack submit needs the Pub/Sub controller dependency; the job ran, and I waited with gcloud batch jobs describe.

Steps 6-8 done: generator (crates/mshogi-search/examples/selfplay), shards.py, fit.py, stack.py and Dockerfile.stack; documentation docs/m5/learned-stack.md. Apple laptop sample shard (24 games, 5,000 nodes, F1): 65% of searches kept, about 2.2M nodes/s per thread, identical bytes with 2 and 4 threads. Review by a fresh subagent: 3 bugs (validation split was every 64th game; initialize_from accepted a different feature map; bypass difference could overflow i32) and 4 small items, all fixed in a343d2e. Checks: tools/checks.py run --base origin/main passed (format, clippy, workspace tests, chess deep perft, neural deep tests, desktop); GitHub Actions Rust workspace and Learning tools on Linux, macOS and Windows passed (runs 48518453179, 48518453183).
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Built the generic learned-evaluation stack that the approved campaign (doc-2 revision 2) uses. Native inference (learned.rs) has selectable width, clipped or squared clipped ReLU, linear bypass, royal and output buckets, i16 accumulators and load-time overflow proofs; model format 2. Chess runs on it with piece-square and mirrored King-bucket maps. F1 is bundled as its exact format-2 re-encoding b392c294… (identical scores). A fixed-node self-play generator writes 38-byte packed shards whose prefixes form nested datasets; shards.py reports yield and diversity; fit.py trains and exports format 2 and can start from a smaller model with its exact scores; stack.py runs speed, generation and fits on Cloud Batch. x86-64 builds target x86-64-v3. Speed on C3, one thread: classical 0.95M nodes/s, F1/A0 1.70M, A1 1.59M, A2 1.29M, A2 with King buckets 0.97M. Cloud spend below US$0.25. Follow-up: MSH-305 moves the format-1 campaign tools onto the stack; MSH-55.6 stage 1 needs an opening catalog outside the reserved families.
<!-- SECTION:FINAL_SUMMARY:END -->
