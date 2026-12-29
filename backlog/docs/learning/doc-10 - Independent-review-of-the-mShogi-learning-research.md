---
id: doc-10
title: Independent review of the mShogi learning research
type: other
created_date: '2026-12-29T17:31:00Z'
updated_date: '2026-12-29T17:31:00Z'
---
# Independent review of the mShogi learning research

**The Chu programme has not yet given learning a fair test.** The networks trained in units that almost froze their output layer. They also had no way to share knowledge between squares, and they saw about 1/90 of the Chess positions. I would withdraw the conclusion that Chu resists this method, and rerun it before any transfer or rules-representation work.

I read the task records, reports, trainer and generator. I also ran small local checks: 400 new Chu games, and fits in a scratch folder. I did not re-read the archived cloud data, and I played no strength matches. The repository is unchanged.

## What I found (strong evidence)

**1. The output layer could barely learn.**
- The head weights are in centipawns, but Adam uses a learning rate of 0.001 ([template.py](tools/learning/template.py), [fit.py](tools/learning/fit.py)).
- Over the 15,625-update Chu schedule, a head weight can move at most 6.1 cp. It starts at random within ±8 cp.
- Your qualified Chess model has a mean head weight of 22 cp. Its schedule allowed 770 cp of movement.
- A Chu centipawn also carries one fifth of the Chess win probability. In the units that matter, the Chu head could move about 600 times less.
- Stockfish's trainer avoids this problem: it multiplies the network output by 600 before the loss.

**2. This confounds later conclusions.**

| Study | Problem |
|---|---|
| Width | A wider head also has a larger output range, so width and range were not separated. |
| Bypass | Its weights had the same limit (about 6 cp per 15,625 updates), but a Lion is worth 2,256. The separate linear control got a 100× rate; the bypass did not. |
| Score-only target | It was tested only on the range-limited width-64 network. |
| Shogi transfer | The new head could move about 1.8 cp, and the copied block was 64 of 1,024 lanes. A null result was likely in advance. |

The team saw the range limit, and its 8× head-rate test helped. But the later ranking and transfer fits went back to a single learning rate.

**3. The networks failed to learn an almost linear function.** The static classical evaluator matches the 2,000-node teacher scores at correlation 0.996. My local fits used about 300 training games. "Balanced" means teacher scores within ±200 cp.

| Model | Error, all (cp) | Error, balanced (cp) | Correlation, balanced |
|---|---:|---:|---:|
| Always predict zero | – | 84 | – |
| Your recipe, width 64 | 1,286 | 244 | 0.14 |
| Head units corrected | 713 | 292 | 0.10 |
| Units corrected, Huber loss on score only | 508 | 209 | 0.21 |
| **Same, plus weights shared across squares** | **255** | **97** | **0.46** |
| 41 piece weights only, fitted to scores | 231 | 113 | 0.39 |
| Classical static evaluator | 98 | 51 | 0.68 |

- A second seed and split gave the same pattern for the arms I repeated.
- Your width-1,024 finalist had errors of 372 cp overall and 174 cp in balanced positions, from about ten times more games. The test positions differ, so compare these only roughly.
- Correcting the units alone is not enough. **Sharing across squares and removing outcome noise matter as much.**

## Your questions

**1. Why are Chess and Chu so different?** In my order of importance:
- **Training setup:** the units and the lack of sharing, as above.
- **Data:** 0.72M positions from 2,885 games, against 64M for Chess. Chess at 1M positions scored only 38% against F1, and Shogi at 1M scored 32% against classical. Chu was judged at a stage where the other games also lost.
- **Outcome noise:** the 25% result term shifts a balanced target by about ±458 cp in Chu, against ±91 cp in Chess. All positions in a game share that error.
- **A steep scale:** 1/32 is about −600 Elo. Doubling Chu thinking time gives +370 to +600 Elo, so the finalist may be only one or two doublings behind. The sample is small.

**2. Was the evidence interpreted correctly?** The measurements look careful and honest. These conclusions go too far:
- "Little support for bulk coverage": the models tested could not use the data well.
- "Practical plateau": this held only for that setup.
- The transfer stop: it is fair for that import, but it is not evidence against transfer.

**3. What other methodological problems are there?**
- **Teacher ceiling:** shallow scores mostly repeat the classical evaluator. Copying them perfectly gives roughly classical strength, minus any speed cost. A real gain must come from outcomes, deeper search or iteration.
- **Ordering metric:** the 51% sibling accuracy compares static scores with depth-3 search. A static score cannot see recaptures. I found no classical baseline for it, so the figure is hard to interpret.
- **Screening:** 0/256 cannot rank candidates. Use time or node odds so that scores fall near 50%.
- **Chess scaling:** data and optimizer steps grew together. At matched updates, doubling the data from 64M to 128M gave +0.9 points (−3.5 to +5.3).

**4. What was abandoned too early?** Chu itself, the bypass, score-only targets, small widths and Shogi S2. Shogi had reached 49% for US$2.54.

**5. What got too much attention?** Diagnosis of faulty models, ranking repair, and transfer into a faulty target. I would not fund the US$20 rules-representation study now: it predicts effects that the engine already computes exactly.

**6. Were you too conservative?** Yes on data, no on total spend. Chu work cost about US$19, but the two main training sets cost only about US$0.87. More was spent studying the small dataset than enlarging it.

**7. Does the architecture limit larger variants?** Yes, but width is not the main limit:
- Each of 11,808 piece-square rows learns alone, and 3,748 were never seen. This gets worse in Tenjiku.
- Nothing represents attacks, mobility or royal safety directly.

**8. What would I do differently from the start?**
- Require each new game to pass a cheap test first: recover a known linear evaluator from its own data.
- Then scale data until the curve flattens, and only then study architecture.

**9. Which ideas were overlooked?**
- **Learning from the whole search tree.** You keep at most one label per search. TreeStrap learned Chess weights from random starts by self-play, and its authors report effective weights within about a thousand games. Descent (Athénan) learns values only, from all searched states.
- **Unequal starting armies.** Self-play from random material imbalances measures piece worth from rules and results alone.
- **Temporal-difference targets,** to reduce outcome noise.

**10. How can knowledge accumulate across games?** Share a function, not weights. Describe each piece by its rule-derived movement, and learn one function from that description to its value and square effects. Each new game then starts with a prediction, which its own data corrects. You can test this by holding out one game. This is a hypothesis.

There is an encouraging sign for independence. From **results only**, 300 games gave rough values of Lion 1,217, Free King 928, Rook 496 and Pawn about 0. These are noisy, and classical engines played the games, so this is not yet independent knowledge.

## Priorities

Costs are rough estimates from your recorded rates.

| # | Experiment | Decides | Cost |
|---|---|---|---:|
| 1 | Refit the existing Chu data: corrected units, shared weights, score-only against blended targets, widths 64 and 256. Screen at time odds. | Was the setup the main fault? | $3–5 |
| 2 | Scale the best recipe to about 10M positions, with fewer nodes per move. Separate data from updates. | Is there a Chess-like curve? | $8–15 |
| 3 | Results-only learning from random play and unequal armies, then iterate. | Can Chu knowledge arise independently? | $5–10 |
| 4 | Tree learning against one label per search, at equal compute. | Can data cost fall sharply? | $5–10 |
| 5 | Movement-to-value function, one game held out. | Does knowledge transfer? | Under $5 |

**Stop rule:** if experiment 1 does not clearly reduce the balanced-position error and the time-odds gap, my main explanation is wrong or incomplete.

## Confidence

- **Strong:** the unit fault, the confounded studies, and the near-linear teacher.
- **Moderate:** shared weights and more data will greatly improve Chu play. Better fit has misled you before, so only games can settle it.
- **Speculative:** movement-based transfer, and beating classical Chu without its labels.

**Missing evidence that could change my view:** games with a corrected model, a classical baseline for the ordering metric, and any Chu result above 1M positions.

For our discussion, I would start here: **is the goal to beat classical Chu, or to discover Chu knowledge independently?** Experiments 1 and 2 serve the first goal, and experiment 3 serves the second. I think experiment 3 is the more original research.

Sources: [Stockfish trainer scaling](https://github.com/official-stockfish/nnue-pytorch/blob/master/model/quantize.py) · [TreeStrap / Meep](https://proceedings.nips.cc/paper_files/paper/2009/file/389bc7bb1e1c2a5e7e147703232a88f6-Paper.pdf) · [Minimax Strikes Back](https://arxiv.org/abs/2012.10700v2)
