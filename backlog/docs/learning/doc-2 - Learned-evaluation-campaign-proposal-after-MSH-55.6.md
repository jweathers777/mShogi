---
id: doc-2
title: Learned-evaluation campaign proposal after MSH-55.6
type: other
created_date: '2026-12-09T20:23:00Z'
updated_date: '2026-12-09T20:23:00Z'
tags:
  - learning
  - chess
  - proposal
---
Status on 2026-12-09: a proposal for discussion. Nothing in it is approved.
No implementation or cloud work has started. F1 stays the qualified
incumbent. All earlier evidence and assets stay where doc-1 (Learned-evaluation
research handoff after MSH-55.6) lists them.

Labels: **Measured** (a recorded result), **Inference** (a conclusion from
measurements), **Estimate** (arithmetic from recorded costs),
**Hypothesis** (untested).

## 1. Summary

The two MSH-55.6 campaigns tried to improve the *labels* of an unchanged,
small, lightly trained network. The evidence points to two other limits:
the network cannot express large scores, and it learned from about 850,000
positions. Engines that use this type of network usually train on
50 to 1,000 times more positions, labelled by a *shallow* search.

The recommended campaign changes three things together:

1. **Architecture.** Add a linear piece-square path that does not saturate,
   widen the transformer, and add cheap material-phase output buckets. Use
   one generic sparse-feature design that every game can fill.
2. **Learning.** Replace deep-teacher relabelling and fine-tuning with
   high-volume self-play at a small fixed node budget. Train to
   convergence from the data. Repeat with the new generation's own data.
3. **Selection.** Replace the offline proxies with a cheap equal-time
   screen of about ten different candidates on common opening families.
   Keep fresh-family confirmation and the formal SPRT unchanged.

The campaign has a 2 x 2 design that separates architecture from knowledge.
It ends with a second generation (G2) that has the same architecture as G1
and differs only in that G1 made its data. G2 against G1 is the clean test of
iterative self-improvement. A bounded Standard Shogi pilot uses the same
generic code before the Chess design hardens.

Estimated cloud cost: about US$280, proposed cap US$300, with a stop gate at
about US$75. The gate tests the main hypothesis before most of the money is
spent.

## 2. What the evidence says

### 2.1 The network cannot express the scores that search needs

- **Measured (MSH-55.5):** the trained head weights limit the width-64 model
  to about −507..+489 cp and width 128 to about −806..+843 cp. Every hidden
  lane is clipped to [0, 1] and the output is a linear sum of clipped lanes.
  There is no path for material that does not saturate.
- **Measured (MSH-55.5):** native calibration chose a scale of 1.32 to 1.43.
  The network scores are compressed against the teacher scale.
- **Measured (MSH-55.5, epoch-20 fits):** the classical static evaluation fit
  the teacher labels better than the width-128 network (by .001326 MSE,
  SE .000198).
- **Inference:** a network that cannot fit the teacher better than the
  hand-written function it learns from has a representation problem. The
  missing linear material path is the most direct cause. Up a rook and up a
  queen can produce the same capped score, so the search cannot prefer the
  better conversion.

### 2.2 The search was tuned for another score scale

- **Measured (code):** the shared search uses fixed margins in Chess units
  (`crates/mshogi-search/src/alphabeta/mod.rs`): reverse futility 90 cp per
  ply, razoring 250 cp per ply, futility 150 cp per ply, aspiration 30 cp,
  quiescence delta 200 cp, and null-move reduction by (eval − beta) / 200.
  The quiescence delta test adds the classical material gain of a capture to
  the learned static score.
- **Measured:** positions with five or fewer pieces switch to the classical
  evaluation, which has a different scale.
- **Inference:** a compressed, capped learned score changes the effect of
  every margin. No search retuning was done with F1 (doc-1, section 5). This
  can hide part of the value of any learned evaluator.

### 2.3 The learning loop was too small to show a gain

- **Measured:** F1 learned from 848,713 training rows, then a pointwise
  fine-tune on 8,192 leaf pairs. It is the checkpoint at update 2,048
  of a fine-tune. Campaign 1 added 224,430 plies of F1 self-play. Campaign 2
  added 8,192 leaf pairs. Each candidate was F1 plus 2,000 to 16,000
  fine-tuning updates.
- **Measured:** deeper teacher search (524k against 16k nodes) did not
  improve fit. New F1 trajectories helped slightly.
- **Inference:** each campaign moved F1 by a small amount with a small amount
  of new data. A null result of about ±10 Elo is the expected outcome of such
  a change. The evidence does not show that self-generated knowledge cannot
  help. It shows that label quality was not the limit.
- **Inference:** the outcome-blend contrast in campaign 1 was judged by MSE
  against search-based validation targets. That metric favours targets
  without outcomes by construction. The effect of outcomes on play is
  unknown, not negative.

### 2.4 Literature and practice

- NNUE comes from computer Shogi (Nasu, 2018). King-relative features
  (HalfKP) were designed for Shogi, where king safety dominates. Stockfish
  adopted the design and reported about +100 Elo at its introduction.
- Engines with networks similar to F1's input (768 features, one hidden
  layer) train on 10^8 to 10^9 positions from their own self-play at a few
  thousand nodes per move, with a blend of search score and game result. Each
  generation makes the data for the next. Developers report large gains for
  the first iterations of this loop. These reports are informal, but they are
  consistent across many engines.
- Stockfish 18 added "threat inputs": piece-pair features for attacked
  pieces. Its release gained up to 46 Elo in total, but the separate value of
  the threat features is disputed in forums, and their incremental update is
  expensive.
- Function-preserving expansion (Net2Net, Chen et al., 2016) lets a larger
  network start from the exact function of a smaller one.
- Successive halving (Jamieson and Talwalkar, 2016) gives most measurement to
  the best candidates of a large first round.

## 3. Architecture

### 3.1 Recommended template (all games)

One sparse network template. Each game supplies its feature map.

| Part | Content | Why | Cross-game |
| --- | --- | --- | --- |
| Piece-square inputs | (own/enemy, piece kind, relative square) per perspective, as now | Local incremental updates | Every game. Hand pieces add count features (one input per kind and count). |
| Linear bypass | One learned unclipped value per input, summed per perspective, added to the output | Removes saturation; learns material and placement exactly like a Texel table | Every game, no extra cost. Can be initialized from the classical Texel weights. |
| Transformer | Width 256 (measure 128 to 512), int16 accumulators | Capacity once data is large | Same code |
| Activation | Squared clipped ReLU | Common gain in small networks | Same code |
| Output buckets | 8 heads selected by a material-phase count | Different weights for opening and ending at almost no cost | Chess and Xiangqi: piece count. Drop games: a game-specific phase (for example material on board or in hand). |
| Score scale | Trained so that 100 units = one pawn equivalent at the search's win-probability scale | Makes the search margins mean what they say | Per game constant |

Optional parts, tested as screen candidates, not adopted in advance:

- **Royal-conditioned buckets.** Select the transformer weights by a coarse
  region of the own royal piece (Chess: 4 mirrored king buckets). It
  multiplies the input weights and needs more data. Its value is likely
  larger in Shogi than in Chess. For Chu and Tenjiku, with more than one
  royal piece, use the region of the most advanced royal piece or of each
  royal piece; decide in that game's task.
- **Second nonlinear layer.** A small dense layer (for example 16 → 32 → 1
  per output bucket) after the transformer. The MSH-55.5 residual-8 test
  lost to plain width 128 at one million positions. Retest it only with large
  data.
- **Function-preserving start from F1.** Keep F1's 64 lanes and head, and
  start every new part at zero. The new network then reproduces F1 exactly
  before training. It is one candidate, not the default.
  **Inference:** F1's knowledge comes from under one million positions. A
  network trained on 100 million positions will very probably contain more.
  Preservation is useful as protection against regression and for
  continuity between generations. The screen decides.

Deferred: **rule-derived relational inputs** (attacks, threats, pins). They
are generic in principle, because each move generator can list attacks. Their
value is disputed and their update cost is high, and highest for ranging and
area moves in Chu and Tenjiku. Test them only after the data-scale loop works.

### 3.2 Search coupling

- Train to the defined score scale (above). This removes most of the scale
  mismatch at no search cost.
- Replace the five-piece classical switch with the network, except where the
  KPK bitbase decides the result exactly.
- After G1 is selected, run one bounded search test: a single scale factor
  for all margins at two values against the default, each a normal SPRT
  against G1 with default margins. This is a search change. It is reported
  separately and is never part of a generation's qualification evidence.

### 3.3 Native speed

- **Measured:** width 128 ran at 539k nodes/s against 621k for width 64
  (−13%).
- **Hypothesis:** width 256 costs 20–35% of node rate in scalar safe Rust.
  Use fixed-size arrays that the compiler vectorizes, with no `unsafe`.
  Measure before the screen. If width 256 loses more than 35%, the screen
  uses 128 and 256 only.

## 4. Learning methodology

### 4.1 Data

- **Self-play at a fixed small budget.** The incumbent plays itself at about
  5,000 nodes per move from 8 random legal plies plus the existing seeded
  sources, outside all reserved families. Every position whose best move is
  quiet and whose side to move is not in check is kept with its search score
  and the final result.
- **No separate teacher search.** The search score of the playing search is
  the label. Campaign 1 found no gain from deeper labels, and the teacher
  cost about two thirds of MSH-55.5 data cost.
- **Packed binary shards** of about 40 bytes per position. JSON Lines does not
  scale to 10^8 rows.
- **Targets:** blend sigmoid(search score) and the result. Screen the blend
  weight (0.25 and 0.5) by play, not by loss.

### 4.2 Attribution design

All candidates play the same opening families against F1, so their contrasts
are paired.

| Candidate | Architecture | Data | Measures |
| --- | --- | --- | --- |
| a | F1 topology, from scratch | D1 (100M, F1 self-play) | Data scale and F1 knowledge, no new architecture |
| b | Template | Old corpus (about 0.85M rows) | Architecture alone |
| c | Template | D1 | Both |
| d | Template | D1, first 25M | Data scaling |
| e | Template | D0 (25M, classical self-play, same settings) | Learned-engine knowledge against classical knowledge at equal volume (d − e) |
| f | Template, width 512 | D1 | Capacity |
| g | Template + 4 king buckets | D1 | Royal conditioning |
| h | Template, F1-preserving start | D1 | Preservation |
| i | Template, outcome blend .5 | D1 | Outcome knowledge |
| j | Template + second layer | D1 | Nonlinearity |

- c − a: architecture at large data. c − b: data from the learned engine at
  the new architecture. d − e: who generated the data, at equal volume.
- **Iteration (the main demonstration).** G1 is the winner of the screen
  above. G1 makes D2 with the same settings. G2 has the same architecture and
  training recipe, trained on D2 (one arm) or D2 + D1 (second arm). G2
  against G1 changes only the source of knowledge: the improved engine's own
  play. This is the evidence for MSH-55 acceptance criterion #5.
- **Inference:** a formal G1 > F1 result probably satisfies MSH-55.6
  criterion #3 literally, because D1 comes from F1. It does not separate
  knowledge from architecture. G2 > G1 does.

## 5. Candidate selection and qualification

- **Screen round 1:** 10 candidates x 128 pairs against F1 at 60+0.6 on one
  common set of new development families, balanced by source. With the
  measured pair variance of about .04, the SE per candidate is about
  10 Elo, and paired differences between candidates are smaller.
- **Screen round 2:** the best 3 play 256 more pairs each on the same new
  families.
- **Confirmation:** the leader plays 384 pairs on fresh development families
  that the screen never used. This removes the winner's-curse bias of the
  selection.
- **Formal:** unchanged. Fresh reserved families (the 2,294 unplayed v1
  qualification families are available), SPRT 0 / +10 Elo, α = β = .05,
  ordered stopping, separate approval. Selection uses only development
  families, so the formal evidence is not selected by score.
- **Regression:** 384 pairs against frozen classical for each finalist.
- Offline loss, move panels and blunder suites remain diagnostics. They do
  not select a candidate.

## 6. Cross-game method and cost

### 6.1 One-time work (engineering, little cloud money)

1. Generic sparse network in Rust: feature map trait per game, accumulators,
   bypass, buckets, model format v2 with game and feature-map identity.
2. Generic self-play data generator through the shared search core, with
   packed shards.
3. Trainer for the template, with a fast shard loader.
4. Multi-candidate equal-time screen with common families and successive
   halving. This includes the consolidation in MSH-305 (Consolidate
   learned-evaluation campaign tooling), so no third campaign pipeline is
   written.

### 6.2 Recurring work

- **Per game:** feature map and incremental hooks (put, remove, hand counts),
  phase and royal maps, measured pair variance, opening sources, a classical
  bootstrap dataset, at most 4 screen candidates (width, buckets, blend), one
  formal test per generation.
- **Per generation (Chess estimate):** data US$35, fits US$10, screens US$15,
  formal up to US$17, about US$80 in total.
- **Large variants:** the node rate of Chu and Tenjiku is much lower and their
  games are longer, so data costs several times more per position. The data
  scaling curve from Chess and Shogi (candidates d and c) sizes these
  datasets before they are bought.

### 6.3 Avoid repeating the Chess exploration

After this campaign, record one default recipe: template, node budget,
blend, data-size steps and screen design. Each later game screens only its
game-specific choices. It does not repeat the label-quality studies.

### 6.4 Earlier Standard Shogi pilot

Recommend a bounded Standard Shogi bootstrap pilot inside this campaign,
after the generic code exists and before Chess G2.

- **Why Shogi:** the NNUE feature practice comes from Shogi. Drops, hands
  and promotion are the mechanics that Tori, Chu and Tenjiku share. Shogi has
  an external rating reference for diagnosis. Few draws raise pair variance,
  which the pilot measures for all drop games.
- **Why not Tori first:** Tori is cheaper, but it has no external reference
  and its small board tells less about scaling. Tori is a good second pilot.
- **Scope:** bootstrap from classical Shogi only (50M positions), screen at
  most 4 candidates against the classical Shogi engine. No iteration and no
  formal test in this campaign.
- **Success:** the generic code runs Shogi with no Chess-specific branches,
  and a candidate scores at least 52% against classical Shogi in a 384-pair
  development screen.

## 7. Cost estimate

**Basis:** the MSH-55.5 classical corpus cost US$2.81 (measured). From its
settings it used about 86 billion nodes (estimate: 16k-node play plus 131k-node teacher), which is about 30 billion
nodes per dollar on C3. A clocked pair at 60+0.6 costs US$.0113. At 5,000
nodes per move and about 60% kept positions, 100M positions need about
830 billion nodes: US$28, or US$35 with overhead, and about one day on the
current 8-VM quota.

| Stage | Content | US$ |
| --- | --- | --- |
| 0 | Speed and parity checks, 1M-position calibration run, CI | 5 |
| 1 | D1 100M (35), D0 25M (9), 10 fits (20) | 64 |
| 1 | Screen round 1 and 2: 2,048 pairs | 23 |
| | **Gate 1 (about US$75 spent after the screen)** | |
| 1 | Confirmation 384 pairs, classical regression 384 pairs | 9 |
| 1 | Formal G1 against F1, at most 1,500 pairs (separate approval) | 17 |
| 1 | Margin-scale search test | 14 |
| 2 | Shogi pilot: speed and variance, 50M data, fits, screens | 70 |
| 3 | D2 100M, 2 fits, screen, confirmation, regressions | 60 |
| 3 | Formal G2 against G1 (separate approval) | 17 |
| | **Total** | **279** |

Proposed cap: US$300. Engineering is the larger cost: estimate several
agent-days for section 6.1 and 1–2 days for the Shogi hooks.

## 8. Expected benefit

- **Hypothesis:** G1 is +40 to +120 Elo over F1 at 60+0.6. The range is
  wide. It rests on informal reports from other engines and on the
  saturation and data-scale findings above.
- **Hypothesis:** G2 is +10 to +40 Elo over G1. Gains per generation become
  smaller as the loop advances.
- Independent of the result, the campaign gives a data-scaling curve, a
  separated estimate of architecture and knowledge effects, a measured
  Shogi variance and a generic stack for MSH-135.

## 9. Risks

| Risk | Effect | Control |
| --- | --- | --- |
| Data scale is not the limit | No candidate gains | Gate 1 stops at about US$75 |
| Wide network is too slow | Gains lost at equal time | Measure in stage 0; screen decides width |
| Screen selects a lucky candidate | False formal entry | Fresh-family confirmation, formal on reserved families |
| Generic code is shaped only by Chess | Rework for drop games | Shogi pilot before G2 |
| Overfitting to random-opening positions | Weak on human openings | Per-source screen reporting; human and book families in all screens |
| VM quota | Slower data | One day per 100M on current quota; request more only if needed |
| Search retuning mixed with learning | Wrong attribution | Margin test separate, after G1 |

## 10. Stopping criteria

- **Stage 0:** stop if native parity fails or no width up to 256 keeps at
  least 65% of F1's node rate.
- **Gate 1:** after round 2, stop the Chess line if the best candidate's
  cumulative development score against F1 is below 52% (about +14 Elo) over
  384 pairs. Report the attribution contrasts. Do not run a formal test.
- **Confirmation:** ask for formal approval only at 51.5% or more over 384
  fresh pairs.
- **Formal:** the SPRT decides. On H0, keep F1 and report.
- **G2:** same screen, confirmation and formal rules against G1. One G2
  attempt in this campaign.
- **Shogi pilot:** stop after its screen, whatever the result. Stop earlier if
  its data cost per million positions is above three times the Chess cost.
- **Spend:** the AGENTS.md forecast and stop rules apply at each stage.

## 11. Alternatives considered

- **More label-quality research** (deeper teachers, leaf targets, loss
  weights): rejected. Two campaigns gave nulls and the deep-target contrast
  was negative.
- **Width only, on the existing corpus:** rejected. Width 128 had better loss
  and no better play.
- **Policy/value search (MSH-59):** rejected for this campaign. It needs large
  GPU training, slow native inference without SIMD libraries, and a new
  search. It stays optional research, possibly for very wide games later.
- **TD-leaf style updates:** campaign 2 was close to this. Not repeated.
- **Transfer or multi-game pretraining (MSH-292, MSH-293):** premature. The
  generic recipe is the transfer that matters first.

## 12. Roadmap and Backlog changes (on approval)

- Run stages 1 and 3 as the third MSH-55.6 campaign, with this protocol in
  its notes.
- New task: Generic Learned-Evaluation Stack (section 6.1, items 1–3), Chess
  first, designed to the Shogi feature map.
- Widen MSH-305 to include the multi-candidate screen, or replace it with a
  new task that does.
- New MSH-135 subtask: Standard Shogi Learned-Evaluation Pilot. It depends
  on the generic stack only, not on MSH-55.
- Rewrite the architecture and data sections of
  `docs/m5/learned-evaluation.md` after the campaign, from its results.
- No change to MSH-55 acceptance criteria.

## Sources

- Nasu, *Efficiently Updatable Neural-Network-based Evaluation Functions for Computer Shogi* (2018)
- [Stockfish NNUE architecture](https://official-stockfish.github.io/docs/nnue-pytorch-wiki/docs/nnue.html)
- [Stockfish 18 release (threat inputs)](https://stockfishchess.org/blog/2026/stockfish-18/)
- [Talkchess: threat inputs and evaluation stability](https://talkchess.com/viewtopic.php?p=988754)
- [Talkchess: generating original training data](https://www.talkchess.com/viewtopic.php?p=976198)
- [Chess.com: Stockfish absorbs NNUE](https://www.chess.com/news/view/stockfish-absorbs-nnue-100-elo)
- Chen, Goodfellow and Shlens, *Net2Net* (ICLR 2016)
- Jamieson and Talwalkar, *Non-stochastic best arm identification and hyperparameter optimization* (2016)
