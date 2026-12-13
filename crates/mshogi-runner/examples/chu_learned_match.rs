//! Clocked native Chu pilot. Each invocation plays one game on its assigned CPU.
use mshogi_core::chu::{Action, Game, GameCommand, GameRecord, GameRequest, GameStatus};
use mshogi_engine::WorkLimits;
use mshogi_runner::experiments::{ClockReceipt, FischerClock, clock_receipt, clock_work};
use mshogi_search::{
    alphabeta::timing::TimeBudget,
    chu::{self, model::ChuModel},
    root,
};
use serde::{Deserialize, Serialize};
use std::{
    io::Read,
    path::Path,
    time::{Duration, Instant},
};

type Error = Box<dyn std::error::Error>;

#[derive(Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
struct Settings {
    opening: GameRecord,
    // Side order. Each participant uses the same native search build.
    evaluators: [String; 2],
    clock: FischerClock,
    max_plies: usize,
    wall_ms: u64,
}

#[derive(Deserialize, Serialize)]
struct Turn {
    evaluator: String,
    side: usize,
    pieces: usize,
    nodes: u64,
    depth: u16,
    score: Option<i32>,
    elapsed_ns: u64,
    receipt: ClockReceipt,
    action: Action,
}

#[derive(Deserialize, Serialize)]
struct Report {
    settings: Settings,
    turns: Vec<Turn>,
    record: GameRecord,
    conclusion: Option<mshogi_core::chu::Conclusion>,
    stop: String,
    elapsed_ms: u64,
}

fn apply(game: &mut Game, action: &Action) -> Result<(), Error> {
    game.submit(GameRequest {
        expected: game.context(),
        actor: game.position().side_to_move(),
        command: GameCommand::Play {
            action: action.clone(),
        },
    })?;
    Ok(())
}

fn replay(report: &Report) -> Result<(), Error> {
    let cfg = &report.settings;
    let mut game = cfg.opening.to_game()?;
    let mut remaining = [cfg.clock.base_ms; 2];
    let mut flagged = false;
    for (i, t) in report.turns.iter().enumerate() {
        let side = game.position().side_to_move().index();
        let charged = t.elapsed_ns.div_ceil(1_000_000);
        let admitted = charged <= remaining[side];
        if flagged
            || i >= cfg.max_plies
            || t.side != side
            || t.evaluator != cfg.evaluators[side]
            || t.pieces != game.position().pieces().count()
            || t.nodes > root::MAX_NODES
            || t.depth > root::MAX_DEPTH
            || t.receipt != clock_receipt(cfg.clock, remaining[side], t.elapsed_ns, admitted)
        {
            return Err("invalid replayed Chu turn or clock ledger".into());
        }
        remaining[side] = t.receipt.after_ms;
        if admitted {
            apply(&mut game, &t.action)?;
        } else {
            flagged = true;
        }
    }
    let correct = match report.stop.as_str() {
        "conclusion" => game.conclusion().is_some() && !flagged,
        "clock_exhausted" => flagged && game.conclusion().is_none(),
        "no_board_actions" => !flagged && game.status() == GameStatus::NoBoardActions,
        "ply_limit" => {
            !flagged && game.conclusion().is_none() && report.turns.len() == cfg.max_plies
        }
        "wall_limit" => !flagged && game.conclusion().is_none() && report.elapsed_ms >= cfg.wall_ms,
        _ => false,
    };
    if !correct
        || game.conclusion() != report.conclusion
        || GameRecord::from_game(&game)? != report.record
    {
        return Err("Chu stop or final record differs on replay".into());
    }
    Ok(())
}

fn run(cfg: Settings, model_dir: &Path) -> Result<Report, Error> {
    if cfg.clock.base_ms == 0 || cfg.max_plies == 0 || cfg.wall_ms == 0 {
        return Err("invalid clock or game bounds".into());
    }
    let load = |id: &str| -> Result<Option<ChuModel>, Error> {
        if id == chu::EVALUATOR_ID {
            return Ok(None);
        }
        if id.len() != 64
            || !id
                .bytes()
                .all(|c| c.is_ascii_hexdigit() && !c.is_ascii_uppercase())
        {
            return Err("invalid Chu model identity".into());
        }
        Ok(Some(ChuModel::load(
            &std::fs::read(model_dir.join(format!("{id}.nnue")))?,
            id,
        )?))
    };
    let models = [load(&cfg.evaluators[0])?, load(&cfg.evaluators[1])?];
    let mut engines = [chu::new_engine(), chu::new_engine()];
    let mut seen = [false; 2];
    let mut game = cfg.opening.to_game()?;
    let mut remaining = [cfg.clock.base_ms; 2];
    let mut turns = vec![];
    let started = Instant::now();
    let stop = loop {
        if game.conclusion().is_some() {
            break "conclusion";
        }
        if turns.len() >= cfg.max_plies {
            break "ply_limit";
        }
        if started.elapsed() >= Duration::from_millis(cfg.wall_ms) {
            break "wall_limit";
        }
        let s = game.position().side_to_move().index();
        let work = clock_work(
            WorkLimits {
                depth: root::MAX_DEPTH,
                nodes: root::MAX_NODES,
                time_ms: None,
            },
            Some(cfg.clock),
            remaining[s],
            !seen[s],
        );
        seen[s] = true;
        let turn = Instant::now();
        let result = match root::search_with_evaluator(
            &game,
            root::Limits {
                depth: work.depth,
                nodes: work.nodes,
            },
            work.time_ms.map(TimeBudget::from_hard_ms),
            &mut engines[s],
            |p| {
                if let Some(model) = &models[s] {
                    p.set_model(model);
                }
            },
            || false,
        ) {
            Err(root::SearchError::NoBoardActions)
                if game.status() == GameStatus::NoBoardActions =>
            {
                break "no_board_actions";
            }
            other => other?,
        };
        let elapsed_ns = turn.elapsed().as_nanos() as u64;
        let Some(chu::Decision::Choose(action)) = result.decision else {
            return Err("missing Chu decision on playable turn".into());
        };
        let admitted = elapsed_ns.div_ceil(1_000_000) <= remaining[s];
        let receipt = clock_receipt(cfg.clock, remaining[s], elapsed_ns, admitted);
        remaining[s] = receipt.after_ms;
        let pieces = game.position().pieces().count();
        if admitted {
            apply(&mut game, &action)?;
        }
        turns.push(Turn {
            evaluator: models[s]
                .as_ref()
                .map_or(chu::EVALUATOR_ID, ChuModel::identity)
                .into(),
            side: s,
            pieces,
            nodes: result.nodes,
            depth: result.completed_depth,
            score: result.score,
            elapsed_ns,
            receipt,
            action,
        });
        if !admitted {
            break "clock_exhausted";
        }
    };
    let report = Report {
        settings: cfg,
        turns,
        record: GameRecord::from_game(&game)?,
        conclusion: game.conclusion(),
        stop: stop.into(),
        elapsed_ms: started.elapsed().as_millis() as u64,
    };
    replay(&report)?;
    Ok(report)
}

fn main() -> Result<(), Error> {
    let mut data = String::new();
    std::io::stdin().read_to_string(&mut data)?;
    let op = std::env::args()
        .nth(1)
        .ok_or("expected model directory or --replay")?;
    if op == "--replay" {
        return replay(&serde_json::from_str(&data)?);
    }
    let report = run(serde_json::from_str(&data)?, Path::new(&op))?;
    serde_json::to_writer(std::io::stdout().lock(), &report)?;
    Ok(())
}
