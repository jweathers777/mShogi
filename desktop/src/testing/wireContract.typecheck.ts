// These negative cases complement the positive, Rust-serialized fixture literals.
import type { ChessSnapshot, GameCommand, ToriSnapshot } from "../sessionTypes";
import type { MatchCommand, SessionOperation, WorkLimits } from "../wire.generated";

type Assert<T extends true> = T;
type Rejected<Candidate, Contract> = Candidate extends Contract ? false : true;
type ClaimWithoutIntention = { claim: { reason: "threefold" } };

export type CommandAndSnapshotChecks = [
  Assert<ClaimWithoutIntention extends GameCommand ? true : false>,
  Assert<Rejected<ClaimWithoutIntention, MatchCommand>>,
  Assert<Rejected<{ kind: "replace"; record: never; human: never }, SessionOperation>>,
  Assert<Rejected<Omit<ChessSnapshot, "tori"> & { tori: ToriSnapshot["tori"] }, ChessSnapshot>>,
  Assert<Rejected<{ depth: 1; nodes: 1; time_ms: null }, WorkLimits>>,
];
