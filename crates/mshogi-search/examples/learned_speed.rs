//! Fixed-work Chess search speed of learned models against the classical
//! evaluator: `learned_speed NODES classical|MODEL.nnue...`. Each model file
//! is named by its SHA-256. One thread, a fresh table for each root.
#[path = "support/chu_learned.rs"]
mod chu;
use mshogi_core::chess::{AdjudicatedGame, ClaimPolicy};
use mshogi_search::{
    chess_engine::ChessEngine,
    chess_model::{self, Evaluator},
    search::SearchLimits,
};
use std::{path::Path, sync::Arc, time::Instant};

type Error = Box<dyn std::error::Error>;

const ROOTS: [&str; 8] = [
    "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
    "r1bq1rk1/pp2bppp/2n1pn2/3p4/2PP4/2N1PN2/PP3PPP/R2QKB1R b KQ - 0 8",
    "r2q1rk1/ppp2ppp/2n1bn2/3pp3/1bPP4/2N1PN2/PPQ1BPPP/R1B1K2R w KQ - 0 8",
    "r3k2r/pp3ppp/2n5/8/8/2N5/PP3PPP/R3K2R w KQkq - 0 1",
    "4r1k1/1p3ppp/p7/3Q4/8/1P4P1/P4P1P/6K1 b - - 1 30",
    "2r3k1/p4p1p/1p4p1/8/8/1P4P1/P4P1P/2R3K1 b - - 0 25",
    "8/5k2/3p4/2pP1p2/2P2P2/4K3/8/8 w - - 0 40",
    "6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1",
];

fn main() -> Result<(), Error> {
    let args: Vec<String> = std::env::args().skip(1).collect();
    if args.first().is_some_and(|s| s == "--chu") {
        return chu::run(&args[1..]);
    }
    if args.first().is_some_and(|s| s == "--shogi") {
        return shogi_speed(&args[1..]);
    }
    let (nodes, models) = args.split_first().ok_or("expected NODES and evaluators")?;
    let nodes: u64 = nodes.parse()?;
    for name in models {
        let evaluator = if name == "classical" {
            Evaluator::Classical
        } else {
            let id = Path::new(name)
                .file_stem()
                .ok_or("model file name")?
                .to_string_lossy();
            Evaluator::Learned(Arc::new(chess_model::load(&std::fs::read(name)?, &id)?))
        };
        let (mut visited, mut seconds) = (0, 0.0);
        for fen in ROOTS {
            let game = AdjudicatedGame::from_fen(fen, ClaimPolicy::ExplicitOnly)
                .map_err(|e| format!("{e:?}"))?;
            let mut engine = ChessEngine::new(16);
            engine.set_evaluator(evaluator.clone());
            let start = Instant::now();
            let result = engine
                .search(
                    &game,
                    SearchLimits {
                        depth: 64,
                        nodes: Some(nodes),
                    },
                    Default::default(),
                    || false,
                )
                .map_err(|e| format!("{e:?}"))?
                .result;
            seconds += start.elapsed().as_secs_f64();
            visited += result.nodes;
        }
        println!(
            "{{\"evaluator\":\"{}\",\"nodes\":{visited},\"seconds\":{seconds:.3},\"nodes_per_second\":{:.0}}}",
            evaluator.identity(),
            visited as f64 / seconds
        );
    }
    Ok(())
}

/// Reuse the frozen Standard Shogi benchmark roots for node rate. The eval
/// operation scores supplied SFENs for cross-language model export checks.
fn shogi_speed(args: &[String]) -> Result<(), Error> {
    use mshogi_core::shogi::{
        CounterSource, Game, GameCommand, GameRequest, GameRoot, Position, RootCategory, RootError,
    };
    use mshogi_search::{
        alphabeta::SearchPosition,
        root,
        shogi::{self, model::ShogiModel, position::ShogiPosition},
    };
    fn load(path: &str) -> Result<ShogiModel, Error> {
        let id = Path::new(path)
            .file_stem()
            .and_then(|s| s.to_str())
            .ok_or("model file name")?;
        Ok(ShogiModel::load(&std::fs::read(path)?, id)?)
    }
    if let [op, path, sfens @ ..] = args
        && op == "--eval"
    {
        let model = load(path)?;
        for sfen in sfens {
            let mut board = ShogiPosition::from_position(&Position::from_sfen(sfen)?);
            board.set_model(&model);
            println!("{}", board.evaluate());
        }
        return Ok(());
    }
    let (nodes, names) = args.split_first().ok_or("expected NODES and models")?;
    let nodes = nodes.parse()?;
    let catalog: serde_json::Value = serde_json::from_str(include_str!(
        "../../../tools/strength/data/shogi-bench-v1.json"
    ))?;
    let mut roots = vec![];
    for row in catalog["positions"].as_array().unwrap() {
        let mut game = if let Some(sfen) = row["sfen"].as_str() {
            let position = Position::from_sfen(sfen)?;
            let root = match GameRoot::import(
                position.clone(),
                RootCategory::FullMaterialDiagram,
                CounterSource::Supplied,
            ) {
                Err(RootError::CategoryMismatch) => GameRoot::import(
                    position,
                    RootCategory::ReducedMaterialDiagram,
                    CounterSource::Supplied,
                ),
                other => other,
            }
            .map_err(|error| format!("{error:?}"))?;
            Game::from_root(root)
        } else {
            Game::new()
        };
        for action in row["moves"].as_array().unwrap() {
            game.submit(GameRequest {
                expected: game.context(),
                actor: game.position().side_to_move(),
                command: GameCommand::Play(action.as_str().unwrap().parse()?),
            })
            .map_err(|error| format!("{error:?}"))?;
        }
        roots.push(game);
    }
    for name in names {
        let model = (name != "classical").then(|| load(name)).transpose()?;
        let (mut visited, mut seconds) = (0, 0.0);
        for game in &roots {
            let mut engine = shogi::new_engine();
            let start = Instant::now();
            let result = root::search_with_evaluator(
                game,
                root::Limits { depth: 64, nodes },
                None,
                &mut engine,
                |p| {
                    if let Some(model) = &model {
                        p.set_model(model)
                    }
                },
                || false,
            )?;
            seconds += start.elapsed().as_secs_f64();
            visited += result.nodes;
        }
        println!(
            "{}",
            serde_json::json!({"evaluator": model.as_ref().map_or(shogi::EVALUATOR_ID,ShogiModel::identity),
            "roots":roots.len(),"nodes":visited,"seconds":seconds,"nodes_per_second":visited as f64/seconds})
        );
    }
    Ok(())
}
