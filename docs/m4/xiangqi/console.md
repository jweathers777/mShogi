# Xiangqi diagnostic console

From the repository root:

```
cargo run --locked --bin mshogi -- --game xiangqi profile
cargo run --locked --bin mshogi -- --game xiangqi shell
```

The console uses `mshogi.xiangqi.wxf2018.v1`. The
[consumer contract](rules-consumer-contract.md) describes game authority.
See the [external protocol](protocol.md) for `--game xiangqi uci`.

## Commands and notation

`help` prints the actual commands. Example:

```
position startpos
show
legal
move a3a4 a6a5
history
undo 2
record print
record save /tmp/xiangqi-new.json
record load-file /tmp/xiangqi-new.json
quit
```

- Explicit `--game xiangqi` selects the console/profile. Chess remains the default;
  `--game xiangqi uci` selects the separate Xiangqi UCI adapter.
- Input is complete origin/destination `a0a1`: files a–i from Red's left,
  ranks 0–9 from Red's baseline. It has no promotion/drop/declaration fields.
  `show` prints rank 9 first, uppercase Red/lowercase Black piece letters and river;
  the board is 90 intersections. Diagnostic B means Elephant, N Horse; it does not
  rename the kinds or select an external dialect.
- `position [explicit|auto_valid_claims] startpos|fen <FEN>|json <root-JSON>`
  starts a new known-history segment. FEN counters/provenance are preserved;
  neither FEN nor a structural diagram can restore earlier repetition/claim
  history. The live-root validator rejects inadmissible diagrams.
- `fen`, `show`, `status`, `legal`, `history`, `warnings` inspect game state.
  Status preserves explicit conclusion/pending/fast-assessment data. History prints
  full game root provenance and event JSON, including same-ply warning/claim/
  conclusion events. `legal-local` is not permission to bypass game admission.
- `move <action>...` is one atomic batch: all game commands must admit and the
  final position and history replace the session after all actions admit.
  A failed batch does not change the current game.
- `eligibility red|black` is advisory. `claim`, `resign`, `offer-draw`,
  `accept-draw`, `decline-draw` submit actual game commands with the specified actor. Claims use
  claimant-specific history and can return an admitted rejection audit without
  a board action or penalty. Game admission checks the actor and context of each
  command.
- `undo [n]` reverses **game commands**, not arbitrary individual derived events.
  Claims, offers and resignation can consume a command while preserving board ply.
  Restored records retain undo across their entire known command history. Root
  automatic conclusions have no command handle. Runtime identity never rewinds.
- `perft <0..3>` / `divide <1..3>` are explicitly local legality diagnostics, ignoring
  match outcomes. Complete actions/counts remain rules-owned.

The [compact board diagram](../../console-presentation.md) uses one-character
cells separated by spaces and shows the river, files and ranks.

## Canonical Save/Load and bounds

`record print` emits `record <complete-canonical-envelope-JSON>`; save/load-file
uses the same wrapper. `record load-json` accepts it inline;
`load-file` reads it from a file. Neither has a byte limit (MSH-268). FEN-only or foreign-game restoration,
unknown/duplicate/missing/conflicting fields and forged derived history reject
before replacement.

`record save <path>` atomically publishes a fully written new file and refuses
existing files/symlinks, reusing the established no-overwrite console helper.
Failed saves preserve the existing file and complete session. No canonical
history/audit is discarded. Game records have no command, event or byte limit
(MSH-268).

`GameRecord::to_game_with_undo` uses rules-owned replay and retains the undo
handle for each complete command. `GameRecord::to_game` returns only the
replayed game. Warning and claim events are derived by the rules. Read the
admitted policy through `Game::claim_policy`.

Commands produce common tagged text/JSON on stdout, bounded escaped diagnostics
on stderr (`error: line N:`). Exit status 0 means success,1 any shell error,2 invalid
program arguments. Input lines have no byte limit.
Game admission, resource refusal, audited claim rejection and execution failure
remain distinct. Internal invariant failures are explicit; no result is invented.

## No-win assessment

```
nowin fast
```

`nowin fast` prints the scoped fast assessment of the current position;
`status` prints the same value. `unknown` is a fast miss, not a possible win or
a draw. There is no exact no-win analysis. This is not general practical WXF
completeness.
