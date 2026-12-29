# Can an encoder apply rules in a game it has never seen?

**MSH-293.1 deferred pending MSH-135.12.** The [Chu training investigation](learned-evaluation.md)
comes first. Implementation and spending require a new decision. The proposal recommends
the middle design below, with a **US$20 hard cap** for one conditional
rules-only campaign. Keep [MSH-293](../../backlog/tasks/msh-293%20-%20Multi-Game-Pretraining.md)
open for value, specialization, cost per game and equal-time play.

An engine already computes exact effects. It can supply many cheap learning
targets and a decisive test of mistakes. A future student encountering an
unfamiliar historical variant might reuse the relationships between actions,
blockers, captures and rights. First test whether it applies them to new
contexts without target examples. High source accuracy demonstrates mechanics.
A gain on withheld effects tests transfer. Neither proves that the student
understands which consequences are desirable, predicts outcomes better or
plays more strongly.

## Three different tests

Use [the typed rule interface](cross-game-learning.md#shared-rules-interface-for-training)
outside search. The primary models learn from Chess and Standard Shogi only.
Keep all Chu labels, layouts and demonstrations out of fitting, representation
design choices after registration, threshold choice and early stopping.

| Test | Withhold and vary | What a success means |
|---|---|---|
| A. Familiar action, different environment | Move a Rook or Bishop on a 12×12 board after 8×8 and 9×9 training. Vary distance, each edge, blockers before and beyond the landing, owner, friendly screens and opposing captures. Report distances beyond source range separately. | Application to new geometry and occupancy. A familiar displacement alone may suffice at short range. |
| B. New combination | Reserve the Free King union of orthogonal and diagonal rays, Dragon King and Dragon Horse ray-plus-step unions, Phoenix and Kirin step-plus-jump unions, and a directional promotion transition such as Lance to White Horse. Test both movement and the available or required promotion choice where applicable. | Composition only if **every** required operation has source support. Report each combination separately, including components and capture semantics. |
| C. New capability | Test Lion second legs with an intermediate victim, two captures, departure and return, plus cases where protection or remaining royals change the consequence. Contrast one legal leg with the whole route and vary the first victim or a defender while holding the final site fixed. | Distinguish a new sequence of known operations from a new primitive. An unseen protection predicate with only an opaque ID is unidentifiable. Report that case separately. |

Enumerate rule signatures before selecting boards. Record atomic operations,
parameters observed, whole unions and promotion edges, including any target
conditions on capture, history and rights. For example, a jump over a blocker
with a new offset tests parameter extrapolation if jump is a generic operator.
If the vocabulary represents only knight leaps, count a new leap as C.
A new promotion trigger or capture restriction can put the complete event in
C even when its movement is B. Give separate component and joint results.
Never promote a missing primitive to B to fill a quota.

For C, supply ordered legs, local move and capture permissions per leg, return
permission, conditional predicates, protected status and remaining royal
identities as applicable. Supply the rule that determines protection and the
necessary prior rights, never the truth of the proposed capture or a computed
attack relation. For a known operation in a longer program, measure exact
intermediate effects as well as the final board. For a novel operator with a
definition in known primitives, test its expansion. An evaluation-only ablation
can hide that definition on the same probes. Give the resulting ambiguity and
the attainable coverage. If even the expansion needs unseen semantics, list
the missing semantics and withhold a learning verdict. The expanded design
tests whether separate practice on such primitives helps.

## Sampling and leakage checks

- Use the selected [Chess](../../crates/mshogi-core/src/chess/),
  [Shogi](../../crates/mshogi-core/src/shogi/) and [Chu](../m4/chu/profile.md)
  authorities. Check admission, complete actions, replay, reversal, owned
  victims, promotions, rights and terminal effects against conformance
  fixtures. Preserve provenance for playable histories and separately admitted
  constructed states. Label the latter as diagrams, with no claim of historical
  reachability. No self-play, search teacher, material, rankings or advice.
- Split connected families before proposing actions. Group ancestors, layout
  siblings, shared setup templates, translations, color swaps, genuine
  symmetries, transpositions and equivalent normalized inputs. Use independent
  source development families and sealed target panels. Audit exact keys and
  near-duplicate templates across splits. Report rejected families and yields.
  A thousand mutations of one diagram count as one family.
- Remove withheld combinations from **all** source training and development
  boards, hands, context pieces, candidate descriptors, reachable promotion
  metadata exposed to the network, successors and auxiliary answers. Exclude
  the Chess starting Queen and any visible promotion chain to Queen. Use
  independently admitted pawn-free, queen-free Chess diagrams if necessary.
  In Shogi exclude Dragons, Horses and any Rook or Bishop that exposes those
  promotion edges. Ordinary Chess sliders can supply those rays. Keep generic
  promotion examples from other faces. Restrict the source vocabulary to
  supported facts without changing actual legal outcomes. Exclude whole
  contaminated families, including synthetic variants. If no valid source
  remains for an atom, reclassify the test before training or stop.
- Use an unordered collection of owned pieces, current movement clauses,
  board dimensions and sites, raw and relative coordinates, reserve and
  promotion facts, relevant rights and a proposed action with ordered sites.
  Generate proposals from geometry before querying legality. Include plausible
  rejected routes, changed blockers, identical inventories with different
  alignments, and quiet as well as capture choices. Predict accept/reject and,
  on legal proposals, ordered captures and sites, placement or return, face,
  reserve, rights and royal/terminal changes. Score exact tuples. Report the
  legality confusion matrix and legal-only effects separately. Invalid actions
  cannot inflate the legal-only score. Mask lists, generator order, post-state,
  answer flags, derived edges and label-dependent padding. Randomize instance
  names and enumeration. Check invariance on repeated encodings.
- Use eight candidate queries per context. Cover both owners, corner, edge
  and interior origins, and occupancy below 25%, 25–50% and above 50%
  where admitted. In recommended, 120k Chu proposals give up to 15k
  contexts. Allocate 3,750 enriched contexts per test, targeting at least
  400 distinct families for each of the six B combinations and each
  supported critical category. Give each B combination 625 contexts.
  Use 400 independent base layouts per combination. Within each layout
  propose both clear and blocked paths where possible. Use up to 225
  additional contexts per combination for paired changes to occupancy,
  victims or royal counts. Keep both layouts in one family. Count overlapping
  categories separately without claiming more independent samples. Reserve one quarter of Chu queries
  for a separate, unaltered sample from eligible archived positions with the
  fixed proposal law. Split the rest equally across A, B and C by design.
  Retain every attempted query, including rejected proposals. On the enriched
  panels use prespecified strata and count shortfalls. Do not select by model
  score. Report conditional results and frequencies separately. Count every
  extra oracle call for eligibility checks or setup against the query budget,
  reducing usable slots if necessary. Keep target reads and source work separate.

## Models and matched comparisons

Use the same input facts, output heads, loss and batch order. Start with
64 channels, two nonlinear layers for a pooled factorized model (joint
piece, site and candidate features) and two sparse message-passing rounds
for a relational model (site, piece and proposed route nodes with geometric
offsets and leg order). Connect sites by geometry irrespective of occupancy.
Never supply a computed blocking, capture or legal edge. Match trainable
parameters within 10% by adjusting hidden projection widths before fitting.
Report actual counts, time, memory, prediction and query throughput, accuracy
per VM-hour and representation refresh cost. No native evaluator change.

For **each** architecture compare shared weights with two independent
source-specific copies and a shared model with shuffled descriptors.
The independent arm routes half the common exposure stream to each separate
copy, giving the same total examples and active parameters per example.
On Chu average the two predictive distributions with equal weights, decode
once, and charge both passes. Report double stored capacity. No target fitting
or selection of the better source. Use fixed seed-paired permutations of
complete movement descriptions across faces within source and complexity
strata. Preserve frequencies by balanced sampling where possible. Record
marginals, changed assignments and identical signatures. Pool sparse strata
before training if permutations are ineffective. Keep identities consistent
across a board. Evaluate with the same corruption protocol on target faces.
A separate pooled identity-only arm uses opaque local names and an unknown
token on Chu. A cheap majority baseline, count-matched contrasts and renamed
instances check shortcuts. Exact native replay is the oracle. Seen source
mechanics on unseen source families are the positive control. Use separate, fixed
source test layouts for this check. Reserve one quarter of the source
development query budget for disjoint test families. Only the other three
quarters inform duration. Once the endpoint is fixed, including when there is
no extension, score the reserved source test once before opening Chu.
This fits within the final pass allowance.
Budget any repeated encodings or ablations inside the designated passes.

## Alternatives and cost

Each option is a separate choice. Counts below are ceilings in thousands,
except seeds, hours and dollars. Training examples include repeated draws.
An independent pair counts as one condition with two disjoint parameter sets.
Use balanced source batches of 128 (short final batches allowed) and paired seeds. Include setup and source
sanity checks within the designated source budgets.

| | Minimal | Recommended | Expanded |
|---|---|---|---|
| Decision | Can the interface learn A and one B union? | Does sharing help A and several B unions across architectures? Which C effects remain accessible? | Does added primitive practice improve C? How stable are longer curves and rare effects? |
| Arms | Factorized shared, independent, shuffled, identity | Both architecture triples plus pooled identity | Recommended plus relational shared and shuffled with synthetic practice |
| Queries, train / source development / Chu | 192 / 8 / 40 = 240 | 832 / 8 / 120 = 960 | 1,664 / 16 / 240 = 1,920 |
| Contexts at eight proposals | 30 | 120 | 240 |
| Seeds × conditions | 1 × 4 | 4 × 7 | 6 × 9 |
| Exposures per condition and seed | 100 | 384, up to 512 | 640, up to 768 |
| Total training exposures at maximum | 400 | 14,336 | 41,472 |
| Development passes / final Chu passes per model | 2 / 1 | 5 / 1 | 6 / 1 |
| Predictions at maximum, including independent copies | 280 | 5,760 | 22,176 |
| Engineering, one developer | 1–3 weeks | 3–5 weeks | 5–8 weeks |
| Aggregate VM-hours | 0.98–5.84 | 8.12–66.16 | 21.27–181.67 |
| Elapsed compute incl. setup, excluding queue | 1–6 h on one VM | about 3–23 h on up to four | about 7–60 h on up to four |
| Cloud estimate / proposed hard ceiling | $0.96–1.99 / **$3** | $3.22–15.46 / **$20** | $6.99–40.84 / **$50** |
| Follow-up risk | High even after success. No seed replication or relational contrast. | Low for the initial mechanics decision if cells fill. Value still needs a new study. | Lower for primitive coverage. Synthetic-to-real mismatch and value remain open. |

Minimal splits enriched slots between A and the slider union, leaving C
descriptive only. Use two 50k checkpoints. Require source sanity and the
effect sizes below to propose replication. Stop for failed controls or
infeasible data. One seed cannot establish reproducibility. Recommended adds
three independent starts, both representation biases, multiple withheld
families of skills and a protected duration extension in the same build.
Its slow case costs about $13 more than minimal, small compared with rebuilding
the study after an ambiguous screen. Expanded adds two seeds, twice the
contexts and longer matched training. Allocate 416k of its training query
budget to synthetic layouts with independently specified primitive effects.
In the two extra arms replace a quarter of examples with those layouts. Use
the same 1,248k native pool in every expanded arm. Compare with native-only
at fixed exposures. Exercise ordered multi-leg removal and return separately
on invented 6×6 and 10×10 boards, with a checked finite transition enumerator.
Exclude full Lion programs and every withheld union. Tag these arms separately
from strict source-only transfer. This costs up to about $26 more than the
middle design, plus another oracle to validate. Defer it until C failures
identify the missing primitives.

### Feasibility and stopping

Use the [earlier sensitivity assumptions](cross-game-learning.md#planning-prices-in-us-dollars)
of 20–200 queries/s and 100–1,000 training examples/s per Iowa C3-4.
Assume 200–2,000 predictions/s including decoding. These rates are unmeasured.
In recommended the seven conditions include two independent pairs, so
budget nine evaluations per seed. Four seeds × nine × (five passes of 8k
plus 120k Chu proposals) gives a ceiling of 5.76M predictions.
For recommended, 960k/20 + 14.336M/100 + 5.76M/200 seconds gives 61.16
slow-case VM-hours. Add 2–5 VM-hours for startup, caching and analysis
(0.5–1 minimal, 4–9 expanded). Cost at $0.211/hour including disk plus
$1.50 shared ($0.75 minimal, $2.50 expanded) for build, operations, transfer
and first-month storage. Allow up to 20 GiB durable data in recommended
at about $0.40/month thereafter. Reprice actual sizes, retention and current
rates before launch. The former $0.95–1.90 estimate omitted explicit prediction
passes and offered little contingency at $2.

With approval, time a fixture subset within these counts, including the
slowest relational arm, rejected cases and native replay. Parallelize query
shards, fits and scoring. At the slow rates a recommended fit needs 1.43 h
and an expanded fit 2.14 h before evaluation. Partition longer work into
resumable stages within measured wall limits. Reforecast outstanding total
cost using conservative observed throughput and enforce the approved cap on
each transition under the [shared procedure](experiments.md#planning-and-supervision).
Stop before dispatch if even the common comparison cannot fit. Never drop
an expensive control to rescue a preferred result.

Use fixed short probes on source development at 64k, 128k, 256k and 384k
examples in recommended, and 128k through 640k every 128k in expanded.
If any main shared or independent arm improves macro exact accuracy by
at least one point on either of the last two intervals averaged over seeds,
extend **all** arms once by 128k when affordable. Otherwise stop at the common
endpoint. If still improving, mark convergence unresolved. A denied extension also leaves duration unresolved. Score the sealed
target once after fixing the endpoint. Stop on leakage, oracle disagreement
or failed scrambling. Require at least 90% balanced legality and 90% exact
legal effects on the reserved source test for the principal shared and
independent models. Failure leaves transfer unresolved.

### Decision rule

Register the relational comparison as primary and factorized as secondary
before fitting. Use the factorized comparison in minimal. Report both
architectures regardless of direction. Average exact legal-effect accuracy
within family, then equally across B combinations. Count a rejected legal
move as wrong. Report balanced legality and exactness separately by test,
geometry, occupancy, ray length, capture, blocker, promotion, compound leg,
royal consequence and rare decisive change. Include both outcomes of paired
one-fact interventions. Show the worst category and all denominators.

Aim for at least 400 independent families per B combination and per required
rare category in recommended, 800 expanded, 100 minimal. With paired SD 0.30,
400 families give an approximate 95% half-width of 2.94 percentage points
and about 80% power for a 4.2-point difference under a normal approximation.
Report measured precision. Bootstrap whole connected families jointly across
arms and seeds, keeping combinations fixed. Give each seed's result and range.
This measures uncertainty for the selected skills. More layouts do not create
more independent skills.

Advance to a **value proposal only** if B improves by at least five percentage
points against both independent and shuffled controls, the paired 95% lower
bounds exceed zero, and direction agrees in at least three of four seeds
(five of six expanded). Require at least 90% balanced legality and 85% exact
legal effects in A, B and each supported critical category including C, with
no drop exceeding five points against independent on any such category.
Report unspecified C rules outside this verdict and limit claims accordingly.
A critical failure replicated by the same seed majority stops that encoder.
Before fitting, lock the support audit and publish all exclusions. Keep
each ineligible B cell as a C diagnostic within its own allocation. Require
the slider union for minimal and at least three supported B combinations
including two different kinds of union for either larger study. Otherwise
stop as inconclusive. Compute the B mean over that locked set only and
limit any advance to the tested capabilities. If the upper confidence
bound excludes a five-point gain against either control, stop for insufficient
practical benefit. Separate ceiling effects when all models already succeed.
Treat underfilled required cells, seed conflict, inadequate precision and
unresolved training as inconclusive. Do not tune against the held panel.

## Decision on value learning

Defer the value extension. The encoder reads an action. A position evaluator
would need a rule for pooling proposals or compiling a static representation,
a cost and parity study and its own matched controls. The [archived outcome
bank](../../backlog/docs/learning/doc-9%20-%20Shogi-initialization-on-the-archived-Chu-fold.md)
has 32 previously exposed families. Another small fit on it could repeat the
same ambiguity. Even the older 12-fit schedule would add 25.17M examples.
At 100–1,000 examples/s that alone costs about 7–70 VM-hours ($1.48–14.76)
before adapting inputs or testing independent outcomes. This rate assumes
one encoded example per position. Enumerating actions could cost much more.

If the mechanics test succeeds, cost a separate comparison of independent,
shared, sequential and shuffled starts with matched Chu examples and a fresh
points head. Measure held family error, sample efficiency, unfamiliar effects
and actual inference cost. Require independent natural outcomes before a
strength proposal. Keep [independent labels](training-curriculum.md#first-chu-experiment-for-approval)
ahead of MSH-292.4 and defer MSH-135.10–11 until labels and natural gains warrant them.
