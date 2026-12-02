# Classic mShogi benchmark

The classic benchmark compares the historical C++ engine (the `legacy-cpp` tag)
with the current Rust engine for Chu Shogi and Tenjiku Shogi. It is a
measurement tool. It is not a second product. The tasks that use it are
MSH-294 (build), MSH-295 (interface), MSH-296 and MSH-297 (rules
harmonization), MSH-298 and MSH-299 (comparisons), MSH-301 (time odds) and
MSH-302 (a Chu hash-move defect).

## Branches and workflow

| Ref | Content |
| --- | --- |
| `legacy-cpp` (tag, `941cd4dc37e6e6210d4f993c96a553753e228b19`) | The untouched historical sources. Never move it. |
| `classic-benchmark-build-v1` (tag, `0af6ea5229cd16157b2dae62e1a99bdd924dc985`) | The build-fixed, rule-unchanged revision from MSH-294: the headless build, observation script, probe and Cloud Build config. No source file differs from the tag `legacy-cpp`. |
| `classic-benchmark-interface-v1` (tag, `c1b851131dffd2b8d892a900801df783aa6cf383`) | The interface-ready, rule-unchanged revision from MSH-295: `benchmark/interface.cpp` and its checks. No source file differs from the tag `legacy-cpp`. |
| `classic-benchmark-chu-v1` (tag, `e86df44957a7ef388c306f1a31a9d79faa35ac1e`) | The harmonized Chu revision from MSH-296: Chu plays the current profile `mshogi.chu.jcsa2019.v1` (see "Harmonized Chu rules" below). Tenjiku keeps its historical rules, apart from the shared Phoenix, Soaring Eagle and Horned Falcon fixes. |
| `classic-benchmark-tenjiku-v1` (tag, `67b35de7bd60b8c2c96231353965d8e17b142441`) | The verified Tenjiku harmonization of MSH-297, merged after `classic-benchmark-chu-v1`: Chu and Tenjiku play the current profiles (Tenjiku: Adams or Muller, selected with `new`). MSH-297 changes no search, evaluation, move ordering, quiescence or transposition-table code. |
| `classic-benchmark-chu-v2` (tag, `f6d368d0f7a7181fccf8c613dfd08122bf8b3cdb`) | `classic-benchmark-tenjiku-v1` plus the Chu hash-move fix of MSH-302 (see "Chu hash-move defect" below). Use it for new Chu comparisons. Tenjiku is unchanged. |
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
5. Defect fixes that a benchmark task approves: MSH-302 (a transposition-table
   move of a piece that is not on its source square).

Any other change to search or evaluation needs John's approval. Keep each
kind of change in its own commit so that each revision stays addressable.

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
  Tenjiku rules checks use `setup`, `state` (other formats than Chu) and
  `effects` (MSH-297): `setup` replaces the start by a diagram before the
  first play or search, `state` reports every square, and `effects` lists
  every legal move with its changed squares and the status after it.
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
A route landing before the last one appears only when it captures. A landing
on the origin captures nothing: the origin is empty while the piece moves.
Tenjiku igui is `origin-target-origin`. One Tenjiku exception (MSH-297): a
route that lands in the promotion zone only on an empty square before its
end, while its start and end are outside the zone, names that landing (a
Lion route, or the step-and-return of a Lion, Horned Falcon or Soaring
Eagle: `8f-7e-7f`, `8f-7e-8f`). Such a route offers promotion, and declining
it uses the piece's first opportunity, so its effect differs from the direct
route. Among equal routes the landing of lowest index names the move. The
classic text therefore names one effect. The board signature has one character per
square in classic index order (file 1 rank a first): `.`, `b`/`w` for an
unpromoted piece of the first/second player, `B`/`W` for a promoted one.

**Synchronization checks.** After `new` the classic start board must equal
the current standard board. After each `play` the classic board must equal
the current board after the same action. `play` accepts only a move that
the classic search itself could choose there (its generated moves after its
Lion-capture checks), and plays that `Move` object as the engine plays its
own moves. The engine parser is not used: it loses the second victim of a Lion
double capture and skips the Lion-capture checks. The classic best move maps to the
first current legal action with the same classic text and board after it.
Such actions have the same effect. A refused action, a different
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
replay). The root move sort of each iteration has no check. With the
harmonized rules, Tenjiku depth 1 takes about 1.7 seconds at the start and up
to about 4 seconds in the middle game on Cloud Build (historical rules: 1.5 to
1.9 seconds; their quiescence searched illegal area captures, which also cut
it short). On `c3-standard-4` at 60 + 1.5 seconds (MSH-299) a depth-1 turn took up to
8.6 seconds, and a turn used up to 6.7 seconds more than its budget. The overrun counts against the classic
clock, so a time loss is possible: 2 of 64 games in that pilot, and one game
at 180 + 3 seconds on a loaded machine (MSH-297).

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
since MSH-296 (the engine refuses another Chu profile), and the selected
profile id for Tenjiku since MSH-297 (the engine refuses another Tenjiku
profile). In the engine, the game `tenjikushogi` is Adams and
`tenjikushogi-muller` is Muller; the console accepts both names. At
`classic-benchmark-interface-v1` every reply said `rules historical`. For
both games the adapter also compares the complete classic `state` with the
current state after `new` and after each `play` (`ClassicGame::state`; for
Tenjiku with the promotion rights).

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
$C record FILE NODES                      # a recorded game, one process
```

At each position the set of classic move texts must equal the texts of the
current legal actions (one text is one effect), the classic `state` must
equal the current state, and a played action must give the same board.
Searches at depth 1 and 2 use `verify 1`: every move that the search makes
must be allowed in its position. MSH-296 records the results. `record`
replays a Chu game record from the standard start in one classic process and
searches before each action with `go depth 64 nodes NODES verify 1`, so the
transposition tables of earlier searches stay, as in a clocked game; the
classic choice and the classic state after each search are compared as in
`games`. A board corruption is found when it becomes visible in the state. The fixture
`crates/mshogi-runner/tests/fixtures/classic/chu-msh302-record.json` with
50,000 nodes fails at `classic-benchmark-chu-v1` (MSH-302).

At `classic-benchmark-chu-v1` the Linux reference build (the
`cloudbuild-interface.yaml` recipe) gives `mshogi-classic-engine` SHA-256
`87a33dccb1753c2d317fc8ce210d61db10af00a3f4c5ce390aa9014ecf2f65a3`.

## Chu hash-move defect (MSH-302)

A transposition-table entry names the best move's piece by its piece object,
but the position key identifies pieces only by side and type. In a position
with the same key, an equal piece (for example the other Blind Tiger) can
stand on the source square while the recorded piece stands elsewhere or is
captured. `ChuShogi::CreateMove` generated the moves of the recorded piece
from its stale square and returned the matching move. Make and unmake of that
move left the recorded piece on the board as a ghost: the board kept its
signature at first, and a later search showed a piece that the game does not
have. The defect is historical (the tag `legacy-cpp` has it). It needs
deep searches with transposition tables that survive between them, so the
rare depth-2 searches of the MSH-296 checks did not meet it; in MSH-301 one Chu game at 8x stopped with "classic
divergence: no current action has the effect of classic move 5k-3i" (the
reported board after the move had an extra gote Blind Tiger on 8f).

From `classic-benchmark-chu-v2`, `CreateMove` gives no hash move when the
recorded piece is captured or is not on the source square. Search, ordering
and the tables are otherwise unchanged. The adapter compares the complete Chu
state after every history action and maps every classic choice to a current
action with the same effect, so the defect could not change a rules outcome.
But the `state` reply shows only side, type and promotion on each square, so
the swap of two equal pieces is not visible until one of them moves. A game
with `classic-benchmark-chu-v1` can therefore have continued, or ended, with
the classic engine searching a wrong board, and only the game that diverged
shows it. This can affect the classic engine's play in some MSH-298 and
MSH-301 Chu games; it does not affect their legality. `TenjikuShogi::CreateMove` has the same
code (see MSH-303).

## Tenjiku rules (MSH-297)

From `classic-benchmark-tenjiku-v1`, classic Tenjiku plays the two ratified
[profiles](../m4/tenjiku/profile.md). The changes are in the Tenjiku rules
code: `TenjikuShogi`, `TenjikuBoard`, `TenjikuProfile.hpp` and the Tenjiku
piece types. MSH-297 changes no search, evaluation, move ordering,
quiescence or transposition-table code; the search hook of MSH-296
(`Game::WonBeforeMove`) stays false for Tenjiku. The search sees the rules
through move generation (`TenjikuShogi::PostProcess`), `GameWon`,
`GameDrawn` and the board keys.

The historical engine differed from the current rules as follows (both
profiles unless a profile is named). Each item is corrected:

- **Setup.** The Vertical Mover and Vertical Soldier types were swapped, so
  each piece started on the other's squares and promoted wrongly.
- **Ranked generals.** The Bishop General had rank 0 (now 1) and the Crown
  Prince had no rank (now 4). A jump captured any enemy, also a King. Now a
  jumped-to victim is never royal, and in Adams it must rank below the mover.
- **Area moves.** The Fire Demon and the Vice General could not return to
  their start; a returning Fire Demon burns. Only area moves with an empty
  path are generated: the root's first best move and quiescence used
  unchecked area moves.
- **Heavenly Tetrarchs.** The sideways rule was miscoded. Muller adds
  vertical lines that skip the adjacent square.
- **Free Eagle (Muller).** No orthogonal jumps; one or two diagonal steps
  with a capture on each landing, igui and the return to the start.
- **Fire Demon effects.** A mover dies next to an enemy Fire Demon that the
  move does not capture (a captured Demon still killed). In Muller a dying
  moving Demon burns nothing.
- **Promotion.** Mandatory for a Pawn, Lance or Iron General on the last rank
  and a Knight on the last two ranks, unless the mover dies. Each piece has
  the first-refusal right. Routes through the zone are separate moves (see
  "Move encoding").
- **Royals and endings.** The Crown Prince is royal. Capture of all enemy
  royals wins, loss of both sides' royals draws, the bare-royal rule with an
  immediate escape applies, and two bare royals draw. The old naked-kings and
  third-repetition draws are gone.
- **Repetition.** A move that recreates a known position (board and side to
  move) is illegal and is not generated. The Tenjiku board has keys of its
  own: original type and promotion on each square, side to move, and in the
  search key the promotion rights. The historical keys used 16 piece types
  for 46: they aliased, and on the last two squares they read past their
  table.

Historical search behavior that stays:

- After a move the search asks only whether the mover won. A mover's own
  loss (its last royal lost by its own move, a side that makes itself bare,
  a bare side's move that does not escape) shows only at the opponent's next
  move: Tenjiku does not use the hook `Game::WonBeforeMove` of MSH-296. Draws
  inside the tree are not scored: only the root uses `GameDrawn`.
- The repetition score of the search is not reached, because repeating moves
  are not generated. Transposition keys do not include the history.

Check the rules with the example `classic_tenjiku_check` on `main`. It
compares, per position, every legal move with its effect (changed squares
with original piece, promotion and promotion right) and the status after
it, and the successor state after each move. The interface `effects` command
also compares the keys after each move with keys computed from scratch, and
the position and keys after unmake with those before.

```sh
cargo build --release -p mshogi-runner --example classic_tenjiku_check
T=target/release/examples/classic_tenjiku_check
$T <classic>/build/mshogi-classic-engine adams fixtures docs/m4/tenjiku/fixtures.json
$T <engine> muller random 5000 1001     # seeded random diagrams
$T <engine> muller walk 6 300 2001      # seeded random games
$T <engine> adams replay record.json 3  # a recorded game, then a classic search
$T <engine> adams tree 2                # every position to depth 2 (effect perft)
```

`fixtures` checks the classic engine directly against the independent
corpus (202 rows and 410 assertions per profile; the two profile-mixing rows
concern records and do not apply). One corpus row rejects a Muller Free Eagle
jump over a piece; the classic notation names its effect, which the legal
two-diagonal-step route around that piece also has.

Every Tenjiku position differs from `classic-benchmark-interface-v1`, because
the Vertical Mover and Vertical Soldier squares changed. At the start, depth
1 to 3 give these console values (move, interior nodes, quiescence nodes):
Adams `6l-6k` 70/63, `9m-9d` 1,531/10,975, `6l-6k` 10,446/78,570; Muller
`3l-3k` 74/63, `7m-7d+` 1,706/16,870, `3l-3k` 11,074/130,542 (Cloud Build
`71bba4f3`, and the same at the tag, Cloud Build `864f0c28`). The historical
values were `3n-2o` 74/2,405, 357/12,545, 6,325/159,425 (66a9146). Adams has
four root moves fewer: the Rook Generals' jump captures of the equal-ranked
Rook Generals on 10d and 7d, with and without promotion. Most historical
quiescence nodes were area captures through occupied squares. MSH-297 does
not change the Chu values.

At `classic-benchmark-tenjiku-v1` the Linux reference build (the
`cloudbuild-interface.yaml` recipe) gives `mshogi-classic-engine` SHA-256
`b1ac001d318c77a6675bd7816ff443428896296586ef41fe65af749d44179612`. The
checks at the tag (Cloud Build `864f0c28`) found no difference: the Tenjiku
fixtures, the depth-2 trees (4,961 Adams and 5,546 Muller leaves), 10,000
random diagrams and 12 seeded games per profile, the Chu checks of MSH-296,
and current-against-classic games in both colors for Chu and both Tenjiku
profiles.

## Chu comparison at equal time (MSH-298)

The pinned Chu opponent of MSH-298 and MSH-301 is `classic-benchmark-chu-v1`
with the `mshogi-classic-engine` above (SHA-256 `87a33dcc...`), played through
`mshogi-classic` from `main`. New Chu comparisons use
`classic-benchmark-chu-v2` (SHA-256 `4e360c66...`, MSH-302). A later classic
revision is a different opponent: use it only after the Chu checks of MSH-296
pass for it, and record it. A rebuild with another SHA-256 needs the same
checks.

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
  404 ms for 656 interior nodes at a 54 ms budget). The current engine used at
  most 49 ms more than its budget. One classic game of 64 ended at the clock
  limit, which the runner records as an unscored stop.
- In a game report, `step.player` is the participant index (0 candidate,
  1 baseline), not the seat. Use `pairing.swapped` only to find the seat.

## Tenjiku comparison at equal time (MSH-299)

The pinned Tenjiku opponent is `classic-benchmark-tenjiku-v1` with the
`mshogi-classic-engine` of that tag (SHA-256 `b1ac001d...`), played through
`mshogi-classic` from `main`. The same rule as for Chu applies: a later
classic revision or another build is a different opponent and needs the
MSH-297 checks for both profiles first.

The comparison measures the same thing as the Chu comparison: two
rules-harmonized implementations at the same clock, including their speed.
It is not the untouched historical engine (the Tenjiku rules, the board keys
and the deadline differ) and not an ablation of one algorithm. Report Adams
and Muller separately; do not pool them. No Elo anchor or public rating.
MSH-299 records the pilot result.

Method of the pilot, for reuse (the Chu method above, with these
differences):

- The current engine is the accepted Tenjiku baseline `747e7db`. It speaks
  engine protocol 7, so it runs under the current runner. Build its `mshogi`
  from that revision and `mshogi-classic`, `mshogi-match` and `strength` from
  `main`.
- `match --game tenjiku --profile PROFILE` with
  `tenjiku-PROFILE-openings-v1.json` in catalog order, `--base 60 --increment
  1.5` (the MSH-214 control), `--max-steps 768`, the default watchdog and game
  wall, four games per `c3-standard-4`.
- Classic time use at 60 + 1.5: a classic turn that ends at depth 1 takes
  1.5 to 8.6 seconds (median about 2.4 seconds), and the move budget falls to
  about 1.2 to 2 seconds when the clock is low. A calibration of 16 games had no time loss and a lowest classic clock
  of 7.4 seconds; in the 64-game pilot two Muller games ended on a classic
  time loss (unscored). The current engine stayed within 24 ms of its budget.
  Calibrate again on another machine type or concurrency.

## Time odds for the classic engine (MSH-301)

The time-odds curve asks how much more time the classic engine needs to
compete. It uses the pilot methods above without change (pinned executables,
current revisions, catalogs, controls, `c3-standard-4` with four games per
VM) and gives only the classic engine 2, 4 and 8 times its base and
increment, on opening seeds 1..16 in both colors per factor. The equal-time
pilots are the 1x point.

`--candidate-time-factor F` multiplies only the candidate's clock, and the
runner configuration is otherwise symmetric in clock mode (both players get
the same safety caps). So make the classic engine the candidate:
`match --candidate ./mshogi-classic --baseline ./mshogi
--candidate-time-factor F`. The harness rows are then from the classic
engine's view. The default game wall includes the odds: at 8x it is 594
seconds for Chu and 6,296 seconds for Tenjiku (768 plies). Use the controller
Python environment of `tools/experiments/requirements-controller.txt` for
`cloud-submit`.

Result, classic engine's view (games won and lost, no draws; mean pair score
with the harness 95% interval):

| Game | 1x (pilot) | 2x | 4x | 8x |
| --- | --- | --- | --- | --- |
| Chu | 0-31, 0 | 0-32, 0 | 0-32, 0 | 0-31, 0 (0..0.10) |
| Tenjiku Adams | 4-28, 0.125 | 2-30, 0.063 | 7-24, 0.233 | 6-25, 0.200 (0.04..0.36) |
| Tenjiku Muller | 4-26, 0.107 | 6-26, 0.188 | 9-23, 0.281 | 9-23, 0.281 (0.13..0.43) |

The factor at which the classic engine would score 50% lies beyond 8x for
every game and profile. Chu has no classic win at any factor, so the data
give no estimate. For Tenjiku, a logistic fit of the game score on the
logarithm of the factor gives about 50 (Adams) and 56 (Muller) Elo per
doubling, and 50% near 190x and 47x, with 95% lower bounds of 16x and 10x and
no upper bound. These are extrapolations, not measurements, and not a public
rating. Report each game and profile separately.

Time use: at 8x the classic engine used 8.1 to 8.6 times the current
engine's total time, but its median completed depth rose only from 2 to 3
(the current engine stays at 4 to 5). The larger budgets removed classic
clock losses at every factor. MSH-301 records the commands, timing and cost
(below US$7). Three games were unscored: a Chu rules or synchronization
divergence at 8x (MSH-302), a classic Tenjiku crash (SIGSEGV) at 4x
(MSH-303), and one Adams game at the 768-ply limit.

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
- **Game end.** With the historical rules the engine draws on a third
  repetition and when only two kings remain. The Chu depth-1 self-play from
  the start did not finish in 900 s (2,047 plies), while the historical
  Tenjiku depth-1 self-play finished after 921 plies. Chu (MSH-296) and
  Tenjiku (MSH-297) now follow the current profiles: see their sections.
- **Linux word size.** `uint32` is `unsigned long` (64 bits on Linux). The
  random number generator and the 64-bit hash keys give the same values as a
  32-bit build, so fixed-depth results do not depend on it.

## Reproducibility

Fixed-depth console sessions are deterministic. Two runs of the default build,
and one run of the `-ansi -pedantic` build, gave identical output for all 24
sessions that end by themselves (except the printed search time). The default executable has the same
SHA-256 in separate Cloud Build runs.
