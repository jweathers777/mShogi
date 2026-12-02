# Classic mShogi benchmark build

This branch (`classic-benchmark`) starts at the untouched `legacy-cpp` tag
(`941cd4dc37e6e6210d4f993c96a553753e228b19`). It is a benchmark, not a second
product. Task claims, notes and the benchmark guide are on `main`
(`docs/m5/classic-benchmark.md`). Do not merge `main` into this branch. Do not
merge this branch into `main`. Do not move the tag.

Rule: do not change search, evaluation, move ordering, transposition tables or
board representations. A change here must be a build fix or a change that the
benchmark tasks approve (interface and timing, rules harmonization). Keep each
kind of change in its own commit.

## Files added by MSH-294

| File | Purpose |
| --- | --- |
| `benchmark/headless.mk` | Headless build (engine library, `mShogiConsole`, `probe`). No wxWidgets, no premake. |
| `benchmark/observe.sh` | Fixed-depth observation sessions for Chu and Tenjiku. |
| `benchmark/probe.cpp` | Read-only probe: destinations per piece, search stop behavior. |
| `cloudbuild.yaml` | Linux build and observation run on Google Cloud Build. |
| `.gcloudignore` | Keeps `.git` and build output out of the Cloud Build upload. |

No file under `src/` changed. The sources compile as they are with g++ 13.3.0.

## Files added by MSH-295

| File | Purpose |
| --- | --- |
| `benchmark/interface.cpp` | Machine interface `mshogi-classic-engine` for the harness on `main`. Protocol in the file header. |
| `benchmark/check_interface.py` | Fixed-depth equality of console and interface, move round trip, deadline timing. |
| `benchmark/cloudbuild-interface.yaml` | Linux build of the interface and the checks on Cloud Build. |

The interface links the engine library. It plays the historical
`iter-deep` search with its default settings. A class derived from
`AlphaBetaMemory` reads the statistics of each iteration and tests the
deadline and the node cap at the existing check point (every 300 interior
nodes), through the abort path of the historical stop flag. The deadline is
tested only after the first completed iteration. Moves are written from the
`Move` object (source, visited square, destination, promotion). `play` applies
the one legal move with the given text through `Game::MakeMove`, as the
engine applies its own moves; it does not use the engine parser, which loses
the second victim of a Lion double capture and skips the Lion-capture rules.
Use one process for each game: the transposition tables are only empty in a
fresh process, so `new` is refused after the first game. On Linux the
interface stops when its parent process stops.

## Chu rules (MSH-296)

Chu plays the ratified profile `mshogi.chu.jcsa2019.v1` of the current
rules; `new chu <profile>` refuses another profile and replies
`rules mshogi.chu.jcsa2019.v1`. The rules code is `src/Engine/ChuShogi.*`,
`ChuBoard.*` (side to move, Lion protection and counted pieces, with hash
components whose low 32 bits are zero) and the shared Phoenix, Soaring Eagle
and Horned Falcon fixes. Search, evaluation, ordering, quiescence and the
transposition tables are unchanged, except one terminal test in
`AlphaBetaMemory` (`Game::WonBeforeMove`, false for the other games). The
interface commands `state`, `setup`, `perft` and `go ... verify 1` serve the
rules checks on `main` (example `classic_chu_check`). The guide on `main`
lists the corrected differences.

MSH-302: `ChuShogi::CreateMove` refuses a transposition-table move whose
recorded piece is captured or is not on the source square. The table names
the mover by its piece object, but the position key identifies pieces only
by side and type, so a position with the same key can hold an equal piece
there. Such a move corrupted the board in a long clocked game (one process,
tables kept between searches). Check: `classic_chu_check ... record`.

## Tenjiku rules (MSH-297)

Tenjiku plays the ratified profiles of the current rules: the game
`tenjikushogi` is Adams 1999 Modern, `tenjikushogi-muller` is Muller
completed (console `new <name>`). The interface selects the game from the
profile of `new tenjiku <profile>` and replies `rules <profile>`. The rules
code is `src/Engine/TenjikuShogi.*`, `TenjikuBoard.*`, `TenjikuProfile.hpp`
and the Tenjiku piece types; search, evaluation, ordering, quiescence and the
transposition tables are unchanged. The interface commands `setup`, `state`
and `effects` serve the rules checks on `main` (example
`classic_tenjiku_check`). The guide on `main` lists the corrected
differences.

## Build

Needs g++ and Boost headers (`libboost-dev`). Run from the repository root:

```sh
make -f benchmark/headless.mk CXXFLAGS="-O2 -DNDEBUG" all probe interface
build/mShogiConsole
```

The default dialect of g++ 13 is gnu++17. The original premake Release flags
are `-O2 -DNDEBUG -ansi -pedantic`. Both builds compile and play identical
fixed-depth games (see the guide on `main`). The `.gitignore` of this branch
ignores files named `Makefile`, so the makefile has another name.

## Reproducible Linux run

```sh
gcloud builds submit . --project mshogi --config cloudbuild.yaml
gcloud builds submit . --project mshogi --config benchmark/cloudbuild-interface.yaml
```

The base image is pinned by digest. The build prints compiler, package
versions, executable SHA-256, observation reproducibility and probe output,
and uploads them to
`gs://mshogi-experiments-216675633801/runs/msh-294/<build id>/`. The second
builds the interface and runs `benchmark/check_interface.py`; it uploads the
results and `mshogi-classic-engine` to
`gs://mshogi-experiments-216675633801/runs/msh-295/<build id>/`.
Never commit these results.

## Console facts that matter for observations

- Default game `tenjikushogi`; default search `iter-deep` (iterative deepening
  over `AlphaBetaMemory`); depth 6; quiescence on, quiescence depth 2;
  300 s search time (unused, see the guide); 131,072 transposition table entries
  for each side.
- Use a fresh process for each observation. `new <game>` does not clear the
  transposition tables (`TranspositionTable::ClearTable` copies one byte per
  entry).
- `Search Time` is wrong in its fractional part on Linux (the fraction is ten
  times too small). Measure wall time outside the engine.
- The console does not stop at end of input; it prints `No command given.`
  forever. End every session with `quit`.
