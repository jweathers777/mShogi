//! Inspect stored Chess histories with the same fresh classical search as bootstrap generation.
use mshogi_core::chess::{AdjudicatedGame, ClaimPolicy};
use mshogi_search::{
    alphabeta::{MATE_BOUND, SearchPosition},
    chess_bitboard::ChessPosition,
    chess_engine::ChessEngine,
    chess_eval,
    chess_model::{self, Evaluator},
    search::{SearchChoice, SearchDecision, SearchLimits, SearchResult},
};
use serde_json::{Value, json};
use std::io::{self, BufRead};

type Error = Box<dyn std::error::Error>;

fn search(game: &AdjudicatedGame, depth: u16, nodes: u64) -> Result<SearchResult, Error> {
    let mut engine = ChessEngine::new(4);
    engine.set_evaluator(Evaluator::Classical);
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

fn observation(result: SearchResult) -> Value {
    let (kind, action) = match result.decision {
        Some(SearchDecision::Choose(SearchChoice::Move(action))) => ("move", Some(action)),
        Some(SearchDecision::Choose(SearchChoice::Claim(_))) => ("claim", None),
        Some(_) => ("terminal", None),
        None => ("incomplete", None),
    };
    json!({"kind":kind,"action":action,"score":result.score,"mate":result.score.is_some_and(|s| s.abs() >= MATE_BOUND),"depth":result.completed_depth,"nodes":result.nodes})
}

fn inspect(request: &Value, evaluator: Option<&Evaluator>) -> Result<Value, Error> {
    let mut game = match request["fen"].as_str() {
        Some(fen) => AdjudicatedGame::from_fen(fen, ClaimPolicy::AutoClaim)?,
        None => AdjudicatedGame::new(ClaimPolicy::AutoClaim),
    };
    for action in request["moves"].as_array().ok_or("missing history")? {
        game.apply(serde_json::from_value(action.clone())?)?;
    }
    if let Some(selected) = evaluator {
        let next = request["next"]
            .as_str()
            .ok_or("missing move for accumulator check")?
            .parse()?;
        let mut board = ChessPosition::from_game(&game);
        board.set_evaluator(selected);
        let before = board.evaluate();
        let mv = board.find(next).ok_or("move missing from search board")?;
        if !board.make(mv) {
            return Err("illegal search board move".into());
        }
        let after = board.evaluate();
        board.unmake();
        return Ok(json!([before, after, board.evaluate()]));
    }
    let static_cp = chess_eval::evaluate(&ChessPosition::from_game(&game));
    let mut searches = serde_json::Map::new();
    for (name, spec) in request["searches"].as_object().ok_or("missing searches")? {
        let limits: (u16, u64) = serde_json::from_value(spec.clone())?;
        searches.insert(
            name.clone(),
            observation(search(&game, limits.0, limits.1)?),
        );
    }
    let mut replies = serde_json::Map::new();
    if let Some(reply) = request.get("reply") {
        let (depth, nodes): (u16, u64) = serde_json::from_value(reply.clone())?;
        for name in ["weak", "strong", "deep"] {
            if let Some(action) = searches.get(name).and_then(|v| v["action"].as_str())
                && !replies.contains_key(action)
            {
                let mut after = game.clone();
                after.apply(action.parse()?)?;
                replies.insert(
                    action.to_owned(),
                    observation(search(&after, depth, nodes)?),
                );
            }
        }
    }
    Ok(json!({"static_cp":static_cp,"searches":searches,"replies":replies}))
}

fn main() -> Result<(), Error> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let evaluator = match args.as_slice() {
        [] => None,
        [flag, path, digest] if flag == "--accumulator" => Some(Evaluator::Learned(
            std::sync::Arc::new(chess_model::load(&std::fs::read(path)?, digest)?),
        )),
        _ => return Err("expected no arguments or --accumulator MODEL SHA256".into()),
    };
    for line in io::stdin().lock().lines() {
        let request = serde_json::from_str(&line?)?;
        println!("{}", inspect(&request, evaluator.as_ref())?);
    }
    Ok(())
}
