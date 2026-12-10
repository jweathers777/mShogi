//! Fixed-work Chess search speed of learned models against the classical
//! evaluator: `learned_speed NODES classical|MODEL.nnue...`. Each model file
//! is named by its SHA-256. One thread, a fresh table for each root.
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
