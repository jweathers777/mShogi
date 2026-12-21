---
id: doc-9
title: Shogi initialization on the archived Chu fold
type: other
created_date: '2026-12-21T13:10:00Z'
updated_date: '2026-12-21T13:15:00Z'
---
## Decision

**Stop this Shogi-to-Chu initialization.** Against scratch, copying the rule-matched block increased integrated held outcome loss by 0.07% in seed 292301 and reduced it by 0.18% in seed 292302. Every fresh-head condition first met the fixed development error at 524,288 exposures. Both results fall well short of the prespecified 10% loss reduction or 25% exposure saving. The mask control lost narrowly to the correct block in both seeds, but the spatial scramble beat it in seed 292302. There is no basis to buy a longer comparison or a fresh validation bank for this initialization.

Classical Chu stays the playing default. The incumbent learned from 16 million Chu exposures before this comparison. It supplied a useful initial value estimate without additional training. These twelve fits measure early historical target learning. Fresh games, rule prediction, asymptotic convergence and strength at equal time require different evidence. [Frozen archive probe](doc-8%20-%20Frozen-Chess-and-Shogi-features-on-archived-Chu-positions.md) · [Research order](../../../docs/m5/cross-game-learning.md#order-for-a-decision)

## Before training

On the exact 7,809 validation rows from 32 opening families, the inherited Shogi head assigned a mean of .5941 to winners and .4380 to losers. Resampling whole families 10,000 times gave a 95% interval of +.0169 to +.2882 for the +.1561 gap. The piece scramble predicted .5919/.4377 (gap +.1543), spatial .5576/.3821 (+.1755), and random output .5070/.5351 (−.0282). The paired intervals for the mapped gap minus these controls were −.0859 to +.0904, −.0615 to +.0242 and +.0196 to +.3398. The trained readout carried a signal about historical outcomes. Both wrong maps retained it. Broad features shared by these conditions could account for the signal; the evidence does not attribute it to correct piece or square correspondence.

The corresponding Brier losses were .2873, .2830, .2498 and .2732, versus .2500 for a half-point forecast. The mapped head's lowest/highest bins predicted .038/.958 for observed .252/.657. It distinguished eventual winners and losers while making overconfident forecasts. Both the Shogi donor and the Chu historical targets descend from classical policies. The donor learned from a 2M-row prefix with classical search scores and game outcomes. Its split contained 1,968,849 training rows, 31,136 validation rows and 15 excluded input duplicates. Across 32 epochs it received 63,003,168 prior Shogi training exposures. The native Chu reference was the 15,625-update finalist. See DOC-8 for generation identities, search depths, dataset filters and the separate qualified Chess lineage.

## Fixed comparison

Commit `7f4aaa1` fixed six conditions, paired seeds 292301/292302, 1,024 lanes, 1,024 rows per Adam update and the historical learning-rate decay from .001 toward .0001 over 15,625 updates. The scalar target was .75 times sigmoid(classical cp × .0010905435065349223) plus .25 times mover points. All parameters could train. Scratch used ordinary random initialization. The next four arms populated the first 64 lanes with mapped, role-scrambled, space-scrambled or independently shuffled coefficients. Their remaining 960 lanes and entire new Chu head matched scratch within each seed. The continued reference started from the exact float weights that re-exported as `0f1000646d0f`, with reset Adam. The frozen score is identical across all steps and both seeds. [Training implementation](../../../tools/learning/campaigns/msh2923_fit.py)

Both scrambled projections preserved the set of 3,744 covered Chu rows and the exact per-owner, per-lane coefficient distributions and biases. The piece permutation changed all 3,744 rows and the square permutation changed 3,666. The random-mask control independently permuted each lane's nonzero values within each owner, retained every zero and bias, and changed all 3,744 rows in each seed. This also preserves chance zeros within covered rows. The role and space controls retained more row structure than the random mask. The observed contrasts can distinguish a distribution-only benefit from the incremental effect of correct correspondence within this design.

All arms shared the protected historical pool of 678,474 rows from 2,711 training families. Each seed used the same nested 64/256/1,024-family order for all six conditions. Each step sampled a family uniformly and a row uniformly within the family for each batch slot. Distinct mover inputs through 128/512/2,048 updates numbered 15,682/64,791/250,685 in the first seed and 16,562/64,704/254,733 in the second. At the endpoint each fit used 2,097,152 exposures, or 13.11% of the finalist's 16M. This design changes available families along with updates. It cannot isolate the effect of longer optimization on fixed data.

The development bank contained 22,204 positions from 174 other training families, capped at 128 per family. The evaluation bank contained the original 7,809 positions from 32 pilot validation families. The training fold excluded exact mover-relative duplicates of development and validation inputs. These panels had already been used for historical research and selection. The target .210 development Brier was fixed before training, halfway from .250 to the archived scratch reference .1699869 on those development families. Exposures are first **observed** crossings. Intermediate crossings are interval-censored between measurements.

## Held curves

The four entries in each curve correspond to 0, 131,072, 524,288 and 2,097,152 additional Chu exposures. Each family contributes one mean. Brier is squared error against mover points; MAE is absolute error in points. Area is mean Brier integrated with trapezoids over log(1 + exposures), divided by the log span. The last column recomputes area from 131,072 exposures onward.

| Seed | Start | Brier at four checkpoints | Points MAE at four checkpoints | Area | Post-128 area |
|---|---|---|---|---:|---:|
| 292301 | scratch | 0.2503 / 0.2279 / 0.2045 / 0.1715 | 0.5001 / 0.4397 / 0.4073 / 0.3612 | 0.23205 | 0.20209 |
| 292301 | mapped | 0.2509 / 0.2278 / 0.2039 / 0.1716 | 0.5007 / 0.4404 / 0.4073 / 0.3614 | 0.23221 | 0.20183 |
| 292301 | piece | 0.2514 / 0.2284 / 0.2048 / 0.1721 | 0.5011 / 0.4410 / 0.4084 / 0.3620 | 0.23277 | 0.20254 |
| 292301 | spatial | 0.2521 / 0.2279 / 0.2040 / 0.1714 | 0.5016 / 0.4405 / 0.4075 / 0.3612 | 0.23271 | 0.20182 |
| 292301 | mask | 0.2517 / 0.2280 / 0.2047 / 0.1719 | 0.5013 / 0.4406 / 0.4083 / 0.3621 | 0.23270 | 0.20233 |
| 292301 | continued | 0.1729 / 0.1739 / 0.1716 / 0.1707 | 0.3502 / 0.3515 / 0.3490 / 0.3471 | 0.17313 | 0.17196 |
| Both | frozen | 0.1729 / 0.1729 / 0.1729 / 0.1729 | 0.3502 / 0.3502 / 0.3502 / 0.3502 | 0.17288 | 0.17288 |
| 292302 | scratch | 0.2501 / 0.2240 / 0.2119 / 0.1762 | 0.5000 / 0.4420 / 0.4115 / 0.3660 | 0.23114 | 0.20602 |
| 292302 | mapped | 0.2500 / 0.2235 / 0.2110 / 0.1757 | 0.4997 / 0.4427 / 0.4116 / 0.3657 | 0.23072 | 0.20530 |
| 292302 | piece | 0.2498 / 0.2239 / 0.2115 / 0.1760 | 0.4997 / 0.4430 / 0.4123 / 0.3662 | 0.23091 | 0.20570 |
| 292302 | spatial | 0.2496 / 0.2230 / 0.2109 / 0.1759 | 0.4995 / 0.4421 / 0.4115 / 0.3659 | 0.23036 | 0.20516 |
| 292302 | mask | 0.2509 / 0.2244 / 0.2121 / 0.1766 | 0.5007 / 0.4437 / 0.4127 / 0.3668 | 0.23171 | 0.20628 |
| 292302 | continued | 0.1729 / 0.1705 / 0.1736 / 0.1722 | 0.3502 / 0.3468 / 0.3498 / 0.3488 | 0.17186 | 0.17248 |

The first interval occupies **80.95%** of the full log span, giving the starting forecast substantial weight. From 128 updates onward, mapped minus scratch area was −.00026 (95% interval −.00083 to +.00031) and −.00073 (−.00154 to +.00006). Early progress was similar after controlling for the start. In the first seed, mapped had slightly worse final MAE than scratch (+.00022, −.00033 to +.00078); in the second it had slightly better MAE (−.00026, −.00107 to +.00056). Both seeds learned markedly over the measured interval. The available checkpoints give no evidence that one would converge sooner or finish stronger.

| Mapped minus control, full area | Seed 292301, difference [95% interval] | Seed 292302, difference [95% interval] |
|---|---:|---:|
| scratch | +0.00017 [-0.00013, +0.00048] | -0.00042 [-0.00112, +0.00024] |
| piece | -0.00055 [-0.00088, -0.00024] | -0.00018 [-0.00062, +0.00024] |
| spatial | -0.00050 [-0.00081, -0.00019] | +0.00037 [-0.00005, +0.00079] |
| mask | -0.00049 [-0.00093, -0.00004] | -0.00099 [-0.00161, -0.00035] |
| continued | +0.05909 [+0.02743, +0.08884] | +0.05887 [+0.02996, +0.08591] |

Intervals pair the same 32 families across conditions within each seed. Negative differences favor mapped. The mask contrast was resolved but only .21%/.43% of mask loss. The actual extra exposures saved at the observed development threshold were zero in both seeds. The continued and frozen reference both met it at zero additional exposures. Their prior target work explains their starting advantage. Continued finished near the frozen reference. The training-only blended constant gave row-weighted Brier .24989 on validation.

## What the outputs learned

At the last checkpoint, mapped assigned eventual winners/losers .635/.362 and .629/.369 on the validation rows. Scratch assigned .635/.361 and .629/.369. Thus both starts learned historical discrimination. Mapped's extreme forecast bins predicted .052/.952 for observed .000/1.000 in the first seed and .056/.947 for .005/.996 in the second. Those bins comprised 604/501 and 574/517 rows. Reliability over all occupied bins, MAE, Brier and blended loss by family at each checkpoint are in the evidence. Mapped's family-mean blended error reached .01891/.01946. These measures describe the historical screened population. Replicated rows from a game share one outcome.

On positions with |classical cp| ≤200, row-weighted endpoint Brier was .257/.266 for both mapped and scratch to three decimals, versus .250 for a half-point forecast. From sparse to dense (≤40, 41–70, >70 occupied), mapped Brier was .087/.163/.229 and .094/.163/.237. Scratch was .086/.162/.229 and .093/.164/.238. Strong absolute performance in sparse historical outcomes does not guarantee a reliable forecast on balanced positions or a correct choice between moves.

The confirmation bank had 32 parents from 16 families, 3,068 judged children and 154,223 sibling pairs with unequal classical scores. Give each parent one accuracy, then each family one mean; a predictor tie earns half credit. The table gives endpoint accuracies as percentages. The fork measure uses 27 non-tied played forks; none had a common-depth gap of 100 cp. Balanced confirmation comparisons came from only three families.

| Start | Seed | All | ≥100 cp | Balanced | Familiar movers | Any unfamiliar mover | Promotion | Compound | Different double-capture or royal danger | Fork |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| scratch | 292301 | 50.7 | 46.5 | 61.5 | 54.4 | 50.6 | 40.6 | 48.3 | 51.1 | 59.3 |
| mapped | 292301 | 50.6 | 46.6 | 61.2 | 54.1 | 50.5 | 40.4 | 48.4 | 51.5 | 59.3 |
| piece | 292301 | 50.5 | 46.4 | 61.2 | 54.0 | 50.4 | 40.7 | 48.1 | 51.0 | 59.3 |
| spatial | 292301 | 50.6 | 46.5 | 60.9 | 54.3 | 50.5 | 40.4 | 48.2 | 51.5 | 59.3 |
| mask | 292301 | 50.5 | 46.2 | 61.3 | 53.9 | 50.4 | 40.8 | 48.1 | 51.1 | 55.6 |
| continued | 292301 | 50.8 | 46.4 | 62.8 | 51.6 | 50.9 | 37.0 | 51.4 | 51.6 | 59.3 |
| frozen | Both | 51.0 | 46.8 | 64.1 | 53.5 | 50.9 | 37.3 | 51.2 | 49.2 | 68.5 |
| scratch | 292302 | 50.6 | 46.5 | 64.3 | 52.7 | 50.4 | 38.9 | 51.0 | 47.9 | 63.0 |
| mapped | 292302 | 50.7 | 46.8 | 64.4 | 52.8 | 50.6 | 39.3 | 51.3 | 47.7 | 63.0 |
| piece | 292302 | 50.6 | 46.7 | 64.0 | 52.5 | 50.5 | 39.1 | 51.0 | 47.7 | 63.0 |
| spatial | 292302 | 50.8 | 46.7 | 64.1 | 52.8 | 50.7 | 39.1 | 51.3 | 49.2 | 63.0 |
| mask | 292302 | 50.7 | 46.7 | 65.0 | 52.8 | 50.6 | 39.1 | 51.3 | 47.8 | 63.0 |
| continued | 292302 | 51.5 | 47.8 | 59.4 | 52.6 | 51.4 | 37.9 | 51.6 | 48.2 | 59.3 |

Mapped minus scratch on unfamiliar moves was −0.07 percentage points (paired 95% family interval −0.28 to +0.14) and +0.15 (−0.12 to +0.41). On consequential gaps it was +0.03 (−0.18 to +0.26) and +0.25 (−0.07 to +0.55). Mapped opening/middle ordering was 48.7%/52.4% and 50.9%/50.5%. On the 58 actual fork children its Brier was .224/.230. Neither the predefined five-point unfamiliar regression nor a reproducible correspondence advantage appeared. Weak choices shared by both arms persist, especially promotion comparisons. Classical sibling judgments and played outcomes answer different questions.

All twelve final exports and frozen Chu passed 252/252 elementary tactical cases. In the paired Prince-capture fixture the two mapped starts gave static gains of 0/+2 cp and quiescent gains of +255/+546 cp. The frozen model gave −118 cp statically and +744 cp after quiescence. Mirroring reproduced each sign and score. This is one constructed layout. Families containing unfamiliar effects remain scarce. No result establishes generalization to natural, independently labeled episodes.

## What happened to the copied block

On a fixed sample of up to eight validation positions per family, the 64 mapped lanes began with effective rank 5.01 (squared sum of covariance eigenvalues divided by their squared sum). About 34.5% of sums were at or below zero and 27.3% at or above the clip ceiling. By 2,048 updates, effective rank was 6.12/7.09, low saturation 43.6%/45.6% and high saturation 25.3%/22.1%. The correlation between initial and final centered activations fell to .606/.585 through .860/.871 at 128 and .731/.733 at 512. The mapped block retained part of its original response while adapting.

Mapped rows changed by RMS .062/.073 in float parameter units and initially zero unmapped rows by .066/.076, with 60.0%/61.2% of those unmapped rows changed. Fresh lanes and unmapped rows learned in all arms. At the endpoint the 64-lane contribution had a spread of 58/71 cp for mapped, 54/63 for piece, 55/71 for spatial and 34/49 for mask. Its own readout retained some outcome information: using that block and the learned intercept alone gave Brier .244/.242, compared with mask .247/.245. The independently initialized 960 lanes supplied a much larger 1,391/1,371 cp spread in mapped. With just these lanes and the intercept its Brier was .1710/.1768, close to the full sampled .1703/.1758. Piece and spatial produced similar fresh-lane scores and losses. The fresh lanes supplied most of the prediction under every map. These output decompositions are descriptive and retain interactions from joint training. They do not predict the result of training a 64-lane model separately.

All 48 checkpoint evaluations and the separately scored frozen reference agreed with native Rust on 449 fixtures and the 32 archived parents apiece. The largest conservative accumulator bound among the 48 checkpoints was 16,499 (int16 limit 32,767), and the largest per-perspective head bound 55,695,469 (int32 limit 2,147,483,647). Across the fixed quantization sample the largest mean error at any checkpoint was 3.51 cp or less and the largest individual float-to-integer deviation was 12.95 cp or less. Export and scoring parity passed; differences between floating and integer models are recorded separately.

## Next decision for John

1. **MSH-293.1 is the next proposal, independently of this stop.** A static square-row import never had to predict rays through blockers, compound captures or the consequences of losing a royal. Test whether a small encoder trained on rules-derived Chess and Shogi transitions predicts exact held Chu effects. Compare shared, independent and shuffled descriptors at matched work. Hold out entire movement combinations and contexts before sampling actions; mask answer-derived features. Keep Chu out of source training and count target queries separately. Price 1–3 engineering weeks, 240k rule queries and four short fits totaling 400k examples, .94–5.44 aggregate VM-hours including I/O, about 1–6 elapsed hours on one C3-4, and **$0.95–1.90** including shared costs. Proposed cap $2 after a current price and throughput check. Stop if leakage cannot be removed, configurations exceed the cap, or exact consequences on withheld families fail to beat both controls reproducibly, including rare decisive effects. A positive result could support a separate value-study proposal. There is no current authority to start it.
2. **MSH-135.9 precedes MSH-292.4** if John later wants to investigate position selection. Test cheap, sufficiently complete independent labels on ordinary contexts first. The existing feasibility block is about $0.85–1.35 and 0.5–2 elapsed hours plus fixture implementation. Stop on censoring, biased returns, weak yield or unaffordable cost. This study supplied neither an independent labeler nor a reliable selector.
3. **MSH-135.10 and MSH-135.11 stay deferred.** Consider the ordinary-versus-mixture comparison only after label feasibility, and attribution or curriculum order only after a reproduced natural gain. Test guided sampling in MSH-292.4 only if it can compete with uniform, coverage-based and scrambled choices using those labels. Neither a longer transfer fit nor fresh natural validation of the present bilinear import merits expenditure now. Another architecture, donor or independently supported mechanism would need its own proposal. Chess remains a possible focused comparison. MSH-292 and MSH-293 stay open. [Cross-game experimental design](../../../docs/m5/cross-game-learning.md) · [Corpus design and feasibility stops](../../../docs/m5/training-curriculum.md)

## Reproduction and cost

Use the published curves with `python -m tools.learning.campaigns.msh2923_analysis curves.json.gz summary.json`. The prespecified two seeds, twelve arms-by-seed fits, hashes for both data manifests, Chu checkpoint and Shogi export, fixed map and initialization, step-addressed sampler and native diagnostic code are in commit `7f4aaa1`. Every checkpoint contains the model, Adam state, step, seed, configuration, parent references, exposure index and worker image. The loader validated all 48 checkpoint manifests and the referenced part sizes after completion. The native image digest was `sha256:e5ab9e53cd9ad3cd3f147a0e8291ff0a9071745c4a6edefd5299e1e6bec7c69f`. The checksummed parts, reports and manifests are retained below `gs://mshogi-experiments-216675633801/learning/chu/mshogi.chu.jcsa2019.v1/sources/initialization-2923-v1/`. The closeout identifies the four task results. `gs://mshogi-experiments-216675633801/runs/MSH-292.3/initialization-v1/analysis/` contains the complete retrieved curves, quantitative summary, pretraining analysis, outcome and test log; all five uploaded files were verified by readback. The run prefix expires after 60 days.

**Incremental spend through cleanup and the first-month allowance was at most $0.975 on the project estimate**, below the $5 cap. Four Iowa C3-4 workers used at most 1.06578 aggregate VM-hours through verified cleanup ($0.22488 at $0.211/hour), roughly 16 elapsed minutes from Batch creation through removal. The remaining $0.75 is a conservative allowance for the ten-minute-limited overlay build, storage, archive transfers, operations and validation. There were no failed paid jobs. Owned jobs, VMs and disks were verified absent. The durable prefix measured 6,977,496,464 bytes (6.498 GiB) including 167 content-addressed checkpoint parts, about **$0.13/month** at $0.020/GiB-month until John retires them. The scoped first-month allowance covers the first month of that retention.

Historical costs are separate. The Shogi pilot cost $2.5414 including $0.7381 for production, about $0.054 for the 2M fit and $1.4984 for testing. The Chu pilot, width study, diagnosis and ranking cost approximately $7.87, $8.1054, $0.8120 and $1.0282 respectively. The frozen transfer probe cost under $0.02. No prior generation or fit was repurchased. All 108 local learning tests passed. Linux, macOS and Windows learning CI and routine repository CI passed. [Learning CI](https://github.com/jweathers777/mShogi/actions/runs/50804572630) · [Repository CI](https://github.com/jweathers777/mShogi/actions/runs/50804573003)
