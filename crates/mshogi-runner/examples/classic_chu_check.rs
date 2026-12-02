//! Rules equivalence checks of the classic Chu engine (MSH-296) against the
//! current rules. The current rules and the independent fixtures govern; the
//! classic engine is never an oracle.
//!
//! ```text
//! classic_chu_check ENGINE fixtures FIXTURES_JSON
//! classic_chu_check ENGINE games SEED COUNT PLIES
//! classic_chu_check ENGINE diagrams SEED COUNT PLIES
//! classic_chu_check ENGINE perft DEPTH
//! classic_chu_check ENGINE record RECORD_JSON NODES
//! ```
//!
//! At every compared position the set of classic legal move texts must equal
//! the classic texts of the current legal actions (one text is one effect),
//! and the classic `state` (pieces with original identity and promotion, side
//! to move, Lion protection, conclusion, must-vary obligations) must equal
//! the current one. Every played action must give the same board. `perft`
//! counts leaves over distinct texts with the classic board make/unmake;
//! the classic engine also checks that unmake restores every state. `games`
//! and `diagrams` also search at depth 1 and 2: every move that the classic
//! search makes (interior, quiescence and root ordering) must be allowed in
//! its position, and the classic choice must be a current legal action with
//! the same effect. `record` replays a recorded game from the standard start
//! in one classic process and searches before each action with fixed work
//! (`go depth 64 nodes NODES`), so that the transposition tables of earlier
//! searches stay, as in a clocked game (MSH-302); the choice must have a
//! current equal and the search must leave the classic state unchanged. The
//! exit status is 1 if any check fails.
use mshogi_core::{
    chu::{self, Action, Base, Game, LocalPosition, Piece, Position, RootMetadata, Side, Square},
    game::CanonicalRecord,
};
use mshogi_engine::game::Chu;
use mshogi_runner::classic::{
    ClassicGame, chu_pieces, chu_state, decode, encode, label, play, signature,
};
use serde_json::Value;
use std::{
    collections::{BTreeMap, BTreeSet},
    error::Error,
    io::{BufRead, BufReader, Write},
    path::PathBuf,
    process::{Child, ChildStdin, ChildStdout, Command, Stdio},
};

type Result<T> = std::result::Result<T, Box<dyn Error>>;

/// One classic engine process.
struct Engine {
    child: Child,
    input: ChildStdin,
    output: BufReader<ChildStdout>,
}
impl Engine {
    fn start(program: &PathBuf) -> Result<Self> {
        let mut child = Command::new(program)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .spawn()?;
        let input = child.stdin.take().ok_or("stdin")?;
        let output = BufReader::new(child.stdout.take().ok_or("stdout")?);
        let mut engine = Self {
            child,
            input,
            output,
        };
        let reply = engine.ask(&format!("new chu {}", chu::PROFILE_ID))?;
        if !reply.starts_with(&format!("ready chu {0} rules {0} ", chu::PROFILE_ID)) {
            return Err(format!("classic start: {reply}").into());
        }
        Ok(engine)
    }
    /// Send one line; return the last reply line (after "info" lines).
    fn ask(&mut self, line: &str) -> Result<String> {
        writeln!(self.input, "{line}")?;
        self.input.flush()?;
        loop {
            let mut reply = String::new();
            if self.output.read_line(&mut reply)? == 0 {
                return Err(format!("classic engine ended after {line}").into());
            }
            let reply = reply.trim_end().to_owned();
            if !reply.starts_with("info ") {
                return Ok(reply);
            }
        }
    }
}
impl Drop for Engine {
    fn drop(&mut self) {
        let _ = writeln!(self.input, "quit");
        let _ = self.child.wait();
    }
}

/// Failures and counts of a run.
#[derive(Default)]
struct Tally {
    positions: u64,
    moves: u64,
    plays: u64,
    searches: u64,
    /// Rule situations met: positions with Lion protection or must-vary
    /// obligations, conclusions, and played promotions, double captures,
    /// capture-returns and quiet returns.
    seen: BTreeMap<&'static str, u64>,
    failures: Vec<String>,
}
impl Tally {
    fn fail(&mut self, message: String) {
        if self.failures.len() < 200 {
            println!("FAIL {message}");
        }
        self.failures.push(message);
    }
}

/// Classic text of a local action: origin, a capturing first landing and the
/// final landing, "+" for promotion.
fn local_text(local: &LocalPosition, action: &Action) -> String {
    let square = |s: Square| label((s.file(), s.rank()));
    let mut text = square(action.from);
    let (last, between) = action.route.split_last().expect("route");
    for s in between {
        if local.position().piece(*s).is_some() {
            text += &format!("-{}", square(*s));
        }
    }
    text += &format!("-{}", square(*last));
    if action.promote {
        text.push('+');
    }
    text
}

/// Classic texts of local actions. Actions with one text must have one
/// effect (board and Lion protection after them).
fn texts(
    local: &LocalPosition,
    actions: Vec<Action>,
    tally: &mut Tally,
    at: &str,
) -> BTreeMap<String, Action> {
    let mut work = local.clone();
    let mut found: BTreeMap<String, (Action, String)> = BTreeMap::new();
    for action in actions {
        let text = local_text(local, &action);
        let (_, mut undo) = work.apply(&action).expect("legal action");
        let after = format!("{} {:?}", chu_pieces(work.position()), work.protection());
        work.undo(&mut undo).expect("undo");
        match found.get(&text) {
            Some((_, seen)) if *seen != after => tally.fail(format!(
                "{at}: current actions with text {text} have different effects"
            )),
            Some(_) => {}
            None => {
                found.insert(text, (action, after));
            }
        }
    }
    found.into_iter().map(|(t, (a, _))| (t, a)).collect()
}

/// Classic texts of the current legal actions of a game.
fn current_texts(game: &Game, tally: &mut Tally, at: &str) -> BTreeMap<String, Action> {
    let local = game.snapshot().local_position();
    let actions = game.legal_actions();
    for action in &actions {
        if encode::<Chu>(game, action).as_deref() != Ok(local_text(&local, action).as_str()) {
            tally.fail(format!("{at}: adapter text of {action:?} differs"));
        }
    }
    texts(&local, actions, tally, at)
}

/// Compare legal move sets and the complete state at one position.
fn compare(engine: &mut Engine, game: &Game, tally: &mut Tally, at: &str) -> Result<()> {
    tally.positions += 1;
    let mut see = |what| *tally.seen.entry(what).or_default() += 1;
    if game.snapshot().protection().owner.is_some() {
        see("protection");
    }
    if !game.obligations().is_empty() {
        see("obligations");
    }
    match game.conclusion() {
        Some(chu::Conclusion::RoyalCapture { .. }) => see("royal capture"),
        Some(chu::Conclusion::Mate { .. }) => see("mate"),
        Some(chu::Conclusion::Material { .. }) => see("material"),
        Some(_) => see("other conclusion"),
        None => {}
    }
    let state = engine.ask("state")?;
    let want = chu_state(game);
    if state.strip_prefix("state ") != Some(want.as_str()) {
        tally.fail(format!(
            "{at}: state differs\n  classic {state}\n  current state {want}"
        ));
    }
    if game.conclusion().is_some() {
        return Ok(());
    }
    let reply = engine.ask("moves")?;
    let mut words = reply.split(' ');
    if words.next() != Some("moves") {
        return Err(format!("{at}: moves reply {reply}").into());
    }
    words.next();
    let classic: BTreeSet<String> = words.map(str::to_owned).collect();
    let current = current_texts(game, tally, at);
    let current: BTreeSet<String> = current.into_keys().collect();
    tally.moves += current.len() as u64;
    if classic != current {
        let extra: Vec<_> = classic.difference(&current).cloned().collect();
        let missing: Vec<_> = current.difference(&classic).cloned().collect();
        tally.fail(format!(
            "{at}: legal moves differ; classic only {extra:?}; current only {missing:?}\n  pieces {}",
            chu_pieces(game.position())
        ));
    }
    Ok(())
}

/// Play one current action on both; compare the board after it.
fn play_both(
    engine: &mut Engine,
    game: &mut Game,
    action: &Action,
    tally: &mut Tally,
    at: &str,
) -> Result<bool> {
    let text = encode::<Chu>(game, action).map_err(|e| format!("{at}: {e}"))?;
    let victims = action
        .route
        .iter()
        .filter(|s| **s != action.from && game.position().piece(**s).is_some())
        .count();
    let returns = action.route.last() == Some(&action.from);
    play::<Chu>(game, action).map_err(|e| format!("{at}: current refused {text}: {e}"))?;
    tally.plays += 1;
    let mut see = |what| *tally.seen.entry(what).or_default() += 1;
    if action.promote {
        see("promotion");
    }
    if victims == 2 {
        see("double capture");
    }
    if returns {
        see(if victims == 0 {
            "quiet return"
        } else {
            "capture-return"
        });
    }
    let reply = engine.ask(&format!("play {text}"))?;
    let want = format!("ok {}", signature::<Chu>(game));
    if reply != want {
        tally.fail(format!("{at}: play {text}: classic {reply}"));
        return Ok(false);
    }
    Ok(true)
}

/// Search with fixed work ("depth 2"); the choice must be a current legal
/// action.
fn search(engine: &mut Engine, game: &Game, work: &str, tally: &mut Tally, at: &str) -> Result<()> {
    if game.conclusion().is_some() || game.legal_actions().is_empty() {
        return Ok(());
    }
    tally.searches += 1;
    let reply = engine.ask(&format!("go {work} verify 1"))?;
    let words: Vec<_> = reply.split(' ').collect();
    let field = |key: &str| words.windows(2).find(|w| w[0] == key).map(|w| w[1]);
    match (
        words.first(),
        words.get(1),
        field("after"),
        field("verify_errors"),
    ) {
        (Some(&"bestmove"), Some(text), Some(after), Some(errors)) => {
            if decode::<Chu>(game, text, after).is_none() {
                tally.fail(format!("{at}: {work} chose {text} with no current equal"));
            }
            if errors != "0" {
                tally.fail(format!(
                    "{at}: {work} search made {errors} disallowed moves"
                ));
            }
        }
        _ => tally.fail(format!("{at}: {work} search: {reply}")),
    }
    Ok(())
}

/// Classic `setup` of a current game root.
fn setup(engine: &mut Engine, game: &Game, tally: &mut Tally, at: &str) -> Result<bool> {
    let side = if game.position().side_to_move() == Side::Sente {
        "b"
    } else {
        "w"
    };
    let reply = engine.ask(&format!("setup {side} {}", chu_pieces(game.position())))?;
    if !reply.starts_with("state ") {
        tally.fail(format!("{at}: setup refused: {reply}"));
        return Ok(false);
    }
    Ok(true)
}

/// SplitMix64.
struct Rng(u64);
impl Rng {
    fn next(&mut self) -> u64 {
        self.0 = self.0.wrapping_add(0x9e37_79b9_7f4a_7c15);
        let mut z = self.0;
        z = (z ^ (z >> 30)).wrapping_mul(0xbf58_476d_1ce4_e5b9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94d0_49bb_1331_11eb);
        z ^ (z >> 31)
    }
    fn below(&mut self, n: usize) -> usize {
        (self.next() % n as u64) as usize
    }
    fn chance(&mut self, percent: u64) -> bool {
        self.next() % 100 < percent
    }
}

/// Choose an action. Policies: 0 uniform; 1 captures and promotions first;
/// 2 repeat (reverse the own previous move, or pass) to reach must-vary
/// obligations; 3 Lion and Lion-like pieces first; 4 captures of Lions
/// first.
fn choose(game: &Game, policy: usize, rng: &mut Rng) -> Option<Action> {
    let legal = game.legal_actions();
    if legal.is_empty() {
        return None;
    }
    let captures: Vec<_> = legal
        .iter()
        .filter(|a| a.promote || a.route.iter().any(|s| game.position().piece(*s).is_some()))
        .cloned()
        .collect();
    let pick = |list: &[Action], rng: &mut Rng| list[rng.below(list.len())].clone();
    match policy {
        1 if !captures.is_empty() && rng.chance(70) => Some(pick(&captures, rng)),
        2 if rng.chance(85) => {
            let plays = Chu::plays(game);
            let own = plays.len().checked_sub(2).map(|i| &plays[i]);
            let reverse: Vec<_> = legal
                .iter()
                .filter(|a| {
                    own.is_some_and(|o| {
                        o.route.len() == 1
                            && a.route.len() == 1
                            && a.from == o.route[0]
                            && a.route[0] == o.from
                            && !a.promote
                            && game.position().piece(a.route[0]).is_none()
                    }) || (a.route.last() == Some(&a.from)
                        && a.route
                            .iter()
                            .all(|s| *s == a.from || game.position().piece(*s).is_none()))
                })
                .cloned()
                .collect();
            if reverse.is_empty() {
                Some(pick(&legal, rng))
            } else {
                Some(pick(&reverse, rng))
            }
        }
        4 if rng.chance(80) => {
            let lion: Vec<_> = captures
                .iter()
                .filter(|a| {
                    a.route.iter().any(|s| {
                        *s != a.from && game.position().piece(*s).is_some_and(|p| p.is_lion())
                    })
                })
                .cloned()
                .collect();
            let list = if lion.is_empty() { &legal } else { &lion };
            Some(pick(list, rng))
        }
        3 if rng.chance(70) => {
            let lion: Vec<_> = legal
                .iter()
                .filter(|a| {
                    game.position().piece(a.from).is_some_and(|p| {
                        p.is_lion()
                            || matches!(
                                p.face(),
                                chu::Face::SoaringEagle
                                    | chu::Face::HornedFalcon
                                    | chu::Face::Kirin
                            )
                    })
                })
                .cloned()
                .collect();
            if lion.is_empty() {
                Some(pick(&legal, rng))
            } else {
                Some(pick(&lion, rng))
            }
        }
        _ => Some(pick(&legal, rng)),
    }
}

/// Continue a game with checks at every ply.
fn continue_game(
    engine: &mut Engine,
    game: &mut Game,
    policy: usize,
    plies: usize,
    rng: &mut Rng,
    tally: &mut Tally,
    name: &str,
) -> Result<()> {
    compare(engine, game, tally, &format!("{name} ply 0"))?;
    for ply in 1..=plies {
        if game.conclusion().is_some() {
            break;
        }
        let Some(action) = choose(game, policy, rng) else {
            break;
        };
        let at = format!("{name} ply {ply}");
        if !play_both(engine, game, &action, tally, &at)? {
            return Ok(());
        }
        compare(engine, game, tally, &at)?;
        if ply % 25 == 0 {
            search(engine, game, "depth 2", tally, &at)?;
        }
    }
    search(engine, game, "depth 1", tally, &format!("{name} end"))
}

fn games(
    program: &PathBuf,
    seed: u64,
    count: usize,
    plies: usize,
    tally: &mut Tally,
) -> Result<()> {
    let mut rng = Rng(seed);
    for index in 0..count {
        let mut engine = Engine::start(program)?;
        let mut game = Game::standard();
        let policy = index % 4;
        let name = format!("game {index} policy {policy}");
        continue_game(
            &mut engine,
            &mut game,
            policy,
            plies,
            &mut rng,
            tally,
            &name,
        )?;
        let obligations = game
            .events()
            .iter()
            .filter(|e| !e.obligations.is_empty())
            .count();
        println!(
            "{name}: {} plies, conclusion {:?}, positions with obligations {obligations}",
            Chu::plays(&game).len(),
            game.conclusion()
        );
    }
    Ok(())
}

/// Where a random piece goes.
#[derive(Clone, Copy)]
enum Spot {
    Anywhere,
    Near(Square),
    /// The last rank of its side (a dead Pawn or Lance).
    LastRank,
}

/// Kinds of random diagram.
#[derive(Clone, Copy, PartialEq)]
enum Kind {
    /// Both Kings, Lion-family pieces near each other, Pawns and
    /// Go-betweens as first victims, other pieces.
    Normal,
    /// Lions and promoted Kirins of both sides with non-Lion attackers and
    /// defenders near them: Lion law and next-turn protection.
    LionFight,
    /// Few pieces near each other: royal capture, the immediate mate test,
    /// the material award with dead Pawns and Lances, Princes.
    Endgame,
}

/// Random sparse diagram of a kind.
fn diagram(rng: &mut Rng, kind: Kind) -> Option<Game> {
    let mut used = BTreeSet::new();
    let mut entries = Vec::new();
    let mut counts = BTreeMap::new();
    let mut place = |rng: &mut Rng, side: Side, base: Base, promoted: bool, spot: Spot| {
        let count = counts.entry((side, base)).or_insert(0u8);
        if *count >= base.cap() {
            return None;
        }
        for _ in 0..20 {
            let near = |c: Square, rng: &mut Rng| {
                let file = i16::from(c.file()) + rng.below(5) as i16 - 2;
                let rank = i16::from(c.rank()) + rng.below(5) as i16 - 2;
                Square::new(u8::try_from(file).ok()?, u8::try_from(rank).ok()?)
            };
            let square = match spot {
                Spot::Anywhere => Square::new(1 + rng.below(12) as u8, 1 + rng.below(12) as u8),
                Spot::Near(c) => near(c, rng),
                Spot::LastRank => Square::new(
                    1 + rng.below(12) as u8,
                    if side == Side::Sente { 1 } else { 12 },
                ),
            };
            let Some(square) = square else { continue };
            if used.insert(square) {
                *count += 1;
                entries.push((square, Piece::new(side, base, promoted)?));
                return Some(square);
            }
        }
        None
    };
    let side_of = |rng: &mut Rng| {
        if rng.chance(50) {
            Side::Sente
        } else {
            Side::Gote
        }
    };
    let center = Square::new(3 + rng.below(8) as u8, 3 + rng.below(8) as u8)?;
    if kind == Kind::LionFight {
        for side in [Side::Sente, Side::Gote] {
            place(rng, side, Base::King, false, Spot::Anywhere)?;
            place(rng, side, Base::Lion, false, Spot::Near(center));
            if rng.chance(70) {
                place(rng, side, Base::Kirin, true, Spot::Near(center));
            }
        }
        let others = [
            Base::Pawn,
            Base::GoBetween,
            Base::Gold,
            Base::Silver,
            Base::Rook,
            Base::Bishop,
            Base::FreeKing,
            Base::Kirin,
            Base::Phoenix,
            Base::DragonKing,
        ];
        for _ in 0..2 + rng.below(8) {
            let base = others[rng.below(others.len())];
            let side = side_of(rng);
            place(rng, side, base, false, Spot::Near(center));
        }
    } else if kind == Kind::Endgame {
        for side in [Side::Sente, Side::Gote] {
            if rng.chance(80) {
                place(rng, side, Base::King, false, Spot::Near(center));
            }
            if rng.chance(30) {
                place(rng, side, Base::Elephant, true, Spot::Near(center));
            }
        }
        let extras = [
            (Base::Gold, false),
            (Base::Pawn, false),
            (Base::Pawn, true),
            (Base::Lance, false),
            (Base::GoBetween, false),
            (Base::GoBetween, true),
            (Base::Elephant, false),
            (Base::Lion, false),
            (Base::Rook, false),
            (Base::FreeKing, false),
        ];
        for _ in 0..rng.below(4) {
            let (base, promoted) = extras[rng.below(extras.len())];
            let side = side_of(rng);
            let dead = !promoted && matches!(base, Base::Pawn | Base::Lance) && rng.chance(50);
            let spot = if dead {
                Spot::LastRank
            } else {
                Spot::Near(center)
            };
            place(rng, side, base, promoted, spot);
        }
    } else {
        for side in [Side::Sente, Side::Gote] {
            place(rng, side, Base::King, false, Spot::Anywhere)?;
        }
        let lionish = [
            (Base::Lion, false),
            (Base::Kirin, true),
            (Base::Kirin, false),
            (Base::DragonKing, true),
            (Base::DragonHorse, true),
            (Base::Phoenix, false),
        ];
        for _ in 0..1 + rng.below(4) {
            let (base, promoted) = lionish[rng.below(lionish.len())];
            let side = side_of(rng);
            place(rng, side, base, promoted, Spot::Near(center));
        }
        let others = [
            Base::Pawn,
            Base::GoBetween,
            Base::Pawn,
            Base::Gold,
            Base::Rook,
            Base::Bishop,
            Base::FreeKing,
            Base::Elephant,
            Base::Lance,
            Base::ReverseChariot,
            Base::Silver,
            Base::Copper,
            Base::Leopard,
            Base::Tiger,
            Base::SideMover,
            Base::VerticalMover,
        ];
        for _ in 0..rng.below(10) {
            let base = others[rng.below(others.len())];
            let side = side_of(rng);
            let promoted = base.promotable() && rng.chance(25);
            let spot = if rng.chance(60) {
                Spot::Near(center)
            } else {
                Spot::Anywhere
            };
            place(rng, side, base, promoted, spot);
        }
    }
    let turn = side_of(rng);
    let position = Position::from_diagram(&entries, turn, RootMetadata::diagram(0)).ok()?;
    Game::from_root(position).ok()
}

fn diagrams(
    program: &PathBuf,
    seed: u64,
    count: usize,
    plies: usize,
    tally: &mut Tally,
) -> Result<()> {
    let mut rng = Rng(seed);
    let mut engine = Engine::start(program)?;
    let mut made = 0;
    while made < count {
        let kind = [Kind::Normal, Kind::LionFight, Kind::Endgame][made % 3];
        let Some(mut game) = diagram(&mut rng, kind) else {
            continue;
        };
        let name = format!("diagram {made}");
        made += 1;
        if !setup(&mut engine, &game, tally, &name)? {
            continue;
        }
        let policy = if kind == Kind::LionFight {
            4
        } else {
            1 + made % 3
        };
        continue_game(
            &mut engine,
            &mut game,
            policy,
            plies,
            &mut rng,
            tally,
            &name,
        )?;
    }
    Ok(())
}

fn square_of(value: &Value) -> Option<Square> {
    serde_json::from_value(value.clone()).ok()
}

fn fixture_root(root: &Value) -> Option<Game> {
    if root == "standard_start" {
        return Some(Game::standard());
    }
    let entries = root["board"]
        .as_array()?
        .iter()
        .map(|p| {
            let side: Side = serde_json::from_value(p["side"].clone()).ok()?;
            Some((
                square_of(&p["at"])?,
                Piece::from_code(side, p["piece"].as_str()?)?,
            ))
        })
        .collect::<Option<Vec<_>>>()?;
    let turn: Side = serde_json::from_value(root["turn"].clone()).ok()?;
    let declared = root["declared_board_plies"].as_u64()?;
    let position = Position::from_diagram(&entries, turn, RootMetadata::diagram(declared)).ok()?;
    Game::from_root(position).ok()
}

fn fixtures(program: &PathBuf, path: &str, tally: &mut Tally) -> Result<()> {
    let document: Value = serde_json::from_str(&std::fs::read_to_string(path)?)?;
    let mut used = 0;
    let mut skipped = Vec::new();
    for fixture in document["fixtures"].as_array().ok_or("fixtures")? {
        let id = fixture["id"].as_str().unwrap_or("?");
        let given = &fixture["given"];
        let Some(mut game) = given.get("root").and_then(fixture_root) else {
            skipped.push(id.to_owned());
            continue;
        };
        used += 1;
        let mut engine = Engine::start(program)?;
        if game.position().root().kind() != chu::RootKind::Standard
            && !setup(&mut engine, &game, tally, id)?
        {
            continue;
        }
        compare(&mut engine, &game, tally, &format!("{id} root"))?;
        search(&mut engine, &game, "depth 2", tally, &format!("{id} root"))?;
        let commands = given["commands"].as_array().cloned().unwrap_or_default();
        for (index, command) in commands.iter().enumerate() {
            if command["kind"] != "move" || game.conclusion().is_some() {
                continue;
            }
            let at = format!("{id} command {}", index + 1);
            let (Some(from), Some(route)) = (
                square_of(&command["from"]),
                command["route"]
                    .as_array()
                    .and_then(|r| r.iter().map(square_of).collect::<Option<Vec<_>>>()),
            ) else {
                continue;
            };
            let action = Action {
                from,
                route,
                promote: command["promote"].as_bool().unwrap_or(false),
            };
            if game.legal_actions().contains(&action) {
                if !play_both(&mut engine, &mut game, &action, tally, &at)? {
                    break;
                }
                compare(&mut engine, &game, tally, &at)?;
            } else if let Ok(text) = encode::<Chu>(&game, &action) {
                // A refused action must also be refused by the classic engine,
                // unless another current action has the same text (effect).
                let current = current_texts(&game, tally, &at);
                if !current.contains_key(&text) {
                    let reply = engine.ask(&format!("play {text}"))?;
                    if !reply.starts_with("error ") {
                        tally.fail(format!("{at}: classic admitted refused {text}: {reply}"));
                        break;
                    }
                }
            }
        }
    }
    println!(
        "fixtures used {used}; without a playable root {}: {skipped:?}",
        skipped.len()
    );
    Ok(())
}

/// Replay a recorded game in one classic process with a fixed-work search
/// before each action (MSH-302).
fn record(program: &PathBuf, path: &str, nodes: u64, tally: &mut Tally) -> Result<()> {
    let CanonicalRecord::Chu(record) = CanonicalRecord::from_json(&std::fs::read_to_string(path)?)?
    else {
        return Err(format!("{path}: not a Chu record").into());
    };
    let recorded = record.to_game()?;
    if recorded.position().root().kind() != chu::RootKind::Standard {
        return Err(format!("{path}: the record does not start from the standard position").into());
    }
    let mut engine = Engine::start(program)?;
    let mut game = Game::standard();
    let work = format!("depth 64 nodes {nodes}");
    for (index, action) in Chu::plays(&recorded).iter().enumerate() {
        let at = format!("record ply {index}");
        compare(&mut engine, &game, tally, &at)?;
        search(&mut engine, &game, &work, tally, &at)?;
        if !play_both(&mut engine, &mut game, action, tally, &at)? {
            return Ok(());
        }
    }
    compare(&mut engine, &game, tally, "record end")?;
    search(&mut engine, &game, &work, tally, "record end")?;
    compare(&mut engine, &game, tally, "record end after the search")
}

/// Leaves over distinct classic texts with the current local rules.
fn current_perft(local: &mut LocalPosition, depth: u32, tally: &mut Tally) -> u64 {
    let actions = local.legal_actions();
    let found = texts(local, actions, tally, "perft");
    if depth <= 1 {
        return found.len() as u64;
    }
    let mut total = 0;
    for action in found.values() {
        let (_, mut undo) = local.apply(action).expect("legal");
        total += current_perft(local, depth - 1, tally);
        local.undo(&mut undo).expect("undo");
    }
    total
}

fn perft(program: &PathBuf, depth: u32, tally: &mut Tally) -> Result<()> {
    let mut engine = Engine::start(program)?;
    for d in 1..=depth {
        let reply = engine.ask(&format!("perft {d}"))?;
        let want = current_perft(&mut LocalPosition::standard(), d, tally);
        let words: Vec<_> = reply.split(' ').collect();
        let ok = words.len() == 6 && words[3].parse::<u64>().ok() == Some(want) && words[5] == "0";
        println!("perft {d}: current {want}; classic {reply}");
        if !ok {
            tally.fail(format!("perft {d}: current {want}; classic {reply}"));
        }
    }
    Ok(())
}

fn main() -> Result<()> {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let usage = "usage: classic_chu_check ENGINE (fixtures FILE | games SEED COUNT PLIES | diagrams SEED COUNT PLIES | perft DEPTH | record FILE NODES)";
    let program = PathBuf::from(args.first().ok_or(usage)?);
    let number = |i: usize| -> Result<u64> { Ok(args.get(i).ok_or(usage)?.parse()?) };
    let mut tally = Tally::default();
    match args.get(1).map(String::as_str) {
        Some("fixtures") => fixtures(&program, args.get(2).ok_or(usage)?, &mut tally)?,
        Some("games") => games(
            &program,
            number(2)?,
            number(3)? as usize,
            number(4)? as usize,
            &mut tally,
        )?,
        Some("diagrams") => diagrams(
            &program,
            number(2)?,
            number(3)? as usize,
            number(4)? as usize,
            &mut tally,
        )?,
        Some("perft") => perft(&program, number(2)? as u32, &mut tally)?,
        Some("record") => record(&program, args.get(2).ok_or(usage)?, number(3)?, &mut tally)?,
        _ => return Err(usage.into()),
    }
    println!(
        "positions {} moves {} plays {} searches {} failures {}",
        tally.positions,
        tally.moves,
        tally.plays,
        tally.searches,
        tally.failures.len()
    );
    println!("seen {:?}", tally.seen);
    if !tally.failures.is_empty() {
        std::process::exit(1);
    }
    Ok(())
}
