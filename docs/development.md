# Development

How to build, test and check mShogi. The checks each change needs are in
[AGENTS.md](../AGENTS.md#checks). Desktop development is in
[desktop/README.md](../desktop/README.md).
Model and reasoning-setting recommendations are in
[agent selection](agent-selection.md). For computational research see the
[budget policy](../AGENTS.md#research-budgeting) and
[operating procedure](m5/experiments.md#planning-and-supervision).

## Setup

You need Git, Python 3.11 or later for check tooling, [rustup](https://rustup.rs/) and the host's native build tools:
the Xcode command-line tools on macOS, the MSVC C++ build tools on Windows, a C
compiler and linker on Linux.

```sh
git clone --branch main https://github.com/jweathers777/mShogi.git
cd mShogi
python3 tools/checks.py install-hooks
cargo build --workspace --locked
cargo run --locked --bin mshogi -- --help
```

`rust-toolchain.toml` pins stable Rust 1.99.1 with rustfmt and Clippy; the
workspace uses edition 2024. `.cargo/config.toml` builds every x86-64 target for
`x86-64-v3` (see the [design](design.md)). A `RUSTFLAGS` environment variable
replaces those flags, so do not set one for product or CI builds. A `cargo +toolchain` or rustup override takes
precedence over the pin, so check `rustc --version` when results differ.

## Workspace

The root is a virtual Cargo workspace. `desktop/src-tauri` is a separate
package outside it. The desktop wire generator is a separate development-only
package under `desktop/scripts/wire-types`.

| Crate | Role |
| --- | --- |
| `mshogi-core` | Rules, positions, histories and records of all six games |
| `mshogi-conformance` | Development-only conformance machinery for the fixtures; no rules |
| `mshogi-search` | Shared alpha-beta core and per-game search positions and evaluation |
| `mshogi-engine` | Shared internal protocol, retained engine session and process supervision |
| `mshogi-console` | The `mshogi` binary: shell, UCI and other adapters |
| `mshogi-runner` | `mshogi-match`: recorded and clocked engine matches and experiments |
| `mshogi-desktop-session` | Desktop session state between the rules and the UI |

Rules and search must not depend on UI, console I/O or Python. Product code
forbids `unsafe`; Clippy treats warnings as errors.

## Dependencies

`Cargo.lock` is committed, and builds, tests and lints use `--locked`. A new
dependency must serve the task, keep the rules and search boundary, and have a
reviewed license (the workspace uses MIT or Apache-2.0 dependencies). Say why in
the task. Use `cargo tree --workspace --locked --edges normal` to inspect the
graph. After `cargo fetch --locked`, builds and tests can run with `--offline`.

## Checks and Git hooks

Install the tracked hook once per clone with `python3 tools/checks.py install-hooks`.
It sets the local `core.hooksPath` to `.githooks`, which also works in linked
worktrees. It refuses to replace a different hook configuration or existing
local hooks; integrate those explicitly first. On Windows, `python` can be used
instead of `python3`. The hook supports either command.

The pre-commit hook checks staged whitespace and Python syntax. For Rust changes,
it checks formatting of affected packages, including the separate Tauri package.
It exports formatting inputs from the index to a temporary directory, so partial
staging is checked correctly and neither the index nor working files are changed.
A root manifest, toolchain or formatting configuration change checks all packages.
The hook performs no builds, tests or dependency installation. Cargo runs offline
and automatic toolchain installation is disabled; install the pinned formatter
during setup before committing Rust changes. There is no pre-push hook. Follow
the [push policy in AGENTS.md](../AGENTS.md#do-the-work). CI also checks
formatting, since local hooks can be bypassed or not installed.

Before integration, from any directory inside the checkout:

```sh
python3 tools/checks.py run --base origin/main --dry-run
python3 tools/checks.py run --base origin/main
```

The diff includes commits since the merge base, staged and unstaged changes, and
untracked files. Use an explicit earlier base when checking a change already on
`main`; an empty diff selects no product suites. A missing base is an error.
Markdown documentation and Backlog changes select no product suites; content,
links and task structure still need review. Python syntax checks do not import
scripts or create bytecode. Known script test directories are selected when their
Python code changes (strength, experiments and desktop scripts). Changes to the
Xiangqi tools or shared rules-check helper also run the local Xiangqi sentinels
on POSIX. Checks that require external oracles run separately using their
documented commands.

Rust changes select workspace formatting, Clippy and tests. Shared rules/engine/
desktop-session changes also select frontend checks. Frontend changes select
TypeScript and frontend tests. Tauri changes additionally select engine preparation
and host checks, including the verification feature. Install frontend dependencies
with `npm ci` in `desktop` before those checks and use the platform prerequisites
in the desktop guide. Changes to shared build configuration select broad checks.
Tooling changes select the check-policy and Git-hook tests.

CI and local runs use the same named suites and path policy. CI uses
`--ci --scripts-only` for the same Python syntax and script-test selection, based
on the event diff. To run a focused
suite explicitly, use `python3 tools/checks.py run --suite tooling`, or select
`rust-format`, `rust-lint`, `rust-test`, `search-smoke`, `frontend` or `host`.
Repeat `--suite` for several suites. `--dry-run` prints commands without executing
them. The command stops at the first failure. It does not replace rules evidence,
strength matches, platform CI or review required by AGENTS.md. Reuse valid results;
commits and pushes do not require another full run by themselves.

### Rules and search consistency

Edits to `mshogi-core`, `mshogi-search` or `mshogi-conformance` select checks
for both position representations. The local workspace test already runs the
ordinary cases. Routine CI runs the release search library (`search-smoke`)
and the native `rules-perft` suite. Changes confined to the fixture inputs
for these tests select the two suites directly.

| Game | Native perft and divide evidence | Search comparison |
| --- | --- | --- |
| Chess | `perft` corpus and ordered divides | Bitboard actions, castling rights, en passant, promotion, child state and undo |
| Standard Shogi | `shogi_legal` fixture totals and divides | Board and hands, drops, promotion choices and check evasions |
| Xiangqi | `xiangqi_board` hand-derived totals and divides | Cannon screens, horse legs, checks and complete legal actions |
| Tori Shogi | Core library tests for bounded local perft and divide | Drops, Swallow restrictions, promotion and forbidden root departures |
| Chu Shogi | Core library conformance fixtures for the remote-kings divide | Lion rights, complete compound routes, victims and royal captures |
| Tenjiku Shogi | Core library full-game perft and divide for Adams Modern and Muller | Both profiles' complete routes, promotion rights, burns and undo |

The search tests compare legal actions and resulting state against the rules,
including restored state after make/unmake. Full legal generation retains
all compound routes. Private search can group routes with identical successors
and approximate repetition inside the tree. The game decides root admission
and the actual outcome. See the [search position design](m5/shared-search-core.md).

Chess position, shared traversal and build configuration changes also select
`chess-deep-perft` locally and in routine CI. This runs the ignored native
divides and published deep bitboard totals in release mode. Run any of these
suites directly with `python3 tools/checks.py run --suite NAME`.

### Desktop wire types

Rust owns the desktop JSON contract. After a contract change, run
`npm --prefix desktop run wire:generate` and commit
[the declarations](../desktop/src/wire.generated.ts). The generator uses Syn
and Serde's derive metadata to read the source. Its [catalog](../desktop/scripts/wire-types/src/catalog.rs)
names the boundary types, the underlying declarations for custom serializers,
and their module names. The generator reads the Rust engine adapters’ associated
types and the rules profile ID methods. Update the catalog when a custom
serializer changes representation. Opaque actions
keep their wire spelling. The embedded canonical record payload stays opaque
to the UI.

[Session presentation types](../desktop/src/sessionTypes.ts) narrow the
generated envelope to the active game and the commands its controls expose.
The game menu owns the display names and order. `npm --prefix desktop run check`
checks freshness and compiles the UI and Rust fixture literals in one strict
TypeScript run. Its Rust build is limited to the small standalone generator.
Routine CI uses this frontend gate for changes to the UI, generator or shared
Rust contracts.

## CI

Pushes to any branch, and pull requests to `main`, run the
lightweight `Routine checks`; expensive steps run only for the changed areas.
The Rust and Desktop workflows also run on demand:

```sh
# Rust: suite=configuration|search|process|persistence|fixtures|full
#       platform=ubuntu-24.04|macos-15|windows-2022|all
gh workflow run rust.yml --ref main -f suite=process -f platform=all

# Desktop: operation=configuration|host|package, same platforms
gh workflow run desktop.yml --ref main -f operation=host -f platform=ubuntu-24.04
```

Use them for platform-sensitive changes on the affected systems. The process
suite includes the strength harness script tests and Rust subprocess tests. The full
three-platform `suite=full` and `operation=package` runs are for releases.
A skipped or configured-only job is not a pass.

## Rules verification tools

**Perft baseline.** `cargo run --release --locked -p mshogi-core --example
perft_baseline` times Chess perft to depth 4 on three reference positions and
asserts their independent totals. It measures a correctness tool, not search
speed.

**Sequences.** `cargo test -p mshogi-core --test sequences --locked` plays
fixed-seed legal sequences from every fixture start position with exact
reversal, FEN round trips and replay of saved regressions (in every test run).
Add `--release ... -- --ignored` for the deeper run.

**Chess differential.** `python tools/differential_chess.py --mshogi
target/release/mshogi` compares the real `mshogi shell` binary with pinned
python-chess: perft 2 at every start position, then legal sets, classification
and FEN at every ply of seeded playouts. Build the binary first with
`cargo build --release --locked --bin mshogi`. Options: `--seed`, `--playouts`,
`--plies`, `--perft-depth`; `--save FILE` writes disagreements as replayable
cases and `--fill FILE` adds oracle expectations. Add a failing case to
[sequence-regressions.json](../tests/fixtures/chess/sequence-regressions.json);
the Rust test replays it. python-chess (GPL-3.0-or-later) runs only as a
separate optional process and is never linked or shipped. See the
[fixture README](../tests/fixtures/chess/README.md).

Agreement in these runs is evidence about the sampled positions only. The
conformance rules are in [conformance-policy.md](testing/conformance-policy.md).
