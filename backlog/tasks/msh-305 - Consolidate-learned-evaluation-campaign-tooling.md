---
id: MSH-305
title: Consolidate learned-evaluation campaign tooling
status: Done
assignee:
  - '@claude'
created_date: '2026-12-09T20:03:00Z'
updated_date: '2026-12-10T12:07:00Z'
labels:
  - model:large
  - effort:high
  - learning
dependencies: []
ordinal: 289000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The Chess learning campaigns left two parallel pipelines, tools/learning/iteration and tools/learning/leaf. Each has its own worker, launcher, supply, reservation and clock logic, bound to fixed campaign paths and digests. Move the generic parts into shared modules and keep each campaign's constants in one small file, so that a later campaign or another game does not copy a third pipeline.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Shared modules provide job submission with completion events, opening reservation with exposure protection, development and regression clocks, stratified estimators, and the formal plan and finish
- [x] #2 Each finished campaign keeps only a small constants file and can still replay its stored decisions
- [x] #3 Learning unit tests pass and no stored evidence or asset record changes
- [x] #4 An adaptive multi-candidate equal-time screen plays several candidates against one opponent on common development families in blocks, drops candidates by the paired rule in doc-2 section 8, and reports per-source scores
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. New shared package tools/learning/campaign: objects (digest-bound objects), jobs (Batch submit, completion events, worker dispatch), estimate (pair strength, source-stratified score, paired differences, ordered SPRT), families (opening identities, exposure ledger, source-balanced reservation), matches (native paired games with explicit model files), clock (development and regression blocks with same-source replacements), formal (plan check, observer, finish, promotion), screen (adaptive multi-candidate screen of doc-2 section 8), replay (re-derive stored decisions).
2. Constants files tools/learning/campaigns/msh555.py, msh556.py, msh556_leaves.py, each with its stored decision references and rules; replay reads only durable stored objects.
3. Remove the campaign pipelines iteration/, leaf/, bootstrap/ and the format-1 trainer (network.py, trainer.py, train.py) with their tests. lifecycle reads format-2 model exports. stack.py uses campaign.jobs. The stack image also builds the engine and match runner.
4. Tests: estimators, reservation, screen drop rule, formal stop, replay of each campaign against stored objects (online check, run once and recorded).
5. Docs: learned-stack.md, model-training.md, learned-evaluation.md, training-data.md.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
2026-12-10 (John): approved doc-2 revision 2 first tranche. The campaign needs this consolidation plus the adaptive screen (doc-2 section 8) before Chess stage 1 screening.

From MSH-306 (Generic Learned-Evaluation Stack): the engine now loads only model format 2. Format-1 exports, including the original F1 file a2124a2b…, no longer load natively; the bundled F1 is its exact format-2 re-encoding b392c294… with identical scores. tools/learning/network.py and trainer.py still write format 1, and iteration/common.py still names a2124a2b. Move these tools onto tools/learning/template.py, shards.py and fit.py (docs/m5/learned-stack.md).

Feasibility of the end-to-end check (msh305-check-*): 3 Batch jobs on one c3-standard-4 each (2 physical cores, 2 slots): screen round 0 (2 candidates x 4 pairs), clocked block (4 pairs), formal series (4 pairs, stops at the maximum). Clock 5+0.05, about 40 games of at most 30 s each, so each job ends in about 10 minutes including VM start, well inside the 1,800 s limit. Projected cost: 3 x 0.25 VM-hour x US$0.21 plus one Cloud Build, below US$0.30. Exposed spare families, not a measurement.

Review (fresh subagent): 3 real findings fixed in 409547b. (1) reserve now blocks every family with an exposed member (transitive case tested). (2) formal settings must match a digest-bound approved plan (series, players, models, bank, maximum, SPRT, clock, slots, image). (3) spare replacements skip families used by this or any earlier block. Also: H1 without promote is an error, continued blocks must keep candidate/bank/clock, screen rounds keep rows and replay as 'screen', replay reads sources from settings, per-source screen score tolerates thin sources.
Replay (python -m tools.learning.campaign.replay msh555 msh556 msh556_leaves): all 12 stored decisions re-derived (MSH-55.5 ranks full64/full64-extension and formal H1 from counts; 556 v1 clocks 64/continue/stop; leaves approvals, first pass, classical and attribution measured, formal H0 from 856 rows).
Exposure ledger from msh556_leaves.EXPOSURE: 1,036,905 keys in 9 s.
End-to-end check (commit 409547b, image stack@sha256:821ccfb58a184b8f311b1053cd976d47b5a4b483ed71cfe8c6952f3191186270, 3 jobs on c3-standard-4, 2 slots, 5+0.05, exposed spares): screen round 0 dropped synthetic (paired -0.4375 +/- 0.1875) and finished with classical; block check measured 0.625 +/- 0.198 and replays; formal series stopped at its maximum 4 with no decision. Jobs 38-130 s; no VMs left. Cost about US$0.30 (two Cloud Builds about 0.25, VMs about 0.03). Evidence gs://mshogi-experiments-216675633801/runs/MSH-305/; check objects in learning/.../sources/msh305-check/.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Consolidated the learned-evaluation campaign tooling. New shared package tools/learning/campaign: digest-bound objects, Batch jobs with Pub/Sub completion events and one worker, opening families with the exposure ledger and source-balanced reservation, the native paired-game runner with explicit model files, source-stratified and paired estimators with the ordered SPRT, clocked blocks with disjoint same-source replacements, the adaptive multi-candidate screen of doc-2 section 8, the formal test checked against an approved plan, standard operations and replay. Each finished campaign (msh555, msh556, msh556_leaves) is one constants module in tools/learning/campaigns; replay re-derives all 12 stored game decisions from durable objects. Removed the iteration, leaf and bootstrap pipelines and the format-1 trainer (about 13,000 lines); lifecycle reads format-2 exports, cli.py keeps the model and generation commands, stack.py uses the shared jobs, and one stack image now also holds the engine, match runner, strength helper and native identity module. No stored evidence or asset record changed; the F1 generation record still reads.
Checks: 43 learning tests; Learning tools CI and tooling checks on Linux, macOS and Windows; fresh-agent review with 3 real findings fixed; cloud end-to-end check of screen, block and formal (about US$0.30, no VMs left).
Follow-up: MSH-55.6 stage 1 defines its campaign module (OPERATIONS from stack plus operations.standard, RULES, promote) and reserves its banks from msh556_leaves.EXPOSURE.
<!-- SECTION:FINAL_SUMMARY:END -->
