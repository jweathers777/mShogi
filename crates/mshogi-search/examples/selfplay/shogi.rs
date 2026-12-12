//! Standard Shogi classical and learned self-play using full game histories.
use super::{GameOut, GamePlayer, Result, Rng, Settings};
use mshogi_core::shogi::{
    Action, Game, GameCommand, GameRequest, PieceKind, Position, Side, Square,
};
use mshogi_search::{
    alphabeta::MATE_BOUND,
    root,
    shogi::{self, model::ShogiModel},
};
use serde_json::Value;

pub(super) struct Player {
    engine: shogi::Engine,
    model: Option<ShogiModel>,
}

fn submit(game: &mut Game, command: GameCommand) -> Result<()> {
    game.submit(GameRequest {
        expected: game.context(),
        actor: game.position().side_to_move(),
        command,
    })
    .map(drop)
    .map_err(|e| format!("Shogi admission: {e:?}").into())
}

impl GamePlayer for Player {
    type Opening = Vec<Action>;
    type Evaluator = Option<ShogiModel>;
    const PROFILE: &'static str = mshogi_core::shogi::PROFILE_ID;
    const PACKING: &'static str = "mshogi.shogi.board-hand-109.v1";
    const RECORD: usize = 109;
    fn parse(line: &Value) -> Result<Self::Opening> {
        if line.get("sfen").is_some_and(|s| !s.is_null()) {
            return Err("self-play Shogi openings require a known standard-root history".into());
        }
        let moves = line["moves"]
            .as_array()
            .ok_or("Shogi opening needs moves")?;
        moves
            .iter()
            .map(|m| Ok(m.as_str().ok_or("USI move must be text")?.parse()?))
            .collect()
    }
    fn evaluator(model: Option<&(Vec<u8>, String)>) -> Result<Self::Evaluator> {
        Ok(model
            .map(|(bytes, id)| ShogiModel::load(bytes, id))
            .transpose()?)
    }
    fn identity(model: &Self::Evaluator) -> &str {
        model
            .as_ref()
            .map_or(shogi::EVALUATOR_ID, ShogiModel::identity)
    }
    fn new(model: &Self::Evaluator) -> Self {
        Self {
            engine: shogi::new_engine(),
            model: model.clone(),
        }
    }
    fn play(
        &mut self,
        opening: &Self::Opening,
        line: u32,
        number: u32,
        rng: &mut Rng,
        settings: &Settings,
    ) -> Result<GameOut> {
        let mut game = Game::new();
        for &action in opening {
            submit(&mut game, GameCommand::Play(action))?;
        }
        let mut out = GameOut::default();
        out.count("games", 1);
        self.engine.clear();
        let random = rng.below(u64::from(settings.random_plies) + 1) as usize;
        let mut ply = 0;
        while ply < random && game.conclusion().is_none() {
            let legal = game.position().legal_actions();
            let action = legal[rng.below(legal.len() as u64) as usize];
            submit(&mut game, GameCommand::Play(action))?;
            ply += 1;
        }
        let mut kept = Vec::new();
        while ply < settings.max_plies && game.conclusion().is_none() {
            let result = root::search_with_evaluator(
                &game,
                root::Limits {
                    depth: 64,
                    nodes: settings.nodes,
                },
                None,
                &mut self.engine,
                |p| {
                    if let Some(model) = &self.model {
                        p.set_model(model)
                    }
                },
                || false,
            )?;
            out.count("nodes", result.nodes);
            out.count("searches", 1);
            let action = match result.decision {
                Some(shogi::Decision::Choose(shogi::Choice::Move(action))) => action,
                Some(shogi::Decision::Choose(choice @ shogi::Choice::Declare { .. })) => {
                    submit(&mut game, choice.command())?;
                    break;
                }
                None if result.completed_depth == 0 && result.status == root::Status::NodeLimit => {
                    out.count("first_iteration_fallbacks", 1);
                    game.position()
                        .legal_actions()
                        .into_iter()
                        .min_by_key(ToString::to_string)
                        .ok_or("ongoing Shogi game has no legal action")?
                }
                _ => return Err(format!("missing decision at ply {ply}").into()),
            };
            let pos = game.position();
            if pos.is_in_check(pos.side_to_move()) {
                out.count("skip_in_check", 1);
            } else if matches!(action, Action::Move {to,promote,..} if promote || pos.piece(to).is_some())
            {
                out.count("skip_nonquiet_move", 1);
            } else if let Some(score) = result.score.filter(|_| result.completed_depth > 0) {
                if score.abs() < MATE_BOUND {
                    kept.push(pack(pos, score, ply, line, number));
                } else {
                    out.count("skip_mate_score", 1);
                }
            } else {
                out.count("skip_no_score", 1);
            }
            submit(&mut game, GameCommand::Play(action))?;
            ply += 1;
        }
        let Some(conclusion) = game.conclusion() else {
            out.count("unfinished_games", 1);
            out.count("skip_unfinished_game", kept.len() as u64);
            return Ok(out);
        };
        let scores = conclusion.score_half_points();
        out.count(
            ["gote_wins", "draws", "sente_wins"][usize::from(scores[0])],
            1,
        );
        for mut record in kept {
            record[96] = scores[usize::from(record[95])];
            out.records.extend_from_slice(&record);
            out.count("positions", 1);
        }
        if settings.keep_histories {
            out.moves = Some(
                game.events()
                    .iter()
                    .filter_map(|e| match e.command {
                        GameCommand::Play(a) => Some(a.to_string()),
                        _ => None,
                    })
                    .collect(),
            );
        }
        Ok(out)
    }
}

fn pack(pos: &Position, score: i32, ply: usize, line: u32, game: u32) -> [u8; Player::RECORD] {
    let mut row = [0; Player::RECORD];
    for sq in Square::all() {
        if let Some(piece) = pos.piece(sq) {
            let face = shogi::position::face_index(piece.kind, piece.promoted);
            row[sq.index()] = (1 + face + 14 * usize::from(piece.side == Side::Gote)) as u8;
        }
    }
    for (owner, side) in [Side::Sente, Side::Gote].into_iter().enumerate() {
        for (i, kind) in PieceKind::HAND_KINDS.into_iter().enumerate() {
            row[81 + owner * 7 + i] = pos.hand(side).count(kind);
        }
    }
    row[95] = u8::from(pos.side_to_move() == Side::Gote);
    row[97..99].copy_from_slice(&(score as i16).to_le_bytes());
    row[99..101].copy_from_slice(&(ply as u16).to_le_bytes());
    row[101..105].copy_from_slice(&line.to_le_bytes());
    row[105..109].copy_from_slice(&game.to_le_bytes());
    row
}

/// Seeded legal openings with unique eight-ply roots. At a fixed depth,
/// transpositions and color-rotated model inputs represent the same family.
pub(super) fn openings(count: usize, seed: u64) -> Result<()> {
    use sha2::{Digest, Sha256};
    use std::{collections::HashSet, io::Write};
    let mut seen = HashSet::new();
    let mut out = std::io::BufWriter::new(std::io::stdout().lock());
    for candidate in 0.. {
        if seen.len() == count {
            break;
        }
        let mut rng = Rng::new(seed, candidate);
        let mut pos = Position::initial();
        let mut moves = Vec::new();
        for _ in 0..8 {
            let actions = pos.legal_actions();
            if actions.is_empty() {
                break;
            }
            let action = actions[rng.below(actions.len() as u64) as usize];
            pos.apply(action)?;
            moves.push(action.to_string());
        }
        if moves.len() < 8 || pos.legal_actions().is_empty() {
            continue;
        }
        // Every root is Sente to move. Board and hands identify its model
        // input irrespective of the moves that led to it.
        let record = pack(&pos, 0, 0, 0, 0);
        let family = format!("{:x}", Sha256::digest(&record[..95]));
        if seen.insert(family.clone()) {
            writeln!(
                out,
                "{}",
                serde_json::json!({"id":format!("seed-{candidate}"),"source":"seed",
                "family":family,"sfen_root":pos.to_sfen(),"moves":moves})
            )?;
        }
    }
    Ok(())
}
