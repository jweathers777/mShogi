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
  boolean that the search reads every 300 interior nodes.
- **The stop flag stays set.** Nothing clears it except `Engine::SetGame`
  (a new game with a game name). After one stop, every later search in the
  same process stops at its first check.
- **What a stop returns.** `IterDeepSearch` keeps the best move of the last
  completed iteration. Depth 1 has fewer than 300 interior nodes in both games,
  so it always completes and a stopped search always returns a move. Statistics
  and principal variation after a stop belong to the stopped iteration. Do not
  use them.
- **Which searches are safe to stop.** The default `iter-deep` and
  `alpha-beta-memory` leave the board unchanged. `iter-deep-pvm`,
  `principle-var-mem` and `alpha-beta` leave the board changed after a stop.
  Use only `iter-deep` for timed play.
- **Stop latency.** Chu: the search returned 0.2 to 11 ms after the stop.
  Tenjiku with `iter-deep`: it returned 0.3 to 2.0 s after the stop. The root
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
  played back. A compound action needs the square list from the `Move` object.
- **No end of input handling.** The console prints `No command given.` for ever
  at end of input. A harness must end every session with `quit`.
- **Game end.** The engine draws on a third repetition and when only two kings
  remain. It does not implement the forced promotion of Tenjiku, and the Chu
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
