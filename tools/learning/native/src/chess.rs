use mshogi_core::{
    chess::{Action, AdjudicatedGame, ClaimPolicy, Color, MatchConclusion, PieceKind, Position},
    game::CanonicalRecord,
};
use mshogi_search::{
    alphabeta::{MATE_BOUND, SearchPosition},
    chess_bitboard::ChessPosition,
    chess_engine::{ChessEngine, MAX_TABLE_MEGABYTES},
    chess_features,
    chess_model::{Evaluator, Model},
    search::{MAX_DEPTH, SearchChoice, SearchDecision, SearchLimits, SearchResult, SearchStatus},
};
use serde::Deserialize;
use serde_json::{Value, json};
use std::{collections::BTreeMap, sync::Arc};

pub type Result<T> = std::result::Result<T, String>;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Opening {
    root_fen: Option<String>,
    fen: Option<String>,
    record: Option<Value>,
    #[serde(default)]
    moves: Vec<Action>,
}

impl Opening {
    pub fn replay(&self) -> Result<AdjudicatedGame> {
        let mut game = match (&self.record, &self.fen) {
            (Some(value), None) => {
                let CanonicalRecord::Chess(record) =
                    CanonicalRecord::from_json(&value.to_string()).map_err(|e| e.to_string())?
                else {
                    return Err("wrong record profile".into());
                };
                AdjudicatedGame::replay_record(&record).map_err(|e| e.to_string())?
            }
            (None, Some(fen)) => {
                AdjudicatedGame::from_fen(fen, ClaimPolicy::AutoClaim).map_err(|e| e.to_string())?
            }
            (None, None) => AdjudicatedGame::new(ClaimPolicy::AutoClaim),
            _ => return Err("expected one Chess root".into()),
        };
        for action in &self.moves {
            game.apply(*action).map_err(|e| e.to_string())?;
        }
        if self
            .root_fen
            .as_ref()
            .is_some_and(|fen| *fen != game.position().to_fen())
        {
            return Err("root_fen differs from the replayed opening".into());
        }
        Ok(game)
    }
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Settings {
    play_nodes: u64,
    teacher_nodes: u64,
    play_depth: u16,
    teacher_depth: u16,
    max_plies: usize,
    table_mb: usize,
}

impl Settings {
    pub fn validate(&self) -> Result<()> {
        if self.play_nodes == 0
            || self.teacher_nodes <= self.play_nodes
            || self.teacher_depth < self.play_depth
            || self.play_depth == 0
            || self.teacher_depth > MAX_DEPTH
            || self.max_plies == 0
            || !(1..=MAX_TABLE_MEGABYTES).contains(&self.table_mb)
        {
            return Err("expected positive fixed limits, a larger teacher node budget and at least the play depth".into());
        }
        Ok(())
    }
}

pub fn learned(bytes: &[u8], sha256: &str) -> Result<Evaluator> {
    Ok(Evaluator::Learned(Arc::new(Model::from_bytes(
        bytes, sha256,
    )?)))
}

pub fn search(
    game: &AdjudicatedGame,
    nodes: u64,
    depth: u16,
    table_mb: usize,
    evaluator: &Evaluator,
) -> Result<SearchResult> {
    if nodes == 0
        || depth == 0
        || depth > MAX_DEPTH
        || !(1..=MAX_TABLE_MEGABYTES).contains(&table_mb)
    {
        return Err("invalid fixed search limits".into());
    }
    let mut engine = ChessEngine::new(table_mb);
    engine.set_evaluator(evaluator.clone());
    engine
        .search(
            game,
            SearchLimits {
                depth,
                nodes: Some(nodes),
            },
            Default::default(),
            || false,
        )
        .map(|report| report.result)
        .map_err(|e| e.to_string())
}

pub fn judgment(opening: &Opening, depth: u16, nodes: u64, evaluator: &Evaluator) -> Result<Value> {
    let game = opening.replay()?;
    let (result, bounded_nodes, bounded_score, replay_nodes) =
        completed(&game, depth, nodes, evaluator)?;
    Ok(summary(
        &game,
        &result,
        bounded_nodes,
        bounded_score,
        replay_nodes,
        evaluator,
    ))
}

fn completed(
    game: &AdjudicatedGame,
    depth: u16,
    nodes: u64,
    evaluator: &Evaluator,
) -> Result<(SearchResult, u64, Option<i32>, u64)> {
    let bounded = search(game, nodes, depth, 4, evaluator)?;
    // The playing engine can retain a partial root move on node exhaustion. Only a
    // completely searched iteration is an admissible training target.
    let bounded_nodes = bounded.nodes;
    let bounded_score = bounded.score;
    let mut replay_nodes = 0;
    let result = if bounded.status == SearchStatus::NodeLimit && bounded.completed_depth > 0 {
        let complete = search(game, nodes, bounded.completed_depth, 4, evaluator)?;
        if complete.status != SearchStatus::Complete
            || complete.completed_depth != bounded.completed_depth
        {
            return Err("completed teacher iteration did not reproduce".into());
        }
        replay_nodes = complete.nodes;
        complete
    } else {
        bounded
    };
    Ok((result, bounded_nodes, bounded_score, replay_nodes))
}

fn summary(
    game: &AdjudicatedGame,
    result: &SearchResult,
    bounded_nodes: u64,
    bounded_score: Option<i32>,
    replay_nodes: u64,
    evaluator: &Evaluator,
) -> Value {
    let (kind, action) = match result.decision {
        Some(SearchDecision::Choose(SearchChoice::Move(m))) if result.completed_depth > 0 => {
            ("move", Some(m.to_string()))
        }
        Some(SearchDecision::Choose(SearchChoice::Claim(_))) => ("claim", None),
        Some(SearchDecision::Finished(_)) => ("terminal", None),
        _ => ("incomplete", None),
    };
    json!({
        "evaluator":evaluator.identity(), "kind":kind, "action":action, "depth":result.completed_depth,
        "nodes":bounded_nodes, "bounded_score":bounded_score, "replay_nodes":replay_nodes, "score":result.score,
        "mate":result.score.is_some_and(|cp|cp.abs()>=MATE_BOUND), "inputs":chess_features::encode(game.position())
    })
}

/// A fixed-model completed search, with optional signed static-leaf reconstruction.
pub fn project(
    opening: &Opening,
    depth: u16,
    nodes: u64,
    trace: bool,
    evaluator: &Evaluator,
) -> Result<Value> {
    let game = opening.replay()?;
    if let Some(outcome) = game.outcome() {
        return Ok(
            json!({"kind":"terminal","outcome":outcome,"evaluator":evaluator.identity(),
                        "nodes":0,"replay_nodes":0,"depth":0,"action":null,"score":null,"pv":[]}),
        );
    }
    let (result, bounded, bounded_cp, extra) = completed(&game, depth, nodes, evaluator)?;
    let mut row = summary(&game, &result, bounded, bounded_cp, extra, evaluator);
    let mut tip = game.clone();
    let mut pv = Vec::new();
    let mut claim = false;
    // A search PV can extend beyond the automatic draw in the authoritative
    // history. Preserve the playable prefix and reject this line as a label.
    for choice in &result.principal_variation {
        if tip.outcome().is_some() {
            row["pv_after_outcome"] = json!(true);
            break;
        }
        match choice {
            SearchChoice::Move(m) => {
                tip.apply(*m).map_err(|e| e.to_string())?;
                pv.push(m.to_string());
            }
            SearchChoice::Claim(_) => {
                claim = true;
                break;
            }
        }
    }
    row["pv"] = json!(pv);
    row["pv_claim"] = json!(claim);
    row["pv_outcome"] = json!(tip.outcome());
    row["pv_claimable"] = json!(!tip.available_claims().is_empty());
    row["pv_pieces"] = json!(chess_features::encode(tip.position())[0].len());
    if trace {
        let inputs = chess_features::encode(tip.position());
        let mut board = ChessPosition::from_game(&tip);
        board.set_evaluator(evaluator);
        let cp = board.evaluate();
        let sign = if pv.len() % 2 == 0 { -1 } else { 1 };
        let reason = if row["kind"] != "move" || row["mate"] == true || pv.is_empty() {
            Some("nonfinite")
        } else if claim || tip.outcome().is_some() || !tip.available_claims().is_empty() {
            Some("terminal_or_claimable")
        } else if inputs[0].len() <= 5 || tip.position().in_check() {
            Some("fallback_or_checked")
        } else if result.score != Some(-sign * cp) {
            Some("static_disagreement")
        } else {
            None
        };
        row["tip"] = json!({"inputs":inputs,"sign":sign,"native_cp":cp,"reason":reason});
    } else {
        row["legal"] = json!(
            game.position()
                .legal_actions()
                .iter()
                .map(ToString::to_string)
                .collect::<Vec<_>>()
        );
    }
    Ok(row)
}

fn quiet(position: &Position, action: Action) -> bool {
    action.promotion.is_none()
        && position.piece_at(action.to).is_none()
        && !(position
            .piece_at(action.from)
            .is_some_and(|p| p.kind == PieceKind::Pawn)
            && action.from.file() != action.to.file())
}

pub fn play(
    opening: &Opening,
    seed: u64,
    settings: &Settings,
    evaluator: &Evaluator,
    defer_labels: bool,
) -> Result<Value> {
    let mut game = opening.replay()?;
    let mut moves = Vec::new();
    let mut claim = None;
    let mut fallback_plies = Vec::new();
    let mut samples = Vec::new();
    let mut skips = BTreeMap::<&str, usize>::new();
    let mut play_work = Vec::new();
    let mut teacher_work = Vec::new();
    let mut state = seed;
    let mut offset = 0;
    while game.outcome().is_none() && moves.len() < settings.max_plies {
        let ply = moves.len();
        let played = search(
            &game,
            settings.play_nodes,
            settings.play_depth,
            settings.table_mb,
            evaluator,
        )?;
        play_work.push([u64::from(played.completed_depth), played.nodes]);
        let action = match played.decision {
            Some(SearchDecision::Choose(SearchChoice::Move(action))) => action,
            Some(SearchDecision::Choose(SearchChoice::Claim(request))) => {
                game.claim(request).map_err(|e| e.to_string())?;
                claim = Some(
                    json!({"actor":request.actor,"reason":request.reason,"intended":request.intended}),
                );
                break;
            }
            None if played.status == SearchStatus::NodeLimit && played.completed_depth == 0 => {
                // Same policy as UCI when the work limit interrupts the first iteration.
                fallback_plies.push(ply);
                game.position()
                    .legal_actions()
                    .into_iter()
                    .min_by_key(ToString::to_string)
                    .ok_or("ongoing root has no legal move")?
            }
            _ => {
                return Err(format!(
                    "no play decision at ply {ply} with {} nodes",
                    played.nodes
                ));
            }
        };
        if ply % 2 == 0 {
            // Fixed LCG, high bit: select one pre-move offset independently for each interval.
            state = state
                .wrapping_mul(6364136223846793005)
                .wrapping_add(1442695040888963407);
            offset = (state >> 63) as usize;
        }
        if ply % 2 == offset {
            let position = game.position();
            let inputs = chess_features::encode(position);
            let skipped = if inputs[0].len() <= 5 {
                Some("five_or_fewer_pieces")
            } else if position.in_check() {
                Some("in_check")
            } else if !quiet(position, action) {
                Some("nonquiet_move")
            } else if defer_labels {
                samples.push(
                    json!({"ply":ply,"side":position.side_to_move(),"inputs":inputs,
                    "play_depth":played.completed_depth,"play_nodes":played.nodes}),
                );
                None
            } else {
                let teacher = search(
                    &game,
                    settings.teacher_nodes,
                    settings.teacher_depth,
                    settings.table_mb,
                    evaluator,
                )?;
                teacher_work.push([
                    ply as u64,
                    u64::from(teacher.completed_depth),
                    teacher.nodes,
                ]);
                match teacher.score.filter(|_| teacher.completed_depth > 0) {
                    None => Some("missing_score"),
                    Some(cp) if cp.abs() >= MATE_BOUND => Some("mate_score"),
                    Some(cp) => {
                        samples.push(json!({"ply":ply,"side":position.side_to_move(),"inputs":inputs,"teacher_cp":cp,
                                "play_depth":played.completed_depth,"play_nodes":played.nodes,"teacher_depth":teacher.completed_depth,"teacher_nodes":teacher.nodes}));
                        None
                    }
                }
            };
            if let Some(reason) = skipped {
                *skips.entry(reason).or_default() += 1;
            }
        }
        game.apply(action).map_err(|e| e.to_string())?;
        moves.push(action);
    }
    let replayed = AdjudicatedGame::replay_record(&game.record()).map_err(|e| e.to_string())?;
    if replayed.outcome() != game.outcome() {
        return Err("replayed conclusion differs from self-play".into());
    }
    let result = replayed
        .outcome()
        .and_then(|o| MatchConclusion::Chess(o).white_score_twice());
    if let Some(white) = result {
        for sample in &mut samples {
            let mover = if sample["side"] == json!(Color::White) {
                white
            } else {
                2 - white
            };
            sample["result_to_move"] = json!(f64::from(mover) / 2.0);
        }
    } else {
        skips.insert("unfinished_game_samples", samples.len());
        samples.clear();
    }
    let mut record = json!({"moves":moves,"claim":claim,"outcome":replayed.outcome(),"first_score_twice":result,"play_work":play_work,"fallback_plies":fallback_plies,
        "teacher_work":teacher_work,"skips":skips,"samples":samples});
    if defer_labels {
        record["play_evaluator"] = json!(evaluator.identity());
    }
    Ok(record)
}

/// Replay structural positions without reading scores or fitting a model.
pub fn trajectory_inputs(
    opening: &Opening,
    moves: &[Action],
    plies: &[usize],
) -> Result<Vec<[Vec<u16>; 2]>> {
    if plies.last().is_some_and(|&ply| ply > moves.len()) || plies.windows(2).any(|p| p[0] >= p[1])
    {
        return Err("trajectory indices must increase and stay within the record".into());
    }
    let mut game = opening.replay()?;
    let mut out = Vec::with_capacity(plies.len());
    let mut previous = 0;
    for &ply in plies {
        for action in &moves[previous..ply] {
            game.apply(*action).map_err(|e| e.to_string())?;
        }
        out.push(chess_features::encode(game.position()));
        previous = ply;
    }
    Ok(out)
}
