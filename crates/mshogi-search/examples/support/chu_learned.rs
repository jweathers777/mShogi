//! Frozen Chu cost roots and cross-language evaluation samples.
use mshogi_core::chu::{
    Game, GameCommand, GameRecord, GameRequest, LocalPosition, Piece, Position, RootMetadata,
    Square,
};
use mshogi_search::{
    alphabeta::SearchPosition,
    chu::{
        self,
        model::{ChuModel, packed_board},
        position::ChuPosition,
    },
    root,
};
use serde_json::{Value, json};
use std::{hint::black_box, path::Path, time::Instant};

type Error = Box<dyn std::error::Error>;

fn load(path: &str) -> Result<ChuModel, Error> {
    let identity = Path::new(path)
        .file_stem()
        .and_then(|s| s.to_str())
        .ok_or("model file name")?;
    Ok(ChuModel::load(&std::fs::read(path)?, identity)?)
}

fn samples(model: &ChuModel) -> Result<(), Error> {
    fn emit(model: &ChuModel, local: &LocalPosition) -> Result<(), Error> {
        let mut board = ChuPosition::from_local(local);
        board.set_model(model);
        println!(
            "{}",
            json!({"packed":packed_board(local).as_slice(),"side":local.position().side_to_move(),
            "pieces":local.position().pieces().collect::<Vec<_>>(), "protection":local.protection(),
            "score":board.evaluate()})
        );
        Ok(())
    }
    emit(model, &LocalPosition::standard())?;
    let fixtures: Value =
        serde_json::from_str(include_str!("../../../../docs/m4/chu/fixtures.json"))?;
    for case in fixtures["fixtures"].as_array().unwrap() {
        let given = &case["given"];
        let root = &given["root"];
        if !root.is_object() {
            continue;
        }
        let pieces = root["board"]
            .as_array()
            .ok_or("fixture board")?
            .iter()
            .map(|p| -> Result<_, Error> {
                let at: Square = serde_json::from_value(p["at"].clone())?;
                let piece = Piece::from_code(
                    serde_json::from_value(p["side"].clone())?,
                    p["piece"].as_str().ok_or("fixture piece")?,
                )
                .ok_or("invalid fixture identity")?;
                Ok((at, piece))
            })
            .collect::<Result<Vec<_>, _>>()?;
        let mut local = LocalPosition::admit(Position::from_diagram(
            &pieces,
            serde_json::from_value(root["turn"].clone())?,
            RootMetadata::diagram(0),
        )?);
        emit(model, &local)?;
        for cmd in given["commands"]
            .as_array()
            .into_iter()
            .flatten()
            .take_while(|c| c["kind"] == "move")
            .chain(
                [&given["action"], &given["legal_probe"]]
                    .into_iter()
                    .filter(|c| c["route"].is_array()),
            )
        {
            let a = serde_json::from_value(
                json!({"from":cmd["from"], "route":cmd["route"],"promote":cmd["promote"]}),
            )?;
            if local.apply(&a).is_ok() {
                emit(model, &local)?;
            }
        }
    }
    Ok(())
}

pub(super) fn run(args: &[String]) -> Result<(), Error> {
    if let [op, path] = args
        && op == "--eval"
    {
        return samples(&load(path)?);
    }
    let (nodes, names) = args.split_first().ok_or("expected nodes and evaluators")?;
    let nodes = nodes.parse()?;
    let openings: Value = serde_json::from_str(include_str!(
        "../../../../tools/strength/data/chu-openings-v1.json"
    ))?;
    let tactics: Value = serde_json::from_str(include_str!(
        "../../../../tools/strength/data/chu-tactics-v1.json"
    ))?;
    let forcing: Value = serde_json::from_str(include_str!(
        "../../../../tools/strength/data/chu-forcing-v1.json"
    ))?;
    let first_dev = |v: &Value| {
        v["positions"]
            .as_array()
            .unwrap()
            .iter()
            .find(|r| r["split"] == "development")
            .unwrap()["record"]
            .clone()
    };
    let mut roots = vec![];
    for (id, record) in [
        ("opening", openings["openings"][0]["record"].clone()),
        ("compound", first_dev(&tactics)),
        ("sparse", first_dev(&forcing)),
    ] {
        roots.push((id, GameRecord::from_json(&record.to_string())?.to_game()?));
    }
    let mut middle = Game::standard();
    for ply in 0..80 {
        let legal = middle.legal_actions();
        if legal.is_empty() || middle.conclusion().is_some() {
            break;
        }
        let a = legal[(ply * 179 + 97) % legal.len()].clone();
        middle.submit(GameRequest {
            expected: middle.context(),
            actor: middle.position().side_to_move(),
            command: GameCommand::Play { action: a },
        })?;
    }
    roots.push(("middle", middle));
    for name in names {
        let model = (name != "classical").then(|| load(name)).transpose()?;
        let mut observations = vec![];
        for (root_id, game) in &roots {
            let mut board = ChuPosition::from_game(game);
            if let Some(model) = &model {
                board.set_model(model);
            }
            let moves = board.legal_moves();
            let start = Instant::now();
            let mut n = 0;
            for &m in moves.iter().cycle().take(1000) {
                assert!(board.make(m));
                black_box(board.evaluate());
                board.unmake();
                n += 1;
            }
            let incremental_ns = start.elapsed().as_nanos() as f64 / n as f64;
            let refresh_ns = model.as_ref().map(|model| {
                let mut board = ChuPosition::from_game(game);
                let start = Instant::now();
                for &m in moves.iter().cycle().take(n) {
                    assert!(board.make(m));
                    black_box(board.full_score(model));
                    board.unmake();
                }
                start.elapsed().as_nanos() as f64 / n as f64
            });
            let mut engine = chu::new_engine();
            let start = Instant::now();
            let result = root::search_with_evaluator(
                game,
                root::Limits { depth: 64, nodes },
                None,
                &mut engine,
                |p| {
                    if let Some(model) = &model {
                        p.set_model(model);
                    }
                },
                || false,
            )?;
            let seconds = start.elapsed().as_secs_f64();
            observations.push(json!({"root":root_id,"nodes":result.nodes,"depth":result.completed_depth,"seconds":seconds,
                "nodes_per_second":result.nodes as f64/seconds, "incremental_make_eval_undo_ns":incremental_ns,
                "make_refresh_eval_undo_ns":refresh_ns}));
        }
        let bytes = if model.is_some() {
            std::fs::metadata(name)?.len()
        } else {
            0
        };
        println!(
            "{}",
            json!({"evaluator":model.as_ref().map_or(chu::EVALUATOR_ID,ChuModel::identity),"model_bytes":bytes,"roots":observations})
        );
    }
    Ok(())
}
