---
id: doc-11
title: Chu refit reproduction and playing experiment
type: other
created_date: '2026-12-29T17:44:00Z'
updated_date: '2026-12-30T01:49:00Z'
---
## Completed archive study

**Decision.** Keep classical as the default. Keep the two width-64 exports as development references. At 60+0.6 both beat the archived width-1,024 finalist by a large margin. Both passed the prespecified preliminary screen against classical. The 24-family classical screen leaves meaningful advantages and disadvantages plausible. Recommend one separately approved confirmation on fresh openings before a formal qualification decision. MSH-135.3 still requires a qualified supplier. MSH-293.1 remains deferred.

### Which changes improved the fit

The 18 runs used the same 678,474 training rows from 2,711 families, 22,204 development rows from 174 families and 7,809 validation rows from 32 families. All nine arms within a seed received the same ordered 16 million examples. Errors below are mean absolute errors (MAE) against the 2,000-node teacher in Chu centipawns (cp). Give each family equal weight. The balanced band contains 2,328 rows within ±200 cp from 29 families. Three other families had no balanced row. All 18 exports and four linear controls passed 449 native parity fixtures apiece. Neither playing entrant introduced an elementary tactical failure.

| Fixed width-64 arm | All, seed 135201 | All, seed 135202 | Balanced, seed 135201 | Balanced, seed 135202 |
|---|---:|---:|---:|---:|
| Original rate, local, blended target | 1,092.2 | 1,091.0 | 100.6 | 101.2 |
| Original rate, local, score only | 1,059.9 | 1,059.2 | 72.0 | 71.6 |
| Original rate, shared, blended target | 1,063.8 | 1,065.7 | 111.1 | 109.8 |
| Original rate, shared, score only | 1,017.6 | 1,020.1 | 53.4 | 53.1 |
| Corrected rate, local, blended target | 355.5 | 366.1 | 249.6 | 268.9 |
| Corrected rate, local, score only | 162.2 | 163.2 | 63.9 | 68.5 |
| Corrected rate, shared, blended target | 356.5 | 345.3 | 280.1 | 265.2 |
| Corrected rate, shared, score only | 201.5 | 201.7 | 60.2 | 65.6 |
| **Corrected rate, shared, score-only Huber (played)** | **117.0** | **116.2** | **59.4** | **57.0** |

Relative to its matched width-64 original recipe, the entrant reduced broad MAE by 89.3% in each seed and balanced MAE by 41.0% and 43.7%. The earlier 96-update smoke check had the opposite balanced result. Every occupancy band improved at full work. Across the two seeds, row MAE fell from 299 to 58 cp on the 2,380 densest rows (82–92 pieces) and from 2,319–2,341 to 246–267 cp on the 159 sparsest (1–12 pieces). The intermediate bands retained errors of 100–247 cp. Fits took 6.2–11.3 minutes each. The two original arms processed about 41,800 examples/s and the played arms about 25,100/s. Maximum head displacement was 7.08/6.91 cp in the original arms and 327.91/321.67 in the played arms. Mean export rounding error rose from 1.77/1.32 to 18.71/17.64 cp. All reported MAEs and ordering scores use the integer export.

**Paired effects.** Positive values are cp of error removed. Brackets give 95% percentile bootstrap intervals from 10,000 resamples of whole validation families. The first three rows average the four matched comparisons for that factor across the probability-MSE arms. Huber changes only the loss in its matched comparison. Intervals describe each contrast separately.

| Change | All, 135201 | All, 135202 | Balanced, 135201 | Balanced, 135202 |
|---|---:|---:|---:|---:|
| Correct the head rate | +789 [523, 1,077] | +790 [525, 1,076] | −79 [−94, −63] | −83 [−99, −67] |
| Share piece weights over squares | +8 [−6, 22] | +12 [0.2, 23] | −5 [−15, 6] | +4 [−6, 15] |
| Remove the 25% outcome blend | +107 [85, 128] | +106 [87, 123] | +123 [107, 139] | +122 [105, 138] |
| Score-only Huber vs shared, corrected score MSE | +84 [42, 134] | +85 [46, 131] | +0.8 [−3.5, 5.0] | +8.6 [2.7, 15.0] |
| Played combination vs matched original | +975 [698, 1,277] | +975 [698, 1,274] | +41 [23, 63] | +44 [27, 64] |

The small nominal output steps were a major cause of broad underfitting. Correcting them while retaining the outcome blend made balanced predictions considerably worse even as broad error fell. Removing the blend improved teacher agreement in every matched condition in both seeds. That finding concerns this teacher and weighted loss. Game outcomes can contain information absent from the teacher. On the balanced archive, the played models' outcome Brier scores were .254/.256 versus .250 for a constant 50% prediction. Scores from classical-played trajectories give limited evidence about a stronger independent policy.

The original review assigned a similarly large role to sharing. The factorial does not support that ranking. At corrected rates with score MSE, sharing raised broad error by 39/39 cp and decreased balanced error by 4/3 cp. Under the original rates with score MSE it decreased both errors, including 19/19 cp in the balanced band. The lowest balanced MAE came from the slow shared score-only arms, which still missed broad values by over 1,000 cp. With both rate and sharing fixed, Huber gave a reproducible broad gain and a smaller, variable balanced gain. Only the combined entrant played. The gain in games cannot be assigned to any individual factor. A local-Huber arm would be needed to isolate sharing at the played loss.

### What the teacher and move controls show

| Validation control | All MAE [95% interval] | Balanced MAE [95% interval] |
|---|---:|---:|
| Always zero | 1,385 [1,054, 1,737] | 82 [73, 91] |
| Fitted piece imbalances and tempo | 175 [160, 192] | 96 [81, 112] |
| Fitted piece, advancement and center | 103 [95, 113] | 57 [51, 65] |
| Native classical static | 103 [93, 114] | 60 [51, 72] |
| Same placement basis fitted to known classical values | 103 [93, 114] | 60 [51, 72] |

The known-target fit recovered classical static to **0.124 cp mean absolute error against static**. The table instead measures all controls against the shallow teacher. Native static and that teacher correlated .996 overall and .684 on balanced rows. The placement control received a basis that includes the classical Lion advancement cap. These controls demonstrate recoverable inherited knowledge. They also show that improving all-row error alone can reward broad material estimates while masking weak near-equal positions.

The independent sample for sibling comparisons was 16 previously used confirmation families with two parents each. Across 154,223 non-tied common depth-three comparisons, first average parents within a family, then weight families equally. Native classical static agreed **61.3%**, the fitted placement control 59.1%, the old finalist 51.0%, the two matched originals 50.4% each, and the two entrants **53.1% and 52.9%**. The prespecified paired gains over the matched originals were **+2.67 percentage points [0.63, 4.75]** and **+2.45 [0.11, 4.89]**. Static ordering improved modestly. Native classical remained considerably closer to its own deeper judge. The fresh match outcomes below give separate evidence about playing strength.

### Native play on fresh families

| Opponent | Seed | Independent paired families | W–D–L | Score and 95% family interval |
|---|---:|---:|---:|---:|
| Archived width-1,024 finalist | 135201 | 48 | 84–0–12 | 87.5% [81.3, 93.8] |
| Archived width-1,024 finalist | 135202 | Same 48 | 89–0–7 | 92.7% [87.5, 96.9] |
| Frozen classical | 135201 | 24 new | 21–0–27 | 43.8% [31.3, 56.3] |
| Frozen classical | 135202 | Same 24 | 24–0–24 | 50.0% [37.5, 60.4] |

The prespecified seed-average score against the finalist was **90.1% [85.9, 94.3]**. Against classical the descriptive seed-average was **46.9% [39.6, 54.2]**. Each pair of intervals comes from common opening families across seeds. The seed-two minus seed-one difference against classical was +6.25 points [−12.5, +25.0]. Two fits give limited evidence about variation over future training seeds. All 288 slots produced a replay-verified board outcome, with 276 mates and 12 royal captures. No game required a missing-score bound. The conservative distribution-free 95% classical bounds for each seed were [16.0, 71.5]% and [22.3, 77.7]%. A sample this size cannot establish equivalence or a positive advantage.

Both engines used 60+0.6, the same native search build, and the same C3-4 conditions. Across both seeds against the finalist, the entrant and finalist searched 180k and 165k nodes/s. Their median completed depths were 8 and 7, with mean time per turn 881 and 882 ms. Against classical, the entrant and classical searched 203k and 224k nodes/s at 855 ms/turn each. Median completed depths were 7 and 8. Among turns with ≥68 pieces the entrant and classical averaged 7.62 and 7.80 plies, at 107k and 115k nodes/s. These are aggregate measurements of the positions each side encountered during alternating play. The comparison with the old width-1,024 model combines training changes with lower width and faster search. The factorial controls identify effects on error at fixed width. The matches establish the **deployed combination's** strength at this clock. Isolating its accuracy and speed contributions to playing strength would require another control.

Mean game wall time was 322 s against the finalist and 346 s against classical. Maxima were 597 and 761 s, below the 1,452 s game wall. The longest classical game used 1,098 of the allowed 2,000 plies. All score summaries and game-report digests were checked after completion. Game clocks, node counts and depths above cover every turn of the 288 reports (5.4 MB compressed).

### Cost, evidence and next decision

Campaign source `59ce2f0`, Iowa C3-4. Shared allowance $1.50. Through verified cleanup, preparation cost $0.013, fits $0.767, offline checks $0.017, finalist games and decision $2.207 and classical games and decision $1.161. Total was **18.924536 VM-hours at $0.22/h plus $1.50 = $5.663398** conservatively, with $0 active. The coordinator confirmed all 13 cleanup receipts and zero outstanding jobs, VMs or disks. This includes the shared allowance for retrieval and first-month retention. The monthly retention estimate after month one is given below. The operator acknowledged the completed callback. The result is durable under `learning/chu/mshogi.chu.jcsa2019.v1/sources/refit-13512-v1/` in `gs://mshogi-experiments-216675633801/`. Use `effects.json.gz`, `controls.json.gz`, `ordering.json.gz`, `fits/`, `models/`, `scores/` and the stored sequence plan. Temporary full game reports are under `runs/MSH-135.12/refit-v1/` in the same bucket.

**Recommended next decision for John.** Authorize a separate, fixed 192-family confirmation of the **first specified seed, 135201** (`3c5e3630f3c7…`), against frozen classical. Choosing by seed order avoids promoting seed two because it scored higher on 24 openings. Reserve 192 new natural families that exclude all prior training and match banks. Use both colors, 384 games total, the same search build, C3-4 and 60+0.6. Test one unchanged export and preserve the second as a replication reference. Reusing the 24-family screen in the confirmation estimate would bias the estimate after passing its gate.

The immediate question is whether one frozen engine reproducibly clears the 40% development floor against classical or merits a superiority test. Its current interval of 31.3–56.3% supports either path and also permits a substantial deficit. Confirmation reuses the saved export and isolates opening uncertainty without generating or fitting a single new label. If the floor holds, a matched new-target study can measure incremental knowledge against a stable imitation reference. If it falls below the floor, a win against that baseline alone would be a weak reason to invest in the new target. Inspect the remaining move and search errors before buying labels. Designing candidate sources can proceed in parallel at no compute cost.

At the observed first-seed family SD of .340, 192 independent families have an estimated 95% half-width of **4.8 score points**, or roughly 80% power at two-sided 5% for a 6.9-point displacement. These figures assume the fresh openings have similar variance. Define 40% as the historical development floor before play. If the lower 95% endpoint exceeds 50%, propose the program's separately approved pentanomial superiority test. If it exceeds 40% but includes 50% or lies below it, retain the model as a development control for one matched deeper-search or outcome-label experiment. If the upper endpoint falls below 40%, stop this recipe as a candidate for qualification. If the interval overlaps 40% without meeting the higher rule, report the uncertainty and leave classical in place. Close the fixed sample without outcome-based extensions. A development control may be used for comparisons before qualification. Generating successor lineages under MSH-135.3 still requires formal qualification.

At **$1.152 per 96 classical games** observed, 384 games project **$4.61 for play, about $6.2 including shared charges**. At the observed mean wall time, four dual-slot VMs need about five hours of game work plus starts and cleanup. The full clock ceilings imply about 24 hours for six waves of four workers. Recommend a new **$24 all-in cap**, sufficient for 24 existing eight-pair worker reservations (~$20.87), preparation and decision (~$0.34), shared charges ($1.50) and contingency. Freeze scope at 384 games. Use checkpoints after 64 and 128 families and at completion to give spend, active exposure and the forecast. Reconcile interruptions and stop before the next unaffordable whole worker. A partial set remains incomplete. The current controller implements the completed 72-family protocol. A separately approved confirmation needs new disjoint openings, its own series settings and a local sequence simulation before launch.

A 96-family screen would project ~$3.8 including shared costs, with an estimated 6.8-point half-width. A 384-family screen would project ~$10.8 and narrow it to 3.4 points. The 192-family choice resolves more of the present uncertainty at modest cost, without committing to a long formal test of a model whose observed score is below 50%. Stopping here costs $0 and preserves both references if the research priority changes. No further spending is authorized by the completed campaign.

For strength beyond classical, use the fixed imitation model as a comparison. Give an otherwise identical arm deeper-search residuals or rules-adjudicated returns. Match training and search resources and use fresh, independently scored equal-time games. This tests incremental knowledge in a classical-ancestry bootstrap. A rules-only claim needs independent ancestry in sampling, search guidance and labels as well. Refer to the separate MSH-135.9 feasibility design before pursuing that path. The current near-classical score provides no evidence of strategic knowledge beyond classical.

## Approved scope for the completed campaign

John approved this scope on December 29 with a **US$50 hard total incremental cap** to avoid artificial truncation. The recommendation was $12. The larger cap does not add fits, games, corpus generation or qualification. Historical throughput projects **$4–6**, with a slow case near **$10–11**. All scheduled worker deadlines and cleanup allowances together with shared charges reserve **$20.675** at the verified $0.22/VM-hour planning rate. The local investigation cost $0. The coordinator verified the cloud configuration and pinned finalist and panel identities before launch. Classical remains the default. MSH-293.1 is deferred.

## What failed in the first models

The width-64 model learned a narrow range. Its eightfold head-rate control reduced teacher error from 1,028 to 435 cp at equal work and cut endpoint saturation from 31.9% to 0.53%. Its move advantage of 17.3 cp had a family interval of −24.6 to +62.7. Post-training rescaling by 4.64 recovered few of the missed alternatives. The range was one failure. Ordering which moves to search, the cost of each evaluation, the label distribution, and search depth still matter. The width-1,024 finalist reproduced its offline move advantage across two seeds, then scored 1/32 against classical at 60+0.6. Its smaller output rounding error and one fewer completed ply in some phases cannot account for all diagnosed decisions. In the later case audit, seven families contained eight stable classical disagreements. Some persisted at greater search depth. All active rows in those children had training exposure. [Archived results](doc-7%20-%20Chu-learned-evaluation-study-results.md)

The original review correctly identifies a unit mismatch. The Chu rate sum is 6.108 cp over 15,625 steps. Adam can move further when gradient magnitude changes. For example, on step i = 1…15,625, use gradient exp(log(0.00001) × (1 − i/15,625)), the original decay, Adam defaults and bias correction. The total displacement is 8.948 cp. The qualified Chess export has mean **absolute** head weight 22.318 cp and signed mean 0.304 cp. Its rate sum through the selected 1,908,701st update is 763.73 cp on the 1,970,272-update horizon, or 770.11 cp for the full horizon. Chu's 2,048-step transfer schedule sums to 1.768 cp. These sums measure nominal step size. Multiplying their ratio by the logistic-slope ratio gives a comparison of units and work, not an observed 600-fold loss of learning capacity. A model's prediction can also change through many head weights and hidden rows at once. [Review](doc-10%20-%20Independent-review-of-the-mShogi-learning-research.md) · [Trainer](../../../tools/learning/fit.py)

At a zero teacher score, a decisive outcome moves the 75/25 target from 0.5 to 0.625 or 0.375. Inverting the actual sigmoid gives ±468.4 Chu cp and ±93.4 Chess cp. Labels within one game share its outcome. Outcomes may also carry knowledge omitted by the teacher. The original review changed both the target and loss when it introduced Huber. The study below separates those effects.

The comparison of 0.72M Chu and 64M Chess positions is descriptive. Corpus size, independent games, board, search, training work and calibration all differed. The archived full-versus-half family-balanced comparison actually favored full data by 64.3 cp on move loss (95% interval 7.0–127.1) at one seed. No extrapolation to 10M follows. The Chess 128M-minus-64M comparison at matched updates was +0.91 score points (−3.47 to +5.29). Classical Chu's short-clock doubling measurements apply to the classical engine and those particular clocks. Converting 1/32 to about −597 Elo does not identify how much additional time would rescue a learned engine. The width, bypass, score-only and transfer results establish useful limits for the recipes tested. The transferred block comprised 64 of 1,024 lanes. Unmapped lanes supplied most of the prediction. Wider sharing could give a different result. [Transfer measurements](doc-9%20-%20Shogi-initialization-on-the-archived-Chu-fold.md) · [Chu time-odds assessment](../../tasks/msh-52.3%20-%20Chu-Strength-Assessment.md)

## Independent local evidence

The original scratch fits are unavailable. The durable pilot, finalist and panel files are in Iowa. This check read the program, historical reports, shipped Chess exports and committed opening bank. A fresh release build played 16 legal Chu games from distinct eight-ply openings at 2,000 nodes per move. All 16 concluded (10 Sente wins, six Gote). The original quiet filter retained 4,451 of 5,884 searched turns. Fit, development and validation used 8/4/4 families. Mover-relative duplicate inputs across roles were excluded. The protocol seeds and local data differ from Claude's.

| Comparison | All quiet rows | Balanced rows, absolute teacher score ≤200 cp |
|---|---:|---:|
| Native classical static against 2k teacher, all 16 families | 99.6 cp MAE, r=.994, n=4,451 | 54.0 cp, r=.717, n=1,226 |
| Native classical, four validation families | 82.3 cp | 57.6 cp |
| Always zero, same validation | 1,881.4 cp | 86.4 cp |
| Fitted 41 piece imbalances plus tempo, same validation | 231.3 cp | 144.4 cp |
| Fitted piece, advancement and center terms, same validation | 243.5 cp | 140.5 cp |

The first result closely reproduces the reported 98 cp overall and 51 cp balanced. The existing 128 distinct, depth-3-balanced openings gave 32.1 cp and r=.806 against a fresh 2k search. Quiescence and static scores there agreed. The generator excludes played captures, promotions, immediate royal threats, mate scores, depth-zero turns and unfinished games. Accuracy on these quiet positions can coexist with serious errors on alternative tactical children. Even when trained on the known classical static score with the correct placement basis, the eight-family fit missed held static values by 131.7 cp. Sparse and correlated observations limit coefficient recovery. Exact static scores are available as a positive control from the native evaluator itself.

In each of two seeds we ran all nine width-64 arms for 96 updates of 32 rows, only 3,072 examples per arm. All starts matched within each seed. At this small exposure the corrected/shared/Huber arm cut held **family-mean** overall MAE from 1,483 to 1,406 and from 1,482 to 1,366 cp. It **increased** balanced MAE from 98 to 133 and 95 to 116 cp. The slow-head shared score-only arms gave balanced errors of 69 and 68 cp. The first seed's largest head changes were 0.042 cp for legacy and 34.72 cp for the corrected/shared/Huber arm. These very short fits check direction, implementation and sensitivity. They do not replicate the full training budget or confirm that sharing improves balanced decisions. The preceding table weights rows, whereas the seed comparisons weight families equally.

On eight parents from the four validation families, 24,905 non-tied sibling comparisons reached common child depth three. Giving each parent equal weight, native classical static agreed 63.4%, legacy 53.4%, corrected/shared/Huber 54.2%, and the 41-piece fit 50.4%. This supplies a classical baseline on new roots. It does not replace the missing classical measurement on the exact archived parents. All 18 neural exports and four linear controls passed 449 native fixture comparisons each. Four 3+0.03 games on two unused families reached replayed board conclusions. The first-seed corrected/shared/Huber smoke model won all four against its smoke legacy peer. Repeating the clocked test on the same starts again gave four wins with different turn histories. These are two independent families. The experiment does not estimate archival strength or establish an Elo gain.

## Prespecified experiment

1. **Reuse existing data.** Read the two manifests pinned by MSH-292.3. Rebuild the 678,474-row, 2,711-family fold, its separate development families and 7,809 validation rows from 32 families. Measure zero, piece-only, smooth placement, known-target recovery and exact static on identical rows. Check both player perspectives and all published model identities. The sample contains 3,748 historically unseen piece-square rows across both perspectives.
2. **Change one factor at a time and measure interactions.** Use a full 2×2×2 comparison at width 64. Cross the original cp head rate versus rate divided by the recorded Chu slope, local piece-square rows versus a zero-initialized shared piece-identity vector added to each local row, and blended versus teacher-only probability MSE. All start with identical predictions, use the same ordered batches in each seed and end at 15,625 × 1,024 examples. Add one matched shared, corrected, score-only Huber arm (200 cp transition) per seed. This yields 18 fits for seeds 135201 and 135202. Native exports fold the shared vectors into existing rows. Record actual head displacement, quantization error, Brier error, overall and balanced cp error, and exact parity. The prespecified playing entrant is the corrected/shared/Huber arm. A better exploratory arm warrants a new comparison.
3. **Evaluate families and seeds separately.** Use paired family means with 10,000 cluster-bootstrap draws. A favorable accuracy explanation requires at least 10% lower overall **and** balanced family MAE in both seeds versus matched legacy. Also report zero and classical benchmarks, estimates and intervals in each band, conditional factor effects and their signs. Report errors by occupancy and training throughput for interpreting differences. On the existing 16-family confirmation bank, use identical nonterminal, non-overlapping siblings at complete depth three for classical, each entrant and the frozen finalist. Count ties as half a success. Estimate uncertainty over families. Require native parity, safe arithmetic and no new elementary tactical failure before play. Stop before games only if both seeds have no improvement in overall error, balanced error or ordering. Conflicting offline signals proceed to games. The archived validation and sibling banks have prior study exposure. The new playing families provide a fresh check.
4. **Play the old finalist directly.** Reserve 72 fresh opening families in advance, disjoint from all earlier training, development and playing banks. Play each of two new seeds against the archived 0f1000646d0f… model on the same first 48 families, both colors, 60+0.6, two isolated physical CPU slots per Iowa C3-4. This yields 192 games. It avoids measuring another pair of floor scores against classical. Give each family one vote, average the two seeds within family for the pooled interval, and report each seed separately. For any replayed unscored game use 0 and 1 as sensitivity bounds; use the pessimistic score to continue. Report clocks, completed depth, time, nodes, outcomes and reasons. A missing report or color blocks the decision until reconciled. A budget-truncated prefix remains unfinished. No score-based replacements.
5. **Conditional classical check.** Continue only if each seed scores at least 55% versus the finalist and the paired 95% lower endpoint for their mean exceeds 50%. Play both seeds against frozen classical on the other 24 fresh families, both colors (96 games). Use the historical equal-time preliminary criterion of 40% observed and an upper interval reaching 50% in both seeds before proposing a larger confirmation. This is a development screen. Formal qualification requires a new decision. If no head-to-head gain survives, stop this recipe even if it fits the teacher. A head-to-head gain with a low classical score indicates a stronger learned opponent while leaving the classical gap open.

With family-score SD 0.35–0.50, 48 families yield a nominal 95% half-width of 10–14 points per seed; a two-sided 5% test has about 80% power for a 14–20 point displacement. Requiring replication costs power, and the shared families do not double the sample size. The 24-family classical screen has about 14–20 points of half-width under those same assumptions. It distinguishes a large escape from the floor. Report worst-case missing-game bounds and the distribution-free family bound when bootstrap intervals collapse at an endpoint.

## Cost and scope

The previous 64-game Chu screen cost $0.675 through cleanup at $0.211/VM-hour. Scaling to 288 games at $0.22/h gives $3.17 for play. For 18 fits allow 8–20 minutes each ($0.53–1.32), using the 7.99-minute width-128 measurement and allowing for the shared table. Reserve $1.50 for one bounded Cloud Build, same-region archive operations, registry, first-month storage and cleanup. Central estimate is $4–6 including these allowances. At 720 seconds/game, two physical slots, 15% imbalance and 18 eight-pair starts of three minutes each, play costs about $7.48 and the full slow case approaches $10–11. The controller runs six parallel fitting workers and up to four playing VMs, with smaller groups at the end. Allow approximately 5–16 elapsed hours if all stages run. About 0.2–0.4 GiB of new retained training assets costs approximately $0.004–0.008/month at the historical $0.02/GiB-month until John retires them. Temporary evidence under runs expires in 60 days.

The archived Iowa C3-4 uses 30 GiB of boot disk, 4,000 milliCPU and 12,288 MiB. The planning rates are about $0.202/hour for the VM, $0.005/hour for an external standard IPv4 and $0.000136986 per GiB-hour for pd-balanced. Their sum at 30 GiB is about $0.21111/hour. The controller uses **$0.22/hour** and checks that the actual disk and rate fit. [Disk pricing](https://cloud.google.com/compute/disks-image-pricing) · [IP pricing](https://cloud.google.com/vpc/network-pricing)

Keep the established node/depth ceilings and 2,000-ply allowance. A game can consume at most 120 + 2,000 × 0.6 = 1,320 seconds of player clocks. Game wall is 1,452 seconds. Allow 1,692 seconds per slot for setup, execution and replay. Eight pairs on two slots occupy at most 13,627 seconds including staging, within the six-hour Batch limit. This ceiling is materially longer than the 220–720 second planning scenarios.

| Cost checkpoint | Full reservation at $0.22/hour |
|---|---:|
| Build, storage and shared expenses | $1.500 |
| Load archive, reserve families and fit linear controls | $0.257 |
| Eighteen refits on six workers | $2.860 |
| Held-family, sibling and native tactical checks | $0.257 |
| 192 games against the finalist plus decision | $10.509 |
| Conditional 96 games against classical plus decision | $5.292 |
| **Maximum planned reservation** | **$20.675** |

Each job reserves its full deadline plus ten minutes for startup and deletion, includes active charges and disables automatic retries. Through verified deletion it charges measured job-to-cleanup time or the reservation when a creation time is unavailable. The durable cost checkpoints contain spend, active exposure, the next whole reservation, forecast total and remaining maximum. A warning identifies how many pending pairs fit if measured costs threaten the hard cap. The controller can admit single eight-pair workers if a group no longer fits. It stops before the next unaffordable worker, keeps completed reports and hands back the exact stage and family slots. The unused part of the $50 cap grants no new scope. One failed build or interrupted job must be reconciled before another attempt. The two scientific gates can stop the study before either screen.

Before approval, the smaller $3 offline-only alternative left strength unresolved. Another $3 over the original $12 estimate could have increased the classical screen to 48 families and narrowed its assumed half-width to 10–14 points. John retained the 24-family scope. Buying 10M new teacher-labeled rows would mix coverage, optimizer work and policy effects again. A future scaling proposal should hold updates fixed at each corpus size and compare added updates on the same data.

## Prelaunch rationale and reproduction

The archive can show teacher imitation and a playing improvement over the parent. Neither outcome establishes independent knowledge. A later bootstrap experiment can test deeper-search residuals or outcomes against a matched imitation arm, using fresh natural families, equal compute and equal-time matches. To test **independent** learning, MSH-135.9 first measures whether complete, informative returns can be produced and replayed from legal starts using a rules-only supplier. Use the costed 640-attempt feasibility block, paired continuations, a uniform action component, held natural families, and censoring by phase. Track search heuristics, initialization, sampling and label ancestry. The normal Chu search still uses classical material for move ordering and exchange estimates. A results-only fit to classical-played games inherits that policy. Retain the deferred status of larger training, tree-label and movement-transfer proposals until a suitable supplier and test are approved. [Corpus plan](../../../docs/m5/training-curriculum.md)

Worktree `/private/tmp/msh-135.12`, branch `codex/msh-135.12-chu-refit`. The client and shared launcher are unchanged. Reproduce the local check with the learning Python environment, from the branch root:

```sh
cargo build --offline --locked --release -j 2 -p mshogi-search -p mshogi-runner --features mshogi-search/search-study --example selfplay --example learned_speed --example chu_study --example chu_learned_match
python -m tools.learning.campaigns.msh13512_smoke runs/new-smoke target/release/examples
```

The archive fit, linear controls, factorial contrasts, family reservation, native clock runner, replay, scientific gates, immutable uploads, budget and verified cleanup use the shared sequence controller. A local-store simulation exercised all 288 slots, both scientific stops, budget exhaustion and recovery, individual-worker fallback, and refusal of missing or conflicting family records. An additional offline worker check used actual native binaries and the 16-game shard across all 18 fit code paths. The original paper's 400-game scratch inputs remain unavailable. Raw full-archive fits, actual cloud timing and formal qualification are separate from these local checks.

**Executed campaign command.** The archived full/development data manifests are pinned in `msh2923_fit.fold`. The historical finalist digest starts with 0f1000646d0f and the confirmation panel with 17ada9b23a45, both verified at preflight. The controller used the historical digest-pinned pilot image for its playing and supplier binaries and built the diagnostic executable at `59ce2f0`. The Mac cloud-tools environment provides Pub/Sub. The worker image provides PyTorch. The originating coordinator has acknowledged the completed callback.

```sh
~/.local/bin/codex-computation launch --id msh13512-archive-refit-v1 --thread 01a2c2d6-e3db-7823-b5b7-40bf5a53abac --checkpoint '/private/tmp/msh-135.12/backlog/docs/learning/doc-11 - Chu-refit-reproduction-and-playing-experiment.md' -- /Users/johnweathers/Development/mShogi/runs/.venv/bin/python -m tools.learning.campaigns.msh13512_campaign run --vm-hourly-usd 0.22 --outcome /private/tmp/msh-135.12/runs/MSH-135.12/outcome.json
```

The final decision and durable evidence locations are recorded above. The $50 approval is spent only on the completed scope.
