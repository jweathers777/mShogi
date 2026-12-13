//! Classical fixed-node Chu producer. Full game records preserve ordered routes and rights.
use super::{GameOut, GamePlayer, Result, Rng, Settings};
use mshogi_core::chu::{Action, Game, GameCommand, GameRecord, GameRequest, GameStatus};
use mshogi_search::{
    alphabeta::MATE_BOUND,
    chu::{self, model},
    root,
};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{collections::HashSet, io::Write};

pub(super) struct Player(chu::Engine);

fn apply(game: &mut Game, action: Action) -> Result<()> {
    game.submit(GameRequest {
        expected: game.context(),
        actor: game.position().side_to_move(),
        command: GameCommand::Play { action },
    })?;
    Ok(())
}

impl GamePlayer for Player {
    type Opening = GameRecord;
    type Evaluator = ();
    const PROFILE: &'static str = mshogi_core::chu::PROFILE_ID;
    const PACKING: &'static str = "mshogi.chu.origin-protection-160.v1";
    const RECORD: usize = 160;
    fn parse(line: &Value) -> Result<Self::Opening> {
        Ok(GameRecord::from_json(&line["record"].to_string())?)
    }
    fn evaluator(model: Option<&(Vec<u8>, String)>) -> Result<()> {
        if model.is_some() {
            return Err("Chu pilot generation requires the frozen classical evaluator".into());
        }
        Ok(())
    }
    fn identity(_: &()) -> &str {
        chu::EVALUATOR_ID
    }
    fn new(_: &()) -> Self {
        Self(chu::new_engine())
    }

    fn play(
        &mut self,
        opening: &GameRecord,
        line: u32,
        number: u32,
        _: &mut Rng,
        cfg: &Settings,
    ) -> Result<GameOut> {
        if cfg.random_plies != 0 || cfg.max_plies > u16::MAX as usize {
            return Err("Chu requires reserved openings and a representable ply limit".into());
        }
        let mut game = opening.to_game()?;
        self.0.clear();
        let mut out = GameOut::default();
        out.count("games", 1);
        let mut rows = Vec::new();
        let mut searches = Vec::new();
        for ply in 0..cfg.max_plies {
            if game.conclusion().is_some() {
                break;
            }
            let result = match root::search_with_state(
                &game,
                root::Limits {
                    depth: 64,
                    nodes: cfg.nodes,
                },
                None,
                &mut self.0,
                || false,
            ) {
                Err(root::SearchError::NoBoardActions)
                    if game.status() == GameStatus::NoBoardActions =>
                {
                    out.count("searches", 1);
                    out.count("no_board_action_games", 1);
                    break;
                }
                r => r?,
            };
            out.count("searches", 1);
            out.count("nodes", result.nodes);
            let Some(chu::Decision::Choose(action)) = result.decision else {
                return Err(format!("missing legal response at ply {ply}").into());
            };
            let mover = game.position().side_to_move();
            let captures = action
                .route
                .iter()
                .filter(|&&at| game.position().piece(at).is_some_and(|p| p.side != mover))
                .count();
            out.count("captures", captures as u64);
            out.count("double_captures", u64::from(captures == 2));
            out.count("promotions", u64::from(action.promote));
            if cfg.keep_histories {
                searches.push(json!([result.nodes, result.completed_depth, result.score]));
            }
            if result.completed_depth == 0 {
                out.count("first_iteration_fallbacks", 1);
            }
            let reason = if result.completed_depth == 0 || result.score.is_none() {
                Some("skip_no_score")
            } else if result.score.is_some_and(|s| s.abs() >= MATE_BOUND) {
                Some("skip_mate_score")
            } else if captures != 0 || action.promote {
                Some("skip_nonquiet_move")
            } else if game.has_capture_all(mover)? {
                Some("skip_royal_threat")
            } else {
                None
            };
            if let Some(reason) = reason {
                out.count(reason, 1);
            } else {
                let mut row = [0u8; Self::RECORD];
                row[..144].copy_from_slice(&model::packed_board(game.local_position()));
                row[144] = mover.index() as u8;
                row[146..150].copy_from_slice(&result.score.unwrap().to_le_bytes());
                row[150..152].copy_from_slice(&(ply as u16).to_le_bytes());
                row[152..156].copy_from_slice(&line.to_le_bytes());
                row[156..].copy_from_slice(&number.to_le_bytes());
                rows.push(row);
            }
            apply(&mut game, action)?;
        }
        if cfg.keep_histories {
            let record = GameRecord::from_game(&game)?;
            let replayed = record.to_game()?;
            if game.conclusion() != replayed.conclusion()
                || replayed.local_position() != game.local_position()
            {
                return Err("Chu final outcome or position failed canonical replay".into());
            }
            out.history = Some(
                json!({"game":number, "line":line, "record":record, "searches":searches, "outcome":game.conclusion()}),
            );
        }
        let Some(conclusion) = game.conclusion() else {
            out.count("unfinished_games", 1);
            out.count("skip_unfinished_game", rows.len() as u64);
            return Ok(out);
        };
        let winner = conclusion.winner();
        out.count(
            winner.map_or("draws", |s| ["sente_wins", "gote_wins"][s.index()]),
            1,
        );
        for mut row in rows {
            row[145] = winner.map_or(1, |s| 2 * u8::from(s.index() == row[144] as usize));
            out.records.extend_from_slice(&row);
            out.count("positions", 1);
        }
        Ok(out)
    }
}

/// Generate fixed-length standard-root histories, excluding duplicate terminal model inputs.
pub(super) fn openings(count: usize, seed: u64) -> Result<()> {
    let mut seen = HashSet::new();
    let mut out = std::io::BufWriter::new(std::io::stdout().lock());
    for candidate in 0.. {
        if seen.len() == count {
            break;
        }
        let mut rng = Rng::new(seed, candidate);
        let mut game = Game::standard();
        for _ in 0..8 {
            let moves = game.legal_actions();
            if moves.is_empty() {
                break;
            }
            apply(
                &mut game,
                moves[rng.below(moves.len() as u64) as usize].clone(),
            )?;
        }
        if game.events().len() != 8 || game.status() != GameStatus::Ongoing {
            continue;
        }
        let family = format!(
            "{:x}",
            Sha256::digest(model::packed_board(game.local_position()))
        );
        if seen.insert(family.clone()) {
            writeln!(
                out,
                "{}",
                json!({"id":format!("chu-{seed}-{candidate}"), "source":"seed",
                "family":family, "record": GameRecord::from_game(&game)?})
            )?;
        }
    }
    Ok(())
}

/// Replay full records from stdin; emit mover-relative keys and, on selected plies,
/// fresh fixed-node labels. The row at event n is the position before action n.
pub(super) fn replay() -> Result<()> {
    use std::io::BufRead;
    let input = std::io::stdin().lock();
    let mut output = std::io::BufWriter::new(std::io::stdout().lock());
    for line in input.lines() {
        let request: Value = serde_json::from_str(&line?)?;
        let (record, game) =
            GameRecord::from_json_with_game(&request["record"].to_string(), &mut || false)?;
        let first = request["first"]
            .as_u64()
            .unwrap_or(record.event_count() as u64) as usize;
        if first > record.event_count() {
            return Err("replay starts beyond record".into());
        }
        let probes: Vec<usize> =
            serde_json::from_value(request.get("probes").cloned().unwrap_or(json!([])))?;
        let budgets: Vec<u64> =
            serde_json::from_value(request.get("budgets").cloned().unwrap_or(json!([])))?;
        for event in first..=record.event_count() {
            let prefix = game.event_prefix(event)?;
            let local = prefix.local_position();
            let mover = local.position().side_to_move();
            let mut cells = model::packed_board(&local);
            if mover.index() != 0 {
                cells.reverse();
                for code in &mut cells {
                    if *code > 41 {
                        *code -= 41;
                    } else if *code > 0 {
                        *code += 41;
                    }
                }
            }
            let mut row = json!({"event":event,"side":mover.index(),"key":format!("{:x}",Sha256::digest(cells)),
                "pieces":local.position().pieces().count(),"outcome": prefix.conclusion});
            if let Some(e) = game.events().get(event)
                && let GameCommand::Play { action } = &e.command
            {
                row["quiet"] = json!(
                    !action.promote
                        && !action
                            .route
                            .iter()
                            .any(|&at| local.position().piece(at).is_some_and(|p| p.side != mover))
                        && !mshogi_search::alphabeta::SearchPosition::in_check(
                            &mshogi_search::chu::position::ChuPosition::from_local(&local)
                        )
                );
            }
            if probes.contains(&event) {
                let position = game.record_prefix(event)?.to_game()?;
                let mut labels = Vec::new();
                for &nodes in &budgets {
                    let result = root::search(&position, root::Limits { depth: 64, nodes })?;
                    labels.push(json!({"budget":nodes,"nodes":result.nodes,"score":result.score,"depth":result.completed_depth}));
                }
                row["labels"] = json!(labels);
            }
            writeln!(output, "{row}")?;
        }
    }
    Ok(())
}
