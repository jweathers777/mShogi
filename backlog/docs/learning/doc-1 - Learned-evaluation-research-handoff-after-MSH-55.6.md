---
id: doc-1
title: Learned-evaluation research handoff after MSH-55.6
type: guide
created_date: '2026-12-09T20:03:00Z'
updated_date: '2026-12-11T09:09:00Z'
tags:
  - learning
  - chess
  - handoff
---
Status on 2026-12-09. Written for a new coordinator who will reassess the
learned-evaluation program. You do not need earlier conversations to use it.
Program rules are in `docs/m5/learned-evaluation.md`. The full run history is
in the notes of MSH-55.6 (Iterative Self-Improvement) and MSH-55.5 (Classical
Bootstrapping). This document gives the state, the evidence and the open
questions. It does not recommend a next campaign.

Labels used below:
- **Measured:** a direct result with its sample size and uncertainty.
- **Inference:** a conclusion drawn from measurements. Other readings are
  possible.
- **Hypothesis:** not tested.

## 1. Current state

- **Incumbent:** Chess generation F1 `36c869f3…`, model `a2124a2b…`, a
  width-64 sparse two-perspective network. In MSH-55.5 it qualified against
  frozen classical `33cf3c46…` at 60+0.6. The SPRT reached H1 at 457 pairs:
  53.94%, +27.4 Elo. Classical is still the product default. A learned
  generation is not promoted.
- **MSH-55.6 attempts:** two campaigns tried to build a better generation from
  F1. Neither produced a stronger generation. Acceptance criterion #3 of
  MSH-55.6 is still open. The task stays In Progress.
- **Spend:** campaign 1 cost about $7.64 (cap $18). Campaign 2 cost about
  $6.82 for development (cap $15) and $9.38 for formal qualification
  (cap $45). These are infrastructure estimates from VM and build time.
  Storage and operations are excluded.
- **Cloud:** on 2026-12-09 no VMs, disks, addresses, active Batch jobs,
  Pub/Sub subscriptions or builds remain.

## 2. What the two MSH-55.6 campaigns did

### Campaign 1: knowledge sources (store `self-improvement-556-v1`)

- **Data:** F1 played 2,048 self-play games, 224,430 plies. F1 searches
  labeled positions from these games and from archived games. Contrasts at a
  matched 2,048 updates, width 64, with paired family SE:
  - Deep (524k-node) search targets instead of shallow ones on old roots
    raised validation MSE by .0000465 ± .0000207. More search did not give
    a better fit under this objective.
  - Adding 25% game outcomes to shallow targets raised MSE by
    .000203 ± .000049.
  - Adding genuine F1 trajectories to deep targets lowered MSE by
    .0000798 ± .0000464.
- **Selection:** a 256-family move panel locked candidate `aafc4012` (model
  `6ba14ce1`). Under the F1 judge it gained +.002137 ± .000896.
- **Play vs F1 at 60+0.6:** 384 pairs, 50.59% [48.35, 52.83], +4.1 Elo.
  It stopped at the development threshold, before formal qualification.
- **Width 128:** trained to a plateau, best MSE .012511 against .012706 for
  width 64. It ran slower natively (539k against 621k nodes/s) and scored
  49.74% [45.06, 54.41] in 96 pairs vs F1.
- Permanent decision record: `self-improvement-556-v1/development-decision.json`
  (SHA-256 `048e4979…`).

### Campaign 2: search-leaf supervision (store `self-improvement-556-leaves-v2`)

- **Method:** F1 played neural self-play. At sampled positions F1 proposed
  alternative moves. Each forced alternative was searched deeper (524k
  nodes), and the deep value was projected onto the static leaf position of
  the shallow principal variation. The student was trained with pointwise
  soft BCE on those leaves, mixed with anchor positions from earlier data.
- **Data:** an 8,192-pair corpus in 6,408 families (`study/8192/corpus.json`)
  and a nested 4,096-pair corpus.
- **Fits:** ten width-64 arms with different leaf and legacy weights, and
  broad, retained and shadow data. On held leaf BCE no arm differed from F1
  by more than about one paired SE.
- **Panel:** under F1 judgment at 524k nodes, every entrant chose worse moves
  than F1, by −.0007 to −.0016 (SE about .0006). Classical judgment agreed in
  sign. The fixed priority rule locked broad-legacy, model `e4ef5a6d`
  (generation `ed29ca33`).
- **Development vs F1:** 192 pairs gave 53.65% [50.58, 56.72], +25 Elo. This
  passed the 53% screen. Against classical, 192 pairs gave 55.99%
  [52.18, 59.80]. Attribution against matched broad-leaf, 96 pairs, gave
  51.04% [46.73, 55.35].
- **Formal vs F1:** fresh v1 qualification bank, 800 book, 800 human and
  1,600 seeded families, interleaved. The SPRT (0 / +10 Elo, α = β = .05)
  reached **H0 at 856 pairs**: 382/939/391, 49.74%, −1.8 Elo [−11.2, +7.5],
  LLR −2.993. By source: book 50.47%, human 48.48%, seeded 50.00%.
- **Overshoot accounting:** `formal/result.json` reports `overshoot: 0`. That
  field is wrong. `decision.formal_prefix` received only the rows up to the
  stopping point, so it always returned 0. A local recount of the evidence
  found:
  - pairs 0–855 are complete and contiguous, and they reproduce the stored
    pentanomial and LLR;
  - 50 more pairs completed after the boundary, at indexes 856–956, scoring
    52.5%;
  - no pairs started without completing;
  - all 906 complete pairs together scored 49.89%.

  The decision uses only the 856-pair prefix. The extra pairs are separate
  evidence and do not change it. Commit "Report formal post-boundary pairs…"
  fixes the field for later runs. The stored result is immutable and was not
  rewritten.

## 3. Established findings

1. **Measured:** both locked descendants of F1 were within about ±10 Elo of
   F1 at 60+0.6: +4 (384 pairs) and −1.8 (856 pairs). The methods tried did
   not improve F1 by the +10 Elo that the test was designed to detect.
2. **Measured:** in campaign 2 the development pass (+25 Elo, 192 pairs) did
   not repeat on fresh formal families. If the true effect were 0, a
   192-pair block passes 53% about 2% of the time (pair variance .040, SE
   1.45 percentage points).
   **Inference:** the most likely explanation is a chance high result,
   possibly together with differences between the development and formal
   opening sources. This campaign cannot separate the two.
3. **Measured:** offline diagnostics did not predict play in either
   campaign.
   - Campaign 1: positive panel, null play.
   - Campaign 2: negative panel, a development pass, then a null formal
     test.
   - Held BCE and MSE differences were within noise. Width 128 had better
     MSE and no better play.
4. **Measured:** against F1, the pair-score variance was .040 to .047 and
   about 55% of games were draws. Plans had used .081, from classical-era
   matches. Self-similar opponents need fewer pairs than those plans
   assumed.
5. **Measured:** F1-taught targets in campaign 1:
   - Deeper search targets and outcome blending did not improve fitted
     error.
   - New F1 trajectories helped slightly.
   - These results describe the fitted loss, not playing strength.
6. **Measured:** the finalist e4ef5a6d scored 55.99% against classical in 192
   pairs. F1 scored 53.6–53.9% against classical in MSH-55.5. The openings
   differ, so these numbers are not a paired comparison of the two models.
7. **Measured:** the infrastructure works end to end. It covers:
   - reservation with exposure protection;
   - native label and game generation;
   - training, export and native integer parity;
   - notified Batch jobs and ordered SPRT with replay checks;
   - durable asset records.

   There were zero clock flags and zero unscored pairs in about 3,000 pairs
   at 60+0.6. A pair costs about $.0113 on c3-standard-4 with 2 slots.

## 4. Limitations of the current selection method

- **Single finalist:** a campaign plays one locked candidate. That choice
  rests on proxies (held loss, move panel, fixed priority) whose predictive
  value for play was never shown. In both campaigns the proxy ranking and
  play disagreed.
- **Circular judge:** the panel judges moves with F1 search, or classical
  search. A student that copies F1's preferences scores well under F1's
  judge, whatever its real strength. Classical judgment is weaker than F1.
- **Low-power screen:** a 192-pair screen has an SE of about 10 Elo. The 53%
  threshold is about +21 Elo. A pass that comes from a small true effect
  comes mostly from luck, so the result is biased upward (the winner's
  curse). Fresh formal families corrected this here, as designed.
- **Sources at the margin:** gains are small, and the human and seeded
  sources differed by 2–8 percentage points between blocks. Results move
  with the source mix.
- **Fixed limits:** training budgets were small, at most 16,384 updates and
  8,192 leaf pairs. Fitted improvements were at the noise floor of the held
  metrics. The diagnostics could not resolve effects of the size that
  matter.
- **Panel timing:** the move panel chose moves with `go movetime 1000`.
  Panel choices therefore depend on machine load and cannot be reproduced
  exactly. Use a node limit if a later campaign locks candidates with the
  panel.
- **One time control:** all play was at 60+0.6. Nothing tells us whether a
  candidate would differ at longer controls.

## 5. Open questions

These are untested. Each one is a hypothesis.

- **Search coupling:** search pruning margins, futility and move-ordering
  heuristics were tuned for the classical evaluation scale. A learned score
  can need different margins. No search retuning was done with F1.
- **Features and architecture:**
  - king-conditioned features (HalfKP-style);
  - a second nonlinear layer, used natively;
  - a material bypass;
  - larger widths with a matched speed budget.

  Only width 64 and 128 with the same topology were played.
- **Learning loop:**
  - multiple generations of self-play reinforcement;
  - larger self-play corpora (more than 32k games);
  - win/draw/loss targets at the scale of modern NNUE training;
  - longer training.

  Every campaign started from F1 at about 2–8k updates of fine-tuning.
- **Data scale:** whether gains need one to two orders of magnitude more
  positions than these campaigns used. Their cost per position is known.
- **Selection:** whether a cheap, many-candidate equal-clock tournament (for
  example a few hundred pairs each, with a correction for multiple
  comparisons) selects better than offline proxies. The low pair variance
  vs F1 makes this cheaper than the plans assumed.
- **Opening sources:** whether gains depend on the human, book or seeded
  source. Recorded per-source scores exist for each match.

## 6. Relevance to the other mShogi games

- **General infrastructure:**
  - the asset store and lifecycle (datasets, checkpoints, exports,
    generations);
  - Batch submission with Pub/Sub completion;
  - pentanomial SPRT and ordered stopping;
  - family reservation and exposure protection;
  - per-source reporting.
- **Chess-specific:**
  - the 768 piece-square inputs per perspective;
  - the native training binding;
  - opening sources (book, human 2013 games, seeded legal lines).
- **Inference:** a variance of .04 for nearly equal engines comes from Chess.
  Other games have other draw rates; Shogi variants have few draws, which
  raises variance. Measure it before planning test sizes.
- **Hypothesis:** drops, promotion and large boards (Chu, Tenjiku, with
  Lion and Fire Demon moves) need different feature sets and incremental
  update rules. Their cost per game will be much higher than in Chess.

## 7. Where the evidence and reusable parts are

Durable store: `gs://mshogi-experiments-216675633801/learning/chess/mshogi.chess.match.v1/`.
Retention follows `docs/m5/learned-evaluation.md`: no automatic expiry
outside `runs/`.

| Location | Contents |
| --- | --- |
| `generations/` | 11 records. Baseline `33cf3c46`. Qualified F1 `36c869f3`. Candidates, including `aafc4012` (campaign 1) and `ed29ca33` (campaign 2). |
| `models/`, `checkpoints/`, `datasets/` | All exports and checkpoints of the 19 registered fits and 10 leaf-study arms. All were checked retrievable on 2026-12-09. Datasets include `29f69cd3` (campaign-1 F1 self-play) and `3638b207` (leaf trajectories). |
| `sources/bootstrap-611137b/` | MSH-55.5: corpus, fits, F1 qualification (`pointwise-formal-v1/`). |
| `sources/self-improvement-556-v1/` | Campaign 1: reservation and banks, including the unused 256-family sealed test. Width study, study fits, clocks, decision. `jobs/<name>/` holds each job's settings, cloud and Batch specs. |
| `sources/self-improvement-556-leaves-v2/` | Campaign 2: reservation and exposure maps, leaf and corpus data (`study/4096`, `study/8192`), fits (`study/fits/`), panel, `study/selection.json`, `clocks/{first,classical,attribution}.json`, `formal/result.json`, `formal-approval.json`, `jobs/`. |

- **Temporary match evidence:** raw game reports, PGN-like records and logs
  are under `gs://mshogi-experiments-216675633801/runs/MSH-55.6/`. They
  expire under the 60-day `runs/` rule. Result summaries with per-pair rows
  are kept in the source folders above.
- **Unused reserved families:** the v1 qualification bank has 2,294
  families that the formal test never played: the 51 gap indexes from 871
  to 955 and indexes 957–3199. Post-boundary indexes 906, 908, 910, 920,
  921, 924, 926, 936, 940, 942 and 956 were played. The exposure audit of
  2026-12-10 (doc-2, section 3) found none of the 2,294 in any training,
  validation, test, game, development, panel, attribution or screen record.
  For current eligibility, see the later stage-1 prefix audit in doc-2
  section 3. All 2,294 stay reserved.
- **Sealed test:** the v1 256-family sealed test is still unopened. The rules
  allow it to be scored only after a formal H1.

Code to reuse (branch merged to `main`):

| Code | Purpose |
| --- | --- |
| `tools/learning/{train,trainer,network,lifecycle,assets,generate}.py` | Training, export, asset store |
| `tools/learning/native/` | Native binding for game, label and PV generation |
| `tools/learning/bootstrap/{matches,decision,formal}.py` | Native match runner with replay, pair reading, ordered SPRT |
| `tools/learning/iteration/` | Campaign-1 pipeline. `batch.py` submits jobs and waits on Pub/Sub. `clock.py` stages development and regression clocks. |
| `tools/learning/leaf/` | Campaign-2 pipeline: approvals (`campaign.py`), reservation, leaf supply, study (fit, lock, panel, select, diagnose), formal stage (`formal.py`), worker and launcher |
| `tools/strength/stats.py` | Pentanomial SPRT |
| `tools/experiments/gcp.py` | Batch and GCS |
| `crates/mshogi-search/src/chess_model.rs` | Native learned-evaluation inference |

The `iteration` and `leaf` pipelines duplicate much of each other and are
bound to their own campaign paths and digests. MSH-305 (Consolidate
learned-evaluation campaign tooling) records the refactor. It is planned
but not done.

- **Images:** jobs run a pinned `bootstrap@sha256:` image. Campaign 2 built
  each stage by adding `git archive` of the Python packages on top of a
  pinned native base image with Cloud Build. The last base used was
  `bootstrap@sha256:c95cbb8e…`; the formal stage used
  `bootstrap@sha256:e4f86539…`.
- **Quota:** us-central1 allows 32 C3 vCPUs and 8 external addresses. That
  is 8 c3-standard-4 VMs at once.
