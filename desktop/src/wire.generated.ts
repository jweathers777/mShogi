// Generated from Rust. Run the wire-types tool described in docs/development.md.

export const rulesProfiles = {
  ChessMatchV1: "mshogi.chess.match.v1",
  ShogiCsa36V1: "mshogi.shogi.csa36.v1",
  XiangqiWxf2018V1: "mshogi.xiangqi.wxf2018.v1",
  ToriModernV1: "mshogi.tori.modern.v1",
  ChuJcsa2019V1: "mshogi.chu.jcsa2019.v1",
  TenjikuAdamsModernV1: "mshogi.tenjiku.adams1999-modern.v1",
  TenjikuMullerCompletedV1: "mshogi.tenjiku.muller-completed.v1",
} as const;

export type AnalysisOperation = { depth: number; nodes: number };

export type AnalysisPhase = "idle"
  | "thinking"
  | "complete"
  | "incomplete"
  | "cancelled"
  | "failed";

export type AnalysisState = {
  status: AnalysisPhase;
  target: ExecutionTarget | null;
  operation: AnalysisOperation | null;
  context: ExecutionContext | null;
  result: ChessResult | null;
  message: string | null;
};

export type BoardDescriptor = {
  intersections?: IntersectionTopology;
  files: Array<string>;
  ranks: Array<string>;
  label: string;
  initial_focus: string;
};

export type BoardPiece = {
  square: string;
  color: Color;
  kind: string;
  label: string;
};

export type CanonicalRecord = { envelope_version: number; game_kind: GameKind; payload: unknown };

export type CapacityPhase = "available"
  | "checking"
  | "paused";

export type CapacityState = {
  id: number;
  status: CapacityPhase;
  message: string | null;
  resource: ResourceFailure | null;
};

export type CapturedPiece = {
  square: string;
  owner: TaggedSide;
  original_kind: string;
  movement_face: string;
  promoted: boolean;
};

export type ChessOutcome = { checkmate: { winner: Color } }
  | { draw: DrawReason };

export type ChessPresentation = {
  claims: Array<EngineClaim>;
  live_conclusion: MatchConclusion | null;
  selected_conclusion: MatchConclusion | null;
  in_check: boolean;
  analysis: AnalysisState;
  last_engine_result: ChessResult | null;
  last_engine_turn: Color | null;
  searched_version: number | null;
};

export type ChessResult = { kind: "move"; action: string; telemetry: Telemetry }
  | { kind: "claim"; claim: EngineClaim; telemetry: Telemetry }
  | { kind: "finished"; outcome: ChessOutcome; telemetry: Telemetry }
  | { kind: "incomplete"; telemetry: Telemetry }
  | { kind: "failure"; failure: EngineFailure };

export type ChoiceOrigin = { kind: "intersection"; point: string }
  | { kind: "board"; square: string }
  | { kind: "hand"; owner: string; piece_kind: string };

export type ChuAction = { from: [number, number]; route: Array<[number, number]>; promote: boolean };

export type ChuBase = "P"
  | "GB"
  | "L"
  | "RC"
  | "Cu"
  | "Si"
  | "G"
  | "FL"
  | "BT"
  | "DE"
  | "K"
  | "Ki"
  | "Ph"
  | "SM"
  | "VM"
  | "R"
  | "B"
  | "DH"
  | "DK"
  | "Ln"
  | "FK";

export type ChuCapture = { square: [number, number]; piece: ChuPiece };

export type ChuConclusion = { kind: "royal_capture"; winner: ChuSide }
  | { kind: "mate"; winner: ChuSide }
  | { kind: "material"; winner: ChuSide }
  | { kind: "resignation"; winner: ChuSide }
  | { kind: "agreed_draw" };

export type ChuEffects = {
  actor: ChuSide;
  action: ChuAction;
  mover_before: ChuPiece;
  mover_after: ChuPiece;
  captures: Array<ChuCapture>;
  quiet_return: boolean;
  protection_before: ChuLionProtection;
  protection_after: ChuLionProtection;
};

export type ChuFace = "Pawn"
  | "GoBetween"
  | "Lance"
  | "ReverseChariot"
  | "Copper"
  | "Silver"
  | "Gold"
  | "Leopard"
  | "Tiger"
  | "Elephant"
  | "King"
  | "Kirin"
  | "Phoenix"
  | "SideMover"
  | "VerticalMover"
  | "Rook"
  | "Bishop"
  | "DragonHorse"
  | "DragonKing"
  | "Lion"
  | "FreeKing"
  | "WhiteHorse"
  | "Whale"
  | "FlyingStag"
  | "Prince"
  | "FlyingOx"
  | "FreeBoar"
  | "SoaringEagle"
  | "HornedFalcon";

export type ChuGameCommand = { kind: "play"; action: ChuAction }
  | { kind: "resign" }
  | { kind: "offer_draw" }
  | { kind: "accept_draw" }
  | { kind: "decline_draw" };

export type ChuHistory = {
  event_index: number;
  board_ply: number;
  declared_total_plies: string;
  identities: Array<ChuPieceIdentity>;
  royals: Array<ChuRoyal>;
  capture_all_royals_threat: [boolean | null, boolean | null];
  threat_diagnostics: Array<string>;
  lion_rights: ChuLionProtection;
  occurrences: Array<number>;
  obligations: Array<ChuObligation>;
  conclusion: ChuConclusion | null;
  draw_offer: ChuSide | null;
  last_effects: ChuEffects | null;
};

export type ChuLionProtection = { owner: ChuSide | null; squares: Array<[number, number]> };

export type ChuObligation = {
  occurrences: [number, number, number];
  progress: number;
  responsible_sides: Array<ChuSide>;
  category: ChuResponsibility;
  closing_mover: ChuSide;
};

export type ChuPiece = { side: ChuSide; base: ChuBase; promoted: boolean };

export type ChuPieceIdentity = { square: string; piece: ChuPiece; face: ChuFace };

export type ChuPresentation = {
  root: ChuRootMetadata;
  declared_root_plies: string;
  earlier_history_unknown: boolean;
  historical_reachability_proven: boolean;
  selected: ChuHistory;
  live: ChuHistory;
  execution_supported: boolean;
};

export type ChuResponsibility = "first_quiet_return_mover"
  | "sole_continuous_checker"
  | "continuous_checkers"
  | "sole_attacker"
  | "side_to_move_fallback";

export type ChuResult = { kind: "choice"; choice: ChuAction; telemetry: ChuTelemetry }
  | { kind: "finished"; conclusion: ChuConclusion; telemetry: ChuTelemetry }
  | { kind: "incomplete"; telemetry: ChuTelemetry };

export type ChuRootKind = "standard"
  | "diagram"
  | "imported";

export type ChuRootMetadata = { kind: ChuRootKind; source: string | null; declared_completed_plies: number };

export type ChuRoyal = { identity: ChuPieceIdentity; local_capture_threat: boolean };

export type ChuSide = "sente"
  | "gote";

export type ChuTelemetry = {
  evaluator_id: string;
  search_id: string;
  perspective: ChuSide;
  score: number | null;
  completed_depth: number;
  nodes: number;
  principal_variation: Array<ChuAction>;
  status: StopReason;
};

export type Color = "white"
  | "black";

export type CommandCapabilities = {
  board_action: boolean;
  drops: boolean;
  promotion: boolean;
  take_back: boolean;
  undo: boolean;
  engine_turn: boolean;
  move_analysis: boolean;
  claims: boolean;
  declaration: boolean;
  resign: boolean;
  hands: boolean;
  history: boolean;
  save: boolean;
};

export type CompletedActionGeometry = {
  action: string;
  event_index: number;
  origin: ChoiceOrigin;
  steps: Array<string>;
  ordered_effects?: OrderedActionEffects;
  effects: Array<MoveEffect>;
  captures?: Array<CapturedPiece>;
};

export type Completion = { label: string; glyph: string | null };

export type DeclarationAdvice = {
  actor: PresentedSide;
  eligible: boolean;
  own_turn: boolean;
  king_in_camp: boolean;
  camp_pieces: number;
  points: number;
  required_points: number;
  not_in_check: boolean;
};

export type DrawClaim = "threefold"
  | "fifty_move";

export type DrawReason = "stalemate"
  | "dead_position"
  | "fivefold"
  | "seventy_five_move"
  | { claimed: DrawClaim };

export type EngineChoice = { kind: "move"; action: string }
  | { kind: "claim"; claim: EngineClaim };

export type EngineClaim = { actor: Color; reason: DrawClaim; intended: string | null };

export type EngineFailure = { kind: FailureKind; message: string };

export type EnginePhase = "idle"
  | "thinking"
  | "paused"
  | "cancelled"
  | "failed"
  | "incomplete";

export type ExecutionContext = {
  chess_model?: string;
  purpose: ExecutionPurpose;
  request_id: number;
  session_version: number;
  game: CanonicalRecord;
  limits: WorkLimits;
};

export type ExecutionObservation = { schema_version: number; context: ExecutionContext; result: ExecutionResult };

export type ExecutionPurpose = { kind: "engine_turn" }
  | { kind: "move_analysis"; target: ExecutionTarget };

export type ExecutionResult = { kind: "tenjiku"; result: TenjikuResult }
  | { kind: "chu"; result: ChuResult }
  | { kind: "tori"; result: ToriResult }
  | { kind: "chess"; result: ChessResult }
  | { kind: "shogi"; result: ShogiResult }
  | { kind: "xiangqi"; result: XiangqiResult }
  | { kind: "failure"; failure: EngineFailure };

export type ExecutionTarget = {
  selection_id: number;
  event_index: number;
  board_ply: number;
  session_version: number;
  label: string;
  turn: TaggedSide;
};

export type FailureKind = "invalid_request"
  | "search"
  | "start"
  | "io"
  | "unexpected_exit"
  | "malformed_response"
  | "missing_response"
  | "timeout"
  | "context_mismatch"
  | "cleanup";

export type GameKind = "chess"
  | "shogi"
  | "xiangqi"
  | "tori"
  | "chu"
  | "tenjiku";

export type GameSettings<S> = {
  chess_model?: string;
  play_mode: PlayMode;
  orientation: S;
  analysis_defaults: AnalysisOperation;
};

export type IntersectionTopology = { points: Array<string>; river_between_ranks: [number, number]; palaces: Array<Palace> };

export type IoPhase = "idle"
  | "saving"
  | "opening"
  | "viewing"
  | "complete"
  | "failed";

export type IoState = {
  id: number;
  phase: IoPhase;
  message: string | null;
  resource: ResourceFailure | null;
};

export type MatchCommand = "start"
  | { move: string }
  | { claim: { reason: DrawClaim; intended: string | null } }
  | { resign: { witness: Array<string> | null } }
  | "offer_draw"
  | "accept_draw"
  | "decline_draw"
  | { observe: { witness: Array<string> | null } };

export type MatchCommandInput = "start"
  | { move: string }
  | { claim: { reason: DrawClaim; intended?: string | null } }
  | { resign: { witness?: Array<string> | null } }
  | "offer_draw"
  | "accept_draw"
  | "decline_draw"
  | { observe: { witness?: Array<string> | null } };

export type MatchConclusion = { chess: ChessOutcome }
  | { win: { winner: Color; trigger: TerminationTrigger } }
  | { draw: { trigger: TerminationTrigger | null } }
  | { unresolved: { actor: Color; trigger: TerminationTrigger } };

export type MatchEvent = { request: MatchRequest; reply: MatchReply };

export type MatchRecord = {
  schema_version: number;
  rules_profile: string;
  initial_record_json: string;
  time_control: TimeControl;
  events: Array<MatchEvent>;
};

export type MatchRejectCode = "game_over"
  | "wrong_version"
  | "wrong_actor"
  | "not_started"
  | "already_started"
  | "invalid_claim"
  | "invalid_move"
  | "no_offer"
  | "offer_pending"
  | "offer_too_early"
  | "invalid_witness"
  | "nonmonotonic_time"
  | "clock_overflow";

export type MatchRejection = { code: MatchRejectCode; detail: string };

export type MatchReply = {
  version: number;
  remaining_ns: [number, number] | null;
  active: Color | null;
  conclusion: MatchConclusion | null;
  rejection: MatchRejection | null;
};

export type MatchRequest = {
  at_ns: number;
  version: number;
  actor: Color;
  command: MatchCommand;
};

export type MoveEffect = { from: string; to: string };

export type MovementInspection = {
  token: SessionToken;
  game: GameKind;
  profile?: RulesProfile;
  origin: string;
  side: PresentedSide;
  label: string;
  choices: Array<PresentedChoice>;
  read_only: boolean;
};

export type MovementInspectionQuery = { expected: SessionToken; origin: string };

export type MovesProjection = { root: MovesRoot; entries: Array<PresentedMove>; last_action: CompletedActionGeometry | null };

export type MovesRoot = { label: string; numbering: string };

export type NoPending = never;

export type OrderedActionEffects = { kind: "tenjiku"; stationary_target: string | null; phases: Array<TenjikuEffectPhase> };

export type Orientation = { side: PresentedSide; files: Array<string>; ranks: Array<string> };

export type Palace = { side: PresentedSide; points: Array<string>; diagonals: Array<Array<string>> };

export type PlayMode = "human_engine"
  | "two_humans";

export type PresentedChoice = {
  origin: ChoiceOrigin;
  action: string;
  from: string;
  steps: Array<string>;
  tenjiku?: TenjikuChoiceShape;
  completion: Completion | null;
};

export type PresentedEvent = { index: number; board_ply: number; label: string };

export type PresentedHand = {
  origin: string;
  owner: string;
  kind: string;
  count: number;
  text: string;
  label: string;
};

export type PresentedMove = {
  event_index: number;
  board_ply: number;
  number: number;
  column: number;
  notation: string;
  effects_description?: string;
  action: string;
  command_start: number;
  command_end: number;
};

export type PresentedObservation = { observation: ExecutionObservation; application_error: string | null; historical: boolean };

export type PresentedPiece = {
  square: string;
  owner: string;
  kind: string;
  promoted: boolean;
  text: string;
  label: string;
};

export type PresentedSearchObservation = {
  observation_index: number;
  purpose: string;
  event_index: number;
  board_ply: number;
  perspective: string;
  engine: string;
  score: string | null;
  completed_depth: number | null;
  selective_depth?: number;
  nodes: number | null;
  variation: Array<string>;
  status: string;
  historical: boolean;
  selected: boolean;
};

export type PresentedSide = {
  id: TaggedSide;
  key: string;
  label: string;
  first_mover: boolean;
};

export type PresentedStatus = { concluded: boolean; label: string; score_half_points: [number, number] | null };

export type ResourceCategory = "game_root_bytes"
  | "identity_headroom"
  | "validation_budget"
  | "unknown";

export type ResourceFact = {
  category: ResourceCategory;
  measurement: ResourceMeasurement;
  count: number | null;
  reserved: number | null;
  limit: number | null;
  scope: ResourceScope | null;
  unit: ResourceUnit | null;
};

export type ResourceFailure = { fact: ResourceFact; diagnostic: string };

export type ResourceMeasurement = "accepted"
  | "candidate"
  | "unknown";

export type ResourceScope = "application"
  | "chess"
  | "shogi"
  | "xiangqi"
  | "tori"
  | "chu"
  | "tenjiku";

export type ResourceUnit = "identities"
  | "milliseconds";

export type RulesProfile = (typeof rulesProfiles)[keyof typeof rulesProfiles];

export type SessionOperation = { kind: "play"; action: string }
  | { kind: "command"; command: unknown }
  | { kind: "preferences"; settings: GameSettings<TaggedSide> }
  | { kind: "resign" }
  | { kind: "undo" }
  | { kind: "take_back" }
  | { kind: "inspect"; event_index: number }
  | { kind: "return_live" }
  | { kind: "analyze"; operation: AnalysisOperation }
  | { kind: "cancel" }
  | { kind: "resume" }
  | { kind: "retry" };

export type SessionToken = {
  document: number;
  version: number;
  revision: number;
  selection: number;
};

export type SharedDesktopCommand = { expected: SessionToken; game: GameKind; operation: SessionOperation };

export type SharedDocumentState = {
  revision: number;
  dirty: boolean;
  path: string | null;
  settings: GameSettings<TaggedSide>;
};

export type SharedOpenToken = { document: number; version: number; document_revision: number };

export type SharedSnapshot = {
  moves: MovesProjection;
  xiangqi?: XiangqiPresentation;
  tori?: ToriPresentation;
  chu?: ChuPresentation;
  tenjiku?: TenjikuPresentation;
  open_token: SharedOpenToken;
  document: SharedDocumentState;
  io: IoState;
  capacity: CapacityState;
  token: SessionToken;
  game: GameKind;
  profile: RulesProfile;
  edition: string;
  play_mode: PlayMode;
  local_actor: PresentedSide;
  human: PresentedSide;
  turn: PresentedSide;
  sides: Array<PresentedSide>;
  board: BoardDescriptor;
  orientations: Array<Orientation>;
  pieces: Array<PresentedPiece>;
  hands: Array<PresentedHand>;
  choices: Array<PresentedChoice>;
  capabilities: CommandCapabilities;
  status: PresentedStatus;
  events: Array<PresentedEvent>;
  event_index: number;
  board_ply: number;
  play_limits: WorkLimits;
  historical: boolean;
  paused: boolean;
  close_requires_save: boolean;
  phase: EnginePhase;
  execution_purpose: string | null;
  diagnostic: string | null;
  declaration_advice: Array<DeclarationAdvice>;
  context: CanonicalRecord;
  analysis: PresentedObservation | null;
  observations: Array<PresentedObservation>;
  search_observations: Array<PresentedSearchObservation>;
  score_meaning: string;
  chess: ChessPresentation | null;
  chess_match: MatchRecord | null;
};

export type ShogiChoice = { kind: "move"; action: string }
  | { kind: "declare"; actor: ShogiSide };

export type ShogiConclusion = { kind: "no_legal_action"; winner: ShogiSide; in_check: boolean }
  | {
  kind: "continuous_check";
  winner: ShogiSide;
  first: number;
  fourth: number;
}
  | { kind: "resignation"; winner: ShogiSide }
  | { kind: "entering_king"; winner: ShogiSide }
  | { kind: "false_declaration"; winner: ShogiSide }
  | { kind: "fourfold"; first: number; fourth: number }
  | { kind: "length" };

export type ShogiGameCommand = { kind: "play"; action: string }
  | { kind: "resign" }
  | { kind: "declare_entering_king" };

export type ShogiResult = { kind: "choice"; choice: ShogiChoice; telemetry: ShogiTelemetry }
  | { kind: "finished"; conclusion: ShogiConclusion; telemetry: ShogiTelemetry }
  | { kind: "incomplete"; telemetry: ShogiTelemetry };

export type ShogiSide = "sente"
  | "gote";

export type ShogiTelemetry = {
  evaluator_id: string;
  search_id: string;
  perspective: ShogiSide;
  score: number | null;
  completed_depth: number;
  nodes: number;
  principal_variation: Array<ShogiChoice>;
  status: StopReason;
};

export type StopReason = "complete"
  | "node_limit"
  | "stopped"
  | "unresolved";

export type SyntheticChoice = {
  action: string;
  from: string;
  steps: Array<string>;
  completion: string | null;
};

export type SyntheticCommand = { kind: "play"; version: number; action: string }
  | { kind: "reset"; version: number };

export type SyntheticGeometry = {
  files: Array<string>;
  ranks: Array<string>;
  label: string;
  initial_focus: string;
};

export type SyntheticRecord = {
  schema_version: number;
  rules_profile: string;
  initial_fixture: string;
  actions: Array<string>;
};

export type SyntheticSnapshot = {
  last_action: CompletedActionGeometry | null;
  profile: string;
  version: number;
  geometry: SyntheticGeometry;
  pieces: Array<BoardPiece>;
  choices: Array<SyntheticChoice>;
  record: SyntheticRecord;
  complete: boolean;
};

export type TaggedSide = (WireSide & { game_kind: "chess"; side: Color })
  | (WireSide & { game_kind: "shogi"; side: ShogiSide })
  | (WireSide & { game_kind: "xiangqi"; side: XiangqiSide })
  | (WireSide & { game_kind: "tori"; side: ToriSide })
  | (WireSide & { game_kind: "chu"; side: ChuSide })
  | (WireSide & { game_kind: "tenjiku"; side: TenjikuSide });

export type Telemetry = {
  chess_model?: string;
  score: number | null;
  completed_depth: number;
  selective_depth: number;
  nodes: number;
  principal_variation: Array<EngineChoice>;
  status: StopReason;
};

export type TenjikuAction = {
  kind: TenjikuActionKind;
  from: [number, number];
  route: Array<[number, number]>;
  promote: boolean;
  target?: [number, number];
};

export type TenjikuActionKind = "travel"
  | "igui";

export type TenjikuCapture = { square: [number, number]; piece: TenjikuPiece };

export type TenjikuChoiceShape = { kind: "travel"; route: Array<string> }
  | { kind: "stationary_capture"; target: string };

export type TenjikuConclusion = { kind: "royal_capture"; winner: TenjikuSide }
  | { kind: "simultaneous_royal_loss" }
  | { kind: "bare_royal_loss"; winner: TenjikuSide }
  | { kind: "both_bare_royals" }
  | { kind: "resignation"; winner: TenjikuSide }
  | { kind: "agreement" };

export type TenjikuEffectPhase = { phase: "capture"; victim: TenjikuEffectPiece }
  | { phase: "burn"; victims: Array<TenjikuEffectPiece> }
  | { phase: "mover_dies"; mover: TenjikuEffectPiece }
  | { phase: "promotion"; before: TenjikuEffectPiece; after: TenjikuEffectPiece };

export type TenjikuEffectPiece = { square: string; piece: TenjikuPiece; face: string };

export type TenjikuEffects = {
  actor: TenjikuSide;
  action: TenjikuAction;
  mover_before: TenjikuPiece;
  mover_after: TenjikuPiece | null;
  phases: Array<TenjikuRulesEffectPhase>;
};

export type TenjikuGameCommand = { kind: "play"; action: TenjikuAction }
  | { kind: "resign" }
  | { kind: "offer_draw" }
  | { kind: "accept_draw" }
  | { kind: "decline_draw" };

export type TenjikuHistory = {
  event_index: number;
  board_ply: number;
  declared_total_plies: string;
  identities: Array<TenjikuPieceIdentity>;
  royals: Array<TenjikuPieceIdentity>;
  repetition_key: TenjikuRepetitionKey;
  known_repetition_positions: number;
  first_recurrence_forbidden: boolean;
  pending_bare: TenjikuSide | null;
  conclusion: TenjikuConclusion | null;
  draw_offer: TenjikuSide | null;
  last_effects: TenjikuEffects | null;
};

export type TenjikuPiece = {
  id: number;
  side: TenjikuSide;
  base: string;
  promoted: boolean;
  right: TenjikuPromotionRight;
};

export type TenjikuPieceIdentity = { square: string; piece: TenjikuPiece; face: string };

export type TenjikuPresentation = {
  profile: RulesProfile;
  edition: string;
  root: TenjikuRootMetadata;
  declared_root_plies: string;
  earlier_history_unknown: boolean;
  historical_reachability_proven: boolean;
  selected: TenjikuHistory;
  live: TenjikuHistory;
  execution_supported: boolean;
};

export type TenjikuProfile = "mshogi.tenjiku.adams1999-modern.v1"
  | "mshogi.tenjiku.muller-completed.v1";

export type TenjikuPromotionRight = "unseen"
  | "first_declined_next_move"
  | "consumed";

export type TenjikuRepetitionKey = { profile: TenjikuProfile; side: TenjikuSide; board: Array<[TenjikuSide, string, boolean] | null> };

export type TenjikuResult = { kind: "choice"; choice: TenjikuAction; telemetry: TenjikuTelemetry }
  | { kind: "finished"; conclusion: TenjikuConclusion; telemetry: TenjikuTelemetry }
  | { kind: "incomplete"; telemetry: TenjikuTelemetry };

export type TenjikuRootKind = "standard"
  | "diagram"
  | "imported";

export type TenjikuRootMetadata = { kind: TenjikuRootKind; source: string | null; declared_completed_plies: number };

export type TenjikuRulesEffectPhase = { phase: "capture"; victim: TenjikuCapture }
  | { phase: "burn"; victims: Array<TenjikuCapture> }
  | { phase: "mover_dies"; square: [number, number]; piece: TenjikuPiece }
  | {
  phase: "promotion";
  square: [number, number];
  before: TenjikuPiece;
  after: TenjikuPiece;
};

export type TenjikuSide = "sente"
  | "gote";

export type TenjikuTelemetry = {
  evaluator_id: string;
  search_id: string;
  perspective: TenjikuSide;
  score: number | null;
  completed_depth: number;
  nodes: number;
  principal_variation: Array<TenjikuAction>;
  status: StopReason;
};

export type TerminationTrigger = "resignation"
  | "flag_fall";

export type TimeControl = "untimed"
  | { increment: { initial_ns: [number, number]; increment_ns: number } };

export type ToriAction = {
  kind: "move";
  from: string;
  to: string;
  result_face: ToriFace;
}
  | { kind: "drop"; face: ToriFace; to: string };

export type ToriConclusion = { kind: "checkmate"; winner: ToriSide }
  | { kind: "stalemate_loss"; loser: ToriSide }
  | { kind: "repetition_forfeit"; loser: ToriSide }
  | { kind: "resignation"; winner: ToriSide };

export type ToriFace = "phoenix"
  | "falcon"
  | "eagle"
  | "crane"
  | "pheasant"
  | "left_quail"
  | "right_quail"
  | "swallow"
  | "goose";

export type ToriGameCommand = { kind: "play"; action: ToriAction }
  | { kind: "resign" }
  | { kind: "agree_draw" }
  | { kind: "declare_impasse" };

export type ToriHistoryPresentation = {
  event_index: number;
  board_ply: number;
  in_check: boolean;
  occurrences: Array<number>;
  repetition: ToriRepetition | null;
  conclusion: ToriConclusion | null;
};

export type ToriPresentation = {
  root_kind: ToriRootKind;
  root_source: string | null;
  declared_root_plies: string;
  earlier_history_unknown: boolean;
  historical_reachability_proven: boolean;
  selected: ToriHistoryPresentation;
  live: ToriHistoryPresentation;
};

export type ToriRepetition = { side: ToriSide; forbidden: Array<ToriAction> };

export type ToriResult = { kind: "choice"; choice: ToriAction; telemetry: ToriTelemetry }
  | { kind: "finished"; conclusion: ToriConclusion; telemetry: ToriTelemetry }
  | { kind: "incomplete"; telemetry: ToriTelemetry };

export type ToriRootKind = "standard"
  | "diagram"
  | "imported";

export type ToriSide = "sente"
  | "gote";

export type ToriTelemetry = {
  evaluator_id: string;
  search_id: string;
  perspective: ToriSide;
  score: number | null;
  completed_depth: number;
  nodes: number;
  principal_variation: Array<ToriAction>;
  status: StopReason;
};

export type WireSide = { game_kind: GameKind; side: string };

export type WorkLimits = { depth: number; nodes: number; time_ms?: number };

export type XiangqiChoice = { kind: "move"; action: string }
  | { kind: "claim"; actor: XiangqiSide };

export type XiangqiClaimPolicy = "explicit"
  | "auto_valid_claims";

export type XiangqiConclusion = { kind: "win"; winner: XiangqiSide; reason: XiangqiWinReason }
  | { kind: "draw"; reason: XiangqiDrawReason };

export type XiangqiDrawReason = "repetition"
  | "natural_count"
  | "agreement"
  | "neither_can_win";

export type XiangqiEventKind = {
  kind: "board_action";
  action: string;
  moving_id: number;
  captured_id: number | null;
  gave_check: boolean;
}
  | { kind: "warning"; warning: XiangqiWarning }
  | { kind: "warning_retired"; warning_event_index: number }
  | { kind: "claim_submitted"; evidence: XiangqiNaturalCountEligibility; automatic: boolean }
  | { kind: "claim_rejected"; evidence: XiangqiNaturalCountEligibility }
  | { kind: "claim_accepted"; evidence: XiangqiNaturalCountEligibility }
  | { kind: "draw_offer"; offered_by: XiangqiSide | null }
  | { kind: "resigned" }
  | { kind: "agreement_accepted" }
  | { kind: "adjudication_pending"; pending: XiangqiPendingAdjudication }
  | { kind: "concluded"; conclusion: XiangqiConclusion };

export type XiangqiFaultKind = "perpetual_check"
  | "perpetual_chase";

export type XiangqiGameCommand = { kind: "play"; action: string }
  | { kind: "resign" }
  | { kind: "offer_draw" }
  | { kind: "accept_draw" }
  | { kind: "decline_draw" }
  | { kind: "claim_natural_count" };

export type XiangqiGameEvent = {
  index: number;
  board_ply: number;
  actor: XiangqiSide | null;
  event: XiangqiEventKind;
};

export type XiangqiNaturalCountEligibility = {
  claimant: XiangqiSide;
  known_plies: number;
  claimant_checks: number;
  effective_plies: number;
  eligible: boolean;
};

export type XiangqiNoActionReason = "checkmate"
  | "stalemate";

export type XiangqiNoWinAssessment = { kind: "proven_neither_can_win" }
  | { kind: "proven_natural_win"; winner: XiangqiSide; witness: Array<string> }
  | { kind: "unknown" }
  | { kind: "failure" };

export type XiangqiPendingAdjudication = { occurrences: Array<number>; reason: string };

export type XiangqiPresentation = {
  terminal_actions: XiangqiTerminalActions;
  canonical_context_scope: string;
  selected_canonical: CanonicalRecord | null;
  selected_events: Array<XiangqiGameEvent>;
  selected_position: string;
  root: string;
  claim_policy: XiangqiClaimPolicy;
  count_advice: Array<XiangqiNaturalCountEligibility>;
  warnings: Array<XiangqiWarning>;
  offered_by: XiangqiSide | null;
  conclusion: XiangqiConclusion | null;
  pending: XiangqiPendingAdjudication | null;
  no_win_assessment: XiangqiNoWinAssessment;
};

export type XiangqiResult = { kind: "choice"; choice: XiangqiChoice; telemetry: XiangqiTelemetry }
  | { kind: "finished"; conclusion: XiangqiConclusion; telemetry: XiangqiTelemetry }
  | { kind: "incomplete"; telemetry: XiangqiTelemetry }
  | { kind: "unresolved"; pending: XiangqiPendingAdjudication; telemetry: XiangqiTelemetry };

export type XiangqiSide = "red"
  | "black";

export type XiangqiTelemetry = {
  evaluator_id: string;
  search_id: string;
  perspective: XiangqiSide;
  score: number | null;
  completed_depth: number;
  nodes: number;
  principal_variation: Array<XiangqiChoice>;
  status: StopReason;
};

export type XiangqiTerminalActions = {
  offer_actor: PresentedSide;
  response_actor: PresentedSide;
  offer_draw: boolean;
  accept_draw: boolean;
  decline_draw: boolean;
};

export type XiangqiWarning = {
  side: XiangqiSide;
  fault: XiangqiFaultKind;
  occurrences: Array<number>;
  event_index: number;
  active: boolean;
};

export type XiangqiWinReason = { kind: "no_legal_action"; reason: XiangqiNoActionReason }
  | { kind: "repetition"; fault: XiangqiFaultKind }
  | { kind: "resignation" };
