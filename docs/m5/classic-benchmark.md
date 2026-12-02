# Classic mShogi benchmark

The classic benchmark compares the historical C++ engine (the `legacy-cpp` tag)
with the current Rust engine for Chu Shogi and Tenjiku Shogi. It is a
measurement tool. It is not a second product. The tasks that use it are
MSH-294 (build), MSH-295 (interface), MSH-296 and MSH-297 (rules
harmonization), MSH-298 and MSH-299 (comparisons).

## Branches and workflow

| Ref | Content |
| --- | --- |
| `legacy-cpp` (tag, `941cd4dc37e6e6210d4f993c96a553753e228b19`) | The untouched historical sources. Never move it. |
| `classic-benchmark-build-v1` (tag, `0af6ea5229cd16157b2dae62e1a99bdd924dc985`) | The build-fixed, rule-unchanged revision from MSH-294: the headless build, observation script, probe and Cloud Build config. No source file differs from the tag `legacy-cpp`. |
| `classic-benchmark-interface-v1` (tag, `c1b851131dffd2b8d892a900801df783aa6cf383`) | The interface-ready, rule-unchanged revision from MSH-295: `benchmark/interface.cpp` and its checks. No source file differs from the tag `legacy-cpp`. |
| `classic-benchmark-chu-v1` (tag, `e86df44957a7ef388c306f1a31a9d79faa35ac1e`) | The harmonized Chu revision from MSH-296: Chu plays the current profile `mshogi.chu.jcsa2019.v1` (see "Harmonized Chu rules" below). Tenjiku keeps its historical rules, apart from the shared Phoenix, Soaring Eagle and Horned Falcon fixes. |
| `classic-benchmark` (branch) | The tag plus build fixes, the headless build, the interface and the approved rule changes. Pushed to `origin`. |
| `main` | Everything else: task claims and notes, this guide, harness code, adapters, reports. |

- Never merge `main` into `classic-benchmark`. Never merge `classic-benchmark`
  into `main`. Never rewrite the history of either. Do not move the tag.
- Task claims, Backlog notes, documentation and current-side tooling go on
  `main`. C++ changes go on a task branch that starts from `classic-benchmark`
  (for example `claude/msh-295-classic-interface`), in its own worktree. Merge
  the task branch into `classic-benchmark` and push. Record the classic commit
  SHA in the task.
- Backlog and `tools/` do not exist on `classic-benchmark`. The repository
  pre-commit hook prints a note and skips its checks in a checkout without
  `tools/checks.py`. Check classic changes with the Cloud Build run below.
- Only one worker changes `classic-benchmark` at a time. Check
  `git log origin/classic-benchmark` and the task assignees before you start.
  Do not touch another worker's branch or worktree.
- Record the benchmark revision (a classic commit SHA, the executable SHA-256
  and the build recipe) in every task that uses the benchmark.

## Preservation rule

Do not change search, evaluation, move ordering, transposition tables,
quiescence or board representations. Allowed changes:

1. Build fixes (a separate, identifiable commit each).
2. Interface and timing plumbing that MSH-295 approves.
3. Rule changes that MSH-296 and MSH-297 approve.
4. Read-only instrumentation (a separate commit, and only if needed).

Any other change to search or evaluation needs John's approval. Keep the three
kinds of change in separate commits so that each revision stays addressable.

## Build and run

`benchmark/headless.mk` on `classic-benchmark` builds the engine library, the
console `mShogiConsole` and the read-only `probe` without wxWidgets, premake or
the GUI. Tori and DaiDai pieces are excluded, as in `premake4.lua`. Needs g++
and Boost headers.

```sh
git worktree add <scratch>/classic origin/classic-benchmark
cd <scratch>/classic
make -f benchmark/headless.mk CXXFLAGS="-O2 -DNDEBUG" all probe
```

On Linux, use Google Cloud Build for the reference build and for observation
runs (not John's Mac):

```sh
gcloud builds submit . --project mshogi --config cloudbuild.yaml
```

The config pins `ubuntu:24.04` by digest, installs g++ and `libboost-dev`,
builds with the default dialect and with the original premake flags
(`-O2 -DNDEBUG -ansi -pedantic`), prints compiler and package versions and the
executable SHA-256, runs `benchmark/observe.sh` twice on one build and once on
the other, compares the three outputs, and runs the probe. It uploads the
results to `gs://mshogi-experiments-216675633801/runs/<task-id>/<build id>/`.
Never commit these results.

No source file changed for the Linux build. g++ 13.3.0 gives only warnings:
`std::binary_function` is deprecated, plus unused parameters and variables and
four `delete` calls through a base class without a virtual destructor (the
last four are existing defects of the historical code and stay).

## Engine interface (MSH-295)

The harness plays the classic engine through the existing internal engine
protocol, the runner and the strength commands. Nothing on `main` parses the
old console. Two executables do the work:

- `mshogi-classic-engine` (classic branch, `benchmark/interface.cpp`) links
  the engine library. One line in, one reply line out. The protocol
  is in the file header: `new <chu|tenjiku> <profile>`, `play <move>`,
  `go depth <d> [movetime <ms>] [nodes <n>] [verify 1]`, `board`, `moves`,
  `roundtrip`, `perft <d>`, `quit`, and for Chu `state` and `setup`. It
  refuses a second `new`: use a fresh process for each game.
- `mshogi-classic` (`crates/mshogi-runner`, `src/classic.rs`) answers
  `internal-search` requests like `mshogi`, for Chu and Tenjiku only. It
  starts `mshogi-classic-engine` from its own directory.

The runner is the only rules authority. It applies every move, its own and
the classic engine's, to its game. The classic engine never plays its own
search result: the adapter sends each new history action once, with `play`.
The adapter keeps the history that the classic process has. A request that
extends it sends only the new actions. Any other request, and every
fixed-work request, starts a new classic process.

**Move encoding.** The classic grammar is the origin, at most one visited
square and the final square, with `+` for promotion (`7j-7h`, `6g-5f-6g`).
A route landing before the last one appears only when it captures. Tenjiku
igui is `origin-target-origin`. The board signature has one character per
square in classic index order (file 1 rank a first): `.`, `b`/`w` for an
unpromoted piece of the first/second player, `B`/`W` for a promoted one.

**Synchronization checks.** After `new` the classic start board must equal
the current standard board. After each `play` the classic board must equal
the current board after the same action. `play` accepts only a move that
the classic search itself could choose there (its generated moves after its
Lion-capture checks), and plays that `Move` object as the engine plays its
own moves. The engine parser is not used: it loses the second victim of a Lion
double capture and skips the Lion-capture checks. The classic best move maps to the
first current legal action with the same origin, final square and board
after it. Such actions have the same effect. A refused action, a different
board, a route that the classic notation cannot express, or a classic move
without an equal current action is a typed failure with the squares in the
message (`classic divergence: ...`). The runner records it as an unscored
failure. The adapter never replaces a move.

For Chu the adapter also compares the classic `state` after `new` and after
each `play`: every piece with its original identity and promotion, the side
to move, the Lion protection, the status and the number of must-vary
obligations. A different state is a `classic divergence`.

**Search and time.** The interface uses the historical `iter-deep` search
with its default settings. The deadline and the node cap are tested only at
the existing check point (every 300 interior nodes), through the abort path
of the historical stop flag; `go` clears a previous stop. The deadline is
tested only after the first completed iteration, so a timed search always has
a move. The search returns the best move of the last completed iteration. The
time budget is the `time_ms` of the request, as for the current engine, less
the time that the adapter spent on the request (a restart and the history
replay). The root move sort of each iteration has no check, and Tenjiku depth 1
takes about 1.5 to 1.8 seconds on Cloud Build. So Tenjiku can overrun short
budgets by up to about 1.7 seconds. The overrun counts against the classic
clock, so a time loss is possible at fast controls.

**Telemetry.** The evaluator and search identities are
`mshogi.classic-2005.material` and `mshogi.classic-2005.iter-deep`. The engine
protocol accepts them for Chu and Tenjiku. `completed_depth` is the last
completed iteration. `nodes` counts the classic interior nodes ("Nodes
Searched") plus one root node per iteration, over all iterations. The classic
engine has no node limit. The interface stops at the cap with a margin of 1,000
nodes, and a count above the cap is a failure. Limit fixed work by depth
(`--baseline-depth`) and give a large cap (`--baseline-nodes 5000000`, as the
clocked runs do). The score is the classic score
in classic material units, limited to the heuristic range; its sign depends on
the iteration parity (see "Score sign" below). Use it only as a diagnostic. The principal
variation is the chosen move only.

**Profiles.** The adapter sends the current rules profile with `new`. The
reply names the rules that the classic engine plays, and the adapter requires
the rules of its game (`ClassicGame::rules`): `mshogi.chu.jcsa2019.v1` for Chu
since MSH-296 (the engine refuses another Chu profile), and `historical` for
Tenjiku until MSH-297. At `classic-benchmark-interface-v1` every reply said
`rules historical`. For Tenjiku, compare only positions where the classic and
current rules agree; the synchronization checks stop a game where they do not.

### Build and run

```sh
# classic-benchmark worktree (Linux, or Cloud Build as below)
make -f benchmark/headless.mk CXXFLAGS="-O2 -DNDEBUG" interface
gcloud builds submit . --project mshogi --config benchmark/cloudbuild-interface.yaml
# main
cargo build --release --locked -p mshogi-runner --bin mshogi-classic --bin mshogi-match --example strength -p mshogi-console --bin mshogi
cp <classic>/build/mshogi-classic-engine target/release/
python3 -m tools.strength.cli match --game chu --candidate target/release/mshogi \
  --baseline target/release/mshogi-classic --base 60 --increment 1.5 --out runs/TASK/classic
```

`benchmark/cloudbuild-interface.yaml` builds the interface on Linux and runs
`benchmark/check_interface.py`. It checks that the interface and the console
give the same move, score and node counts in the MSH-294 fixed-depth sessions,
that every legal move comes back unchanged through the input grammar, and the
deadline overrun. Record the classic commit, the SHA-256 of
`mshogi-classic-engine` and of `mshogi-classic` in every task that uses the
benchmark. The strength manifest records the classic engine beside an
`mshogi-classic` participant.

At `classic-benchmark-interface-v1` the Linux reference build (the
`cloudbuild-interface.yaml` recipe) gives `mshogi-classic-engine` SHA-256
`08726c2ef71187c321c6414e4eaa416afb3e637fbf32c5ba8a3bc1e9c26d5af2`. Tenjiku
depth 1 takes 1.5 to 1.9 seconds there, so the classic engine loses on time
in Tenjiku at fast controls such as 10 + 0.2 or 20 + 0.5 seconds.

## Harmonized Chu rules (MSH-296)

From `classic-benchmark-chu-v1` the classic engine plays Chu by the current
profile `mshogi.chu.jcsa2019.v1`. The historical search, evaluation, move
ordering, quiescence strategy and transposition-table policy stay. The current
rules and the fixtures govern; the classic engine is not an oracle.

| Area | Historical engine | Correction |
| --- | --- | --- |
| Phoenix (C02) | Stepped one square south-east and could not jump two squares south-east (a typo in `Phoenix.cpp`). | Fixed in the shared piece type (also Tenjiku). |
| Soaring Eagle, Horned Falcon (C03) | No route that captures on the first step and goes on to an empty second square. | Fixed in the shared piece types (also Tenjiku). |
| Promotion (C04) | Any move that started, visited or ended in the zone could promote. | Only an entry into the zone, a capture in or from the zone, or a Pawn on its last rank. |
| Lion law (C05) | Only moves of the Lion generator were checked, and quiescence never checked them. A Lion taken next to the origin on the second leg was treated as distance two. Defense was not checked after the move (a defender behind the first victim). Captured pieces defended from their old squares. No next-turn protection after a non-Lion takes a Lion. | One check in `ChuShogi::PostProcess`, which every generation path calls (root, search, quiescence, hash move). `ChuBoard` keeps the protection. |
| Royals (C06) | The Prince was never royal; capture of the King won. | King and Prince are royal; the game ends at the last royal. The game status also applies the finite mate test. |
| Draws (C07, C08) | Draw at the fourth occurrence and with two bare kings. | No automatic draw. |
| Must-vary (C07) | None. | Game history in `ChuShogi::MakeMove`. In the game position, the moves that the obligations forbid are removed. The current engine also applies them at its search root only. |
| Material (C08) | None. | The narrow award, also a search terminal. |
| State identity (C05, C07) | The hash had no side to move (a Lion pass was a repetition in the search and scored as nearly lost), no Lion protection, and a promoted piece had the key of the original piece with the same face. | `ChuBoard` adds hash components for these. Their low 32 bits are zero, so a position without that state keeps its key and its table slots (default power-of-two table sizes). |

Edits in search files, each needed by the rules:

- `AlphaBetaMemory.cpp`: `DoSearch` and `DoQuiescenceSearch` score a position
  that the rules already ended for the side to move as a win for that side
  (`Game::WonBeforeMove`). In Chu this is the material award after the
  opponent's move. The historical search tested only whether the mover won.
  The other games return false. Only the `AlphaBetaMemory` searches
  (`iter-deep`, `alpha-beta-memory`) have this test; the interface uses
  `iter-deep`.
- `Game.hpp`: `MakeMove` and `UnmakeMove` are virtual (game history), and
  the hook above.
- `MoveGenerator.cpp` is unchanged. Because `PostProcess` removes Lion-law
  violations before the capture sort, the order of equal-valued captures can
  change where a capture is removed.

Effect on the fixed-depth observations (Cloud Build e904a9d9): Tenjiku gives
the same results as the shared piece fix alone. Chu from the start: depths 1
to 3 are equal (depth 3: 1,486 interior and 41 quiescence nodes, from the
Phoenix fix). Depth 4 gives 12,978/10,895 and depth 5 61,619/13,955 interior
and quiescence nodes (`classic-benchmark-interface-v1`: 12,964/11,383 and
61,282/15,009), with the same moves. Without the side-to-move component, the
interior nodes equal those of the shared fix; the quiescence difference comes
from the Lion-law check of quiescence captures. The mid-game sessions keep
the same moves.

**Checks.** `crates/mshogi-runner/examples/classic_chu_check.rs` on `main`
compares the classic engine with the current rules:

```sh
cargo build --release --locked -p mshogi-runner --example classic_chu_check
C="target/release/examples/classic_chu_check <classic>/build/mshogi-classic-engine"
$C perft 4                                # 36, 1296, 48315, 1801639 effect classes
$C fixtures docs/m4/chu/fixtures.json
$C diagrams SEED COUNT PLIES              # random positions, Lion fights, endgames
$C games SEED COUNT PLIES                 # seeded games from the start
```

At each position the set of classic move texts must equal the texts of the
current legal actions (one text is one effect), the classic `state` must
equal the current state, and a played action must give the same board.
Searches at depth 1 and 2 use `verify 1`: every move that the search makes
must be allowed in its position. MSH-296 records the results.

At `classic-benchmark-chu-v1` the Linux reference build (the
`cloudbuild-interface.yaml` recipe) gives `mshogi-classic-engine` SHA-256
`87a33dccb1753c2d317fc8ce210d61db10af00a3f4c5ce390aa9014ecf2f65a3`.

## Chu comparison at equal time (MSH-298)

The pinned Chu opponent is `classic-benchmark-chu-v1` with the
`mshogi-classic-engine` above (SHA-256 `87a33dcc...`), played through
`mshogi-classic` from `main`. A later classic revision is a different
opponent: use it only after the Chu checks of MSH-296 pass for it, and record
it. A rebuild with another SHA-256 needs the same checks.

What the comparison measures: two rules-harmonized implementations, each
with its own search, evaluation and speed, at the same clock. The classic
engine is not the untouched historical engine (its Chu rules, the Lion pass
identity and the deadline differ, see above), and the result is not an
ablation of one algorithm. Implementation speed is part of the result: at
10 + 0.1 seconds the current engine completed a median depth of 5 and the
classic engine a median depth of 2. (The node counts of the two engines have
different definitions, see "Telemetry", so do not compare nodes per second.)
The comparison is not an Elo anchor and does not give a public rating.
MSH-298 records the pilot result.

Method of the pilot, for reuse:

- The current engine cannot be the frozen `e2658c7` Chu baseline: that
  revision speaks engine protocol 5, and the current runner needs protocol 7.
  Use a `main` revision with the same Chu evaluation weights and no learned
  evaluation, and record it.
- `match --game chu --candidate ./mshogi --baseline ./mshogi-classic` with the
  frozen catalog `chu-openings-v1.json` in catalog order (both colors per
  opening), `--base 10 --increment 0.1` (the MSH-213 Chu control),
  `--max-steps 1000`, the default watchdog and game wall, four games per
  `c3-standard-4`. Give each bin at most `--min-pairs` pairs, so that the SPRT
  cannot stop a bin early and every scheduled game is played.
- Build `mshogi`, `mshogi-classic`, `mshogi-match` and `strength` with
  `tools.strength.cloud_build`. Put `mshogi-classic-engine` beside them in the
  manifest `files` (it must be in the same directory). The worker image base
  (Debian 13, libstdc++ 6.0.33) runs the Ubuntu 24.04 build of the classic
  engine.
- Time use at this clock: when a clock runs low, the move budget falls below
  about 100 ms. Then the classic engine sometimes uses several hundred
  milliseconds more than its budget (at most 521 ms in the pilot), because the
  deadline is tested only after a completed first iteration and every 300
  interior nodes, not in quiescence or in the root move sort (one turn used
  404 ms for 656 interior nodes at a 54 ms budget). The current engine also
  overran by up to 513 ms on a few such turns. One classic game of 64 ended at
  the clock limit, which the runner records as an unscored stop.

## Historical behavior that the benchmark must keep in mind

These facts come from the sources and from the MSH-294 measurements. Keep the
behavior; design around it.

- **Defaults.** The console starts with `tenjikushogi`, the `iter-deep` search
  (iterative deepening over `AlphaBetaMemory`), depth 6, quiescence on with
  quiescence depth 2, and 131,072 transposition table entries for each side.
  The material evaluation is the only evaluation (the Tenjiku piece-square
  weights are all zero). There is no opening book.
- **Time controls do not exist.** `SetSearchTime` and `SetSearchNodes` store a
  number that no search reads. The console has no `time` or `nodes` command.
  The only way to stop a search is `Engine::StopSearch()`, which sets a plain
  boolean that the search reads every 300 interior nodes. The interface adds
  its deadline at this check point (see above).
- **The stop flag stays set.** Nothing clears it except `Engine::SetGame`
  (a new game with a game name). After one stop, every later search in the
  same process stops at its first check.
- **What a stop returns.** `IterDeepSearch` keeps the best move of the last
  completed iteration. Depth 1 has fewer than 300 interior nodes when the side
  to move has fewer than 300 moves, so it completes. Statistics and principal
  variation after a stop belong to the stopped iteration. Do not use them.
- **Score sign.** The score of the last iteration changes sign with the
  iteration parity in some positions: Tenjiku from the start scores -5453 at
  depth 1, +5453 at depth 2 and -5453 at depth 3. The score is not a reliable
  evaluation from the side to move.
- **Which searches are safe to stop.** The default `iter-deep` and
  `alpha-beta-memory` leave the board unchanged. `iter-deep-pvm`,
  `principle-var-mem` and `alpha-beta` leave the board changed after a stop.
  Use only `iter-deep` for timed play.
- **Stop latency.** Chu: the search returned 0.2 to 11 ms after the stop in
  the MSH-294 positions; in tactical late-game positions of MSH-298 it
  returned up to about 0.5 s late. Tenjiku with `iter-deep`: it returned 0.3 to 2.0 s after the stop. The root
  move sort (a quiescence search of every root move) has no check, and the next
  check comes only after 300 interior nodes. A stop at 1 ms returned after
  1.6 s. A stop at 5 s returned 0.3 s late.
- **Reported search time is wrong.** The fraction of `Search Time` is ten times
  too small on Linux. Measure wall time outside the engine.
- **Transposition tables are not cleared.** `TranspositionTable` copies one byte
  per entry when it clears or initializes the table. Use a fresh process for
  each game and for each reproducible observation. A repeated search in one
  process gives different node counts than a fresh process.
- **Move notation.** The output of `search` ("Ln7j-7h", "RGn7dx7m") begins with
  the piece abbreviation, and it omits the middle square of Lion-type two-step
  moves. The input grammar starts with the source square and accepts a middle
  square (`7j-7i-7h`). The engine compares source, middle square, destination,
  mover, promotion and suicide flags exactly, so its own move text cannot be
  played back. The interface writes moves from the `Move` object instead.
- **No end of input handling.** The console prints `No command given.` for ever
  at end of input. A harness must end every session with `quit`.
- **Game end.** The historical engine draws on a third repetition and when
  only two kings remain (Chu since MSH-296: no automatic draw, see below). It does not implement the forced promotion of Tenjiku, and the Chu
  depth-1 self-play from the start did not finish in 900 s (2,047 plies), while
  the Tenjiku depth-1 self-play finished after 921 plies. MSH-296 and MSH-297
  compare these rules with the current profiles.
- **Linux word size.** `uint32` is `unsigned long` (64 bits on Linux). The
  random number generator and the 64-bit hash keys give the same values as a
  32-bit build, so fixed-depth results do not depend on it.

## Reproducibility

Fixed-depth console sessions are deterministic. Two runs of the default build,
and one run of the `-ansi -pedantic` build, gave identical output for all 24
sessions that end by themselves (except the printed search time). The default executable has the same
SHA-256 in separate Cloud Build runs.
