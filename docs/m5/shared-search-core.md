# Shared search core

The game-independent classical search loop uses a private position for
each game. The rules library owns the real game and the adapter admits
a search choice against it.

## Structure

| Module (`crates/mshogi-search/src`) | Content | Game-specific |
|---|---|---|
| `alphabeta/mod.rs` | `SearchPosition` trait, `Searcher`: iterative deepening, aspiration, principal-variation alpha-beta, quiescence, null move, late-move reductions, check extension, shallow futility, move ordering, limits; margins scaled by the game's `MARGIN_UNIT`; optional first-ply quiescence check stage and root mate search | No |
| `alphabeta/mate.rs` | Mate search by continuous checks: df-pn over game-supplied checks and evasions, bucketed proof table, acyclic proof lines | No |
| `texel.rs`, `examples/support/texel.rs` | Shared Texel model trait and fitting tool (corpus format, K calibration, coordinate descent, validation and held-out checks) | No |
| `alphabeta/table.rs` | Transposition table: 16-byte entries, buckets of four, size in megabytes, generation aging | No |
| `chess_bitboard/` | Chess search position: bitboards, magic slider attacks, make/unmake in place, incremental hash, material, placement and phase, staged pseudo-legal generation, static exchange evaluation, repetition and fifty-move detection on the path | Chess |
| `chess_eval.rs` | Classical tapered evaluation on the bitboard position | Chess |
| `chess_engine.rs` | Adapter between an `AdjudicatedGame` and the core; owns the state that lasts for a game | Chess |
| `coordination.rs` | UCI worker for asynchronous stop, replacement and stale-result checks | Chess |
| `tori/position.rs` | Tori Shogi search position: 49-bit bitboards, hands, drops, compulsory promotion, the Swallow drop rules, repetition on the path | Tori |
| `tori/eval.rs` | Tori evaluation weights (Texel-fitted), feature layout and Texel model | Tori |
| `tori.rs` | Adapter between a Tori `Game` and the core | Tori |
| `shogi/position.rs` | Shogi position, hands, drops, promotion, history and classical evaluation | Shogi |
| `shogi.rs` | Shogi root/declaration and continuation adapter | Shogi |
| `xiangqi/position.rs` | Xiangqi board, movement, private history and classical evaluation | Xiangqi |
| `xiangqi.rs` | Xiangqi outcome, count-claim and continuation adapter | Xiangqi |
| `chu/position.rs`, `chu.rs` | Chu board, compound moves, Lion rights and adapter | Chu Shogi |
| `tenjiku/position.rs`, `tenjiku.rs` | Tenjiku board, ranked jumps, Demon effects, both profiles and adapter | Tenjiku Shogi |

The core contains no type of a specific game. `alphabeta/tests.rs` runs it on a
subtraction game, and all six target games use it through the same trait.

## Authority of the rules

The rules in `mshogi_core` decide the real game. Each adapter uses the rules
for the root outcome and command admission. The private tree can approximate
history-dependent scores under [A-03](../design.md#a-03-position-history-and-match-state).
The [development guide](../development.md#rules-and-search-consistency)
describes the checks that compare both position representations.

### Chess root and tree

- With work available, a concluded root returns the game outcome directly.
- Draw claims at the root come from `AdjudicatedGame::available_claims`.
  An adapter that accepts claims takes an available `AutoClaim` immediately
  and otherwise prefers an optional claim to a move scored at zero or below.
  UCI submits with optional root claims disabled.
- The adapter verifies the selected move against the rules' legal actions
  and checks root transitions for representation errors such as counter overflow.
- A zero-scored line can end with the claim the rules make available there.
  UCI emits only the board actions in its PV.

Inside the tree the search uses approximations, as classical engines do
(design A-03, owner clarification of 2026-11-13):

- The transposition table key is the board state: pieces, side to move,
  castling rights, and the en passant file only when a pawn attacks its target. An
  entry can serve a position that was reached through a different history.
- A position that occurs again on the search path is scored as a draw. A
  position from the game before the root is scored as a draw at its third
  occurrence.
- A halfmove counter of 100 is a draw unless the side to move is mated. At 99
  the side to move can claim with an intended quiet move, so its score is at
  least a draw.
- King against king, and king and one minor piece against king, are draws.

These private scores also apply to UCI search. Actual optional claims belong
to the match controller when its recorded policy permits them.

## State that lasts for a game

`ChessEngine` holds the transposition table and history statistics. UCI's
coordinator owns that engine on a worker thread. The serial internal engine
server calls the same search directly. Its host supervises the child process.

- `SearchCoordinator::new_game()` clears it. UCI calls this on `ucinewgame`.
- `SearchCoordinator::set_table_megabytes(n)` sets the table size. UCI exposes
  it as `setoption name Hash value N` (1 to 4096, default 64).
- The desktop can retain one engine process between requests. A timed
  same-game descendant can reuse prior search state. Explicit cancellation
  retires the process, so the next request starts with empty state.
- A fresh engine gives the same result for the same depth or node limit. A
  warm table changes node counts; that is intended.

MSH-179 (Clock and Session for All Games) extends this policy to all six games
and both Tenjiku profiles. Each adapter exposes caller-owned search state; one
server slot mechanism retains it only for timed, exact history continuations.
Fixed-limit requests use fresh state and leave the retained state unchanged.
The core owns clock allocation and iteration timing. Non-Chess adapters use
shared `RequestTime` accounting for setup and engine result work. Chess keeps
its earlier fixed search-time semantics. See the [protocol contract](../desktop/internal-execution-v4.md)
for the request and reply formats.

## Bounded ordering history

MSH-178 (Search Core History Scaling) caps the basic history at 65,536 `i32`
entries (256 KiB) and continuation history at 8,388,608 `i32` entries (32 MiB).
Their combined payload is at most **32.25 MiB**, independent of board size and
piece count. Vector descriptors and indexing metadata add a fixed amount.
This bound excludes the separately configured transposition table and move/PV
buffers. Killers, previous-move slots, static evaluations and excluded moves
have `MAX_PLY + 2` entries; they do not grow with the square of the slot count.

Tables that fit retain their complete dense index and the same update arithmetic.
This includes Chess, Tori, Shogi and Xiangqi. Chu uses the capped table. Above the cap, continuation history
mixes the previous and current slots separately into a fixed table. Basic history
uses the low 16 bits above its cap. Collisions share ordering statistics; they
cannot admit moves or decide game outcomes. Bonus, penalty, clear and basic
history decay remain unchanged. Continuation history is still kept between
searches and cleared at a new game. Sizing uses checked multiplication, so even
an extreme slot count cannot cause a quadratic allocation or integer overflow.
The trait requires a nonzero slot count and in-range move slots.

Payload for current adapters:

| Game | Slots | Basic bytes | Continuation bytes | Total bytes |
| --- | ---: | ---: | ---: | ---: |
| Chess | 768 | 3,072 | 2,359,296 | 2,362,368 |
| Tori Shogi | 882 | 3,528 | 3,111,696 | 3,115,224 |
| Shogi | 2,268 | 9,072 | 20,575,296 | 20,584,368 |
| Xiangqi | 1,260 | 5,040 | 6,350,400 | 6,355,440 |
| Chu Shogi | 12,096 | 48,384 | 33,554,432 | 33,602,816 |
| Tenjiku Shogi | 22,528 | 90,112 | 33,554,432 | 33,644,544 |

Chu uses side × 42 original-identity/promotion states × 144 destinations,
so original identity remains distinct even when movement faces agree. The
MSH-178 estimate used 29 movement faces; the cap accommodates the implemented
index without a core change. Tenjiku uses side × 44 movement faces × 256
destinations. Both use the same capped table.

## Acceptance of engine changes

Use the harness of MSH-163 (Engine Strength Test Harness), see
`strength-harness.md`. A change does not have to keep search output, node
counts or PVs. It must keep:

- `chess_bitboard::tests`: published perft counts, and random walks that compare
  legal moves, resulting positions, hashes and incremental state with the
  rules.
- `chess_engine::tests`: forced mates with exact distance, concluded roots,
  claim policy, repetition choice, limits and legality of each move.

## How to add a game

1. Write a search position for the game: the fastest board representation that
   fits it (bitboards for 64 squares, a 128-bit set for 81 or 90 squares, a
   multi-word set or an array board for larger boards).
2. Implement `SearchPosition` for it. The position owns its hash history, so it
   applies the game's own repetition and move-count rules in `rule_score` and
   `draw_claimable`. Drops are ordinary moves of the quiet or tactical stage.
3. Prove it against the game's rules with perft counts and random-walk
   comparison, as `chess_bitboard::tests` does.
4. Write an adapter like `chess_engine.rs` that takes root outcomes and special
   commands from the rules and checks the chosen move against them.

Do not add a search loop for a game. If a game needs a search behavior that the
core does not have, add it to the core behind a method of the trait.

## Tori Shogi on the core

MSH-165 (Tori Search Core Adoption) moved Tori Shogi to the core and removed
its private full-width minimax. The trait and the core did not change.

- The search position agrees with the Tori rules on perft counts and
  on random games: legal moves and drops, resulting boards and hands, check
  status, hash and move encoding (`tori/position_tests.rs`).
- Session authority: a concluded root returns its game conclusion. The chosen
  action must be in `Game::legal_actions`, which excludes the departures that
  the repetition rule forbids. The reported line is replayed in a private
  game and cut where that game refuses an action or concludes.
- The rule forbids a move that would create a third occurrence of a
  position. In search, that move scores as a loss for the mover. A second
  occurrence scores level if the earlier position is on the search path,
  including its root. Standard Shogi and Tori search back to the most recent
  capture, drop or search-only null move. This can miss a board-and-hand cycle
  that crosses a capture or drop. The rules use the complete history.
- Limits: depth 1 to 64 and at most 5,000,000 nodes. The desktop plays with
  300,000 nodes. Requests without a time budget start with an empty table
  and equal requests give equal results. Timed requests use the shared session
  policy above. The reported line has at
  most eight actions.
- Observations: the new search has the identities `mshogi.tori.shared-core.v1`
  and `mshogi.tori.material-placement.v1`. Its score is not the static value
  of the end of its line, so no exact score check applies to it. Observation
  admission accepts only the current identities (`mshogi-engine/src/adapter.rs`).
- Evaluation (MSH-206, Tori Evaluation Round) is linear in 148 Texel-tuned
  weights (`tori/eval.rs`): board and hand values, rank and column tables for
  each piece, Phoenix safety (own and attacked neighbors, enemy pieces near
  it, drop threats), Eagle and Quail mobility, and tempo. Board, hand and
  table terms are kept incrementally; Phoenix safety and mobility are computed
  per node. Exchange evaluation and move
  ordering use fixed piece values.

## Shogi on the core

MSH-180 (Shogi Search Core Adoption) replaces the private full-width Shogi
search. The core and its trait do not change. The private position uses an
81-square array with u128 piece sets, precomputed step attacks, ray attacks,
incremental material and board/hand hash, and reversible in-place updates.
All promotion choices and legal drops are generated, including Pawn-file,
dead-rank and Pawn-drop-mate restrictions. Perft and randomized differential
tests compare legal actions, resulting boards/hands, hashes and restoration
against the rules.

The adapter checks game root outcomes and entering-king declarations, admits
only a legal chosen action, and replays the reported line through a
private game. A refused or concluded continuation ends the reported
line. Rules remain the authority for actual play and saved history.

Private analysis uses these approximations:

- The table is keyed by board, hands and turn, without history or move count.
- A repeated position on the search path scores as a draw, or a loss for a
  side that checked on every move in the cycle. Pre-root history requires four
  occurrences. Search stops at the last capture, drop or null move. The
  game still recognizes fourfold repetitions across captures and drops.
- At 320 completed actions, the position is drawn unless it has no legal move,
  which takes priority. Null moves do not advance this count.
- Entering-king declarations are checked only at the root, not inside the tree.
- Quiescence includes captures and promotions; in check it searches all evasions.
  Since MSH-190 (Shogi Selectivity Round) the first quiescence ply also tries
  at most eight quiet checks that do not lose the moving piece; the stage does
  not recur. The rejected MSH-187 candidate had an unbounded version.
- The exchange test is a full swap-list SEE with board and hand values
  (MSH-190). Margins use `MARGIN_UNIT = 200`. Quiet ordering adds bonuses for
  checks and drops near the enemy king and a penalty for declining a Pawn,
  Bishop or Rook promotion. In check, only interposing drops are generated.
- A root df-pn mate search uses at most 1/8 of the budget; the alpha-beta
  result is preferred when its mate is no longer. Mate probes inside the tree
  were measured and rejected. See Shogi selectivity round.
- Evaluation (MSH-188, Shogi Evaluation Round) is linear in 133 Texel-tuned
  weights: board and hand values, rank tables, King placement, slider mobility
  and King safety. Static terms are incremental; mobility and King safety are
  computed per node. Fitting uses the shared Texel tool
  (`examples/support/texel.rs`, trait `texel::TexelModel`), which Chess also
  uses. See Shogi evaluation round.

Limits are depth 1–64 and at most 5,000,000 nodes. Desktop play and bare USI
`go` use 1,000 ms with those depth/node safety ceilings; a reported line has at
most eight actions. Explicit fixed-limit requests start with empty tables and
statistics. Timed internal and USI requests use the shared session policy above.
See the [USI adapter](../m4/usi.md) for clock and move-time controls. New game
and incompatible history reset retained state. The engine validates the game
history and the selected analysis target under the [internal protocol](../desktop/internal-execution-v4.md).

Timed Shogi requests also keep one legal root-order move available through
the shared `search_with_fallback` entry point. If time or the node safety
limit stops the first iteration, the result has a legal choice, depth zero, no
score, actual visited nodes and a one-move unsearched continuation. This includes
zero-node timed requests. Explicit cancellation suppresses fallback. Already
concluded roots return the engine result; declaration choices remain distinct.
Mandatory game root checks can exceed a minimum time budget. Fixed work
can return an incomplete result when the first iteration does not finish.

The identities are `mshogi.shogi.shared-core.v1` and
`mshogi.shogi.material-placement.v1`. Observation admission accepts only the
current identities; selective lines can extend beyond nominal depth.

## Xiangqi on the core

MSH-181 (Xiangqi Search Core Adoption) removes Xiangqi's private full-width
search. The core and trait are unchanged. A 90-square array and u128 piece
sets support blocked Horse legs, Elephant eyes and river restrictions, palace
moves, Cannon screens, Soldier river movement and facing Generals. Hash,
material and placement are updated in place. Existing independently specified
board fixtures and perft, randomized comparisons and history tests
verify the boundary.

Session authority stays at the root and the application boundary. A concluded
root reports its conclusion. A root with pending adjudication stays unscored.
The result carries the sound fast root assessment; an existential win
witness is not a forced-win score. A valid count
claim is chosen after a completed search if the move score is no better than
zero. The adapter never claims for the nonmoving player. The selected action
must be locally legal and must pass submission in a private copy. The
reported line is replayed by the rules library and ends at conclusion, pending adjudication
or a refused action. Resource failures on the chosen action remain errors.

Private approximations are explicit:

- The table uses board and turn, without conduct history or count-claim state.
- A search-path repetition is scored at its second occurrence; earlier game
  history needs three occurrences. A continuous checker loses; other cycles,
  including chase cycles, score as a draw. This does not replace the selected
  WXF warning, chase, exchange or fourth-occurrence rules.
- Captures and null moves bound the repetition scan. Non-board game events
  are not turns. Full game board history initializes the private position.
- No-legal-action loss, including unchecked stalemate, is tested before draw
  approximations. Bare Generals draw. No other no-win proof runs inside the
  tree. Count claims are game root options only.
- The exchange test is a one-step estimate. Evaluation uses material, Soldier
  advancement and centralization/development placement with a tempo bonus.
  It is not a rules adjudication or a learned evaluator.

Depth is 1–64 and nodes are bounded at 5,000,000. Desktop play uses depth
64 and 300,000 nodes. Bare UCI 0–9 `go` uses 1,000 ms, with a ceiling of
5,000,000 nodes. The reported line has at most eight actions.
Fixed-limit requests start with empty tables; timed requests use the shared
session policy above. The identities are `mshogi.xiangqi.shared-core.v1` and
`mshogi.xiangqi.material-placement.v1`.

## Chu Shogi on the core

MSH-182 (Chu Search Core Adoption) replaces Chu's private full-width loop.
The shared trait adds `generate_search`, which defaults to complete `generate`.
The core uses this hook at its two staged generation points. A 144-square byte
array and three-word occupancy sets support complete single- and double-landing moves. A compact
32-bit move retains both landings and optional promotion. In-place updates keep
material, placement, original identity, promotion, royal sets, Lion protection
and hash; a small undo record restores up to two captured pieces.

The position implements movement geometry and complete-action rules:
Lion jumps, double captures, igui and quiet returns; Soaring Eagle and Horned
Falcon special routes; optional promotion opportunities; defended-distance Lion
capture, qualifying intermediate victims, and next-turn Lion protection.
Public movement descriptors supply geometry facts. The private position
performs its own route generation and state updates. Rules fixtures, perft and
randomized action/result/hash/undo comparisons verify that boundary.

The adapter supplies the legal root list, including must-vary restrictions.
Game conclusions are reported exactly; a live root without board actions stays
unscored. A selected action must pass submission. The reported line is
replayed by the rules library and stops at a conclusion or refusal. A refusal of
the first action is an error. A one-action conclusion replaces the score of a
completed search iteration.

If a time or node limit stops the first iteration, the adapter uses the best
root move that search scored. If search scored no move, it uses the first
action in the game's ordered legal list. The result reports depth zero, no
score, the actual node count and only the selected move. Explicit cancellation
suppresses this fallback.

Private analysis remains separate from adjudication:

- The hash includes original identity, promotion, turn and active Lion rights,
  but not the complete known history or counters.
- Path repetition at the second occurrence scores zero; pre-root repetition
  requires a third occurrence. Captures and promotion bound the scan. This is
  not the same-sequence must-vary algorithm, and never declares a real
  draw. Game root admission and PV replay enforce that algorithm.
- Real compound passes remain legal complete moves. Null-move pruning is
  disabled. No Chess self-check filter is added.
- A threat means one admitted complete action can capture all surviving royals.
  Separate attacks on King and Prince do not become a one-action loss.
- Actual last-royal loss is terminal. The full finite immediate-mate
  procedure is not called at each private node. Game conclusions retain
  priority at the application boundary.
- A locally admitted complete action that can capture every opposing royal
  scores a win one action ahead. This cuts known losing replies without removing
  any legal move. The reported selective line can stop before that capture;
  an actual win still requires submission. Two separate royal attacks
  do not qualify for this shortcut.
- The private C08 material award counts only the narrow three-piece case,
  excluding dead unpromoted Pawn/Lance from that count while retaining their
  occupancy. The bare side can make an immediate royal-capture or equalizing
  reply. These reply probes use local admission, without full must-vary
  obligations, and do not run immediate-mate precedence. Game root
  conclusions and line replay remain authoritative. No general bare-royal draw
  or material-exhaustion draw is added.
- An internal position with no move scores zero as a private approximation;
  the game root still returns an unscored error, not a draw.
- Classical evaluation uses unchanged material values plus placement and tempo.
  Capture ordering accounts for both victims. It is not a game outcome.
- The exchange filter uses a bounded local material-recapture model. It counts
  both victims and promotion gain, and follows each capturing piece to its
  actual final square, including Lion return routes. Complete local admission
  enforces Lion rights. Each side may stop the exchange. This is not a full
  tactical proof: future checks are outside the exchange model, so a checking
  sacrifice can be undervalued. Actual royal loss, narrow material endings and
  unresolved work limits retain the move. The core bypasses the exchange filter
  when the current node is threatened. Equal recapture successors require equal board,
  turn, Lion rights and next target, not merely an equal hash. The filter changes
  private selective search only; full legal generation and game admission stay
  unchanged.
- Chu limits quiescence to eight additional plies, counted from each tactical
  search entry. The shared trait's default retains the existing absolute-ply
  limit for other games. Royal/material terminals and the one-action royal
  capture proof run before this horizon. Threatened nodes search all quiet
  evasions and do not stand pat before the horizon. At the horizon, a threatened
  position receives an uncertain zero estimate; other positions use static
  evaluation. This follows the existing absolute-ply horizon convention and
  never declares a draw. Long tactical chains can be missed.
- Bounded quiescence stores negative elapsed tactical depth in the table.
  A near-horizon result cannot replace a fresh tactical query: score cutoffs
  require sufficient stored depth. Quiescence entries do not replace a current
  main-search entry. Other games retain zero-depth quiescence entries.
- Search generation keeps one admitted complete route for each equal successor
  within a stage. Equality includes all piece identities and promotions, turn
  and active Lion rights. Game root restrictions apply before this reduction.
  Full `generate`, legal actions and perft retain every route. This avoids
  repeated analysis of equivalent Lion routes without changing actions.

Nominal depth is 1–64, with at most 5,000,000 nodes. Default play uses depth 64
and 300,000 nodes. A reported line contains at most eight complete actions.
Fixed-limit requests start a fresh searcher with a 16 MiB transposition table
and bounded history tables. Timed requests use the shared session policy above.
Current identities are `mshogi.chu.shared-core.v1` and
`mshogi.chu.material-placement.v1`.

## Tenjiku Shogi on the core

MSH-183 (Tenjiku Search Core Adoption) replaces the private full-width loop
with the same shared searcher. No Tenjiku branch is added to the core. Chu
and Tenjiku share a small fixed-word square-set implementation. Tenjiku uses
four words for 256 squares, with cached owner, royal and Fire Demon sets.
The board retains original identities, base pieces, promotion and refusal
rights. A 32-bit move retains up to three landings or a stationary igui action.
An undo record has a count and space for twelve changed squares: the source,
three landings and eight burn neighbours. It restores captures, mover death,
promotion rights, material, placement and both hashes.

Search uses the same single-landing geometry check for candidate moves and attack
tests. Each profile has one table per movement face, indexed by file and rank
displacement from the mover's perspective. A step or direct jump needs only a
lookup. For a ray, search scans the intervening squares in the indicated
direction. A ranked general can jump lower ranks to capture. After a jump,
Adams requires a lower-ranked victim. Muller permits any nonroyal enemy.
A Heavenly Tetrarch ray skips its adjacent square. Its sideways travel stops
at distance three, and only Muller permits vertical rays. To capture an
adjacent enemy, the Tetrarch uses a stationary igui action.

Lion and Lion Hawk routes record both actual landings and can capture twice
or return to the source. The Horned Falcon and Soaring Eagle use restricted
directions. Muller's Free Eagle can take two diagonal steps. For the Fire
Demon and Vice General, generation follows up to three adjacent steps and
stops a route at its first capture. On a complete route, search applies
landing captures and checks the final square for surviving enemy Demons.
Adams lets a moving Demon burn adjacent enemy non-Demons before it dies.
Muller suppresses its burn if it dies. Only survivors promote. A newly
promoted Demon gains its aura for later turns.

The attack test uses geometry to find pieces that could remove a royal.
It then applies complete moves, including captures and burns, to prove that
all enemy royals disappear and an own royal survives. Tests compare complete
actions and successor states with the rules for both profiles.
See the [Tenjiku rules profile](../m4/tenjiku/profile.md).

The adapter obtains exact game root conclusions and legal actions, including
repetition admission. It checks the selected action and replays the reported
line through submission. A refused first action is an error; a later
refusal clips the line. A first-action conclusion replaces the score of a
completed search iteration. The depth-zero fallback follows the same policy
as Chu, using the selected Tenjiku profile's legal action list.

Private analysis has these limits:

- The search hash includes profile, turn, original identities, promotion and
  refusal rights, but omits full history and counters. The repetition hash
  omits physical piece IDs and refusal rights, but retains original kind and
  promotion, as game board repetition does. Known board actions are replayed
  once to seed that history. A private
  repeated board scores zero; it does not declare a draw. Tenjiku
  forbids the first known recurrence, not Chu's same-sequence must-vary rule.
- Complete loss of both royal sets scores zero. A one-action win shortcut
  requires a complete local action that removes every enemy royal while an
  own royal survives. Separate attacks on two royals do not suffice.
- The bare-royal calculation uses Tenjiku's local pending reply: capture all
  enemy royals or equalize to two bare royals. It does not use Chu's narrow
  material award or dead-piece exclusion. These private replies do not apply
  full game history admission. Game root and replay remain authoritative.
- No Chess self-check filter or Chu protected-Lion rule is added. Null-move
  pruning is disabled. An internal position with no move scores zero; a live
  game root without board actions remains an unscored error.
- Both profiles share the classical Texel-fitted face values, four placement
  coefficients and side-to-move tempo. Search maintains these material and
  placement totals through moves and undo. Adams also rewards open space
  ahead of each current Fire Demon, Great General and Vice General. On each
  of the three forward rays, the evaluator counts up to three consecutive
  empty squares at 32 points each. A piece or board edge ends the count.
  Search margins use the 100-point Pawn value. Captured pieces leave the board. Tactical ordering uses the full material gain and the value of the
  moving piece. The gain includes all direct and burn victims, promotion
  and mover suicide.
  The exchange filter follows complete local recaptures of the last mover,
  including off-target Demon burns. It permits either side to stop. This is
  a material heuristic, not proof against future checks or other sacrifices.
  It retains uncertain royal/material endings and exhausted work. Each query
  allows eight recapture levels, 63 projections, 2,048 generated routes and
  4,096 geometry probes. The core bypasses this filter at threatened nodes.
- Quiescence uses a four-ply bound and the shared signed tactical table depth.
  Before the horizon it searches quiet evasions when threatened. At the
  horizon a threatened position receives an uncertain zero estimate; other
  positions use static evaluation. This does not establish an engine result.
  Longer exchanges, repeated threats and delayed burn effects can be missed.
  The initial eight-ply setting exhausted even 100,000 nodes before completing
  an iteration on an ordinary game position. The shorter bound controls that
  cost. Both profiles omit the optional quiet-check stage. At normal search
  nodes they use the shared table move, killers, history and continuation
  scores to order quiet moves.
- Both profiles use royal capture and bare-royal outcomes. A side may leave
  its royal exposed. The shared df-pn solver requires a checked defender
  with no legal reply and excludes positions decided by a rule score. Its
  mate condition does not cover these wins.
- Search generation retains one route for each exactly equal successor in
  each stage. Equality includes every cell's original identity and rights;
  turn and profile are fixed within a stage. Game root admission precedes
  this reduction. Full legal generation and perft retain all complete routes.

Nominal depth is 1–64, with at most 5,000,000 nodes and eight reported actions.
Default play uses depth 64 and 50,000 nodes, selected from fixed-root cost
and completion measurements in both profiles.
Fixed-limit requests create a fresh 16 MiB transposition table. The 22,528 history
slots use 90,112 bytes of basic history and the capped 32 MiB continuation
table. Timed requests use the shared session policy above. Current identities are `mshogi.tenjiku.shared-core.v1` and
`mshogi.tenjiku.material-placement.v1`.

## Shared search position duties

Drops are quiet moves unless the game classifies them as tactical. A game
supplies its no-move score and any applicable draw claims. A game can
restrict root moves using its known history, as Tori does for forbidden
repetition departures.

## Present limits

- MSH-166 (Search Selectivity Completion) adds reverse futility, razoring,
  late-move pruning, internal iterative reduction, singular extensions and an
  improving modifier to the shared core for Chess and Tori. The combined set
  uses private static pruning. The rules library decides root outcomes.
  Low-material LMR is enabled.
- MSH-167 (Engine Time Management) adds shared clock allocation and adaptive
  soft targets with a hard response budget. Chess UCI uses this policy for
  game-clock requests. Fixed move-time requests use a per-search hard budget.
- All six games support time budgets and retained state through the internal
  protocol. Desktop play uses one second per Chess and Standard Shogi search.
  Xiangqi, Tori, Chu and Tenjiku use fixed depth and node limits.
- Search margins scale with the game's material unit. Standard Shogi and
  Tori use 200. Chess, Xiangqi, Chu and Tenjiku use 100. Standard Shogi,
  Tori and Xiangqi enable both the bounded quiescence check stage and the
  shared root mate search.
- The search is single-threaded.
