// The UI narrows the shared Rust envelope to the payload for its active game.
import type * as Wire from "./wire.generated";

export type {
  AnalysisOperation, AnalysisState, ChessOutcome, ChessResult, Color, CompletedActionGeometry,
  DrawReason, EngineChoice, ExecutionObservation, MatchConclusion, MovementInspection,
  MovementInspectionQuery, PlayMode, ResourceFact, ResourceFailure, SyntheticCommand, TaggedSide,
  Telemetry, EngineClaim as Claim, MovesProjection as MovesPresentation, PresentedHand as HandPiece,
  PresentedPiece as GamePiece, PresentedSearchObservation as SearchView, PresentedSide as Side,
  SharedOpenToken as OpenToken,
} from "./wire.generated";

export type BoardChoice = Omit<Wire.PresentedChoice, "origin">;
export type InspectionContext = Pick<Wire.MovementInspection, "token" | "game" | "profile">;

// The synthetic strider offers no promotion or other completion dialog.
export type SyntheticSnapshot = Wire.SyntheticSnapshot & {
  choices: Array<Wire.SyntheticChoice & { completion: null }>;
};

type PayloadKey = Exclude<Extract<keyof Wire.SharedSnapshot, Wire.GameKind>, "chess">;
type Snapshot<K extends Wire.GameKind> = Wire.SharedSnapshot & {
  game: K;
  chess: K extends "chess" ? Wire.ChessPresentation : null;
} & { [P in Exclude<PayloadKey, K>]?: never }
  & Required<Pick<Wire.SharedSnapshot, Extract<K, PayloadKey>>>;
export type ChessSnapshot = Snapshot<"chess">;
export type ShogiSnapshot = Snapshot<"shogi">;
export type XiangqiSnapshot = Snapshot<"xiangqi">;
export type ToriSnapshot = Snapshot<"tori">;
export type ChuSnapshot = Snapshot<"chu">;
export type TenjikuSnapshot = Snapshot<"tenjiku"> & {
  profile: Wire.TenjikuProfile;
  tenjiku: Wire.TenjikuPresentation & { profile: Wire.TenjikuProfile };
};
export type GameSnapshot = { [K in Wire.GameKind]: K extends "tenjiku" ? TenjikuSnapshot : Snapshot<K> }[Wire.GameKind];

// SessionOperation carries an opaque JSON command. Only these rules commands
// have controls in the product. Board choices and resignation use dedicated operations.
export type GameCommand =
  | Extract<Wire.MatchCommandInput, { claim: unknown }>
  | Extract<Wire.ShogiGameCommand, { kind: "declare_entering_king" }>
  | Extract<Wire.XiangqiGameCommand | Wire.ChuGameCommand | Wire.TenjikuGameCommand,
      { kind: "offer_draw" | "accept_draw" | "decline_draw" | "claim_natural_count" }>;
export type Operation = Exclude<Wire.SessionOperation, { kind: "command" }>
  | (Extract<Wire.SessionOperation, { kind: "command" }> & { command: GameCommand });
export type DesktopCommand = Wire.SharedDesktopCommand & { operation: Operation };
