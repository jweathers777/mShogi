# Learned-evaluation program

John set this direction on 2026-11-29. It follows the per-game classical
[strength program](strength-roadmap.md). Task results are in Backlog; this
page holds the durable rules of the program.

## Goal

mShogi learns increasingly strong play from its own engines. It does not
depend on knowledge from stronger external engines.

- **Bootstrap.** The accepted classical engine of a game gives the first
  training knowledge.
- **Better knowledge.** Deeper mShogi search, actual game outcomes and
  iterative self-play are the candidate sources of progressively better
  training knowledge. The program measures which sources help.
- **Iteration.** A learned engine generates the knowledge for the next
  generation. A first learned evaluator that beats the classical engine does
  not complete the program; at least one further qualified generation must
  improve on it.
- **External engines** can measure or diagnose. No training step may need an
  external engine as a teacher.

## Architecture direction

- NNUE-style, efficiently updated evaluation is investigated first. No network
  architecture is mandatory.
- Training is reproducible in Python/PyTorch. The product uses native Rust
  inference and does not ship Python (design A-08).
- The learning process is shared across games. Feature representations,
  network architectures, training objectives and native inference can be
  game-specific where justified.
- Shared infrastructure stays simple. Its abstractions come from actual
  requirements of Chess and then of the other games, not from prediction.

## Tasks

| Task | Content | Depends on |
| --- | --- | --- |
| MSH-55 | Iterative Learned Evaluation (parent; Chess) | Classical baselines, MSH-55.7 |
| MSH-55.1 | Learning Architecture: technique survey, selected design, first compute proposal | Classical baselines |
| MSH-55.2 | Training Data Infrastructure | MSH-55.1 |
| MSH-55.3 | Training and Model Lifecycle | MSH-55.2 |
| MSH-55.4 | Chess Neural Evaluation: features, Rust inference, engine and product integration | MSH-55.1 |
| MSH-55.5 | Classical Bootstrapping: first qualified generation | MSH-55.3, MSH-55.4 |
| MSH-55.6 | Iterative Self-Improvement: a better later generation | MSH-55.5 |
| MSH-55.7 | Learning Infrastructure Qualification: independent review | MSH-55.6 |
| MSH-135 | Six-Game Learned Evaluation: Standard Shogi, Xiangqi, Tori, Chu, Tenjiku Adams and Muller | MSH-55 |
| MSH-292 | Cross-Game Transfer Learning (research) | MSH-135 |
| MSH-293 | Multi-Game Pretraining (research) | MSH-135 |

MSH-55 is an M5 closure obligation (MSH-56). MSH-135, MSH-292 and MSH-293 are
not M5 closure or release prerequisites. Policy/value search (MSH-59) is a
separate optional path. MSH-292 and MSH-293 can narrow their dependency to the
completed game-specific subtasks of MSH-135 that a study needs.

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

## Decisions and resources

- Architecture, features, losses, dataset sizes and experimental method are
  autonomous engineering and research decisions.
- A substantial training campaign and each formal strength qualification need
  an owner-approved proposal: estimated cost, feasibility arithmetic, expected
  benefit and stopping criteria. Do not divide a campaign into smaller tasks
  or runs to avoid this approval. The spending cap of AGENTS.md applies.
- MSH-55.1 prepares the first substantive computational proposal for
  discussion with John.

## Durable learning assets

Datasets, checkpoints, exported models and generation records are expensive
to make and are reused by later generations and games. They are not temporary
run output.

- Do not keep a learning asset only under the `runs/` prefix of the
  experiment bucket. A lifecycle rule deletes that prefix after 60 days.
- AGENTS.md requires durable storage outside `runs/` for these assets.
  MSH-55.1 selects the location, layout and retention and records them on this
  page; MSH-55.2 and MSH-55.3 implement them.
- Logs, match records and reports of a campaign stay run output and follow
  AGENTS.md.
