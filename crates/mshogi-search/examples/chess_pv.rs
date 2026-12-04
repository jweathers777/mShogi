//! Training-only search-line collector. All searches start with an empty transposition table.
use mshogi_core::chess::{Action, AdjudicatedGame, ClaimPolicy};
use mshogi_search::{
    alphabeta::{MATE_BOUND, SearchPosition},
    chess_bitboard::ChessPosition,
    chess_engine::ChessEngine,
    chess_features,
    chess_model::{Evaluator, Model},
    search::{SearchChoice, SearchDecision, SearchLimits, SearchResult, SearchStatus},
};
use serde_json::{Value, json};
use std::io::{self, BufRead};
use std::sync::Arc;

type Error = Box<dyn std::error::Error>;

fn search(
    game: &AdjudicatedGame,
    model: &Evaluator,
    depth: u16,
    nodes: u64,
    mb: usize,
) -> Result<SearchResult, Error> {
    let mut engine = ChessEngine::new(mb);
    engine.set_evaluator(model.clone());
    Ok(engine
        .search(
            game,
            SearchLimits {
                depth,
                nodes: Some(nodes),
            },
            Default::default(),
            || false,
        )?
        .result)
}

fn choice(report: &SearchResult) -> Option<Action> {
    match report.decision {
        Some(SearchDecision::Choose(SearchChoice::Move(m))) if report.completed_depth > 0 => {
            Some(m)
        }
        _ => None,
    }
}

fn label(game: &AdjudicatedGame, depth: u16, nodes: u64) -> Result<Value, Error> {
    if let Some(outcome) = game.outcome() {
        return Ok(json!({"kind":"terminal","outcome":outcome}));
    }
    let report = search(game, &Evaluator::Classical, depth, nodes, 4)?;
    let kind = match report.decision {
        Some(SearchDecision::Choose(SearchChoice::Claim(_))) => "claim",
        _ if choice(&report).is_none() || report.score.is_none() => "incomplete",
        _ if report.score.is_some_and(|s| s.abs() >= MATE_BOUND) => "mate",
        _ => "finite",
    };
    Ok(
        json!({"kind":kind,"child_cp":report.score,"depth":report.completed_depth,"nodes":report.nodes}),
    )
}

fn branch(game: &AdjudicatedGame, action: Action, model: &Evaluator) -> Result<Value, Error> {
    let mut tip = game.clone();
    tip.apply(action)?;
    let child = chess_features::encode(tip.position());
    let judgment = label(&tip, 16, 524_288)?;
    if judgment["kind"] != "finite" {
        return Ok(json!({"move":action,"child":child,"reason":judgment["kind"],"judge":judgment}));
    }
    let bounded = search(&tip, model, 12, 16_384, 4)?;
    // A node stop can replace the last complete PV with a partial root result.
    let shallow = if bounded.status == SearchStatus::NodeLimit && bounded.completed_depth > 0 {
        let completed = search(&tip, model, bounded.completed_depth, 16_384, 4)?;
        if completed.status != SearchStatus::Complete
            || completed.completed_depth != bounded.completed_depth
        {
            return Err("could not reconstruct the last complete shallow iteration".into());
        }
        completed
    } else {
        bounded.clone()
    };
    let mut pv = Vec::new();
    let mut reason = None;
    for choice in &shallow.principal_variation {
        match choice {
            SearchChoice::Move(m) => {
                tip.apply(*m)?;
                pv.push(*m);
            }
            SearchChoice::Claim(_) => {
                reason = Some("pv_claim");
                break;
            }
        }
    }
    let inputs = chess_features::encode(tip.position());
    let sign = if pv.len() % 2 == 0 { -1 } else { 1 };
    let mut board = ChessPosition::from_game(&tip);
    board.set_evaluator(model);
    let native_cp = board.evaluate();
    if reason.is_none() {
        reason = if shallow.score.is_none_or(|cp| cp.abs() >= MATE_BOUND)
            || choice(&shallow).is_none()
            || pv.is_empty()
        {
            Some("nonfinite_pv")
        } else if tip.outcome().is_some() || !tip.available_claims().is_empty() {
            Some("terminal_or_claimable_tip")
        } else if inputs[0].len() <= 5 || tip.position().in_check() {
            Some("fallback_or_checked_tip")
        } else if shallow.score != Some(-sign * native_cp) {
            Some("score_disagreement")
        } else {
            None
        };
    }
    Ok(
        json!({"move":action,"child":child,"judge":judgment,"reason":reason,"pv":pv,"tip":inputs,
        "sign":sign,"native_cp":native_cp,"shallow_cp":shallow.score,"shallow_depth":shallow.completed_depth,"shallow_nodes":bounded.nodes,"complete_nodes":shallow.nodes}),
    )
}

fn inspect(req: &Value, model: &Evaluator) -> Result<Value, Error> {
    let mut game = AdjudicatedGame::new(ClaimPolicy::AutoClaim);
    for m in serde_json::from_value::<Vec<Action>>(req["moves"].clone())? {
        game.apply(m)?;
    }
    if let Some(actions) = req.get("repeat") {
        let mut out = Vec::new();
        for m in serde_json::from_value::<[Action; 2]>(actions.clone())? {
            let mut child = game.clone();
            child.apply(m)?;
            out.push(label(&child, 18, 1_048_576)?);
        }
        return Ok(json!(out));
    }
    let played: Action = serde_json::from_value(req["played"].clone())?;
    if !game.position().legal_actions().contains(&played) {
        return Err("incorrect recorded continuation".into());
    }
    let inc = search(&game, model, 128, 50_000, 64)?;
    let teacher = search(&game, &Evaluator::Classical, 16, 131_072, 4)?;
    let mut branches = Vec::new();
    if let (Some(a), Some(b)) = (choice(&inc), choice(&teacher)) {
        let other = if a == b { played } else { b };
        if a != other {
            for m in [a, other] {
                branches.push(branch(&game, m, model)?);
            }
        }
    }
    Ok(
        json!({"root":chess_features::encode(game.position()),"incumbent":choice(&inc),"teacher":choice(&teacher),
        "inc_depth":inc.completed_depth,"inc_nodes":inc.nodes,"teacher_depth":teacher.completed_depth,"teacher_nodes":teacher.nodes,"branches":branches}),
    )
}

fn main() -> Result<(), Error> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let [path, identity] = args.as_slice() else {
        return Err("expected model path and digest".into());
    };
    let model = Evaluator::Learned(Arc::new(Model::from_bytes(
        &std::fs::read(path)?,
        identity,
    )?));
    for line in io::stdin().lock().lines() {
        println!("{}", inspect(&serde_json::from_str(&line?)?, &model)?);
    }
    Ok(())
}
