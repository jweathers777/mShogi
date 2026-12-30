# Learned-evaluation program

John set this direction on 2026-11-29. It follows the per-game classical
[strength program](strength-roadmap.md). Task results are in Backlog; this
page holds the durable rules of the program.

## Goal

The research goal is a repeatable method for mShogi to acquire strategic
knowledge from its own engines. The long-term goal is to develop engines that
can exceed documented human strategic expertise in comparatively unexplored
games. Training uses mShogi search and rules-adjudicated game outcomes.

- **Bootstrap.** The accepted classical engine supplied the first training
  knowledge in Chess, Standard Shogi and Chu. Track that ancestry through
  later outcomes, search, sampling and transferred parameters. A separate
  independent study must use rules and independently learned experience
  throughout its source and target lineages.
- **Better knowledge.** Deeper mShogi search, actual game outcomes and
  iterative self-play are the candidate sources of progressively better
  training knowledge. The program measures which sources help.
- **Iteration.** A learned engine generates the knowledge for the next
  generation. A first learned evaluator that beats the classical engine does
  not complete the program; at least one further qualified generation must
  improve on it.
- **External engines** can measure or diagnose. No training step may need an
  external engine as a teacher.

For corpus research, the sampler may choose configurations and legal alternatives
that a competent player rarely visits. Train absolute values from computed
evidence. Human material values, promotion preferences and exchange rules cannot
supply the answers. Compare inherited classical knowledge with a rules-only
research path on new natural opening families. [Corpus and curriculum design](training-curriculum.md)

## Research order

1. **Chess.** The 64M evaluator passed classical regression and formally qualified
   against F1. It is the product default. The current campaign is closed.
   Further Chess self-play, training, generation experiments and scaling are
   deferred. Preserve the data, checkpoints, exports, lineage and tooling.
   Use Chess for a specific methods question when its cost or experimental
   controls give it a clear advantage over a larger variant.
2. **Chu Shogi.** Keep classical as the default. MSH-135.5 closed the
   preliminary screen. At equal training work, a width-1,024 model improved
   held-family move choices in two seeds. At 60+0.6 it won one game and
   lost 31 against classical. Width 64 also recovered much of its score
   range when the head learned faster. MSH-135.6 found a repeatable disagreement
   with classical about which move to play. MSH-135.7 trained on 479
   early-opening move pairs. Adding pairwise ranking left confirmation
   ordering accuracy within half a percentage point of the matched control
   in both seeds and reduced accuracy on withheld opening forks. Stop this
   repair. A new Chu experiment requires a separate decision. Qualify the
   first learned supplier before it produces another generation.
   [Study measurements](../../backlog/docs/learning/doc-7%20-%20Chu-learned-evaluation-study-results.md)
   Measure each candidate against its predecessor at equal time and against
   frozen classical for regression. Use fresh opening families for each
   qualification. Record learned strategic patterns and reproducible
   positions for later assessment alongside playing strength.

   MSH-135.12 refitted the archived data with a corrected output rate,
   shared piece weights and a robust loss on the shallow teacher score.
   Correcting the rate reduced broad error but worsened balanced error with
   the historical outcome blend. Removing the blend improved both measures
   of teacher agreement. Sharing had a smaller effect that depended on the
   rate and target. Two compact native models scored 84/96 and 89/96 against
   the old finalist on 48 fresh color-paired families. Against classical
   they scored 21/48 and 24/48 on another 24 families. The 95% family
   intervals were 31–56% and 38–60%. Classical remains the default.
   [Review](../../backlog/docs/learning/doc-10%20-%20Independent-review-of-the-mShogi-learning-research.md) · [Refit and game results](../../backlog/docs/learning/doc-11%20-%20Chu-refit-reproduction-and-playing-experiment.md)

   **Next decision.** The proposed confirmation freezes the first-listed
   seed and tests it against classical on 192 new paired families at 60+0.6.
   John must approve scope and cost. A favorable development result can
   justify a formal superiority test or a matched test of deeper-search or
   outcome targets. The current students and source games inherit classical
   knowledge. Independent learning requires a rules-only source and policy.
   [MSH-293.1](rule-generalization.md) remains deferred.

   MSH-292.3 stopped the Standard Shogi initialization after twelve historical fits. Integrated outcome loss moved by less than 0.2% against scratch in either direction. All five fresh-head conditions reached the common development error at the same measured step in both seeds. The previously trained Chu reference met it before adaptation. Both parent research questions remain open.
   [Initialization results](../../backlog/docs/learning/doc-9%20-%20Shogi-initialization-on-the-archived-Chu-fold.md) · [Experimental design](cross-game-learning.md#order-for-a-decision)

   MSH-135.9 through MSH-135.11 stay deferred. If released, validate
   independent returns before buying the [two-arm corpus comparison](training-curriculum.md#first-chu-experiment-for-approval).
   Test source-guided proposals separately from the policy that supplies
   outcomes. Consider the [shared rules representation](cross-game-learning.md#c-learn-a-representation-of-actions-and-their-effects)
   on withheld abilities before any joint value training. Keep a separate
   native evaluator per game. Each implementation and experiment requires
   further approval.
3. **Tenjiku Shogi.** Use the Chu measurements to scope a separately approved
   pilot for a named Tenjiku profile. Measure how fire effects and multiple
   captures change the active features, update cost and training coverage.
   Select Tenjiku's architecture and training schedule from its own evidence.
4. **Dai, Dai Dai, Maka Dai Dai, Tai and Taikyoku Shogi.** Treat these as
   long-term research targets, with Taikyoku conditional. The selected rules profile, playable baseline and product scope
   require separate decisions. See [the larger-variant roadmap](../design.md#6-future-direction-larger-historical-shogi-variants).

Standard Shogi S2, Tori and Xiangqi learned research remain lower priority.
The transfer design uses the existing Chess and Standard Shogi assets.
It does not reopen either training campaign.
Obtain [owner approval](../../AGENTS.md#research-budgeting) for each paid experiment, substantial campaign and formal test.

## Architecture direction

- NNUE-style, efficiently updated evaluation is investigated first. No network
  architecture is mandatory.
- Training is reproducible in Python/PyTorch. The product uses native Rust
  inference and does not ship Python (design A-08).
- The learning process is shared across games. Feature representations,
  network architectures, training objectives and native inference can be
  game-specific where justified.
- Compare width alone at matched optimizer work, then measure each feasible
  width after adequate training. Test bypass, activation and phase heads
  separately. Across games, record input identities, active and changed
  features, examples per rare feature, optimizer work to convergence, native
  search cost and equal-time strength against the game's classical baseline.
  Use these measurements to test scaling hypotheses for Dai Dai and larger
  variants once their rules and playable baselines are established.
- Shared infrastructure stays simple. Its abstractions come from actual
  requirements of Chess and then of the other games, not from prediction.
- The [generic learned-evaluation stack](learned-stack.md) holds the shared
  network, self-play generator and trainer.

### Transfer to larger boards

The measurements below use each game's own feature map and classical engine.
The Chess entry is a qualified generation. The Shogi and Chu scores come
from development screens on independent opening families.

| Game | Board, rows per perspective, maximum active | Measured training and search result |
|---|---|---|
| Chess | 64 squares, 768 piece-square rows, 32 active | Width 64 on the 64M corpus reached 76.63% against classical across 384 color pairs. Its selected checkpoint had 1,908,701 updates. |
| Standard Shogi | 81 squares, 2,344 board and hand rows, 40 active | Width 64 on the 1M and 2M prefixes scored 32.03% and 49.22% on 64 common families. The supplier covered 33,024 families. A0 and classical searched about 963k and 954k nodes/s in the C3 speed panel. |
| Chu | 144 squares, 11,808 origin and rights rows, 92 active | Widths 64–1,024 on 2,885 shallow families. At 15,625 updates the first activation component accounted for 96.8% of variance at 64 and 15.6% at 1,024. Of the 11,808 rows, 3,748 had no exposure in the training fold. The width-1,024 finalist won 1/32 games on 16 fresh families. |
| Tenjiku | 256 squares | Measure identities, rights, active rows and changed rows per action under the chosen Adams or Muller profile. Stratify Fire Demon burns, multi-captures and promotions. Compare refresh and make/eval/undo at equal clock before selecting width. |
| Dai Dai and larger | Dai Dai has 289 squares | Select rules and validate a playable classical baseline first. Map the actual identities and effects before estimating coverage, memory or training cost. |

Chu's wider dense tables increased opening refresh cost from 1.90 to
10.17 microseconds between widths 64 and 1,024. Static accuracy also varied
by occupancy. In Tenjiku, measure exposure per row and phase, changed rows
per action, lane covariance, teacher disagreement and held-family moves
against optimizer work and search depth. Compare shared movement or
factorized square features to an unfactored control if rare identities or
cache cost limits that profile. Use each game's own equal-time match to
judge strength. [Chess results](../../backlog/tasks/msh-55.6%20-%20Iterative-Self-Improvement.md)
· [Standard Shogi results](../../backlog/tasks/msh-135.1%20-%20Standard-Shogi-Learned-Evaluation-Pilot.md)
· [Chu results](../../backlog/docs/learning/doc-7%20-%20Chu-learned-evaluation-study-results.md)

## First Chess evaluator

The reference design is a sparse, two-perspective network. It estimates the
side-to-move score in centipawns inside the existing alpha-beta search. The
classical engine supplies the first games and labels. Its 49,345 parameters
give the infrastructure and inference work a concrete test case. Choose the
architecture and scale of the first strength campaign from the evidence.
The reference configuration has the same standing as other plausible choices.

### Why this design

- A move changes a few piece-square inputs. A network can add and subtract
  the corresponding weight rows, then evaluate a small output layer. The
  Stockfish authors describe both this approach and king-conditioned HalfKP.
  A 768-input first layer keeps weights active across many examples and its
  inputs also change locally on king moves. This suits a first corpus and
  scalar Rust inference. HalfKP buys more explicit king-piece interactions
  at greater memory and data cost. [Stockfish NNUE architecture and quantization](https://official-stockfish.github.io/docs/nnue-pytorch-wiki/docs/nnue.html)
- A deeper search score gives a target for each sampled position. The
  finished game gives a second, noisier observation of eventual performance.
  Train on a blend and keep both original labels so later generations can
  test their contributions. The Stockfish trainer implements this type of
  blend. All mShogi labels come from mShogi search and rules.
  [Stockfish training loss](https://github.com/official-stockfish/nnue-pytorch/blob/master/model/nnue.py)
- Silver and colleagues used self-play by the strongest accepted player to
  generate the next training data, then tested the candidate against that
  player. Use that iteration with our alpha-beta player. Reverse colors for
  each opening and use the project's paired sequential test to promote the
  candidate. [Silver et al., *Mastering the game of Go without human knowledge*](https://discovery.ucl.ac.uk/id/eprint/10045895/1/agz_unformatted_nature.pdf) and [Fishtest paired-game statistics](https://official-stockfish.github.io/docs/fishtest-wiki/Fishtest-Mathematics.html)

### Data and targets

The [strength harness](strength-harness.md#self-play-tuning-and-deeper-judging)
can produce seeded legal openings, run both engines, replay reports and split
samples by opening family. Its Chess Texel export retains quiet boards and
the White game result. It excludes any board with a legal capture, promotion
or specialized ending. The shared [Texel fitter](../../crates/mshogi-search/src/texel.rs)
fits integer classical weights. The richer [experiment projection](experiments.md#evidence-data-and-bounds)
already binds a move to its full pre-move record, search observation and final
result, when available. It can supply checked examples for the learning path.

The training-only PyO3 module exposes batch generation and encoding. Rust
admits and replays the game, searches through the existing Chess adapter,
and returns mover-first sparse indices and typed labels. The piece-square
index function in `mshogi-search` is shared with native evaluation work.
See [training datasets](training-data.md) for generation, reservations,
fixture retrieval and the trainer interface. See [model training and
export](model-training.md) for checkpoints, the wire format and Batch workers.
The engine loads verified integer Chess models and maintains both perspective sums through make and unmake. The [Batch configuration](../../tools/experiments/gcp.py)
supports CPU C3 instances and digest-pinned images.

For the bootstrap, play from seeded legal training openings. Take one
pre-move position from each two-ply interval with a seeded choice of offset.
Keep positions with more than five pieces where the mover is outside check
and the played move is a quiet board move. Rerun a higher-budget classical
search on the **same root and history** before the move. Keep its finite
centipawn score from the last completed iteration and the outcome of the
replayed, concluded game. Count skipped positions, mate scores, missing
scores and unfinished games separately. An interrupted iteration cannot
supply its partial score. Record the limits, achieved depth and nodes for
both searches. Use one fixed-work thread per game with a reproducible engine
state policy.

For a White win, draw and loss, set the White result to 1, 0.5 and 0.
For Black to move, use one minus that result. Let `p(c) = 1/(1+10^(-0.95*c/400))`
for a side-to-move score `c` in centipawns. This starts with the Chess Texel
scale used in MSH-168. Minimize mean squared error between `p(network_cp)`
and `0.75*p(search_cp) + 0.25*result_to_move`. Select the checkpoint by
validation loss. Read the held-out loss after selecting it. These choices
are starting values for Chess.

Store the full game root and continuation once per game with the selected
ply indices so the teacher can search with known history again. Use gzipped
UTF-8 JSON Lines shards and a JSON manifest for the first dataset. Each
sample identifies its game, ply, side to move, teacher score and outcome.
Keep these original labels and source IDs independent of network weights. Reserve qualification openings before generating training
data. Exclude their opening families and matching reserved root inputs from
the learning splits. Keep each opening family, including descendants and
both colors, in one split. Extend the existing 80/10/10 family split to
remove duplicate inputs across partitions using the actual ordered feature
vectors (sorted active indices within each perspective). This catches positions that differ only in fields the model
omits. Preserve these partitions when combining generations.

### Features, arithmetic and search

- Each perspective sees 768 binary inputs. Number squares from a1 = 0 to
  h8 = 63 by rank, then file within the rank. Reverse ranks for Black
  (`square XOR 56`). Use pawn, knight, bishop, rook, queen and king numbered
  0 through 5. The index is `(6*enemy + kind)*64 + relative_square`, with
  `enemy` 0 for an own piece and 1 for an opponent. Include both kings.
  Castling rights, en passant and history still enter rules and search.
  The network derives its features from pieces and turn only.
- Each perspective uses the same 768 × 64 weights and 64 biases. Sum the
  active rows and bias, then clip each lane to [0,1] in the float reference.
  Concatenate the mover's 64 lanes followed by the other 64. One linear
  128-to-1 head produces centipawns. There are 49,345 parameters.
- Train in PyTorch. Export the first-layer weights and biases as signed
  16-bit integers scaled by 127. The initial reference used 32-bit sums.
  [Format 2](learned-stack.md#network) uses checked 16-bit accumulators.
  Clip lanes to [0,127]
  only at readout. Export head weights in signed 16 bits at 64 units per
  centipawn and its bias in signed 32 bits at 8,128 units per centipawn.
  Add the bias and integer dot product in 64 bits, divide by 8,128 and
  round to nearest, with ties away from zero. Use the same rounding on
  export. Constrain trainable weights to their representable ranges and
  reject out-of-range or nonfinite exports. Bound static output to ±20,000
  centipawns, safely within the search mate band. The weight and bias
  payload occupies 98,692 bytes. Test the exported integer PyTorch
  reference against Rust exactly, including rounding ties and clipping.
- Start each root with two full sums. The Chess position's `put` and
  `remove` operations give the changed squares for moves, undo and rollback
  of illegal moves. Update both sums for these changes. Castling moves the
  rook too, en passant removes a pawn off the destination, and promotion
  changes the moving piece's kind. A null move swaps the readout order.
  Compare full sums and scores after each move and undo, including these
  cases and root reconstruction. Measure the incremental path on the
  normal search benchmark.
- `ChessEngine` selects the evaluator when it builds `ChessPosition` from
  the rules game. Dispatch the static score at `SearchPosition::evaluate`.
  Use the classical evaluator for positions with five or fewer pieces so
  its specialized endings, including the KPK bitbase, remain available.
  Root outcomes, claims, repetition and mate distances stay with their
  present owners. Reset model-dependent search state, including the
  transposition table, on a model change. [Chess position](../../crates/mshogi-search/src/chess_bitboard/mod.rs) and [Chess engine](../../crates/mshogi-search/src/chess_engine.rs)
- Ship a qualified model as a bundled resource file. The loader checks a
  versioned little-endian header with profile, feature encoding, dimensions,
  scales and exact payload length, plus the expected SHA-256 of the entire
  file from its manifest. Store first-layer rows in feature-index order,
  then bias lanes, mover-first head weights and head bias. Fail model
  selection explicitly on mismatch.
  Pass the selected identity through UCI, console, desktop and experiment
  configuration and results. The classical mode remains selectable. Small
  synthetic weights exercise the loader and arithmetic before qualification.

## Tasks

| Task | Content | Depends on |
| --- | --- | --- |
| MSH-55 | Iterative Learned Evaluation (parent; Chess) | Classical baselines, MSH-55.7 |
| MSH-55.1 | Learning Architecture: technique survey, selected design, first compute proposal | Classical baselines |
| MSH-55.2 | Training Data Infrastructure | MSH-55.1 |
| MSH-55.3 | Training and Model Lifecycle | MSH-55.2 |
| MSH-55.4 | Chess Neural Evaluation: Rust inference, engine and product integration | MSH-55.3 |
| MSH-55.5 | Classical Bootstrapping: first qualified generation | MSH-55.3, MSH-55.4 |
| MSH-55.6 | Iterative Self-Improvement: 64M Chess qualification, promotion and campaign closeout | MSH-305, MSH-306 |
| MSH-55.7 | Learning Infrastructure Qualification: independent review | MSH-55.6 |
| MSH-135 | Six-Game Learned Evaluation: Chu first, then Tenjiku in the current research program | MSH-306 |
| MSH-135.2 | Chu Shogi Learned-Evaluation Pilot | MSH-52, MSH-306 |
| MSH-135.5 | Chu Shogi Learned Evaluation Diagnosis and Architecture Study | MSH-135.2 |
| MSH-135.6 | Diagnose saved Chu move disagreements | MSH-135.5 |
| MSH-135.7 | Test pairwise move ranking for Chu Shogi | MSH-135.6 |
| MSH-135.12 | [Reproduce Chu learned evaluation and isolate training failures](../../backlog/tasks/msh-135.12%20-%20Reproduce-Chu-learned-evaluation-and-isolate-training-failures.md), archived refit and equal-time screens | MSH-135.7 |
| MSH-135.8 | [Design informative Chu and larger-variant training corpora and curricula](training-curriculum.md) | MSH-135.7 |
| MSH-135.9 | Build Chu position samplers and independent outcome labeling, deferred | MSH-135.8 |
| MSH-135.10 | Test label feasibility and compare two Chu corpora on fresh natural families, deferred | MSH-135.9 |
| MSH-135.11 | Attribute a gain and test presentation order, deferred and conditional on natural transfer | MSH-135.10 |
| MSH-135.3 | Chu Shogi Generational Self-Improvement | MSH-135.5 and a formally qualified Chu supplier |
| MSH-135.4 | Tenjiku Shogi Learned-Evaluation Pilot | MSH-135.5, MSH-53 |
| MSH-292 | Cross-Game Transfer Learning, open research question | Direct prerequisites per comparison |
| MSH-292.1 | [Joint design for transfer and multi-game pretraining](cross-game-learning.md) | Historical evidence |
| MSH-292.2 | [Probe Chess and Shogi features on archived Chu positions](../../backlog/tasks/msh-292.2%20-%20Probe-Chess-and-Shogi-features-on-archived-Chu-positions.md), completed archive probe | MSH-292.1, MSH-55.6, MSH-135.1, MSH-135.5 |
| MSH-292.3 | [Test transferred initialization on the existing Chu fold](../../backlog/tasks/msh-292.3%20-%20Test-transferred-initialization-on-the-existing-Chu-fold.md), completed; stop this initialization | MSH-292.2 |
| MSH-292.4 | [Isolate transfer effects on Chu sampling and continuation](../../backlog/tasks/msh-292.4%20-%20Isolate-transfer-effects-on-Chu-sampling-and-continuation.md), proposed | MSH-292.2, MSH-135.9 |
| MSH-293 | Multi-Game Pretraining, open research question | Direct prerequisites per comparison |
| MSH-293.1 | [Test rule representations on withheld Chu abilities](../../backlog/tasks/msh-293.1%20-%20Test-rule-representations-on-withheld-Chu-abilities.md), deferred | MSH-292.1, MSH-135.12 |

MSH-55 is an M5 closure obligation (MSH-56). MSH-135, MSH-292 and MSH-293 are
not M5 closure or release prerequisites. Policy/value search (MSH-59) is a
separate optional path. Each MSH-135 task uses its own game prerequisites.
The shared stack and the Chess research assets remain available.

F1 qualified in MSH-55.5. MSH-55.6 records the later campaign decisions,
including formal qualification of its 64M successor. The
Backlog handoff records the limits of the evidence and the locations of the
research assets and reusable code.

## Qualification

- Playing strength at equal thinking time is the qualification criterion. Use
  the sequential test and the game-test rules of the
  [strength program](strength-roadmap.md#game-tests), with H1 chosen before the
  test starts.
- Equal-node comparisons, tactical and blunder suites, inference speed,
  training loss and resource use are supporting diagnostics. They do not
  qualify a generation.
- There is no Elo target. A failure to improve is unfinished work, not a
  result to report as success.
- Keep the classical baseline and every qualified generation retrievable, and
  measure each new generation against them for regression.
- Strength-qualification openings are not training data.
- Offline diagnostics did not predict play in either MSH-55.6 campaign. Held
  loss and the move panel (judged by the parent's search) ranked candidates
  differently from equal-clock games. Do not treat a diagnostic gain as
  evidence of strength.
- Against the parent generation, Chess pair scores had a variance of about
  .04, with about 55% draws. Use measured variance against the actual
  opponent to size development screens and the formal maximum. A short
  development screen passes by chance often enough that a pass is only
  permission to run the formal test. MSH-55.6's 192-pair pass at +25 Elo
  ended in formal H0.

### Repeat a Chess generation

1. Retrieve the last qualified generation, its exact integer export and the
   frozen classical executable. Record the engine revision, both opponents and
   the actual initialization checkpoint. Record an owner-approved protocol in
   Backlog with the cost cap, opening-source weights, selection and stopping
   rules. The first iteration's worked protocol is in MSH-55.6.
2. Reserve independent development, regression, qualification and offline test
   families by source before fitting. Replay histories and protect both earlier
   split roles and matching model inputs. Record previous exposure. Keep a
   structural projection of the sealed data separate from its labels.
3. Generate self-play shards with the qualified export at a fixed node
   budget from openings outside every reserved family, and fit the candidate
   architectures on nested dataset prefixes.
   [Self-play generator and trainer](learned-stack.md#self-play-generator)
4. Check native integer parity of each export. Play the candidates against
   the qualified parent at equal thinking time in the adaptive screen on
   common, color-reversed development families. Confirm the leader on fresh
   development families that no screen used, then run the classical and
   earlier-generation regression blocks. Record the source dataset, parent
   generation and screen decision in the candidate's immutable provenance.
5. Present the development scores by opening source, uncertainty, costs and
   remaining independent families to John. A formal test needs its own
   approval. Bind both model identities through the color swap and replay.
   Apply the approved paired sequential test in opening order. On H1, publish
   a qualified generation linked to the candidate, then evaluate its frozen
   offline test. Retain the previous qualified generation after H0, a capped
   no-decision or a development stop. A further attempt needs a new campaign
   with fresh comparison families. The shared
   [campaign tools](learned-stack.md#campaigns) play the screen, the clocked
   blocks and the formal test. The formal result reports complete pairs after
   the boundary separately from the deciding prefix.
6. Keep the datasets, exports, generation records and the source folder
   outside the expiring run prefix. Each job keeps its settings, cloud
   configuration and Batch specification under the source folder's
   `jobs/<job-name>/`, and the worker verifies the settings digest. For an
   authorized retry, use the stored settings with the same image, inputs and
   family indexes. A new campaign has its own constants module in
   `tools/learning/campaigns/`, its own source folder and its parent identity.

## Decisions and resources

- Architecture, features, losses, dataset sizes and experimental method are
  autonomous engineering and research decisions.
- Compare plausible model sizes, corpus sizes and teacher search effort before
  choosing a campaign scale. Use measured data yield, teacher search quality
  and cost, training behavior, and native search throughput. Where existing
  evidence cannot distinguish the choices, use a bounded comparison that could
  change the recommendation. Include unfavorable results and explain which
  choice has the best supported path to stronger play at equal thinking time.
  The earlier estimate is cost context for one possible configuration.
- Each paid experiment, substantial campaign and formal qualification needs
  a proposal approved by John with estimated cost, feasibility arithmetic, expected
  benefit and stopping criteria. Do not divide a campaign into smaller tasks
  or runs to avoid this approval. Propose a higher cap when the evidence gives
  a credible path to practical gains that needs more compute. Follow the
  spending, early-warning and resume rules in AGENTS.md.
- MSH-55.1 records the reference design and first cost estimate. MSH-55.5
  selects a campaign using the evidence and obtains approval before launch.

## Durable learning assets

Use `gs://mshogi-experiments-216675633801/learning/<game>/<rules-profile>/`.
For Chess the suffix is `chess/mshogi.chess.match.v1/`. The regional
Standard bucket deletes objects aged 60 days under `runs/`. Its existing
rule excludes `learning/`. Keep learning assets there without automatic
expiration. Keep temporary logs, screenshots and full match reports in
`runs/<task-id>/`. [Cloud Storage lifecycle prefix matching](https://docs.cloud.google.com/storage/docs/lifecycle)

| Relative location | Contents |
| --- | --- |
| `datasets/<dataset-id>/` | Split manifest, opening catalogs, game records needed for regeneration and compressed sample shards. Record seeds, source revision, engine identity, search settings, schema, split and checksums. |
| `checkpoints/<training-id>/<step>/` | Weights, optimizer state, random state, data cursor and configuration needed to resume the published checkpoint. |
| `models/<model-sha256>/` | Exact exported weights and their format manifest. Each `exports/<export-id>/` record identifies source datasets, training, parent and checkpoint. |
| `generations/<generation-id>/` | Immutable records of baseline, candidate and qualification decisions with parent IDs, engine build, model, datasets, settings and a short match result. Preserve the frozen classical executable or its verified build artifact here too. |

Identify datasets by the digest of a manifest listing its shard hashes,
independent of its storage path. Write assets create-only, split large data
into shards within the store's 128 MiB object limit, and publish the manifest
after the shards. Verify hashes on retrieval. A retry can reuse a matching
object. A different payload at an occupied key is an error. Publish later
decisions as new entries linked to the candidate. Keep every published
dataset, checkpoint, export and generation record, including the ancestry
of qualified generations, until John explicitly retires it. The records
contain enough information to identify and retrieve assets after diagnostic
reports expire. MSH-55.2 exercises a dataset round trip and MSH-55.3 exercises
checkpoint resumption and model retrieval. [Project object store](../../tools/experiments/gcp.py)
