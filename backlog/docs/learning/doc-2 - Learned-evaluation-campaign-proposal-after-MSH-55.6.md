---
id: doc-2
title: Learned-evaluation campaign proposal after MSH-55.6
type: other
created_date: '2026-12-09T20:23:00Z'
updated_date: '2026-12-11T09:09:00Z'
tags:
  - learning
  - chess
  - proposal
---
Status on 2026-12-10: revision 2 of a proposal for discussion. Nothing in it
is approved. No implementation or substantial cloud work has started. F1
stays the qualified incumbent. All earlier evidence and assets stay where
doc-1 (Learned-evaluation research handoff after MSH-55.6) lists them.

Revision 2 follows John's review of revision 1 (commit a511724). It replaces
revision 1 completely.

Labels: **Measured** (a recorded or newly computed result), **Inference** (a
conclusion from measurements), **Estimate** (arithmetic from recorded
costs), **Hypothesis** (untested).

## 1. Summary

The two MSH-55.6 campaigns tested specific combinations of knowledge source,
representation and training. Each was a short fine-tune of one small network
on a small amount of new data, and none produced a qualified improvement.
They do not show which of these factors limits F1.

This campaign changes the method and measures the result in stages:

1. **Generic, modular infrastructure.** One sparse network whose components
   (linear bypass, activation, phase buckets, royal buckets, width) are
   switched independently, with a feature map per game. One self-play data
   generator, one trainer and one equal-time screen for all games. This
   absorbs MSH-305 (Consolidate learned-evaluation campaign tooling).
2. **Shallow, high-volume self-play in nested stages.** Datasets of about 1M,
   8M, 32M and, if the evidence supports it, 128M positions. Each smaller
   dataset is a prefix of the next. Each stage is played against F1 at equal
   time before the next stage is bought. Search budget is compared at equal
   compute, not assumed.
3. **Adaptive equal-time selection.** A few candidates per stage share common
   opening families. Pairs go to candidates in blocks, and weak candidates
   are dropped as evidence accumulates. Fresh-family confirmation and the
   formal SPRT stay unchanged.
4. **An early Standard Shogi pilot** at about 1–2M positions to test
   compatibility, incremental speed, data cost and early learning behaviour.
5. **A second generation G2** trained on data from G1. Replacement and
   cumulative training are reported separately.

The first approval asked for is a **US$80 first tranche**: Chess stages 0–2
and the Shogi S1 pilot (section 10). Each later tranche needs a decision at
a gate. If the work stops at gate 1, the total is about US$80. A full
campaign costs about US$185 to US$335, depending on the evidence at the
gates.

## 2. Reassessment of the existing evidence

### 2.1 F1's score range and saturation (new measurement)

Revision 1 used the −507..+489 cp range of the original width-64 model. That
range does not apply to F1. I decoded the bundled F1 export
(`a2124a2b…`) and scored it with its exact integer arithmetic.

- **Measured (weights):** F1's theoretical static range is −906..+907 cp
  (head bias +2.8 cp). Input weights are in −347..+419; first-layer biases
  in −111..+165, at scale 127.
- **Measured (53,862 rows of the opened MSH-55.5 test split, classical
  games, 131k-node teacher):**
  - score percentiles 0.1/1/5/50/95/99/99.9%: −865, −779, −615, +3, +617,
    +782, +871; the extremes reach the ceiling (−906, +907);
  - |score| ≥ 600 cp in 10.9% of rows;
  - least-squares slope of F1 against the teacher by teacher range: 0.90
    (|t| < 100), 0.87 (100–300), 0.81 (300–600), 0.52 (600–2,000);
  - where |teacher| ≥ 600 (10,435 rows), mean |F1| is 598 against a mean
    |teacher| of 1,189.
- **Measured (3,581 validation rows of F1 self-play, F1 labels, campaign 1):**
  slopes 0.80, 0.77, 0.76 and 0.69 over the same ranges.
- **Measured (lanes):** no lane is dead or clipped in more than 90% of
  positions. A median of 78 of 128 lanes is in the linear region per
  position. 34 lanes are at the top clip in more than half of positions.

**Inference:** saturation is real but secondary. It affects mainly decided
positions (about one row in ten) and the conversion of large advantages.
Across the range that decides most games, F1 tracks its teacher with a slope
of 0.8–0.9. Revision 1 overstated saturation as a principal limitation. A
linear bypass is still a reasonable component, because it is cheap, it removes
the ceiling and it carries material directly in every game, but its value
must be measured, not assumed.

### 2.2 What the earlier campaigns show about labels

Revision 1 said that label quality was not the limit. That is not
established. The campaigns show only these points:

- **Measured:** with F1 as the student, width 64 and 2,048 matched updates,
  deep (524k) targets fit validation slightly *worse* than shallow targets,
  measured by MSE against search targets.
- **Measured:** leaf supervision, on 8,192 pairs and fine-tuned for at most
  16,384 updates, gave held losses within noise and a formal H0.
- **Inference:** these are results for small, short fine-tunes. A label that
  is better but no larger cannot show its value when the student barely
  moves. Label quality, data quantity and training length were never varied
  independently at a scale where the student could change materially.
- **Inference:** the outcome-blend contrast was measured by MSE against
  search targets, which favours search-only targets by construction. Its
  effect on play is unknown.

This campaign therefore treats search budget per label as an open variable
and measures it at equal compute (section 4.3).

### 2.3 Evaluation and search

- **Measured (code):** the shared search uses fixed margins in Chess units
  (`crates/mshogi-search/src/alphabeta/mod.rs`): reverse futility 90 cp per
  ply, razoring 250 cp per ply, futility 150 cp per ply, aspiration 30 cp,
  quiescence delta 200 cp, and null-move reduction by (eval − beta) / 200.
  The quiescence delta test adds the classical material gain of a capture to
  the learned static score.
- **Measured:** F1 scores about 0.8–0.9 times its teacher in the main range
  (above). With the same margins, F1 therefore prunes somewhat less than the
  classical engine did for the same true advantage.
- **Measured:** positions with five or fewer pieces use the classical
  evaluation, which has another scale.
- **Inference:** the best score scale for the learned evaluator in this search
  is unknown. It is not necessarily the classical scale. Section 5 measures
  it as a variable.

## 3. Exposure audit of the remaining formal bank

doc-1 said that the unused v1 qualification families were indexes 906–3199.
That is wrong. I audited the actual records:

- **Source:** the stored campaign-2 formal catalog (`formal/catalog.json.gz`,
  3,200 families), `formal/result.json` (rows and overshoot indexes) and
  every pair and game object under
  `runs/MSH-55.6/leaves-v2/matches/msh556leaf-formal/`.
- **Measured:** 906 pairs have records, each with both games (1,812 game
  results). The deciding prefix is indexes 0–855, contiguous. The 50
  post-boundary pairs have indexes from 856 to 956, with gaps, because each
  slot plays a fixed stride of indexes and stops at its own next check.
- **Measured:** the 2,294 unplayed families are the 51 gap indexes from 871
  to 955 plus indexes 957–3199. Indexes 906, 908, 910, 920, 921, 924, 926,
  936, 940, 942 and 956 **were played**.
- **Measured:** by source, the unplayed families are 1,155 seeded legal, 571
  human and 568 book.
- **Measured:** I compared all 2,294 unplayed families with every family
  value in:
  - the seven durable Chess datasets (all training, validation, test, game
    and opening records);
  - all banks of both MSH-55.6 campaigns;
  - the MSH-55.5 catalogs, screens and PV-ranking banks.

  They occur only in reservation lists (as protected families) and in the
  MSH-55.5 qualification catalog. There, 815 of them lie at indexes 965–3525,
  which the MSH-55.5 formal never reached (it played indexes up to 501).
  None occurs in any training, validation, test, game, development, panel,
  attribution or screen record.
- **Limits:** the run records show completed games. A game killed mid-play
  would leave no record. The worker checks the stop rule only before it
  starts a pair, the Batch job succeeded, and every recorded pair has both
  games. The raw run records expire under the 60-day rule; `result.json`
  keeps the played indexes durably.
- **Inference before the stages campaign:** 2,294 families were clean for a formal test. That was enough
  for one formal test of up to about 1,500 pairs with the source balance
  kept. G2's formal test needs a new reservation, made before any G2 data is
  generated.

I corrected section 7 of doc-1 with these numbers.

The later Chess stage-1 all-prefix audit found that old self-play lines crossed
the eight-ply prefix identities of previously unplayed formal indices 1082,
1154, 1693 and 2582. Unplayed index 958 matched a line reserved only for
confirmation. All 2,294 remain formally unplayed and reserved. No full formal
start was used. Give John these exposure records before any future formal
plan. The durable identity report is `banks/repaired/formal-identity-audit.json`
in `msh556_stages.STORE`; the current guide is `docs/m5/learned-stack.md`.

## 4. Architecture

### 4.1 Modular template

One network template. Each component is a switch, so the screen can change
one at a time and later games can choose their own set.

| Component | Options | Cross-game notes |
| --- | --- | --- |
| Piece-square inputs | (own/enemy, kind, relative square), both perspectives | Every game. Drop games (Shogi, Tori) add hand-count inputs (one per kind and count). Chu and Tenjiku have promotions but no drops or hand pieces. |
| Linear bypass | off / one unclipped value per input, per perspective, per output bucket | Every game; can start from Texel weights. Removes the ceiling (section 2.1). |
| Activation | clipped ReLU / squared clipped ReLU (SCReLU) | Same code |
| Width | 64, 128, 256, 512 | Chosen by equal-time play |
| Output buckets | 1 / 8 by a phase count | Chess, Xiangqi: piece count. Drop games: a material phase that counts hand pieces. Chu, Tenjiku: piece count or material on board. |
| Royal buckets | off / input weights selected by a coarse region of the own royal piece | Chess: mirrored king buckets. Shogi and Tori: king region. Xiangqi: few palace squares. Chu and Tenjiku can have more than one royal piece; that game's task defines the rule. |
| Second layer | off / small dense layer per output bucket | Retest only at large data |

Deferred: rule-derived relational inputs (attacks, threats). Their value is
disputed and their update cost is high, highest for ranging and area moves in
Chu and Tenjiku.

### 4.2 A small first architecture set

Architecture differences need data to show. The plan does not start with ten
architectures. It uses three, then adds options only where the evidence
points:

- **A0:** F1's topology (width 64, clipped ReLU, no bypass), from scratch.
  The control for data and supplier effects.
- **A1:** A0 + linear bypass + 8 phase buckets, width 128. The minimal change
  that removes the ceiling and adds phase dependence.
- **A2:** A1 with SCReLU and width 256. The "capacity" direction.

Royal buckets, width 512 and the second layer enter only at a stage with
enough data (8M or more) and only if A2 is the leading direction.

### 4.3 Accumulator bounds

Native inference should use fixed-width i16 accumulators so that the
compiler can vectorize them. Overflow must be excluded by construction.

- **Accumulator:** for each lane, |bias| plus the sum of the N largest |weight|
  values in that lane must not exceed 32,767, where N is the largest number of
  active inputs. N is 32 in Chess and Xiangqi, at most 40 in Shogi (board
  plus one hand input per kind), 32 in Tori, 92 in Chu and 156 in Tenjiku.
  At scale 127 this allows a uniform weight limit of about 1,020 in Chess
  (F1's largest is 419), 350 in Chu and 205 in Tenjiku. With royal buckets
  the bound applies per bucket.
- **Enforcement:** the trainer clamps weights to the bound for the game. The
  loader computes the exact per-lane bound from the weights and rejects a
  model that can overflow. A unit test builds the worst case.
- **Readout:** for SCReLU with lanes clipped to [0, Q], the product
  (clip × weight) must fit in i16 (|w| × Q ≤ 32,767) and the sum of
  2 × width × Q² × |w| must fit in i32. At Q = 127, width 256 allows |w| up
  to about 260; width 512 about 130. The loader checks this too.
- **Bypass:** i32 per perspective and bucket. It has no practical bound.
- If a game cannot meet the i16 bound at a useful weight range (possible for
  Tenjiku), it uses a smaller scale or i32 lanes and the speed cost is
  measured.

### 4.4 Quantized inference speed

- **Measured (code):** the present accumulator uses `Vec<i32>` lanes of
  runtime width, and the readout accumulates in i64. That is safe but not
  efficient.
- Use const-generic fixed-size `[i16; W]` arrays, i16 add and subtract for
  updates, and an i32 multiply-add readout. This is all safe Rust. Update the
  accumulator lazily, only when a node evaluates.
- **Measured:** width 128 ran 13% slower than width 64 in the present code.
- **Open point for John (product):** stable safe Rust vectorizes for the
  compile target only. The default x86-64 target gives 128-bit SSE2 vectors.
  AVX2 needs either an x86-64-v3 build target or runtime dispatch, which
  needs `unsafe` or a dependency that contains it. Apple and other aarch64
  targets have 128-bit NEON by default. Cloud measurements can use the C3
  target. The product build target is a product decision.
- Stage 0 measures node rate for A0–A2 against F1 on C3 and on an Apple
  laptop. A component whose speed cost is larger than its gain loses in the
  equal-time screen, which is the measure that counts.

### 4.5 Function-preserving initialization

Exact preservation of F1 is possible only for some changes:

| Change | Exact? | Method |
| --- | --- | --- |
| Linear bypass | yes | start at zero |
| Phase buckets | yes | copy F1's head to every bucket |
| Royal buckets | yes | copy F1's input rows to every bucket |
| More width | yes | new lanes with zero head weights |
| Second layer | yes | residual path with zero output weights |
| SCReLU | **no** | clip(x)² is not clip(x). Keep F1's 64 lanes on clipped ReLU and give only new lanes SCReLU (mixed activation), or distil F1 into the new network, which is approximate. |
| New quantization scale | yes, if the scale ratio is an integer | otherwise approximate |

**Inference:** F1 learned from fewer than one million positions, so
preservation is most useful as protection against regression at the 1M and
8M stages. Test it once (one warm-start candidate at 8M) and keep it only if
it wins at equal time.

### 4.6 Classical endgame fallback

Removing the five-piece classical fallback is a separate behavioural change.
It stays in place for every generation comparison in this campaign. If
tested later, it needs:

- an endgame suite with exact answers (KPK by the bitbase, KQK, KRK, KBNK
  mates and known draws);
- verification that rules results, mate distances and KPK exactness do not
  change;
- its own equal-time SPRT, reported separately from generation results.

## 5. Evaluation–search coupling

The best score scale is a measurement, not an assumption.

- **Probe (stage 1, cheap):** play F1 with its static score multiplied by
  0.85 and by 1.15 against F1 at 1.0, up to 384 pairs each. This answers
  whether the coupling is a first-order effect.
- **If either probe changes strength by about 10 Elo or more:** create a
  separate task for joint tuning of the score scale and the margins (SPSA or
  a small grid) with the learned evaluator.
- **In all cases:** search changes are reported separately. A generation's
  qualification compares networks with the same search settings, so that the
  generation result does not include a search-tuning gain.

## 6. Shallow self-play and data scaling

### 6.1 Data generator

- Self-play by the incumbent at a fixed node budget, from a few random legal
  plies plus the existing seeded and human sources, outside all reserved
  families.
- Label each kept position with the playing search's score and the final
  result. No separate teacher search.
- Keep a position when the side to move is not in check and the best move is
  quiet. Record the yield.
- Write packed binary shards (about 40 bytes per position) with game,
  family, ply and both labels.
- **Nesting:** generate games in a fixed seeded order. Stage k is the first
  N_k positions. Every stage reuses all earlier data.

### 6.2 Stages (Chess)

| Stage | Positions | Purpose |
| --- | --- | --- |
| 1 | about 1M | Pipeline, early architecture signal (A0, A1, A2, and A2 on the old classical corpus) |
| 2 | about 8M | Learning curve, search budget at equal compute, supplier contrast, warm start |
| 3 | about 32M | Scaling of the leading configuration |
| 4 | about 128M | Only if stage 3 still gains (gate 2) |

The stage sizes are starting points. Each next stage needs the gate in
section 10.

### 6.3 Search budget, quantity and diversity at equal compute

At stage 2, three datasets with the same node total (about 67 billion
nodes, the cost of 8M positions at 5,000 nodes):

| Arm | Nodes per move | Positions |
| --- | --- | --- |
| Deep | 20,000 | about 2M |
| Middle | 5,000 | about 8M (the main ladder) |
| Shallow | 1,250 | about 32M |

The leading architecture trains on each arm. The screen decides. This
directly tests whether about 5,000 nodes per move gives informative enough
labels, and it is the most important result for Chu and Tenjiku, where nodes
cost most.

For every dataset, record:

- unique positions (by model input), duplicates and the share of positions
  that also occur in other datasets;
- independent opening families and games;
- the phase distribution and the share of decided positions;
- label noise: on a fixed sample, the disagreement between the dataset's
  label and a deeper search (diagnostic only).

### 6.4 Learning curves

For each stage, record held loss against training steps and data size, and
equal-time score against F1 on common families. Strength decides; loss
describes.

### 6.5 Training economics

Before stage 2, benchmark training at 1M and 8M positions:

- C3 CPU (8 and 22 vCPU) against one spot GPU (L4 or T4), same model and
  loader;
- samples per second, time to the selected checkpoint and dollars per fit,
  including data loading from shards;
- check GPU quota first. If no GPU quota exists, the CPU results decide
  stage 2, and a quota request is part of the gate-1 decision.

## 7. Iterative learning and attribution

The controls answer the main questions without separate experiments for every
component.

| Question | Contrast | Stage |
| --- | --- | --- |
| Architecture alone | A2 against A0, both on the old 0.85M classical corpus | 1 |
| Data volume | the same architecture at 1M, 8M and 32M | 1–3 |
| Search budget | deep, middle and shallow arms at equal compute | 2 |
| Learned-engine knowledge | classical-generated 8M (D0) against F1-generated 8M (D1), same settings and architecture | 2 |
| Self-improvement | G2 against G1 | G2 phase |

**Replacement and cumulative training in G2:**

- **G2-replace:** trained only on D2 (G1's self-play), with the same size and
  recipe as G1's training set. Against G1 this changes only the knowledge
  supplier. It is the clean self-improvement test.
- **G2-cumulative:** trained on D1 + D2. It changes the supplier and doubles
  the data, so it is the practical candidate, not the attribution evidence.
- The screen picks the practical finalist. The report states both results.
  If only G2-cumulative qualifies, the report says that volume and supplier
  are confounded.

Practical improvement has priority. The campaign does not isolate each
component further than this table.

## 8. Candidate selection

- **Common families:** at each stage all candidates play F1 on one shared set
  of new development families, balanced by source. Contrasts between
  candidates are then paired.
- **Adaptive allocation:** pairs go to candidates in blocks of 64. After each
  block, drop a candidate when its paired difference from the leader is
  below zero by more than two standard errors. Stop at a per-candidate
  maximum (for example 384 pairs). With pair variance about .04, 64 pairs
  give a standard error of about 2.5 score points (about 17 Elo) and 384
  pairs about 1.0 point (about 7 Elo).
- **Carry-over:** the stage leader plays the next stage's candidates on the
  next stage's families. It does not reuse its earlier scores.
- **Confirmation:** the final candidate plays 384 pairs on fresh development
  families that no screen used. This removes the selection bias.
- **Formal:** unchanged: reserved fresh families (section 3), SPRT 0 / +10
  Elo, α = β = .05, ordered stopping, separate approval.
- **Regression:** 384 pairs against frozen classical for each finalist.
- Offline loss, move panels and blunder suites remain diagnostics.

## 9. Cross-game method and costs

### 9.1 Shared (one-time) engineering

1. Generic modular sparse network in Rust: per-game feature map trait,
   accumulators with proven bounds, bypass and buckets, model format v2 with
   game and feature-map identity.
2. Generic self-play data generator through the shared search core, with
   packed nested shards and the yield and diversity counts of section 6.3.
3. Trainer for the template with a fast shard loader and bound clamps.
4. Adaptive multi-candidate equal-time screen; consolidation of MSH-305.

**Estimate:** several agent-days in total. Build it for Chess, but write the
feature-map trait against the Shogi requirements (drops, hands, promotion)
from the start.

### 9.2 Recurring per game

- feature map, phase and royal rules, incremental hooks (put, remove, hand
  counts) and parity tests: about 1–2 agent-days for Shogi, Tori and
  Xiangqi; more for Chu and Tenjiku;
- measured pair variance and opening sources;
- a classical bootstrap on the same data ladder, stopped at the stage where
  the gain stops;
- at most three screen candidates (game-specific choices only), confirmation
  and one formal test per generation.

### 9.3 Recurring per generation (Chess estimate)

Data at the chosen size, 2–3 fits, a screen, confirmation, regressions and a
formal test: about US$40 at 8M and US$60 at 32M.

### 9.4 Minimum effective requirements per game

The campaign does not carry the Chess parameters over. It carries the
**method**: the nested ladder, the equal-compute budget test and the stage
gate. For each game:

- start at about 1M positions and stop the ladder at the first stage that
  does not gain;
- run the equal-compute budget test once, at the second stage, with the
  game's own node rate;
- for Chu and Tenjiku, measure their node rate and positions per dollar
  first. If the Chess and Shogi budget results favour shallow search, start
  these games at the shallow budget.

### 9.5 Standard Shogi pilot

- **S0 (engineering):** Shogi feature map with hand counts, incremental
  parity, node rate of A0–A2 against classical Shogi.
- **S1 (US$12–15):** about 1–2M positions of classical Shogi self-play, two
  candidates, an adaptive screen against classical Shogi of up to 256 pairs
  each. Measure pair variance, draw rate, yield and cost per million
  positions.
- **S2 (conditional, about US$25):** about 8M positions only if S1 shows
  learning (a candidate at or above classical within one standard error, or
  a clear gain from 1M to 2M) and data cost is no more than three times the
  Chess cost.
- **Why Shogi:** NNUE and king-relative features come from Shogi. It shares
  drops and hands with Tori and promotion with Chu and Tenjiku. It has an
  external rating reference for diagnosis.

## 10. Costs, gates and tranches

**Cost basis:**

- **Measured:** the MSH-55.5 classical corpus cost US$2.81.
- **Estimate:** from its settings it used about 86 billion nodes (16k-node
  play plus a 131k-node teacher), which is about 30 billion nodes per dollar
  on C3.
- **Estimate:** at 5,000 nodes per move and about 60% kept positions, about
  US$0.35–0.50 per million positions. The upper value allows for a slower
  wide network.
- **Measured:** a clocked pair at 60+0.6 costs US$.0113.
- **Correction:** revision 1's first gate was at about US$92 by its own
  items, not US$75.

| Tranche | Content | US$ | Cumulative |
| --- | --- | --- | --- |
| **T1** | Stage 0: node rate, parity, training benchmark at 1M | 3 | 3 |
| T1 | Stage 1: 1M data (0.5), 4 fits (1), screen of up to 4 x 192 pairs (9), coupling probe of up to 768 pairs (9) | 20 | 23 |
| T1 | Stage 2: D1 8M (4), deep and shallow arms (8), classical D0 8M (4), training benchmark at 8M (2), 6 fits (5), adaptive screen of up to 1,500 pairs (17) | 40 | 63 |
| T1 | Shogi S1 (shared with T1's cap; counted in the Shogi line below) | — | — |
| | **Gate 1 at about US$63 of Chess spending** | | |
| T2 | Stage 3: 24M more positions to 32M (9–12), 3 fits (6), screen of up to 600 pairs (7) | 22–25 | 85–88 |
| | **Gate 2** | | |
| T3 | Stage 4 (if gate 2 passes): 96M more positions to 128M (35–50), 2 fits (10), screen (7) | 52–67 | 137–155 |
| T4 | G1: confirmation (4.5), classical regression (4.5), formal (17, separate approval) | 26 | 111–181 |
| T5 | G2 at G1's data size: data (4–65), fits (6–10), screen (9), confirmation (4.5), regressions (9), formal (17, separate approval) | 50–115 | 170–296 |
| Shogi | S1 (12–15); S2 if its gate passes (25) | 15–40 | |

- **First approval asked for:** T1 plus Shogi S1, cap **US$80**
  (US$63 + US$15, rounded).
- **Range:** stopping at gate 1 costs about US$80 in total. A full campaign
  costs about US$185 to US$335 including Shogi, depending on the stage at
  which scaling stops and on whether Shogi S2 runs. The cumulative column
  counts Chess only; T5's range assumes G1 at 32M or 128M.
- **Shared and recurring:** stages 1–2, the budget test, the supplier
  contrast, the training benchmark and the coupling probe (about US$60) are
  shared research. They set the method for every game. G1 and G2 are the
  Chess per-generation costs. Shogi S1 is the first per-game cost.

### Gates

- **Gate 1 (after stage 2):** go to stage 3 if one of these is true:
  - the best stage-2 candidate is ahead of F1 by more than two standard
    errors;
  - the paired gain from stage 1 to stage 2 is more than one standard error
    and positive.

  Otherwise stop the Chess ladder and report the attribution contrasts.
  Choose stage 3's node budget and architecture from stage 2.
- **Gate 2 (after stage 3):** buy stage 4 only if the paired gain from stage
  2 to 3 is at least about 15 Elo, with a lower bound above zero. Otherwise G1
  is the best stage-3 candidate.
- **Confirmation:** ask for formal approval only at 51.5% or more over 384
  fresh pairs.
- **G2:** same rules against G1. One G2 attempt in this campaign.
- **Spend:** the forecast and stop rules of AGENTS.md apply at every
  tranche.

## 11. Research hypotheses

These are hypotheses to test, not expected returns:

- **H-scale:** equal-time strength against F1 rises with data from 1M to at
  least 32M positions at a fixed architecture.
- **H-budget:** at equal compute, the middle or shallow budget beats the deep
  budget.
- **H-arch:** A1 or A2 beats A0 at 8M positions or more.
- **H-supplier:** F1-generated data beats classical-generated data at equal
  volume.
- **H-iterate:** G2-replace beats G1.
- **H-shogi:** the generic stack runs Shogi with no Chess-specific branches,
  and the Shogi learning curve rises between 1M and 2M positions.

Informal reports from other engines suggest that the first well-trained
networks of this kind gain much more than F1's +27 Elo over a hand-written
evaluator. Those reports are not controlled results. The gates exist because
this hypothesis can fail.

## 12. Risks

| Risk | Control |
| --- | --- |
| Scale does not help | Gate 1 stops at about US$63 of Chess spending, with the contrasts reported |
| Wide networks are too slow | Stage 0 speed measurement; the equal-time screen decides |
| Adaptive screen selects a lucky candidate | Fresh-family confirmation; formal on audited reserved families |
| Generic code fits only Chess | Feature-map trait written to Shogi requirements; Shogi S1 before stage 3 |
| Random-opening data does not match human openings | Human and book families in all screens; per-source reports |
| Accumulator overflow | Training clamps, loader bound check, worst-case tests |
| Search tuning mixed into generation results | Coupling probe and fallback changes reported separately |
| GPU quota missing | CPU fallback; quota request at gate 1 |

## 13. Alternatives considered

- **Another label-quality campaign on the present network:** not first. Label
  depth is tested instead at equal compute in stage 2.
- **Width only on the existing corpus:** width 128 already had better loss and
  no better play.
- **Policy/value search (MSH-59):** large GPU training and a new search. It
  stays optional research.
- **Transfer or multi-game pretraining (MSH-292, MSH-293):** later. A shared
  recipe comes first.

## 14. Roadmap and Backlog changes (on approval)

- Run the Chess stages as the third MSH-55.6 campaign with this protocol in
  its notes.
- New task: Generic Learned-Evaluation Stack (section 9.1, items 1–3).
- Widen MSH-305 to include the adaptive multi-candidate screen.
- New MSH-135 subtask: Standard Shogi Learned-Evaluation Pilot, depending on
  the generic stack only, not on all of MSH-55.
- New task, only if the coupling probe shows a large effect: Learned
  Evaluation Search Coupling.
- New reservation for G2's formal test before any G2 data is generated.
- After the campaign, rewrite the architecture and data sections of
  `docs/m5/learned-evaluation.md` from its results.

## Sources

- Nasu, *Efficiently Updatable Neural-Network-based Evaluation Functions for Computer Shogi* (2018)
- [Stockfish NNUE architecture](https://official-stockfish.github.io/docs/nnue-pytorch-wiki/docs/nnue.html)
- [Stockfish 18 release (threat inputs)](https://stockfishchess.org/blog/2026/stockfish-18/)
- [Talkchess: threat inputs and evaluation stability](https://talkchess.com/viewtopic.php?p=988754)
- [Talkchess: generating original training data](https://www.talkchess.com/viewtopic.php?p=976198)
- [Chess.com: Stockfish absorbs NNUE](https://www.chess.com/news/view/stockfish-absorbs-nnue-100-elo)
- Chen, Goodfellow and Shlens, *Net2Net* (ICLR 2016)
- Jamieson and Talwalkar, *Non-stochastic best arm identification and hyperparameter optimization* (2016)
