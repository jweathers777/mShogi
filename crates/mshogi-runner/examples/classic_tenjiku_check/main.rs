//! Rules check of the classic Tenjiku engine against the current rules
//! (MSH-297). The current rules are the authority. The check compares, for
//! each position, the set of legal moves with their complete effects (every
//! changed square with its original piece and promotion, and the game status
//! after the move), then plays a move on both sides and compares the whole
//! successor state.
//!
//! ```sh
//! cargo run --release -p mshogi-runner --example classic_tenjiku_check -- \
//!   <mshogi-classic-engine> <adams|muller> walk <games> <plies> <seed>
//! cargo run ... -- <engine> <profile> random <positions> <seed>
//! cargo run ... -- <engine> <profile> fixtures docs/m4/tenjiku/fixtures.json
//! ```
//! `walk` plays seeded random games from the standard start. `random` checks
//! seeded random diagrams, which reach board edges and rare piece contacts.
//! `fixtures` checks the classic engine directly against the expectations of
//! the independent corpus. The exit status is 1 when a difference exists;
//! each difference is printed with a reproduction (the setup line or the
//! move history).
mod fixtures;

use mshogi_core::tenjiku::{
    Base, Conclusion, Game, Piece, Position, Profile, PromotionRight, RootMetadata, Side, Square,
};
use mshogi_engine::game::Tenjiku;
use mshogi_runner::classic::{encode, label, play};
use std::{
    collections::BTreeMap,
    io::{BufRead, BufReader, Write},
    process::{Child, ChildStdin, ChildStdout, Command, Stdio},
};

/// Effect of one move: game status after it and the changed squares.
type Effects = BTreeMap<String, (String, String)>;

struct Classic {
    child: Child,
    input: ChildStdin,
    output: BufReader<ChildStdout>,
}
impl Classic {
    fn start(program: &str, profile: Profile) -> Self {
        let mut child = Command::new(program)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .spawn()
            .expect("classic engine starts");
        let input = child.stdin.take().expect("stdin");
        let output = BufReader::new(child.stdout.take().expect("stdout"));
        let mut classic = Self {
            child,
            input,
            output,
        };
        let reply = classic.ask(&format!("new tenjiku {}", profile.id()));
        assert!(reply.starts_with("ready "), "{reply}");
        classic
    }
    fn send(&mut self, line: &str) {
        writeln!(self.input, "{line}").expect("classic input");
        self.input.flush().expect("classic input");
    }
    fn line(&mut self) -> String {
        let mut text = String::new();
        self.output.read_line(&mut text).expect("classic output");
        assert!(!text.is_empty(), "classic engine ended");
        text.trim_end().to_owned()
    }
    fn ask(&mut self, line: &str) -> String {
        self.send(line);
        self.line()
    }
    fn effects(&mut self) -> Effects {
        self.send("effects");
        let mut out = Effects::new();
        loop {
            let line = self.line();
            let words: Vec<_> = line.split(' ').collect();
            match words.as_slice() {
                ["effect", text, status, changes] => {
                    out.insert(
                        (*text).to_owned(),
                        ((*status).to_owned(), (*changes).to_owned()),
                    );
                }
                ["effects", _] => return out,
                _ => panic!("classic effects: {line}"),
            }
        }
    }
}
impl Drop for Classic {
    fn drop(&mut self) {
        let _ = writeln!(self.input, "quit");
        let _ = self.child.wait();
    }
}

fn token(game: &Game, square: Square) -> String {
    match game.position().piece(square) {
        None => ".".into(),
        Some(piece) => format!(
            "{}{}{}{}",
            if piece.side == Side::Sente { "b" } else { "w" },
            piece.base.code(),
            if piece.promoted { "+" } else { "" },
            match piece.right {
                _ if piece.promoted || !piece.base.promotable() => "",
                PromotionRight::Unseen => "",
                PromotionRight::FirstDeclinedNextMove => "!",
                PromotionRight::Consumed => "~",
            }
        ),
    }
}
fn tokens(game: &Game) -> Vec<String> {
    Square::all().map(|s| token(game, s)).collect()
}
fn status(game: &Game) -> &'static str {
    match game.conclusion() {
        None => "in_progress",
        Some(Conclusion::RoyalCapture { winner } | Conclusion::BareRoyalLoss { winner }) => {
            if winner == Side::Sente {
                "black_win"
            } else {
                "white_win"
            }
        }
        Some(Conclusion::SimultaneousRoyalLoss | Conclusion::BothBareRoyals) => "draw",
        Some(other) => panic!("no board conclusion {other:?}"),
    }
}
/// The classic "state" reply that the current game expects.
fn state_line(game: &Game) -> String {
    format!(
        "state {} {} {}",
        game.position().side_to_move().index(),
        status(game),
        tokens(game).join(",")
    )
}
fn square_label(square: Square) -> String {
    label((square.file(), square.rank()))
}

/// Effects of the current legal actions. Actions with one classic text must
/// have one effect.
fn expected(game: &Game, problems: &mut Vec<String>) -> Effects {
    let before = tokens(game);
    let mut out = Effects::new();
    for action in game.legal_actions() {
        let text = match encode::<Tenjiku>(game, &action) {
            Ok(text) => text,
            Err(e) => {
                problems.push(format!("cannot encode {action:?}: {e}"));
                continue;
            }
        };
        let mut next = game.clone();
        play::<Tenjiku>(&mut next, &action).expect("legal action");
        let after = tokens(&next);
        let changes: Vec<_> = Square::all()
            .zip(before.iter().zip(&after))
            .filter(|(_, (a, b))| a != b)
            .map(|(s, (_, b))| format!("{}={b}", square_label(s)))
            .collect();
        let changes = if changes.is_empty() {
            "-".into()
        } else {
            changes.join(",")
        };
        let effect = (status(&next).to_owned(), changes);
        if let Some(other) = out.get(&text)
            && *other != effect
        {
            problems.push(format!(
                "text {text} has two current effects: {other:?} and {effect:?}"
            ));
        }
        out.insert(text, effect);
    }
    out
}

fn compare(want: &Effects, got: &Effects, problems: &mut Vec<String>) {
    for (text, effect) in want {
        match got.get(text) {
            None => problems.push(format!("classic lacks {text} {} {}", effect.0, effect.1)),
            Some(other) if other != effect => problems.push(format!(
                "{text}: current {} {} / classic {} {}",
                effect.0, effect.1, other.0, other.1
            )),
            Some(_) => {}
        }
    }
    for (text, effect) in got {
        if !want.contains_key(text) {
            problems.push(format!("classic extra {text} {} {}", effect.0, effect.1));
        }
    }
}

/// Seeded generator (SplitMix64).
struct Random(u64);
impl Random {
    fn next(&mut self) -> u64 {
        self.0 = self.0.wrapping_add(0x9E37_79B9_7F4A_7C15);
        let mut z = self.0;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        z ^ (z >> 31)
    }
    fn below(&mut self, n: usize) -> usize {
        (self.next() % n as u64) as usize
    }
}

fn report(what: &str, problems: &[String]) -> bool {
    if problems.is_empty() {
        return true;
    }
    println!("DIFFERENCE {what}");
    for p in problems.iter().take(40) {
        println!("  {p}");
    }
    if problems.len() > 40 {
        println!("  ... {} more", problems.len() - 40);
    }
    false
}

/// Seeded random games from the standard start.
fn walk(program: &str, profile: Profile, games: usize, plies: usize, seed: u64) -> bool {
    let mut ok = true;
    let mut random = Random(seed);
    let mut positions = 0;
    for g in 0..games {
        let mut classic = Classic::start(program, profile);
        let mut game = Game::standard(profile);
        let mut history = vec![];
        for _ in 0..plies {
            let mut problems = vec![];
            let want = expected(&game, &mut problems);
            let got = classic.effects();
            compare(&want, &got, &mut problems);
            positions += 1;
            let what = format!("game {g} after [{}]", history.join(" "));
            if !report(&what, &problems) {
                ok = false;
                break;
            }
            let legal = game.legal_actions();
            if legal.is_empty() {
                break;
            }
            let action = legal[random.below(legal.len())].clone();
            let text = encode::<Tenjiku>(&game, &action).expect("encodable");
            play::<Tenjiku>(&mut game, &action).expect("legal");
            history.push(text.clone());
            let reply = classic.ask(&format!("play {text}"));
            let state = classic.ask("state");
            let want_state = state_line(&game);
            if !reply.starts_with("ok ") || state != want_state {
                report(
                    &format!("game {g} successor after [{}]", history.join(" ")),
                    &[
                        format!("play reply {reply}"),
                        format!("classic {state}"),
                        format!("current {want_state}"),
                    ],
                );
                ok = false;
                break;
            }
            if game.conclusion().is_some() {
                break;
            }
        }
    }
    println!(
        "walk {} games {games} positions {positions}: {}",
        profile.id(),
        if ok { "ok" } else { "DIFFERENT" }
    );
    ok
}

const BASES: [Base; 36] = Base::ALL;

/// Seeded random diagrams; each side usually has a King and at least one
/// other piece, so that most diagrams are not concluded at their root.
fn random(program: &str, profile: Profile, count: usize, seed: u64) -> bool {
    let mut ok = true;
    let mut random = Random(seed);
    let mut classic = Classic::start(program, profile);
    let mut checked = 0;
    while checked < count {
        let pieces = 4 + random.below(10);
        let mut entries: Vec<(Square, Piece)> = vec![];
        let mut squares: Vec<Square> = Square::all().collect();
        for id in 0..pieces {
            let at = squares.swap_remove(random.below(squares.len()));
            let side = if id % 2 == 0 { Side::Sente } else { Side::Gote };
            let base = if id < 2 && random.below(8) != 0 {
                Base::K
            } else {
                BASES[random.below(BASES.len())]
            };
            let promoted = base.promotable() && random.below(3) == 0;
            let mut piece = Piece::new(id as u16, side, base, promoted).expect("piece");
            if base.promotable() && !promoted {
                piece.right = [
                    PromotionRight::Unseen,
                    PromotionRight::FirstDeclinedNextMove,
                    PromotionRight::Consumed,
                ][random.below(3)];
            }
            entries.push((at, piece));
        }
        let side = if random.below(2) == 0 {
            Side::Sente
        } else {
            Side::Gote
        };
        let Ok(position) =
            Position::from_diagram(profile, &entries, side, RootMetadata::diagram(0))
        else {
            continue;
        };
        let Ok(game) = Game::from_root(position) else {
            continue;
        };
        let setup = format!(
            "setup {} {}",
            if side == Side::Sente { "b" } else { "w" },
            entries
                .iter()
                .map(|(s, _)| format!("{}={}", square_label(*s), token(&game, *s)))
                .collect::<Vec<_>>()
                .join(" ")
        );
        let reply = classic.ask(&setup);
        let mut problems = vec![];
        if !reply.starts_with("ok ") {
            problems.push(format!("setup reply {reply}"));
        } else {
            // A concluded root has no moves; compare its status only
            let state = classic.ask("state");
            let want_state = state_line(&game);
            if state != want_state {
                problems.push(format!("root classic {state}"));
                problems.push(format!("root current {want_state}"));
            } else if game.conclusion().is_none() {
                let want = expected(&game, &mut problems);
                let got = classic.effects();
                compare(&want, &got, &mut problems);
            }
        }
        if !report(&setup, &problems) {
            ok = false;
        }
        checked += 1;
    }
    println!(
        "random {} positions {count}: {}",
        profile.id(),
        if ok { "ok" } else { "DIFFERENT" }
    );
    ok
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let usage = "usage: <engine> <adams|muller> walk <games> <plies> <seed> \
        | random <positions> <seed> | fixtures <fixtures.json>";
    let profile = match args.get(1).map(String::as_str) {
        Some("adams") => Profile::AdamsModern,
        Some("muller") => Profile::MullerCompleted,
        _ => panic!("{usage}"),
    };
    let number = |i: usize| -> u64 { args.get(i).and_then(|a| a.parse().ok()).expect(usage) };
    let ok = match args.get(2).map(String::as_str) {
        Some("walk") => walk(
            &args[0],
            profile,
            number(3) as usize,
            number(4) as usize,
            number(5),
        ),
        Some("random") => random(&args[0], profile, number(3) as usize, number(4)),
        Some("fixtures") => fixtures::run(&args[0], profile, args.get(3).expect(usage)),
        _ => panic!("{usage}"),
    };
    std::process::exit(i32::from(!ok));
}
