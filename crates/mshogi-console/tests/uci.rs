//! Exercise the actual UCI child process, including simultaneous search/input.
mod support;
use mshogi_core::chess::{AdjudicatedGame, ClaimPolicy};
use std::{
    io::Write,
    thread,
    time::{Duration, Instant},
};
use support::protocol::Engine;
trait ChessProtocol {
    fn line(&self) -> String;
    fn best(&self) -> (String, Vec<String>);
    fn finish_chess(self) -> String;
}
impl ChessProtocol for Engine {
    fn line(&self) -> String {
        let line = self
            .lines
            .recv_timeout(Duration::from_secs(15))
            .expect("UCI response deadline");
        assert!(
            line == "uciok"
                || line == "readyok"
                || ["id name ", "id author ", "option ", "info ", "bestmove "]
                    .iter()
                    .any(|prefix| line.starts_with(prefix)),
            "nonprotocol stdout: {line:?}"
        );
        line
    }
    fn best(&self) -> (String, Vec<String>) {
        let mut info = Vec::new();
        loop {
            let line = self.line();
            if let Some(action) = line.strip_prefix("bestmove ") {
                return (action.into(), info);
            }
            assert!(line.starts_with("info "), "unexpected response: {line}");
            info.push(line);
        }
    }
    fn finish_chess(self) -> String {
        let (code, errors, _) = self.finish_with_timeout(true, Duration::from_secs(15));
        assert_eq!(code, 0);
        errors
    }
}
fn legal(fen: &str, text: &str) {
    let game = AdjudicatedGame::from_fen(fen, ClaimPolicy::ExplicitOnly).unwrap();
    assert!(
        game.position()
            .legal_actions()
            .contains(&text.parse().unwrap()),
        "illegal bestmove {text}"
    );
}
const START: &str = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";

#[test]
fn handshake_readiness_and_live_stop_keep_stdout_protocol_only() {
    let mut engine = Engine::new(&["uci"]);
    engine.raw("  ignored-token  uci\r\n");
    let name = engine.line();
    assert!(name.starts_with("id name mShogi "));
    assert!(name.ends_with(mshogi_search::chess_model::DEFAULT_MODEL_SHA256));
    assert_eq!(engine.line(), "id author John Weathers");
    assert_eq!(
        engine.line(),
        "option name ClaimPolicy type combo default explicit var explicit var auto"
    );
    assert_eq!(
        engine.line(),
        "option name Hash type spin default 64 min 1 max 4096"
    );
    assert_eq!(
        engine.line(),
        format!(
            "option name ChessEvaluator type string default {}",
            mshogi_search::chess_model::DEFAULT_MODEL_SHA256
        )
    );
    assert_eq!(engine.line(), "uciok");
    engine.raw("ucinewgame\nisready\nposition startpos\ngo infinite\nisready\n");
    assert_eq!(engine.line(), "readyok");
    assert_eq!(
        engine.line(),
        "readyok",
        "readiness must answer while thinking"
    );
    assert!(
        engine
            .lines
            .recv_timeout(Duration::from_millis(20))
            .is_err(),
        "infinite must await stop"
    );
    engine.raw("stop\n");
    let (best, info) = engine.best();
    legal(START, &best);
    assert_eq!(info.len(), 2);
    assert!(info[0].starts_with("info depth "));
    assert_eq!(
        info[1],
        format!(
            "info string ChessEvaluator {}",
            mshogi_search::chess_model::DEFAULT_MODEL_SHA256
        )
    );
    let errors = engine.finish_chess();
    assert!(errors.is_empty() || errors.contains("no completed iteration"));
}
#[test]
fn deterministic_depth_and_node_limits_return_legal_bestmoves() {
    let mut engine = Engine::new(&["uci"]);
    // The pinned centipawn expectation below belongs to the classical evaluator.
    engine.send("setoption name ChessEvaluator value classical");
    assert_eq!(
        engine.line(),
        format!(
            "info string ChessEvaluator {}",
            mshogi_search::chess_eval::EVALUATOR_ID
        )
    );
    engine.raw("position fen 7k/8/5KQ1/8/8/8/8/8 w - - 0 1\ngo depth 1\n");
    let (best, info) = engine.best();
    assert_eq!(best, "g6g7");
    assert!(info[0].contains("score mate 1"));
    engine.raw("position startpos\ngo nodes 0\n");
    let (best, info) = engine.best();
    assert_eq!(best, "a2a3", "zero-work deterministic legal fallback");
    assert!(info[0].contains("depth 0 nodes 0"));
    engine.raw("go depth 1 nodes 20\n");
    let (best, info) = engine.best();
    legal(START, &best);
    assert!(
        info[0].contains("depth 0 nodes 20"),
        "root plus 20 legal leaves require at least 21 visits"
    );
    assert!(!info[0].contains("score "));
    engine.raw("go depth 1 nodes 1000\n");
    let (best, info) = engine.best();
    legal(START, &best);
    let fields: Vec<_> = info[0].split_whitespace().collect();
    assert_eq!(&fields[..4], &["info", "depth", "1", "nodes"]);
    let visits: u64 = fields[4].parse().unwrap();
    assert!(
        (21..=1000).contains(&visits),
        "PVS counts root/leaves plus any re-search"
    );
    assert!(info[0].contains("seldepth 1"));
    assert!(info[0].contains("score cp 52"));
    assert!(engine.finish_chess().contains("no completed iteration"));
}
#[test]
fn position_replays_history_and_invalid_sequence_is_atomic() {
    let mut engine = Engine::new(&["uci"]);
    engine.raw("position startpos moves e2e4\nisready\n");
    assert_eq!(engine.line(), "readyok");
    engine.raw("position startpos moves d2d4 e7e4\ngo depth 1\n");
    let (best, _) = engine.best();
    let mut game = AdjudicatedGame::new(ClaimPolicy::ExplicitOnly);
    game.apply("e2e4".parse().unwrap()).unwrap();
    assert!(
        game.position()
            .legal_actions()
            .contains(&best.parse().unwrap())
    );
    let action: mshogi_core::chess::Action = best.parse().unwrap();
    assert_eq!(
        game.position().piece_at(action.from).unwrap().color,
        mshogi_core::chess::Color::Black
    );
    assert!(engine.finish_chess().contains("move 2:"));
}
#[test]
fn uci_gives_a_move_where_a_claim_exists_and_scores_rule_draws_as_draws() {
    // The UCI adapter cannot make a draw claim, so the engine always gives a
    // move. The search still scores a position that the fifty-move rule or a
    // repetition decides as a draw, because the opponent or the controller can
    // claim it. A mate is never hidden by the move counter.
    let mut engine = Engine::new(&["uci"]);
    for policy in ["explicit", "auto"] {
        engine.raw(&format!("setoption name ClaimPolicy value {policy}\n"));
        engine.raw("position fen 7k/8/5KQ1/8/8/8/8/8 w - - 100 1\ngo depth 1\n");
        let (best, info) = engine.best();
        assert_eq!(best, "g6g7", "the move counter must not hide mate");
        assert!(info[0].contains("score mate 1"));
        for clock in [98, 99, 100] {
            // Black is down a rook and no capture or pawn move is possible.
            let fen = format!("7k/8/8/8/8/8/8/KR6 b - - {clock} 1");
            engine.raw(&format!("position fen {fen}\ngo depth 2\n"));
            let (best, info) = engine.best();
            legal(&fen, &best);
            assert!(info[0].starts_with("info depth 2 "));
            assert_eq!(score(&info[0]), Some(0), "{}", info[0]);
            assert_eq!(first_pv_move(&info[0]), Some(best.as_str()));
        }
        // With the counter at zero the same material is lost for Black.
        engine.raw("position fen 7k/8/8/8/8/8/8/KR6 b - - 0 1\ngo depth 2\n");
        assert!(losing_rook_score(&engine.best().1[0]));
    }
    let stderr = engine.finish_chess();
    assert!(!stderr.contains("fallback"), "{stderr}");
}
#[test]
fn uci_scores_a_repetition_as_a_draw_and_stops_at_fivefold() {
    let mut engine = Engine::new(&["uci"]);
    let cycle = "g8f6 g1f3 f6g8 f3g1 ";
    // Black is down a rook. One repeat: the game is not yet a draw.
    engine.raw(&format!(
        "position fen 6nk/8/8/8/8/8/8/KR4N1 b - - 0 1 moves {cycle}\ngo depth 1\n"
    ));
    let (best, info) = engine.best();
    assert_ne!(best, "0000");
    assert!(losing_rook_score(&info[0]), "{}", info[0]);
    for repeats in [2, 3, 4] {
        engine.raw(&format!(
            "position fen 6nk/8/8/8/8/8/8/KR4N1 b - - 0 1 moves {}\ngo depth 1\n",
            cycle.repeat(repeats)
        ));
        let (best, info) = engine.best();
        assert_eq!(score(&info[0]), Some(0), "{}", info[0]);
        if repeats == 4 {
            // Fivefold: the game is concluded and there is no move.
            assert_eq!(best, "0000");
        } else {
            // A third occurrence can be reached again: Black takes the draw.
            assert_eq!(best, "g8f6");
            assert_eq!(first_pv_move(&info[0]), Some(best.as_str()));
        }
    }
    assert!(!engine.finish_chess().contains("fallback"));
}
#[test]
fn movetime_and_increment_clock_budgets_stop_live_search() {
    let mut engine = Engine::new(&["uci"]);
    for go in [
        "go movetime 15",
        "go wtime 100 btime 100 winc 2 binc 2 movestogo 10",
    ] {
        engine.raw(&format!("position startpos\n{go}\n"));
        let (best, info) = engine.best();
        legal(START, &best);
        assert!(info[0].contains("time "));
    }
    engine.raw("position startpos moves e2e4\ngo wtime 1000 btime 0 winc 10 binc 0\n");
    let (_, info) = engine.best();
    assert!(
        info[0].contains("depth 0 nodes 0"),
        "zero own clock stops before first node"
    );
    let errors = engine.finish_chess();
    assert!(errors.is_empty() || errors.contains("no completed iteration"));
}
#[test]
fn infinite_terminal_waits_for_stop_and_new_position_suppresses_stale_output() {
    let mut engine = Engine::new(&["uci"]);
    engine.raw("position fen 7k/5K2/6Q1/8/8/8/8/8 b - - 0 1\ngo infinite\nisready\n");
    assert_eq!(engine.line(), "readyok");
    assert!(
        engine
            .lines
            .recv_timeout(Duration::from_millis(20))
            .is_err()
    );
    engine.raw("position startpos\nisready\n");
    assert_eq!(engine.line(), "readyok");
    assert!(
        engine
            .lines
            .recv_timeout(Duration::from_millis(20))
            .is_err(),
        "no bestmove from superseded infinite search"
    );
    engine.raw("position fen 7k/5K2/6Q1/8/8/8/8/8 b - - 0 1\ngo infinite\nstop\n");
    assert_eq!(engine.best().0, "0000");
    let errors = engine.finish_chess();
    assert!(errors.is_empty() || errors.contains("no completed iteration"));
}
#[test]
fn invalid_input_and_unsupported_controls_recover_without_stdout_diagnostics() {
    let mut engine = Engine::new(&["uci"]);
    engine.raw(
        "go ponder\ngo depth -1\ngo searchmoves e2e4\ngo winc 100\nsetoption name Ponder value true\n\
         setoption name Hash value 0\nsetoption name Hash value 16\n",
    );
    engine
        .input
        .as_mut()
        .unwrap()
        .write_all(&[0xff, b'\n'])
        .unwrap();
    engine.raw("isready\n");
    assert_eq!(engine.line(), "readyok");
    engine.raw("position startpos\ngo depth 1\n");
    legal(START, &engine.best().0);
    let errors = engine.finish_chess();
    assert!(errors.contains("unsupported go control"));
    assert!(errors.contains("unsigned decimal"));
    assert!(errors.contains("unsupported option"));
    assert!(errors.contains("Hash must be in 1..=4096"));
    assert!(errors.contains("moving side"));
    assert!(errors.contains("ASCII"));
}
#[test]
fn quit_terminates_during_unbounded_search_without_waiting_for_join() {
    let mut engine = Engine::new(&["uci"]);
    engine.raw("position startpos\ngo infinite\nisready\n");
    assert_eq!(engine.line(), "readyok");
    let errors = engine.finish_chess();
    assert!(errors.is_empty() || errors.contains("no completed iteration"));
}

fn assert_representation_failure(go: &str) {
    let mut engine = Engine::new(&["uci"]);
    // Black has legal root actions, but the game cannot represent any
    // of them: each one would overflow the fullmove counter. Do not disguise
    // that as a selected root move or an alleged zero-node search.
    engine.raw(&format!(
        "position fen 7k/8/8/8/8/8/8/KR6 b - - 0 4294967295\n{go}\n"
    ));
    let deadline = Instant::now() + Duration::from_secs(15);
    loop {
        if let Some(status) = engine.child.try_wait().unwrap() {
            assert!(!status.success(), "search failure must fail the process");
            break;
        }
        assert!(Instant::now() < deadline, "failed search did not terminate");
        thread::sleep(Duration::from_millis(1));
    }
    let stdout: Vec<_> = engine.lines.iter().collect();
    assert!(
        stdout.is_empty(),
        "no invented info or bestmove: {stdout:?}"
    );
    let errors = engine.errors.take().unwrap().join().unwrap();
    assert!(errors.contains("search request"), "{errors}");
    assert!(errors.contains("CounterOverflow"), "{errors}");
    assert!(!errors.contains("returning legal fallback"), "{errors}");
}

#[test]
fn root_representation_failure_exits_without_fabricated_result() {
    assert_representation_failure("go depth 2");
}
#[test]
fn infinite_search_failure_exits_immediately_without_waiting_for_stop() {
    assert_representation_failure("go infinite");
}

fn score(info: &str) -> Option<i32> {
    info.split("score cp ")
        .nth(1)
        .and_then(|s| s.split_whitespace().next())
        .and_then(|s| s.parse().ok())
}
fn first_pv_move(info: &str) -> Option<&str> {
    info.split(" pv ")
        .nth(1)
        .and_then(|s| s.split_whitespace().next())
}

// Independent material fixture: Black is down a rook.
// Positional terms may change centipawns; they must not turn that into a draw.
fn losing_rook_score(info: &str) -> bool {
    info.split("score cp ")
        .nth(1)
        .and_then(|s| s.split_whitespace().next())
        .and_then(|s| s.parse::<i32>().ok())
        .is_some_and(|score| score < -400)
}

#[test]
fn selects_verified_model_reports_it_and_retires_running_search() {
    let dir = support::cli::Dir::new();
    let sha = "00d019343c9a2f868d134a6682f8457155f15259d1e22b751b4c9e5759c1a2c6";
    std::fs::write(
        dir.0.join(format!("{sha}.nnue")),
        include_bytes!("../../../tools/learning/fixture/synthetic.nnue"),
    )
    .unwrap();
    let mut engine = Engine::with_env(&["uci"], &[("MSHOGI_MODEL_DIR", &dir.0)]);
    engine.send("go infinite");
    engine.send(&format!("setoption name ChessEvaluator value {sha}"));
    assert_eq!(engine.line(), format!("info string ChessEvaluator {sha}"));
    engine.send("go depth 1");
    let (mv, info) = engine.best();
    legal(START, &mv);
    assert!(info.contains(&format!("info string ChessEvaluator {sha}")));
    engine.send("setoption name ChessEvaluator value absent");
    assert!(engine.line().contains("ChessEvaluator error"));
    engine.send("go depth 1");
    assert_eq!(engine.best().0, "0000");
    engine.send("setoption name ChessEvaluator value classical");
    assert_eq!(
        engine.line(),
        format!(
            "info string ChessEvaluator {}",
            mshogi_search::chess_eval::EVALUATOR_ID
        )
    );
    engine.send("go depth 1");
    legal(START, &engine.best().0);
    assert!(engine.finish_chess().contains("SHA-256"));
}
