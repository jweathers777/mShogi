---
id: doc-8
title: Frozen Chess and Shogi features on archived Chu positions
type: other
created_date: '2026-12-20T22:42:00Z'
updated_date: '2026-12-21T13:14:00Z'
---
## Decision

**Subsequent result.** MSH-292.3 ran the recommended comparison. Both seeds reached the fixed development error at the same observed exposure as scratch and both correspondence controls. Stop the tested initialization. The proposal and evidence below record the decision after the frozen probe. [Twelve-fit result](doc-9%20-%20Shogi-initialization-on-the-archived-Chu-fold.md)

Test **Standard Shogi features with a fresh Chu head** first if John approves MSH-292.3. Shogi recognized movement on 1,227 of 3,068 judged legal moves, passed the target accumulator bound, and distinguished 98.9% of sibling pairs that changed its inputs. Its inherited scores were poorly calibrated and scarcely more accurate than scrambled mappings on the full decision panel. The hidden rows justify a controlled initialization experiment. The evidence gives no reason to put the Shogi readout in control of Chu play.

| Donor | A. Initialize a Chu fit | B. Select informative positions or alternatives | C. Guide exploration or a continuation |
|---|---|---|---|
| Standard Shogi 2M | **Promising.** Safe raw import, broadest rule coverage, responsive lanes in every density band. The potential saving in examples remains unmeasured. | **Inconclusive.** It could change the sampling distribution at all 32 tested roots. The proxy for finding informative alternatives yielded slightly less than uniform. Independent label value and eventual learning gain are unknown. | **Unfavorable for the inherited head.** Weak large-gap ordering, worse played-child outcome error than frozen Chu and a constant, substantial blindness to unfamiliar actions. No continuation under this policy was played. |
| Chess 64M | **Inconclusive after adjustment.** The raw import is unsafe. An unlabelled correction passed export checks and kept variation, but mapped pieces affected only 14.1% of legal moves and the corrected head did worse than both wrong maps on confirmation ordering. Defer this fit. | **Unfavorable for this projection.** It distinguished one of 29 natural forks and none of the balanced confirmation pairs. The selector fell back to uniform on 13 of 32 pools. | **Unfavorable for the inherited head.** Extreme confidence often had the wrong sign on ordinary played histories. Most legal alternatives were tied. |

Classical Chu remains the default. Historical classical judgments measure agreement with that engine. Recorded results measure points under the historical players and sampling filters. A match at equal time would measure playing strength. This probe spent no games or optimizer steps on those questions.

## Sources and populations

| Asset | Verified identity and origin |
|---|---|
| Chess | Qualified generation `5dce870fd4bc5e61c241d4e0006d2d87a12b3e158432b69477d4bf9434487731`, model `0b519af78e92491197dca8bbbafe3564620a4de2604e5421f25c9d2114cf2b49`, epoch 31. The 64M scratch fit learned on finite search scores from F1 and mover outcomes. Book-derived, human-prefix and seeded lines shaped exposure. F1 traces back to classical play and classical judgments. The qualified successor beat F1 and classical on separate confirmation banks. An unqualified 128M candidate does not displace it. The bundled F1 served only as a local fixture control. |
| Standard Shogi | Development candidate `1eb18d5caa3f9fca222b2bc832a67d74fa26ce5378ae278f544e8d5dbb69740f`, model `8eb6f181dda17fe61e9e7172cc9ef6287049c489e4d7372106a342746887cde7`, epoch 32. The 2M prefix used quiet board moves and drops with classical 5k-node scores and mover results from eight-ply starts. On 64 paired families it scored 49.22% against classical, compared with 32.03% for 1M. Both fit reports record outcome weight 0.25 and output scale 1. Their archived trainer digests resolve to the same fixed log-odds slope, 0.95 ln(10)/400. |
| Chu | Frozen screened model `0f1000646d0f68b97b644c5c6f9a8aa52441f222b2e0f00548e981cc1c4291e8`, width 1,024 at 15,625 updates on the 678,474-row, 2,711-family fold. The historical target mixed 75% transformed Chu classical score and 25% mover points, slope 0.0010905435065349223. It won one of 32 games against classical in its earlier screen. |

The archive split and exposure history were held fixed. Diagnostics used 4,096 evenly spaced positions from 64 training families, selected by the original seeded family order. For absolute measures all methods saw the same 7,809 validation positions from 32 families. Each played game supplies one outcome across its retained plies. Quiet moves outside immediate royal danger, finite scores and concluded games entered the source shards. These filters favor some phases and exclude unfinished trajectories.

The exposed confirmation bank has 16 families, two parents per family. Of 3,088 actual legal children, 3,068 had the required finite depth-three classical judgment. Twenty failed the depth or score condition, none were terminal or repeated an incumbent training input. There were 158,920 unordered eligible sibling pairs and 4,697 judge ties. Different sibling pairs frequently share a move. One additional bank had 29 held first forks of 2k/8k classical games with common-depth labels at 32k nodes. On each branch the recorded child's own trajectory supplied its outcome. Across the fork construction, 17 histories failed to finish, five had no distinct fork and 45 lacked a packed child. The retained forks concentrate at 86–92 pieces near the opening. The 479 training forks were excluded from the fork comparison. No result or score determined donor selection or a fit.

## What reached the hidden lanes

Movements came from Chu rules fixtures with step, jump and clear-ray directions, constrained by capture geometry, royal role and origin. Both perspectives use the Chu relative owner and 180° Gote orientation. Coordinates span the full source board, with forward distance increasing in Chess rank and decreasing in Shogi row. The main table uses bilinear interpolation and rounds half away from zero. Nearest-square and lateral reflection are separate sensitivity measurements. The zero contribution of every unmapped row is fixed for this probe.

Chess matches Chu Rook, Bishop and Free King, including their Gold, Leopard and Phoenix promoted origins. Its pawn capture rule precludes a Chu pawn match. Shogi matches Pawn, Lance, Silver, Gold, Rook, Bishop, Dragon Horse and Dragon King. It also matches the promoted Pawn, Gold, Leopard, Rook and Bishop by current movement and identifiable origin where needed. Neither projection includes royals, Lion routes, protected Lions, Horned Falcon or Soaring Eagle effects. Shogi hands stay empty. A captured Shogi piece can return through a drop. Chu removes it permanently. Chess shares removal but has fewer matching movements and a different promotion system. Source strength, corpus size and game similarity are confounded. These two source models cannot establish a causal ordering of games.

| Training diagnostic | Chess | Shogi |
|---|---:|---:|
| Mapped / original Chu identity codes | 6 / 41 | 13 / 41 |
| Maximum source active inputs, mapped initial Chu pieces out of 92 | 32, 10 | 40, 52 |
| Mapped pieces per position, minimum / median / maximum | 0 / 7 / 10 | 2 / 42 / 52 |
| Pre-clip 5th / 50th / 95th percentiles, integer units | −129 / 105 / 365 | −186 / 55 / 274 |
| At or below zero / at or above 127 | 24.8% / 43.5% | 33.8% / 28.7% |
| Variable lanes / lanes ever strictly interior | 64 / 64 | 64 / 64 |
| Covariance participation ratio, all positions | 4.31 | 5.55 |
| Participation ratio at ≤40 / 41–70 / >70 pieces | 2.57 / 2.86 / 4.33 | 2.27 / 3.54 / 9.71 |
| Worst permitted 92-row sum plus bias, limit 32,767 | 45,322 | 16,248 |
| Largest mapped weight / entries above the Chu trainer bound of 254 | 784 / 1,788 | 237 / 0 |

All 432 Chess-covered and 1,227 Shogi-covered legal moves changed at least one post-clip lane. Comparing children with the parent swaps mover and opponent slots. On these moves clipping reduced amplitude and independent dimensionality, but it never erased the entire response. Missing identities explain most ties. Chess has fewer active mapped pieces than its own source limit, yet large weights replicated on the target grid fail the loader's worst-case bound. Shogi can exceed 40 mapped contributions and remains within that bound. The measurements of raw Chess use wide sums and never load a rejected target model. Peak head bounds were 11.75M and 7.90M against the 32-bit limit.

The separately measured unlabelled adjustment used only the 4,096 training inputs. Per lane it matched the pre-clip mean and deviation of random target rows by scaling the copied rows and changing their bias. Raw Chess safety motivated the correction. Its worst sum fell to 8,881 and largest entry to 222. The low/high clip fractions became 51.0% / 0.01%. Effective rank was 4.30 overall and 2.60 / 2.79 / 4.72 across the same density bands. It distinguished 38,314 of 39,111 covered pairs. The mapping still leaves the same moves invisible. Raw Shogi passed safety and changed lanes on every covered move, so it needed no correction.

Same-map integer widening from 64 to 1,024 passed on all eight native Chess fixture inputs for both bundled exports and four native Shogi fixture inputs, including hands. Replicating each lane 16 times split both outgoing coefficients using integer quotients and remainders. Rotated owner-swapped Chu boards gave equal projected scores, and asymmetric corners verified the coordinate transform. An independent native Chu conformance run checked both rotations and the source-derived movement fixtures. The analysis test checks the vectorized readout against the integer reference, including a promoted-origin alias. The loader and game/profile checks stayed intact.

## Absolute guidance

The table gives row-weighted Brier loss against actual validation mover points, absolute error in points, and absolute classical-score error after converting the source logit to the Chu slope. Lower is better. The source and target scores use different units. Unconverted cp errors were 1,470 Chess, 1,289 Shogi, 372 Chu and 1,363 constant. The last column uses actual results of the 58 played children on both branches of the 29 held forks.

| Method | Validation Brier | Points MAE | Aligned cp MAE | Played fork Brier |
|---|---:|---:|---:|---:|
| Chess | 0.3845 | 0.530 | 2,505 | 0.2479 |
| Chess piece | 0.3580 | 0.488 | 2,687 | 0.2597 |
| Chess spatial | 0.3815 | 0.526 | 2,533 | 0.2659 |
| Chess random | 0.2770 | 0.505 | 1,567 | 0.2951 |
| Chess adjusted mapped | 0.3284 | 0.534 | 1,682 | 0.2429 |
| Chess adjusted piece | 0.2813 | 0.484 | 1,603 | 0.2480 |
| Chess adjusted spatial | 0.3193 | 0.529 | 1,641 | 0.2464 |
| Chess adjusted random | 0.2476 | 0.496 | 1,376 | 0.2555 |
| Shogi | 0.2873 | 0.423 | 1,585 | 0.2647 |
| Shogi piece | 0.2830 | 0.423 | 1,472 | 0.2489 |
| Shogi spatial | 0.2498 | 0.411 | 1,325 | 0.2411 |
| Shogi random | 0.2732 | 0.515 | 1,486 | 0.2599 |
| Frozen Chu | 0.1738 | 0.352 | 372 | 0.2249 |
| Constant ½ | 0.2500 | 0.500 | 1,363 | 0.2500 |

The validation mover averaged 0.483 points. For Chess the lowest/highest forecast bins predicted 0.027/0.973 but observed 0.580/0.388 points, from 1,411/1,494 rows. The model assigned eventual winners a lower mean forecast than losers, 0.483 versus 0.542. Shogi separated winners from losers in that descriptive sense, 0.594 versus 0.438, but its extreme bins predicted 0.038/0.958 for observed 0.252/0.657, from 1,428/1,610 rows. Frozen Chu's extreme bins predicted 0.045/0.955 for 0.014/0.989. Shogi's Brier by increasing density was 0.244, 0.265 and 0.326 compared with Chess at 0.361, 0.425 and 0.370. On 2,328 balanced validation rows (|classical cp| ≤200), Shogi Brier was 0.357, Chess 0.286, frozen Chu 0.264 and constant 0.250. The archived results contain all occupied reliability bins and the complete density split. No calibration curve was fitted.

## Siblings and decision coverage

The numerical gate required a distinct integer preference on at least 25% of covered sibling pairs. A covered pair changes the donor's mapped row multiset. The Chess and Shogi main maps passed at 38,746/39,111 (99.1%) and 95,247/96,332 (98.9%). Across all 158,920 pairs, those same numerators represent 24.4% and 59.9%. Against the unrounded interpolated readout, rounding introduced 365/1,085 mapped-pair ties and 156/318 sign reversals. The archived result lists both actual and nominal mapped multisets. In both held banks, piece or spatial scrambling produced no splits or mergers of the nominal pair classification on the observed inputs. The controls changed 1,728/1,692 Chess target rows and 3,744/3,666 Shogi target rows, respectively. A shared role-preserving permutation operates on both views. The spatial control shuffles coordinates without changing which pieces contribute. Random readouts draw independent coefficients matched to each inherited head's per-view mean and spread.

Higher ordering agreement is better. A predictor tie earns half credit after excluding classical ties. The first two accuracy columns pool all eligible pairs and then restrict to pairs on which that predictor expressed a preference. Top-choice loss averages each parent's best classical score minus the classical score of its chosen child, averaging across ties. The last column includes the 27 non-tied classical forks.

| Method | All ordering | Distinguished only | Sole top choice / 32 | Top-choice loss, cp | Fork ordering |
|---|---:|---:|---:|---:|---:|
| Chess | 50.22% | 50.88% | 24 | 835 | 48.15% |
| Chess piece | 50.01% | 50.06% | 26 | 899 | 48.15% |
| Chess spatial | 49.79% | 49.17% | 24 | 721 | 48.15% |
| Chess random | 50.48% | 51.95% | 26 | 997 | 48.15% |
| Chess adjusted mapped | 49.78% | 49.08% | 24 | 863 | 51.85% |
| Chess adjusted piece | 50.34% | 51.45% | 24 | 866 | 51.85% |
| Chess adjusted spatial | 50.60% | 52.44% | 22 | 595 | 48.15% |
| Chess adjusted random | 50.78% | 53.26% | 27 | 904 | 51.85% |
| Shogi | 50.35% | 50.58% | 27 | 713 | 57.41% |
| Shogi piece | 50.14% | 50.24% | 25 | 953 | 55.56% |
| Shogi spatial | 49.90% | 49.83% | 27 | 552 | 51.85% |
| Shogi random | 47.66% | 46.05% | 28 | 805 | 46.30% |
| Frozen Chu | 51.29% | 51.29% | 28 | 851 | 68.52% |
| Constant ½ | 50.00% | — | 0 | 788 | 50.00% |

The main Chess map tied 116,144 of 154,223 non-tied classical comparisons. Shogi tied 61,005. Their median counts of distinct integer scores per parent were 11.5 and 29. Chess scored 0/1 on its distinguishable held fork, Shogi 10/16, frozen Chu 18/26. The 29 forks contained two classical ties and no common-depth gap of 100 cp. On the full confirmation bank with a gap of at least 100 cp (95,424 pairs), Chess and Shogi achieved 49.2% and 49.3%. Among 792 balanced, judge-distinct pairs Chess tied all 792. Shogi was correct on 363, wrong on 268 and tied on 161. These balanced comparisons came from only three families. On the common rook/bishop mask the donors distinguished 19,998 and 20,230 pairs, with overall agreement 50.1% and 49.5%. The coverage advantage of Shogi depends on the additional pieces it can represent.

Of 67,263 non-tied pairs involving a compound move or promotion, Chess tied 56,378 and Shogi 34,396. Where alternatives differed in the presence of a double-capture reply or immediate royal threat, they tied 7,941 and 4,447 of 9,975. Neither table explicitly represents the danger. For example, promoting into an unmapped face can look like disappearance. An unmapped mover can still remove a mapped victim. The archive reports these categories, unfamiliar movers and different reply mobility separately. Opening/middle integer preference rates were 22.6%/25.6% for Chess and 60.3%/59.7% for Shogi. Changing file reflection raised Shogi's overall ordering to 52.1%, but did not make its validation Brier better than a constant. Choosing this reflection on the exposed panel would use its judgments twice.

For the comparison below each parent contributes one accuracy, then each family one mean. The paired differences are percentage points with descriptive 95% intervals from 10,000 resamples of the 16 families. There is one deterministic random control per type. Neither 154,223 comparisons nor repeated plies from a game supply that many independent observations.

| Main map minus control | Piece scramble | Spatial scramble | Random head |
|---|---:|---:|---:|
| Chess | +0.38 (-0.57, +1.37) | +0.35 (-0.99, +1.67) | -0.31 (-1.42, +0.84) |
| Chess adjusted | -0.05 (-1.29, +1.44) | -0.38 (-2.06, +1.20) | -0.94 (-2.68, +0.70) |
| Shogi | +0.15 (-1.59, +1.86) | +0.48 (-1.13, +2.19) | +3.40 (+1.28, +5.86) |

Shogi achieved the specified *direction* versus both scrambles on confirmation and held forks, but the differences on confirmation were small and their intervals crossed zero. Only comparison to the random readout gave a resolved confirmation advantage. The inherited head gave worse played-fork Brier than the constant. Chess showed no repeatable advantage across families, balanced choices and raw or adjusted controls. Readout failure leaves open what a new target head could learn from its hidden features.

As a secondary selection diagnostic, each confirmation parent supplied the played child plus eight fixed, uniformly sampled eligible alternatives. The selector weighted an alternative by the disagreement in the donor's and frozen Chu's within-pool midranks, mixed equally with uniform sampling. An all-tied donor gave uniform sampling. The expected share of alternatives ≥100 classical cp from the played child was 69.14% with uniform sampling, 68.58% with Chess and 68.37% with Shogi. Shogi piece/spatial controls gave 69.15%/69.41%. The frequency of large classical gaps is a proxy. Their information value for an independent student, the value of unfamiliar positions, outcomes on unplayed alternatives, changed exploration, and equal-time strength were unmeasured. Selection on disagreement can simply rediscover shared classical preferences or invisible effects.

## Next approval decision

1. **MSH-292.3 first.** Propose only the Shogi bilinear block for a historical initialization test. Six starts per paired seed cover plain scratch, Shogi rows, role scramble, space scramble, matched random rows on the Shogi mask, and continued frozen Chu with reset Adam. Score the unchanged incumbent. Use a fresh full Chu head and the same 960 random lanes, minibatches and family order for the first five starts. Measure 0/128/512/2,048 updates, 1,024 rows per batch and both seeds. The 12 fits use 25.17M exposures, about 0.74 VM-hours of fitting at the previous measured rate. Allow 1.25–2.5 VM-hours with I/O and checks, 0.5–1.5 hours elapsed on up to four C3-4s, and 1–3 developer days. At the design allowance of $0.211/hour plus $0.75 shared, plan **$1.02–1.28, proposed cap $1.50**, subject to repricing before approval. Require both seeds to beat scratch and correspondence controls, with ≥10% lower integrated held outcome loss or ≥25% fewer exposures to a common error fixed from scratch. Stop for a mask-only gain, regression on unfamiliar effects, failed quantization or an unresolved historical advantage. A positive result would justify asking for fresh validation.
2. **MSH-293.1 is an independent proposal.** Consider it ahead of MSH-292.4. Use held movement combinations and whole held contexts with no leakage of legal effects, source-only versus independent and scrambled controls. The design estimates 1–3 developer weeks, 0.95–1.90 dollars, and roughly 1–6 elapsed VM hours including I/O on one VM. Stop if exact consequences fail to generalize reproducibly. A pass would justify a separately costed value study. These static piece-row projections do not test joint rule representations.
3. **Keep MSH-292.4 and MSH-135.9–11 deferred.** The inherited heads give insufficient guidance for buying or steering trajectories. If John prioritizes guidance later, MSH-135.9 must first establish affordable independent labels and expose missingness on ordinary families. The existing feasibility-only block estimates $0.85–1.35 and 0.5–2 hours plus engineering. Compare a future selector against uniform, rules coverage and a scrambled selector on common pools. Keep policies for exploration and return measurement separate. Reconsider MSH-135.10's mixture only if independent labels pass. MSH-135.11 remains conditional on a natural holdout gain. Parents MSH-292 and MSH-293 remain open.

## Reproduction and spend

Run `python -m tools.learning.campaigns.msh2922 MIRROR analysis.json.gz` in the repository learning environment at commit `5e3638a`. Use a mirror of the named GCS object paths beneath the learning bucket root. The read-only fold builder checks each shard digest from the existing manifests. Source manifests for full/validation have digests `22e86f326191ecfd73d9d578a851c556392e3717e5b687c358f2ff4f41efdc44` and `6aa938dcc9247890d1e6285eca190de129e3af248bc9721ee7684d5acc314524`. The confirmation panel and matched fork digests are `17ada9b23a45b1dcc0c8e32f41e914f2b630a961ba546d25c3d4393809d0b1dd` and `139945cf6c445e08aa960bb82bf68c70dee206f942256a37c568caf0cac8ef25`. The complete source identities remain in durable learning storage.

The single-thread local run took 64.2 seconds including archive retrieval. A repeat from the checked mirror reproduced all original absolute and ordering measurements. The evidence upload and readback verified all four files, 260,484 bytes in total, under `gs://mshogi-experiments-216675633801/runs/MSH-292.2/probe-v1/`. The report digest is `74a8afb1b2b1c0cebdcb484b2fb7ee184d654522028e8589f259ea2e3472f4e2`. The 60-day lifecycle applies to these per-family results, download inventory and retrieval scripts. The source, durable input references and this summary permit reproduction after expiry.

**Incremental cloud spend, conservatively estimated, under $0.02 of $2.00.** The controller counted 142,285,413 attempted download bytes including verification and 114 read, metadata, list and write requests. All 52 archived source objects used Standard storage. US-to-France egress at $0.12/GiB accounts for about $0.0159. Standard retrieval is free. Operations and retention of 0.25 MiB through lifecycle deletion fit in the rounded estimate, which assumes no free egress. The task created no VMs, disks, Batch jobs or build images. Public standard CI runners were free. No paid job failed. Both applicable workflows passed, including the learning tests on Linux, macOS and Windows. [Cloud Storage prices](https://cloud.google.com/storage/pricing) · [GitHub Actions pricing](https://docs.github.com/en/billing/concepts/product-billing/github-actions) · [Learning CI](https://github.com/jweathers777/mShogi/actions/runs/50689254551) · [Routine CI](https://github.com/jweathers777/mShogi/actions/runs/50689254472)
