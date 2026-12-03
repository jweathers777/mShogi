---
id: MSH-55.1
title: Learning Architecture
status: Done
assignee:
  - '@codex'
created_date: '2026-11-29T14:01:00Z'
updated_date: '2026-12-03T09:19:00Z'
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
- [x] #1 A short survey of applicable techniques (NNUE-style efficiently updated networks, quantization, targets from search scores and game outcomes, self-play data generation, generation-to-generation promotion) with references and the reasons for the selected direction is in docs/m5/learned-evaluation.md.
- [x] #2 The current infrastructure is inspected and the record says what is reused (Texel export, strength and match tools, gcp.py, search) and what is missing (for example how Python reads positions from the Rust rules, inference, model storage).
- [x] #3 The initial Chess architecture is selected: features, network shape, quantization, incremental-update plan, search integration point and training targets. NNUE-style evaluation is investigated first; later choices are not fixed.
- [x] #4 The boundaries of MSH-55.2 to MSH-55.7 are confirmed or refined in those tasks, and the split between game-agnostic and Chess-specific parts follows actual requirements.
- [x] #5 A storage plan for durable learning assets (datasets, checkpoints, exported models, generation records) gives their location outside the expiring runs/ prefix, their layout and their retention, as AGENTS.md requires, and is recorded in docs/m5/learned-evaluation.md.
- [x] #6 The first substantive computational proposal (data generation and training for MSH-55.5, and the qualification match) gives estimated cost, feasibility arithmetic, expected benefit and stopping criteria. It is recorded in this task and sent to John for discussion.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
Inspect the Chess search, replay/export, strength and Batch paths and published methods. Specify a small quantized model, its data and safe Rust interface, and reusable storage. Align the delivery tickets, price one bootstrap and qualification proposal from measured project data, present it to John, and check the documents and Backlog.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
2026-11-29 (John): approved the AGENTS.md rule for durable learning assets; criterion 5 now records the storage plan instead of proposing an AGENTS.md change.

### Initial MSH-55.5 bootstrap and qualification estimate (reference sizing)

One campaign on Google Cloud Batch in us-central1, using c3-standard-4 CPUs and a Cloud Build image pinned by digest. Request US$10 total for generation, training and the formal match together. Estimated campaign allowance is $8.96. No training, match or cloud job ran in MSH-55.1. The expected benefit is a cheap static score that learns some consequences of deeper classical search while the final outcome corrects some teacher errors. Whether this improves equal-time play against a strong classical engine is unknown.

- **Data.** Freeze the classical executable from the accepted Chess engine at the start of MSH-55.5 (also the match baseline). Generate 8,192 distinct, seeded eight-ply training openings with Rust-legal moves. Use one fixed-work trajectory per seed. The two color assignments of deterministic same-engine self-play can otherwise duplicate a game. Reserve 2,400 independently seeded, distinct, balanced eight-ply qualification roots first using the strength openings tool at depth 4, 50,000 nodes, |score| ≤100 cp. Exclude reserved opening families and inputs from training. Play with 4,096 nodes/move and label sampled pre-move histories at 32,768 nodes, maximum depth 8, with fresh search state per fixed-work root. Keep the yield and actual depths. Use the sampling and 80/10/10 split in the design.
- **Generation feasibility.** MSH-168 recorded 728,034 plies/6,000 games (121 per game), with 5,999 native conclusions. At 120 plies/game, one sample per two plies and an assumed 50% surviving the quiet-move, material and outcome filters, expect 245,760 rows before deduplication (about 197,000 training rows). The planning rate is 250,000 nodes/s per active worker, versus roughly 1.14 million in MSH-168's short search benchmark. Playing and relabeling cost at most 4.03 + 8.05 billion nodes at this expected length and yield. Allow 13.42 worker-hours of search and 17.07 worker-hours of overhead (50 ms per played ply or relabel); at two effective workers per VM, about 15.25 VM-hours. With the ordinary 500-ply game limit, even 250 relabels plus all move searches cost about 41 s of search plus 38 s overhead under those assumptions, within 180 s. Fixed-work generation uses no game clock. Budget 17 VM-hours for this stage. MSH-55.2 measures complete-game throughput, yield, wall time and rejection reasons on its small fixture; reforecast using the first approved Batch data, retaining those games.
- **Training.** Run one seeded CPU/PyTorch fit of the 49,345-parameter network with batches of 1,024 and up to 20 passes. Stop after three validation passes without improvement or after the 20th pass. Select the lowest validation loss and inspect the untouched test split once. At 197,000 training rows × 20 / an assumed 1,000 rows/s, training takes about 1.1 hours. Allow two VM-hours including validation, export and checkpoint I/O. MSH-55.3 measures this rate with a small CPU fit. Use the integer-reference parity checks, equal-node benchmark and development tactical/blunder screen as diagnostics. Export one candidate before the formal match.
- **Match.** Use the product UCI engine on both sides, the current Rust `mshogi-match run` / `replay` path that MSH-185 used for real clocks, and the strength tool's seed-ordered pentanomial test. The internal Chess match route caps search at depth 8. Send only `wtime/btime/winc/binc` on UCI search, one engine thread each, same hash size, equal 5 s + 0.05 s/move, paired colors, up to 500 post-opening plies (the UCI runner counts the opening, so set max_plies to 508). Run individual openings through the runner and combine their results in seed order. At 120 plies both clocks supply 16 s total and at 500 they supply 35 s. Allow 65 s for a game, 60 s for a move response, and separate replay/cleanup time. Project 45 s average per game including launch, replay and stragglers, then 4,800 games × 45 s / 4 game slots = 15 VM-hours. Allow 18 VM-hours for the match. Each stage fits the Batch 48-hour task maximum; use measured full-game occupancy and required staging/cleanup time when setting job limits. Save cumulative pair counts, opening results and next unused seed across batches so one SPRT controls the complete match.
- **Decision.** H0 = 0 Elo, H1 = +10 Elo, alpha = beta = 0.05, minimum 30 pairs, maximum 2,400 pairs. MSH-168's 597-pair estimate and interval imply roughly 0.081 pair-score variance. With score gap 0.01439 at +10 Elo, expected evidence at H1 reaches ln(19) at about 2 × 0.081 × ln(19) / 0.01439² = 2,305 pairs. This justifies extending the default 600-pair maximum and does not guarantee a decision. Promote only at the upper boundary, retain the classical baseline at the lower boundary, and report no decision at the sample or resource limit without a crossing. Keep all attempted games and score only replay-verified pairs under the harness rules.
- **Cost and pause.** At the $0.201608/VM-hour price used in MSH-185, (17 + 2 + 18) hours cost $7.46. Allow $1.50 for opening screening, diagnostics, build, disks, transfers, startup and storage, giving $8.96. Recheck actual prices and measured throughput before launch. At 1 GiB of durable regional Standard storage the ongoing charge is about $0.02/month, separate from the first month. After each normal checkpoint, compare spent, active and next-unit cost with $10. Warn John as soon as the forecast threatens completion, with spend so far, what still fits and the higher total needed for the remaining work. Continue what fits. If the next useful unit cannot fit, stop dispatch, safely settle active work and verify cloud cleanup. Upload assets and evidence, commit cost, result and exact next seed/checkpoint on the task branch, and leave MSH-55.5 In Progress. Resume without discarding earlier samples or pairs after any approved increase. [VM price basis in the Chess anchor](../../docs/m5/chess-anchor-method.md#sequential-selection-and-resource-stops), [regional storage prices](https://cloud.google.com/storage/pricing).

Architecture handoff on codex/msh-55.1-learning-architecture. The design and MSH-55.2–55.7 ownership are recorded. Bucket metadata verified regional Standard storage with a single 60-day Delete rule matching runs/ only. Next: present the compute proposal to John and verify the final documents, task graph and integration.

The coordinator presented the $8.96 estimate, $10 proposed total, qualification rule and future approval boundary to John on 2026-12-02. Campaign approval is pending for MSH-55.5. Documentation checks verified 11 local links/anchors, the six child-task boundaries, the parameter count and export size, cost estimates, game limits and SPRT sizing. Backlog doctor and whitespace checks passed. The repository check selected no product suites.

2026-12-03 (John): Practical playing strength and a repeatable mShogi-only learning method are the objective. The 49,345-parameter design and approximately 197,000 training positions are reference sizing from the first proposal. Its $10 budget is not a sizing objective or campaign approval. MSH-55.5 uses evidence to choose capacity, corpus and teacher effort for practical strength. Compare plausible configurations and give this reference no preference. John is open to materially more compute when the proposal shows a credible path to stronger engines.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Selected a 49,345-parameter Chess NNUE-style evaluator with shared Rust features, integer inference, search and outcome targets, and durable GCS assets. Refined MSH-55.2 through MSH-55.7 and presented the first bootstrap/qualification proposal to John. Documentation, Backlog and feasibility checks passed. MSH-55.2 (Training Data Infrastructure) is next. MSH-55.5 needs John's approval before spending.
<!-- SECTION:FINAL_SUMMARY:END -->
