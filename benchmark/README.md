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

## Build

Needs g++ and Boost headers (`libboost-dev`). Run from the repository root:

```sh
make -f benchmark/headless.mk CXXFLAGS="-O2 -DNDEBUG" all probe
build/mShogiConsole
```

The default dialect of g++ 13 is gnu++17. The original premake Release flags
are `-O2 -DNDEBUG -ansi -pedantic`. Both builds compile and play identical
fixed-depth games (see the guide on `main`). The `.gitignore` of this branch
ignores files named `Makefile`, so the makefile has another name.

## Reproducible Linux run

```sh
gcloud builds submit . --project mshogi --config cloudbuild.yaml
```

The base image is pinned by digest. The build prints compiler, package
versions, executable SHA-256, observation reproducibility and probe output,
and uploads them to
`gs://mshogi-experiments-216675633801/runs/msh-294/<build id>/`.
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
