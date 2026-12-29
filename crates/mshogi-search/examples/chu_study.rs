//! Read history-preserving Chu research requests as JSON Lines. Each search starts with a fresh table.
use mshogi_core::chu::{Base, Game, GameCommand, GameRecord, GameRequest, Piece, Side, Square};
use mshogi_search::{
    alphabeta::{self, SearchPosition, study::Settings, timing::TimeBudget},
    chu::{
        self, eval,
        model::{ChuModel, cell, packed_board},
        position::ChuPosition,
    },
    root,
};
use serde_json::{Value, json};
use std::{
    io::{self, BufRead},
    path::Path,
    time::Instant,
};

type Error = Box<dyn std::error::Error>;

fn settings(row: &Value) -> Result<Settings, Error> {
    let policy = row["policy"].as_str().unwrap_or("normal");
    if ![
        "normal",
        "off",
        "aspiration",
        "futility",
        "razoring",
        "delta",
        "improving",
        "singular",
    ]
    .contains(&policy)
    {
        return Err("unsupported search policy".into());
    }
    let use_rule = |name| policy == "normal" || policy == name;
    let scale = row["scale"].as_f64().unwrap_or(1.0);
    if !scale.is_finite() || scale <= 0.0 {
        return Err("invalid scale".into());
    }
    Ok(Settings {
        scale,
        aspiration: use_rule("aspiration"),
        futility: use_rule("futility"),
        razoring: use_rule("razoring"),
        delta: use_rule("delta"),
        improving: use_rule("improving"),
        singular: use_rule("singular"),
    })
}

fn children(game: &Game) -> Result<Value, Error> {
    let mut list = Vec::new();
    for action in game.legal_actions() {
        let mover = game.position().side_to_move();
        let mover_piece = game.position().piece(action.from);
        let mut next = game.fork();
        next.submit(GameRequest {
            expected: next.context(),
            actor: mover,
            command: GameCommand::Play {
                action: action.clone(),
            },
        })?;
        let local = next.local_position();
        let victims = game.position().pieces().count() - next.position().pieces().count();
        let replies = next.legal_actions();
        let double_captures = replies
            .iter()
            .filter(|a| {
                a.route.len() == 2
                    && a.route[0] != a.route[1]
                    && a.route
                        .iter()
                        .all(|&sq| next.position().piece(sq).is_some_and(|p| p.side == mover))
            })
            .count();
        let judge = root::search(
            &next,
            root::Limits {
                depth: 3,
                nodes: 100_000,
            },
        )?;
        list.push(
            json!({"action":action,"mover_piece":mover_piece,"victims":victims,
            "reply_mobility":replies.len(),"double_capture_replies":double_captures,
            "reply_royal_threat":ChuPosition::from_local(local).in_check(),
            "mover_cp3":judge.score.map(|cp| -cp),"child_depth":judge.completed_depth,
            "board":packed_board(local).as_slice(),"side":next.position().side_to_move().index(),
            "outcome":next.conclusion()}),
        );
    }
    Ok(
        json!({"children":list,"side":game.position().side_to_move().index(),
              "board":packed_board(game.local_position()).as_slice()}),
    )
}

fn probe(row: &Value, model: Option<&ChuModel>) -> Result<Value, Error> {
    let game = GameRecord::from_json(&row["record"].to_string())?.to_game()?;
    if row["children"] == true {
        return children(&game);
    }
    let settings = settings(row)?;
    let nodes = row["nodes"].as_u64().unwrap_or(root::MAX_NODES);
    let depth = u16::try_from(row["depth"].as_u64().unwrap_or(64))?;
    let time = row["ms"].as_u64().map(TimeBudget::from_hard_ms);
    let mut engine = chu::new_engine().with_study(settings);
    let describe = row["qscore"] == true;
    if row["cache"] == "pressure" {
        let mut bytes = vec![0_u8; 256 * 1024 * 1024];
        for line in bytes.chunks_mut(64) {
            line[0] = 1;
        }
        std::hint::black_box(&bytes);
    }
    let start = Instant::now();
    let result = root::search_with_evaluator(
        &game,
        root::Limits { depth, nodes },
        time,
        &mut engine,
        |p| {
            if let Some(m) = model {
                p.set_model(m)
            }
        },
        || false,
    )?;
    let elapsed = start.elapsed().as_secs_f64();
    let counts = engine.study_counts();
    let (static_cp, q_cp) = if describe && game.conclusion().is_none() {
        let mut pos = ChuPosition::from_game(&game);
        if let Some(m) = model {
            pos.set_model(m);
        }
        let raw = pos.evaluate();
        let mut q = chu::new_engine().with_study(settings);
        let s = q.search(
            &mut pos,
            alphabeta::Limits {
                depth: 0,
                nodes: Some(nodes),
                hard: None,
                soft: None,
                clock: false,
            },
            &mut || false,
        );
        (
            Some(if settings.scale == 1.0 {
                raw
            } else {
                settings.scaled(raw)
            }),
            s.score,
        )
    } else {
        (None, None)
    };
    Ok(
        json!({"score":result.score,"depth":result.completed_depth,"nodes":result.nodes,"seconds":elapsed,
           "pv":result.principal_variation,"terminal":game.conclusion(),
           "static":static_cp,"qscore":q_cp,"qnodes":counts.qnodes,"aspiration_retries":counts.aspiration_retries,
           "futility":counts.futility,"razoring":counts.razoring,"stand_pat":counts.stand_pat,"delta":counts.delta}),
    )
}

/// Mover-owned placement for all 41 packed Chu identities, including both protected Lions.
fn classical_table() -> Value {
    let mut scores = vec![vec![0; 144]; 41];
    for base in Base::ALL {
        for promoted in [false, true] {
            let Some(piece) = Piece::new(Side::Sente, base, promoted) else {
                continue;
            };
            for at in Square::all() {
                let score = eval::DEFAULT[eval::index(piece.face())] + eval::placement(piece, at);
                scores[usize::from(cell(piece, false) - 1)][at.index()] = score;
                if piece.is_lion() {
                    scores[usize::from(cell(piece, true) - 1)][at.index()] = score;
                }
            }
        }
    }
    json!({"placement": scores, "tempo": eval::DEFAULT[eval::COUNT - 1]})
}

fn main() -> Result<(), Error> {
    let path = std::env::args().nth(1).ok_or("model path or classical")?;
    if path == "--classical-table" {
        println!("{}", classical_table());
        return Ok(());
    }
    let model = if path == "classical" {
        None
    } else {
        let id = Path::new(&path)
            .file_stem()
            .and_then(|s| s.to_str())
            .ok_or("model identity")?;
        Some(ChuModel::load(&std::fs::read(&path)?, id)?)
    };
    for line in io::stdin().lock().lines() {
        println!("{}", probe(&serde_json::from_str(&line?)?, model.as_ref())?);
    }
    Ok(())
}
