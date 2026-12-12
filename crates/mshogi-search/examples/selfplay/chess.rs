//! Chess self-play and its packed position record.
use super::{GameOut, Result, Rng, Settings};
use mshogi_core::chess::{
    Action, AdjudicatedGame, ClaimPolicy, MatchConclusion, PieceKind, Position, Square,
};
use mshogi_search::{
    alphabeta::MATE_BOUND,
    chess_engine::ChessEngine,
    chess_model::{self, Evaluator},
    search::{SearchChoice, SearchDecision, SearchLimits, SearchStatus},
};
use serde_json::Value;
use std::sync::Arc;

pub(super) const PROFILE: &str = mshogi_core::CHESS_MATCH_PROFILE_ID;
/// Little-endian record of 38 bytes:
/// - occupancy `u64` (bit 0 = a1);
/// - 32 four-bit pieces, low nibble first, one per occupied square in
///   increasing square order, `6 * color + kind` (White = 0; pawn, knight,
///   bishop, rook, queen, king);
/// - side to move `u8` (White = 0);
/// - result for the side to move `u8` (0 loss, 1 draw, 2 win);
/// - search score for the side to move `i16`, in centipawns;
/// - ply `u16`, counted after the catalog moves and including the random plies;
/// - opening line `u32`; game number `u32`.
pub(super) const PACKING: &str = "mshogi.chess.packed-38.v1";
pub(super) const RECORD: usize = 38;
const TABLE_MB: usize = 16;
const MAX_DEPTH: u16 = 64;

pub(super) struct Opening {
    fen: Option<String>,
    moves: Vec<Action>,
}

impl Opening {
    /// A catalog line with an optional `fen` and optional `moves` in
    /// coordinate notation. Other fields (identity, family) are for the
    /// caller.
    pub(super) fn parse(line: &Value) -> Result<Self> {
        let fen = line.get("fen").and_then(Value::as_str).map(str::to_owned);
        let moves = match line.get("moves") {
            None => Vec::new(),
            Some(m) => m
                .as_array()
                .ok_or("moves must be a list")?
                .iter()
                .map(|a| {
                    a.as_str()
                        .ok_or("move must be text")?
                        .parse::<Action>()
                        .map_err(|e| format!("{e:?}").into())
                })
                .collect::<Result<_>>()?,
        };
        let opening = Self { fen, moves };
        opening.replay()?;
        Ok(opening)
    }

    fn replay(&self) -> Result<AdjudicatedGame> {
        let mut game = match &self.fen {
            Some(fen) => AdjudicatedGame::from_fen(fen, ClaimPolicy::AutoClaim)
                .map_err(|e| format!("{e:?}"))?,
            None => AdjudicatedGame::new(ClaimPolicy::AutoClaim),
        };
        for &action in &self.moves {
            game.apply(action).map_err(|e| format!("{e:?}"))?;
        }
        Ok(game)
    }
}

pub(super) fn evaluator(model: Option<&(Vec<u8>, String)>) -> Result<Evaluator> {
    Ok(match model {
        None => Evaluator::Classical,
        Some((bytes, id)) => Evaluator::Learned(Arc::new(chess_model::load(bytes, id)?)),
    })
}

pub(super) struct Player {
    engine: ChessEngine,
}

/// Position, ply and score of a kept position before the result is known.
struct Kept {
    pack: [u8; RECORD],
    white_to_move: bool,
}

impl super::GamePlayer for Player {
    type Opening = Opening;
    type Evaluator = Evaluator;
    const PROFILE: &'static str = PROFILE;
    const PACKING: &'static str = PACKING;
    const RECORD: usize = RECORD;
    fn parse(line: &Value) -> Result<Opening> {
        Opening::parse(line)
    }
    fn evaluator(model: Option<&(Vec<u8>, String)>) -> Result<Evaluator> {
        evaluator(model)
    }
    fn identity(evaluator: &Evaluator) -> &str {
        evaluator.identity()
    }
    fn new(evaluator: &Evaluator) -> Self {
        let mut engine = ChessEngine::new(TABLE_MB);
        engine.set_evaluator(evaluator.clone());
        Self { engine }
    }

    fn play(
        &mut self,
        opening: &Opening,
        line: u32,
        game_number: u32,
        rng: &mut Rng,
        settings: &Settings,
    ) -> Result<GameOut> {
        let mut out = GameOut::default();
        out.count("games", 1);
        let mut game = opening.replay()?;
        self.engine.new_game();
        let random = rng.below(u64::from(settings.random_plies) + 1) as usize;
        let mut ply = 0;
        while ply < random && game.outcome().is_none() {
            let legal = game.position().legal_actions();
            let action = legal[rng.below(legal.len() as u64) as usize];
            game.apply(action).map_err(|e| format!("{e:?}"))?;
            ply += 1;
        }
        let mut kept = Vec::new();
        while game.outcome().is_none() && ply < settings.max_plies {
            let result = self
                .engine
                .search(
                    &game,
                    SearchLimits {
                        depth: MAX_DEPTH,
                        nodes: Some(settings.nodes),
                    },
                    Default::default(),
                    || false,
                )
                .map_err(|e| format!("{e:?}"))?
                .result;
            out.count("searches", 1);
            out.count("nodes", result.nodes);
            let action = match result.decision {
                Some(SearchDecision::Choose(SearchChoice::Move(action))) => action,
                Some(SearchDecision::Choose(SearchChoice::Claim(request))) => {
                    game.claim(request).map_err(|e| format!("{e:?}"))?;
                    break;
                }
                None if result.status == SearchStatus::NodeLimit && result.completed_depth == 0 => {
                    out.count("first_iteration_fallbacks", 1);
                    game.position()
                        .legal_actions()
                        .into_iter()
                        .min_by_key(ToString::to_string)
                        .ok_or("ongoing root has no legal move")?
                }
                _ => return Err(format!("no decision at ply {ply}").into()),
            };
            let position = game.position();
            let pieces = (0..64)
                .filter(|&s| position.piece_at(square(s)).is_some())
                .count();
            let skip = if pieces <= 5 {
                Some("skip_five_or_fewer_pieces")
            } else if position.in_check() {
                Some("skip_in_check")
            } else if !quiet(position, action) {
                Some("skip_nonquiet_move")
            } else {
                match result.score.filter(|_| result.completed_depth > 0) {
                    None => Some("skip_no_score"),
                    Some(cp) if cp.abs() >= MATE_BOUND => Some("skip_mate_score"),
                    Some(cp) => {
                        kept.push(Kept {
                            pack: pack(position, cp, ply, line, game_number),
                            white_to_move: position.side_to_move()
                                == mshogi_core::chess::Color::White,
                        });
                        None
                    }
                }
            };
            if let Some(reason) = skip {
                out.count(reason, 1);
            }
            game.apply(action).map_err(|e| format!("{e:?}"))?;
            ply += 1;
        }
        let white = game
            .outcome()
            .and_then(|o| MatchConclusion::Chess(o).white_score_twice());
        let Some(white) = white else {
            out.count(
                if ply == random {
                    "ended_in_random_plies"
                } else {
                    "unfinished_games"
                },
                1,
            );
            out.count("skip_unfinished_game", kept.len() as u64);
            return Ok(out);
        };
        out.count(["black_wins", "draws", "white_wins"][usize::from(white)], 1);
        if settings.keep_histories {
            out.moves = Some(game.history().actions().map(|a| a.to_string()).collect());
        }
        for mut k in kept {
            k.pack[25] = if k.white_to_move { white } else { 2 - white };
            out.records.extend_from_slice(&k.pack);
            out.count("positions", 1);
        }
        Ok(out)
    }
}

fn square(index: u8) -> Square {
    Square::new(index % 8, index / 8).unwrap()
}

fn quiet(position: &Position, action: Action) -> bool {
    action.promotion.is_none()
        && position.piece_at(action.to).is_none()
        && !(position
            .piece_at(action.from)
            .is_some_and(|p| p.kind == PieceKind::Pawn)
            && action.from.file() != action.to.file())
}

fn pack(position: &Position, score: i32, ply: usize, line: u32, game: u32) -> [u8; RECORD] {
    let mut out = [0u8; RECORD];
    let mut occupancy = 0u64;
    let mut n = 0;
    for s in 0..64u8 {
        if let Some(piece) = position.piece_at(square(s)) {
            occupancy |= 1 << s;
            let kind = match piece.kind {
                PieceKind::Pawn => 0,
                PieceKind::Knight => 1,
                PieceKind::Bishop => 2,
                PieceKind::Rook => 3,
                PieceKind::Queen => 4,
                PieceKind::King => 5,
            };
            let code = 6 * u8::from(piece.color == mshogi_core::chess::Color::Black) + kind;
            out[8 + n / 2] |= code << (4 * (n % 2));
            n += 1;
        }
    }
    out[..8].copy_from_slice(&occupancy.to_le_bytes());
    out[24] = u8::from(position.side_to_move() == mshogi_core::chess::Color::Black);
    out[26..28].copy_from_slice(&(score.clamp(-32_000, 32_000) as i16).to_le_bytes());
    out[28..30].copy_from_slice(&(ply.min(u16::MAX as usize) as u16).to_le_bytes());
    out[30..34].copy_from_slice(&line.to_le_bytes());
    out[34..38].copy_from_slice(&game.to_le_bytes());
    out
}
