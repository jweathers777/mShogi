//! Test-only child that speaks the classic engine protocol with the current
//! rules, plus scripted faults. Never an opponent. The mode is the first
//! argument, else the content of `fixture-mode` beside the executable, else
//! "good".
use mshogi_core::{chu, tenjiku};
use mshogi_engine::game::{Chu, Tenjiku};
use mshogi_runner::classic::{ClassicGame, encode, play, signature};
use std::io::{self, BufRead, Write};

fn mode() -> String {
    std::env::args().nth(1).unwrap_or_else(|| {
        std::env::current_exe()
            .ok()
            .and_then(|exe| std::fs::read_to_string(exe.with_file_name("fixture-mode")).ok())
            .map_or_else(|| "good".into(), |text| text.trim().to_owned())
    })
}
/// Change the first square of a board signature.
fn altered(board: &str) -> String {
    let first = if board.starts_with('.') { "b" } else { "." };
    format!("{first}{}", &board[1..])
}

fn session<G: ClassicGame>(
    mut game: G::Game,
    mode: &str,
    lines: &mut impl Iterator<Item = String>,
    out: &mut impl Write,
) {
    for line in lines {
        let words: Vec<_> = line.split(' ').collect();
        let reply = match words[0] {
            "quit" => return,
            "board" => format!("board 0 {} 0 in_progress", signature::<G>(&game)),
            "state" => match G::state(&game) {
                Some(state) if mode == "wrong-state" => format!("state {state} x"),
                Some(state) => format!("state {state}"),
                None => "error unknown command".into(),
            },
            "play" if mode == "refuse-play" => "error illegal".into(),
            "play" if mode == "eof-on-play" => return,
            "play" => {
                let found = G::legal(&game)
                    .into_iter()
                    .find(|c| encode::<G>(&game, c).as_deref() == Ok(words[1]));
                match found {
                    Some(choice) => {
                        play::<G>(&mut game, &choice).unwrap();
                        let board = signature::<G>(&game);
                        if mode == "wrong-board" {
                            format!("ok {}", altered(&board))
                        } else {
                            format!("ok {board}")
                        }
                    }
                    None => format!("error illegal {}", words[1]),
                }
            }
            "go" => {
                let value = |key: &str| {
                    words
                        .windows(2)
                        .find(|w| w[0] == key)
                        .map(|w| w[1].parse::<u64>().unwrap())
                };
                let depth = value("depth").unwrap();
                let nodes = value("nodes").unwrap();
                let timed = value("movetime").is_some();
                let (depth, status) = if timed {
                    (1, "stopped")
                } else {
                    (depth, "complete")
                };
                let choice = G::legal(&game).into_iter().next().unwrap();
                let text = encode::<G>(&game, &choice).unwrap();
                let mut next = game.clone();
                play::<G>(&mut next, &choice).unwrap();
                let after = signature::<G>(&next);
                match mode {
                    "eof-on-go" => return,
                    "die-on-go" => {
                        eprintln!("fixture died during a search");
                        std::process::exit(3)
                    }
                    "hang-on-go" => {
                        std::thread::sleep(std::time::Duration::from_secs(20));
                        return;
                    }
                    "malformed-go" => "bestmove".into(),
                    "nomove" => "nomove depth 0 nodes 1 status stopped".into(),
                    "overcap" => format!(
                        "bestmove {text} after {after} depth 1 score 0 nodes {} qnodes 0 status stopped elapsed_ms 0",
                        nodes + 1
                    ),
                    "divergent-move" => format!(
                        "bestmove {text} after {} depth 1 score 0 nodes 1 qnodes 0 status stopped elapsed_ms 0",
                        signature::<G>(&game)
                    ),
                    _ => {
                        writeln!(out, "info depth 1 score 7 nodes 1 qnodes 0").unwrap();
                        format!(
                            "bestmove {text} after {after} depth {depth} score 10000000 nodes {depth} qnodes 0 status {status} elapsed_ms 0"
                        )
                    }
                }
            }
            _ => "error unknown command".into(),
        };
        writeln!(out, "{reply}").unwrap();
        out.flush().unwrap();
    }
}

fn main() {
    let mode = mode();
    let stdin = io::stdin();
    let mut lines = stdin.lock().lines().map_while(Result::ok);
    let mut out = io::stdout().lock();
    let Some(first) = lines.next() else { return };
    let words: Vec<_> = first.split(' ').collect();
    let start = match words.as_slice() {
        ["new", "chu", profile] => {
            Some(("chu", *profile, signature::<Chu>(&chu::Game::standard())))
        }
        ["new", "tenjiku", profile] => tenjiku::Profile::ALL
            .into_iter()
            .find(|p| p.id() == *profile)
            .map(|p| {
                (
                    "tenjiku",
                    *profile,
                    signature::<Tenjiku>(&tenjiku::Game::standard(p)),
                )
            }),
        _ => None,
    };
    let Some((game, profile, board)) = start else {
        writeln!(out, "error usage").unwrap();
        return;
    };
    let board = if mode == "wrong-start" {
        altered(&board)
    } else {
        board
    };
    let rules = if mode == "other-rules" {
        "harmonized"
    } else if game == "chu" {
        Chu::rules(&chu::Game::standard())
    } else {
        "historical"
    };
    writeln!(out, "ready {game} {profile} rules {rules} board {board}").unwrap();
    out.flush().unwrap();
    if game == "chu" {
        session::<Chu>(chu::Game::standard(), &mode, &mut lines, &mut out);
    } else {
        let p = tenjiku::Profile::ALL
            .into_iter()
            .find(|p| p.id() == profile)
            .unwrap();
        session::<Tenjiku>(tenjiku::Game::standard(p), &mode, &mut lines, &mut out);
    }
}
