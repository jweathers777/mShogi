//! Opt-in historical opponent for Chu and Tenjiku (MSH-295).
//!
//! `mshogi-classic internal-search` serves the internal engine protocol and
//! plays through the historical C++ engine of the `classic-benchmark` branch
//! (`benchmark/interface.cpp`, executable `mshogi-classic-engine` next to the
//! adapter). The runner stays the only rules authority: the adapter sends each
//! new history action to the classic engine once, checks the classic board
//! after it, and maps the classic choice back to the one current action with
//! the same effect. A refused action, a different board or a classic move
//! without an equal current action is a failure, never a substitute move.
//! See `docs/m5/classic-benchmark.md`.
use mshogi_core::{chu, game::GameKind, tenjiku};
use mshogi_engine::{
    CLASSIC_EVALUATOR_ID, CLASSIC_SEARCH_ID, EngineFailure, EngineGame, EngineResult,
    EngineTelemetry, ExecutionRequest, ExecutionResult, FailureKind, StopReason, WorkLimits,
    game::{Chu, Tenjiku},
    incremental::{self, SessionServer},
};
use std::{
    ffi::OsString,
    io::{self, BufRead, BufReader, Read, Write},
    path::PathBuf,
    process::{Child, ChildStdin, ChildStdout, Command, Stdio},
    sync::{Arc, Mutex},
    thread,
    time::Instant,
};

/// File name of the classic engine, beside the adapter executable.
pub const ENGINE_NAME: &str = "mshogi-classic-engine";
/// Largest classic reply line.
const MAX_LINE: u64 = 64 * 1024;
/// Retained classic stderr.
const MAX_STDERR: usize = 2048;
/// Largest reported classic score: classic win and repetition scores are
/// outside the heuristic range of the protocol.
const MAX_SCORE: i32 = mshogi_search::alphabeta::MATE_BOUND - 1;

/// File and rank (rank 1 is "a"), both from 1.
pub type Coord = (u8, u8);

/// A game that the classic engine plays.
pub trait ClassicGame: EngineGame {
    /// Game name in the classic protocol.
    const CLASSIC: &'static str;
    /// Files and ranks of the square board.
    const WIDTH: u8;
    /// Rules profile of `game`, sent to the classic engine.
    fn profile(game: &Self::Game) -> &'static str;
    /// Rules that the classic engine must report for the profile of `game`.
    fn rules(game: &Self::Game) -> &'static str;
    /// Complete classic state (`state` reply without its first word), if the
    /// classic engine reports one for this game.
    fn state(_game: &Self::Game) -> Option<String> {
        None
    }
    /// The standard game of the profile, if `game` starts from it.
    fn standard(game: &Self::Game) -> Option<Self::Game>;
    /// Board actions of the history, in order.
    fn plays(game: &Self::Game) -> Vec<Self::Choice>;
    /// Legal actions now.
    fn legal(game: &Self::Game) -> Vec<Self::Choice>;
    /// Whether the game has a conclusion.
    fn concluded(game: &Self::Game) -> bool;
    /// Owner (true for the first player) and promotion of the piece on a square.
    fn piece(game: &Self::Game, at: Coord) -> Option<(bool, bool)>;
    /// Origin and final square.
    fn ends(choice: &Self::Choice) -> (Coord, Coord);
    /// Classic squares of an action before it is played: origin, at most one
    /// visited capture square and the final square.
    fn squares(game: &Self::Game, choice: &Self::Choice) -> Result<Vec<Coord>, String>;
    /// Requested promotion.
    fn promotes(choice: &Self::Choice) -> bool;
}

fn chu_square((file, rank): Coord) -> Option<chu::Square> {
    chu::Square::new(file, rank)
}
fn chu_coord(square: chu::Square) -> Coord {
    (square.file(), square.rank())
}
fn tenjiku_square((file, rank): Coord) -> Option<tenjiku::Square> {
    tenjiku::Square::new(file, rank)
}
fn tenjiku_coord(square: tenjiku::Square) -> Coord {
    (square.file(), square.rank())
}

/// Classic squares of a route: the landings before the last one are only
/// visible to the classic engine when they capture. The origin is vacated
/// while the piece moves, so a landing on it captures nothing.
fn route_squares(
    from: Coord,
    route: &[Coord],
    occupied: impl Fn(Coord) -> bool,
) -> Result<Vec<Coord>, String> {
    let (&last, between) = route.split_last().ok_or("empty route")?;
    let captures: Vec<_> = between
        .iter()
        .copied()
        .filter(|&c| c != from && occupied(c))
        .collect();
    if captures.len() > 1 {
        return Err(
            "the classic notation has one visited square; this route captures twice before its end"
                .into(),
        );
    }
    Ok([vec![from], captures, vec![last]].concat())
}

impl ClassicGame for Chu {
    const CLASSIC: &'static str = "chu";
    const WIDTH: u8 = 12;
    fn profile(_: &chu::Game) -> &'static str {
        chu::PROFILE_ID
    }
    /// The classic Chu rules are harmonized with the profile (MSH-296).
    fn rules(_: &chu::Game) -> &'static str {
        chu::PROFILE_ID
    }
    fn state(game: &chu::Game) -> Option<String> {
        Some(chu_state(game))
    }
    fn standard(game: &chu::Game) -> Option<chu::Game> {
        (game.position().root().kind() == chu::RootKind::Standard).then(chu::Game::standard)
    }
    fn plays(game: &chu::Game) -> Vec<chu::Action> {
        game.events()
            .iter()
            .filter_map(|event| match &event.command {
                chu::GameCommand::Play { action } => Some(action.clone()),
                _ => None,
            })
            .collect()
    }
    fn legal(game: &chu::Game) -> Vec<chu::Action> {
        game.legal_actions()
    }
    fn concluded(game: &chu::Game) -> bool {
        game.conclusion().is_some()
    }
    fn piece(game: &chu::Game, at: Coord) -> Option<(bool, bool)> {
        let piece = game.position().piece(chu_square(at)?)?;
        Some((piece.side == chu::Side::Sente, piece.promoted))
    }
    fn ends(action: &chu::Action) -> (Coord, Coord) {
        let to = action.to().unwrap_or(action.from);
        (chu_coord(action.from), chu_coord(to))
    }
    fn squares(game: &chu::Game, action: &chu::Action) -> Result<Vec<Coord>, String> {
        let route: Vec<_> = action.route.iter().copied().map(chu_coord).collect();
        route_squares(chu_coord(action.from), &route, |c| {
            Self::piece(game, c).is_some()
        })
    }
    fn promotes(action: &chu::Action) -> bool {
        action.promote
    }
}

impl ClassicGame for Tenjiku {
    const CLASSIC: &'static str = "tenjiku";
    const WIDTH: u8 = 16;
    fn profile(game: &tenjiku::Game) -> &'static str {
        game.profile().id()
    }
    /// The classic engine plays the selected profile (MSH-297).
    fn rules(game: &tenjiku::Game) -> &'static str {
        game.profile().id()
    }
    fn state(game: &tenjiku::Game) -> Option<String> {
        Some(tenjiku_state(game))
    }
    fn standard(game: &tenjiku::Game) -> Option<tenjiku::Game> {
        (game.position().root().kind() == tenjiku::RootKind::Standard)
            .then(|| tenjiku::Game::standard(game.profile()))
    }
    fn plays(game: &tenjiku::Game) -> Vec<tenjiku::Action> {
        game.events()
            .iter()
            .filter_map(|event| match &event.command {
                tenjiku::GameCommand::Play { action } => Some(action.clone()),
                _ => None,
            })
            .collect()
    }
    fn legal(game: &tenjiku::Game) -> Vec<tenjiku::Action> {
        game.legal_actions()
    }
    fn concluded(game: &tenjiku::Game) -> bool {
        game.conclusion().is_some()
    }
    fn piece(game: &tenjiku::Game, at: Coord) -> Option<(bool, bool)> {
        let piece = game.position().piece(tenjiku_square(at)?)?;
        Some((piece.side == tenjiku::Side::Sente, piece.promoted))
    }
    fn ends(action: &tenjiku::Action) -> (Coord, Coord) {
        let to = action.to().unwrap_or(action.from);
        (tenjiku_coord(action.from), tenjiku_coord(to))
    }
    fn squares(game: &tenjiku::Game, action: &tenjiku::Action) -> Result<Vec<Coord>, String> {
        let from = tenjiku_coord(action.from);
        match (action.kind, action.target) {
            (tenjiku::ActionKind::Igui, Some(target)) => {
                Ok(vec![from, tenjiku_coord(target), from])
            }
            (tenjiku::ActionKind::Igui, None) => Err("igui without a target".into()),
            (tenjiku::ActionKind::Travel, _) => {
                let route: Vec<_> = action.route.iter().copied().map(tenjiku_coord).collect();
                let mut squares = route_squares(from, &route, |c| Self::piece(game, c).is_some())?;
                if squares.len() == 2
                    && let Some(zone) = zone_landing(game, action)
                {
                    squares.insert(1, tenjiku_coord(zone));
                }
                Ok(squares)
            }
        }
    }
    fn promotes(action: &tenjiku::Action) -> bool {
        action.promote
    }
}

/// The visited square that the classic engine needs for a Tenjiku route
/// that lands in the promotion zone only on an empty square before its end,
/// while its start and end are outside the zone (a Lion route, or the
/// step-and-return of a Lion, Horned Falcon or Soaring Eagle). Such a route
/// offers promotion, and declining it uses the piece's first opportunity, so
/// its effect differs from the direct route. The classic engine names it by
/// the zone landing of lowest index among the equal current routes.
fn zone_landing(game: &tenjiku::Game, action: &tenjiku::Action) -> Option<tenjiku::Square> {
    let piece = game.position().piece(action.from)?;
    let to = action.to()?;
    let side = piece.side;
    let (_, before) = action.route.split_last()?;
    if piece.promoted
        || !piece.base.promotable()
        || side.in_zone(action.from.rank())
        || side.in_zone(to.rank())
        || !before.iter().any(|s| side.in_zone(s.rank()))
    {
        return None;
    }
    game.legal_actions()
        .into_iter()
        .filter_map(|other| match other.route.as_slice() {
            [mid, end]
                if other.from == action.from
                    && *end == to
                    && other.promote == action.promote
                    && *mid != action.from
                    && side.in_zone(mid.rank())
                    && game.position().piece(*mid).is_none() =>
            {
                Some(*mid)
            }
            _ => None,
        })
        .min_by_key(|s| s.index())
}

/// Square label of the classic grammar ("7j").
pub fn label((file, rank): Coord) -> String {
    format!("{file}{}", char::from(b'a' + rank - 1))
}
/// Chu pieces of the classic `state` and `setup` lines: one entry for each
/// square in classic index order, "." or the owner ("b" first player), the
/// original code and "+" for a promoted piece.
pub fn chu_pieces(position: &chu::Position) -> String {
    (1..=12u8)
        .flat_map(|rank| (1..=12u8).map(move |file| (file, rank)))
        .map(|at| match chu_square(at).and_then(|s| position.piece(s)) {
            None => ".".to_owned(),
            Some(piece) => format!(
                "{}{}{}",
                if piece.side == chu::Side::Sente {
                    'b'
                } else {
                    'w'
                },
                piece.base.code(),
                if piece.promoted { "+" } else { "" }
            ),
        })
        .collect::<Vec<_>>()
        .join(",")
}
/// Complete classic Chu state: side to move, pieces, Lion protection,
/// conclusion and the number of must-vary obligations.
pub fn chu_state(game: &chu::Game) -> String {
    let side = |side: chu::Side| if side == chu::Side::Sente { "b" } else { "w" };
    let protection = game.snapshot().protection();
    let protection = match protection.owner {
        None => "-".to_owned(),
        Some(owner) => {
            // Classic index order: rank first, then file.
            let mut squares: Vec<_> = protection
                .protected_squares()
                .iter()
                .map(|&s| chu_coord(s))
                .collect();
            squares.sort_by_key(|&(file, rank)| (rank, file));
            let squares: Vec<_> = squares.into_iter().map(label).collect();
            format!("{}:{}", side(owner), squares.join(","))
        }
    };
    let status = match game.conclusion().and_then(|c| c.winner()) {
        Some(chu::Side::Sente) => "black_win",
        Some(chu::Side::Gote) => "white_win",
        None => "in_progress",
    };
    format!(
        "side {} pieces {} protection {protection} status {status} obligations {}",
        side(game.position().side_to_move()),
        chu_pieces(game.position()),
        game.obligations().len()
    )
}
/// Tenjiku square of the classic `state` line: "." or the owner ("b" first
/// player), the original code, "+" for a promoted piece, and "!" or "~" for
/// a piece that can still promote and declined its first opportunity on its
/// last move or has spent that restriction.
pub fn tenjiku_token(position: &tenjiku::Position, square: tenjiku::Square) -> String {
    match position.piece(square) {
        None => ".".into(),
        Some(piece) => format!(
            "{}{}{}{}",
            if piece.side == tenjiku::Side::Sente {
                "b"
            } else {
                "w"
            },
            piece.base.code(),
            if piece.promoted { "+" } else { "" },
            match piece.right {
                _ if piece.promoted || !piece.base.promotable() => "",
                tenjiku::PromotionRight::Unseen => "",
                tenjiku::PromotionRight::FirstDeclinedNextMove => "!",
                tenjiku::PromotionRight::Consumed => "~",
            }
        ),
    }
}
/// Game status of the classic `state` line.
pub fn tenjiku_status(game: &tenjiku::Game) -> &'static str {
    match game.conclusion() {
        None => "in_progress",
        Some(conclusion) => match conclusion.winner() {
            Some(tenjiku::Side::Sente) => "black_win",
            Some(tenjiku::Side::Gote) => "white_win",
            None => "draw",
        },
    }
}
/// Complete classic Tenjiku state (MSH-297): side to move (0 first player),
/// status and every square in classic index order.
pub fn tenjiku_state(game: &tenjiku::Game) -> String {
    let position = game.position();
    let squares: Vec<_> = tenjiku::Square::all()
        .map(|s| tenjiku_token(position, s))
        .collect();
    format!(
        "{} {} {}",
        position.side_to_move().index(),
        tenjiku_status(game),
        squares.join(",")
    )
}
/// Classic move text of a current action, before it is played.
pub fn encode<G: ClassicGame>(game: &G::Game, choice: &G::Choice) -> Result<String, String> {
    let squares = G::squares(game, choice)?;
    let text = squares.into_iter().map(label).collect::<Vec<_>>().join("-");
    Ok(if G::promotes(choice) {
        text + "+"
    } else {
        text
    })
}
/// Squares and promotion of classic move text.
pub fn parse_move(text: &str, width: u8) -> Option<(Vec<Coord>, bool)> {
    let (body, promote) = text
        .strip_suffix('+')
        .map_or((text, false), |body| (body, true));
    let squares = body
        .split('-')
        .map(|square| {
            let (file, rank) = square.split_at_checked(square.len().checked_sub(1)?)?;
            let file: u8 = file.parse().ok()?;
            let rank = rank.bytes().next()?.checked_sub(b'a')? + 1;
            ((1..=width).contains(&file) && (1..=width).contains(&rank)).then_some((file, rank))
        })
        .collect::<Option<Vec<_>>>()?;
    (2..=3)
        .contains(&squares.len())
        .then_some((squares, promote))
}
/// Board signature of the classic protocol: one character for each square
/// in classic index order (file 1 rank a first), "." for an empty square,
/// "b"/"w" for an unpromoted piece of the first/second player, "B"/"W" for
/// a promoted one.
pub fn signature<G: ClassicGame>(game: &G::Game) -> String {
    (1..=G::WIDTH)
        .flat_map(|rank| (1..=G::WIDTH).map(move |file| (file, rank)))
        .map(|at| match G::piece(game, at) {
            None => '.',
            Some((true, false)) => 'b',
            Some((true, true)) => 'B',
            Some((false, false)) => 'w',
            Some((false, true)) => 'W',
        })
        .collect()
}
/// Squares on which two signatures differ, for diagnostics.
fn differences(width: u8, a: &str, b: &str) -> String {
    if a.len() != b.len() {
        return format!("signature length {} differs from {}", a.len(), b.len());
    }
    let squares: Vec<_> = a
        .bytes()
        .zip(b.bytes())
        .enumerate()
        .filter(|(_, (x, y))| x != y)
        .map(|(i, (x, y))| {
            let at = (i as u8 % width + 1, i as u8 / width + 1);
            format!("{}:{}/{}", label(at), char::from(x), char::from(y))
        })
        .collect();
    squares.join(" ")
}
/// Play `choice` on `game` through the rules.
pub fn play<G: ClassicGame>(game: &mut G::Game, choice: &G::Choice) -> Result<(), String> {
    let (actor, command) = G::command(choice, G::side_to_move(game));
    G::submit(game, actor, command, &mut || false)
}
/// The first current action with the classic text and board after it.
/// Actions with one text and equal boards have the same effect.
pub fn decode<G: ClassicGame>(game: &G::Game, text: &str, after: &str) -> Option<G::Choice> {
    let (squares, promote) = parse_move(text, G::WIDTH)?;
    let ends = (squares[0], *squares.last()?);
    G::legal(game).into_iter().find(|choice| {
        G::ends(choice) == ends
            && G::promotes(choice) == promote
            && encode::<G>(game, choice).is_ok_and(|t| t == text)
            && {
                let mut next = game.clone();
                play::<G>(&mut next, choice).is_ok() && signature::<G>(&next) == after
            }
    })
}

fn failure(kind: FailureKind, message: impl ToString) -> EngineFailure {
    EngineFailure::new(kind, message)
}
fn divergence(message: impl std::fmt::Display) -> EngineFailure {
    failure(
        FailureKind::Search,
        format!("classic divergence: {message}"),
    )
}

/// One classic engine process.
struct Process {
    child: Child,
    input: ChildStdin,
    output: BufReader<ChildStdout>,
    stderr: Arc<Mutex<Vec<u8>>>,
    stderr_reader: Option<thread::JoinHandle<()>>,
}
impl Process {
    fn spawn(program: &PathBuf, args: &[OsString]) -> Result<Self, EngineFailure> {
        let mut child = Command::new(program)
            .args(args)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn()
            .map_err(|e| failure(FailureKind::Start, format!("{}: {e}", program.display())))?;
        let input = child.stdin.take().expect("piped stdin");
        let output = BufReader::new(child.stdout.take().expect("piped stdout"));
        let mut error = child.stderr.take().expect("piped stderr");
        let stderr = Arc::new(Mutex::new(Vec::new()));
        let kept = stderr.clone();
        // The thread ends at the end of the pipe, when the child exits.
        let stderr_reader = thread::spawn(move || {
            let mut chunk = [0u8; 512];
            while let Ok(n @ 1..) = error.read(&mut chunk) {
                let mut kept = kept.lock().expect("stderr buffer");
                let room = MAX_STDERR.saturating_sub(kept.len());
                kept.extend_from_slice(&chunk[..n.min(room)]);
            }
        });
        Ok(Self {
            child,
            input,
            output,
            stderr,
            stderr_reader: Some(stderr_reader),
        })
    }
    /// The end of the child, with its status and stderr.
    fn exited(&mut self, what: &str) -> EngineFailure {
        let status = self
            .child
            .wait()
            .map_or_else(|e| e.to_string(), |s| s.to_string());
        if let Some(reader) = self.stderr_reader.take() {
            let _ = reader.join();
        }
        let stderr =
            String::from_utf8_lossy(&self.stderr.lock().expect("stderr buffer")).into_owned();
        failure(
            FailureKind::UnexpectedExit,
            format!("classic engine ended {what} ({status}): {stderr}"),
        )
    }
    fn send(&mut self, line: &str) -> Result<(), EngineFailure> {
        let written = writeln!(self.input, "{line}").and_then(|()| self.input.flush());
        written.map_err(|_| self.exited(&format!("before \"{line}\"")))
    }
    fn reply(&mut self, line: &str) -> Result<String, EngineFailure> {
        let mut text = String::new();
        match (&mut self.output).take(MAX_LINE).read_line(&mut text) {
            Ok(0) => Err(self.exited(&format!("without a reply to \"{line}\""))),
            Ok(_) if !text.ends_with('\n') => Err(failure(
                FailureKind::MalformedResponse,
                format!("classic reply to \"{line}\" has no line end"),
            )),
            Ok(_) => Ok(text.trim_end_matches(['\n', '\r']).to_owned()),
            Err(e) => Err(failure(FailureKind::Io, e)),
        }
    }
}
impl Drop for Process {
    fn drop(&mut self) {
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}

/// Fields of a classic reply after its first word, as key/value pairs.
fn fields<'a>(words: impl Iterator<Item = &'a str>) -> Option<Vec<(&'a str, &'a str)>> {
    let words: Vec<_> = words.collect();
    (words.len() % 2 == 0).then(|| words.chunks(2).map(|w| (w[0], w[1])).collect())
}
fn field<'a, T: std::str::FromStr>(fields: &[(&'a str, &'a str)], key: &str) -> Option<T> {
    fields.iter().find(|(k, _)| *k == key)?.1.parse().ok()
}

/// The classic engine of one game, with the history that it has played.
pub struct Classic<G: ClassicGame> {
    program: PathBuf,
    args: Vec<OsString>,
    process: Option<Process>,
    mirror: Option<G::Game>,
    sent: Vec<G::Choice>,
}
impl<G: ClassicGame> Classic<G> {
    /// A classic engine started on the first search.
    pub fn new(program: PathBuf, args: Vec<OsString>) -> Self {
        Self {
            program,
            args,
            process: None,
            mirror: None,
            sent: Vec::new(),
        }
    }
    /// Stop the process; the next search starts a new one.
    pub fn retire(&mut self) {
        self.process = None;
        self.mirror = None;
        self.sent.clear();
    }
    /// Search `game`. A `fresh` search starts a new process, so it does not
    /// see the transposition tables of earlier searches.
    pub fn search(&mut self, game: &G::Game, limits: WorkLimits, fresh: bool) -> ExecutionResult {
        match self.try_search(game, limits, fresh) {
            Ok(result) => G::wrap(result),
            Err(failure) => {
                self.retire();
                ExecutionResult::Failure { failure }
            }
        }
    }
    fn try_search(
        &mut self,
        game: &G::Game,
        limits: WorkLimits,
        fresh: bool,
    ) -> Result<EngineResult<G>, EngineFailure> {
        let started = Instant::now();
        if G::concluded(game) {
            return Err(failure(
                FailureKind::InvalidRequest,
                "the game is concluded",
            ));
        }
        if limits.nodes == 0 {
            // The classic engine cannot search without nodes.
            return Ok(EngineResult::Incomplete {
                telemetry: telemetry::<G>(game, None, 0, 0, vec![], StopReason::NodeLimit),
            });
        }
        let standard = G::standard(game).ok_or_else(|| {
            failure(
                FailureKind::InvalidRequest,
                "the classic engine plays only from the standard start",
            )
        })?;
        let plays = G::plays(game);
        let same_profile = self
            .mirror
            .as_ref()
            .is_some_and(|mirror| G::profile(mirror) == G::profile(game));
        if fresh || !same_profile || !plays.starts_with(&self.sent) {
            self.start(game, standard)?;
        }
        while self.sent.len() < plays.len() {
            self.send_play(&plays[self.sent.len()])?;
        }
        let mirror = self.mirror.as_ref().expect("started");
        if signature::<G>(mirror) != signature::<G>(game) {
            return Err(failure(
                FailureKind::InvalidRequest,
                "the history does not reproduce the requested board",
            ));
        }
        self.go(game, limits, started)
    }
    fn process(&mut self) -> &mut Process {
        self.process.as_mut().expect("started")
    }
    fn start(&mut self, game: &G::Game, standard: G::Game) -> Result<(), EngineFailure> {
        self.retire();
        self.process = Some(Process::spawn(&self.program, &self.args)?);
        let line = format!("new {} {}", G::CLASSIC, G::profile(game));
        self.process().send(&line)?;
        let reply = self.process().reply(&line)?;
        let mut words = reply.split(' ');
        let expected = [
            Some("ready"),
            Some(G::CLASSIC),
            Some(G::profile(game)),
            Some("rules"),
            Some(G::rules(game)),
        ];
        if words.by_ref().take(5).map(Some).ne(expected) {
            return Err(malformed(&line, &reply));
        }
        let fields = fields(words).ok_or_else(|| malformed(&line, &reply))?;
        let board: String = field(&fields, "board").ok_or_else(|| malformed(&line, &reply))?;
        let want = signature::<G>(&standard);
        if board != want {
            return Err(divergence(format!(
                "start position differs at {}",
                differences(G::WIDTH, &want, &board)
            )));
        }
        self.check_state(&standard, "the start")?;
        self.mirror = Some(standard);
        Ok(())
    }
    /// Compare the complete classic state, for games that report one.
    fn check_state(&mut self, game: &G::Game, after: &str) -> Result<(), EngineFailure> {
        let Some(want) = G::state(game) else {
            return Ok(());
        };
        self.process().send("state")?;
        let reply = self.process().reply("state")?;
        match reply.strip_prefix("state ") {
            Some(state) if state == want => Ok(()),
            Some(state) => Err(divergence(format!(
                "state after {after} differs: classic {state}; current {want}"
            ))),
            None => Err(malformed("state", &reply)),
        }
    }
    fn send_play(&mut self, choice: &G::Choice) -> Result<(), EngineFailure> {
        let index = self.sent.len() + 1;
        let mirror = self.mirror.as_mut().expect("started");
        let text = encode::<G>(mirror, choice)
            .map_err(|e| divergence(format!("history action {index}: {e}")))?;
        play::<G>(mirror, choice).map_err(|e| failure(FailureKind::InvalidRequest, e))?;
        let want = signature::<G>(mirror);
        let line = format!("play {text}");
        self.process().send(&line)?;
        let reply = self.process().reply(&line)?;
        match reply.split_once(' ') {
            Some(("ok", board)) if board == want => {}
            Some(("ok", board)) => {
                return Err(divergence(format!(
                    "board after history action {index} ({text}) differs at {}",
                    differences(G::WIDTH, &want, board)
                )));
            }
            Some(("error", message)) => {
                return Err(divergence(format!(
                    "the classic engine refused history action {index} ({text}): {message}"
                )));
            }
            _ => return Err(malformed(&line, &reply)),
        }
        let mirror = self.mirror.take().expect("started");
        let checked = self.check_state(&mirror, &format!("history action {index} ({text})"));
        self.mirror = Some(mirror);
        checked?;
        self.sent.push(choice.clone());
        Ok(())
    }
    fn go(
        &mut self,
        game: &G::Game,
        limits: WorkLimits,
        started: Instant,
    ) -> Result<EngineResult<G>, EngineFailure> {
        // The budget covers the whole request, including a restart and the
        // replay of the history.
        let spent = u64::try_from(started.elapsed().as_millis()).unwrap_or(u64::MAX);
        let movetime = limits
            .time_ms
            .map(|ms| ms.saturating_sub(spent))
            .map_or(String::new(), |ms| format!(" movetime {ms}"));
        let line = format!("go depth {} nodes {}{movetime}", limits.depth, limits.nodes);
        self.process().send(&line)?;
        let reply = loop {
            let reply = self.process().reply(&line)?;
            if !reply.starts_with("info ") {
                break reply;
            }
        };
        let mut words = reply.split(' ');
        let kind = words.next();
        let text = if kind == Some("bestmove") {
            words.next()
        } else {
            None
        };
        let fields = fields(words).ok_or_else(|| malformed(&line, &reply))?;
        let (Some(depth), Some(nodes), Some(status)) = (
            field::<u16>(&fields, "depth"),
            field::<u64>(&fields, "nodes"),
            field::<String>(&fields, "status"),
        ) else {
            return Err(malformed(&line, &reply));
        };
        let status = match status.as_str() {
            "complete" => StopReason::Complete,
            "stopped" => StopReason::Stopped,
            _ => return Err(malformed(&line, &reply)),
        };
        if depth > limits.depth || nodes > limits.nodes || nodes < u64::from(depth) {
            return Err(failure(
                FailureKind::Search,
                format!("classic work outside the request: {reply}"),
            ));
        }
        let telemetry = |score, principal_variation| {
            telemetry::<G>(game, score, depth, nodes, principal_variation, status)
        };
        match (kind, text) {
            (Some("nomove"), None) if depth == 0 && status == StopReason::Stopped => {
                Ok(EngineResult::Incomplete {
                    telemetry: telemetry(None, vec![]),
                })
            }
            (Some("nomove"), None) => Err(divergence(format!(
                "the classic engine has no move in a live game: {reply}"
            ))),
            (Some("bestmove"), Some(text)) if depth > 0 => {
                let (Some(after), Some(score)) = (
                    field::<String>(&fields, "after"),
                    field::<i64>(&fields, "score"),
                ) else {
                    return Err(malformed(&line, &reply));
                };
                let choice = decode::<G>(game, text, &after).ok_or_else(|| {
                    divergence(format!(
                        "no current action has the effect of classic move {text}"
                    ))
                })?;
                let score = score.clamp(-i64::from(MAX_SCORE), i64::from(MAX_SCORE)) as i32;
                Ok(EngineResult::Choice {
                    choice: choice.clone(),
                    telemetry: telemetry(Some(score), vec![choice]),
                })
            }
            _ => Err(malformed(&line, &reply)),
        }
    }
}
/// Observations of a classic search, under the classic identity.
fn telemetry<G: ClassicGame>(
    game: &G::Game,
    score: Option<i32>,
    completed_depth: u16,
    nodes: u64,
    principal_variation: Vec<G::Choice>,
    status: StopReason,
) -> EngineTelemetry<G> {
    EngineTelemetry {
        evaluator_id: CLASSIC_EVALUATOR_ID.into(),
        search_id: CLASSIC_SEARCH_ID.into(),
        perspective: G::side_to_move(game),
        score,
        completed_depth,
        nodes,
        principal_variation,
        status,
    }
}
fn malformed(line: &str, reply: &str) -> EngineFailure {
    failure(
        FailureKind::MalformedResponse,
        format!("classic reply to \"{line}\": {reply}"),
    )
}

/// Requests of one adapter process. It keeps one classic process at a time.
pub struct Server {
    chu: SessionServer<Chu>,
    tenjiku: SessionServer<Tenjiku>,
    classic_chu: Classic<Chu>,
    classic_tenjiku: Classic<Tenjiku>,
}
impl Server {
    /// Server whose classic processes run `program` with `args`.
    pub fn new(program: PathBuf, args: Vec<OsString>) -> Self {
        Self {
            chu: SessionServer::default(),
            tenjiku: SessionServer::default(),
            classic_chu: Classic::new(program.clone(), args.clone()),
            classic_tenjiku: Classic::new(program, args),
        }
    }
    /// Answer one request line (without its line end).
    pub fn respond(&mut self, bytes: &[u8]) -> io::Result<incremental::Response> {
        let unsupported = || ExecutionResult::Failure {
            failure: failure(
                FailureKind::InvalidRequest,
                "the classic engine plays only Chu and Tenjiku",
            ),
        };
        if let Ok(request) = serde_json::from_slice::<incremental::Request>(bytes) {
            let response = match request.game_kind() {
                GameKind::Chu => {
                    self.classic_tenjiku.retire();
                    let classic = &mut self.classic_chu;
                    self.chu.execute(request, |game, _, limits, _| {
                        classic.search(game, limits, false)
                    })
                }
                GameKind::Tenjiku => {
                    self.classic_chu.retire();
                    let classic = &mut self.classic_tenjiku;
                    self.tenjiku.execute(request, |game, _, limits, _| {
                        classic.search(game, limits, false)
                    })
                }
                _ => incremental::Response::new(bytes, unsupported()),
            };
            return Ok(response.bind(bytes));
        }
        let request: ExecutionRequest = serde_json::from_slice(bytes).map_err(io::Error::other)?;
        let timed = incremental::Client::supports(&request);
        let response = match request.context.game.game_kind() {
            GameKind::Chu => {
                self.classic_tenjiku.retire();
                let classic = &mut self.classic_chu;
                if timed {
                    self.chu.begin(&request, |game, _, limits, _| {
                        classic.search(game, limits, false)
                    })
                } else {
                    incremental::Response::new(bytes, untimed(&request, classic))
                }
            }
            GameKind::Tenjiku => {
                self.classic_chu.retire();
                let classic = &mut self.classic_tenjiku;
                if timed {
                    self.tenjiku.begin(&request, |game, _, limits, _| {
                        classic.search(game, limits, false)
                    })
                } else {
                    incremental::Response::new(bytes, untimed(&request, classic))
                }
            }
            _ => incremental::Response::new(bytes, unsupported()),
        };
        Ok(response.bind(bytes))
    }
}
/// A fixed-work request, searched by a new classic process.
fn untimed<G: ClassicGame>(
    request: &ExecutionRequest,
    classic: &mut Classic<G>,
) -> ExecutionResult {
    let game = G::record(&request.context.game)
        .filter(|_| request.valid() && G::valid_limits(request.context.limits))
        .ok_or("invalid request")
        .and_then(|record| G::to_game(record).map_err(|_| "invalid game record"));
    match game {
        Ok(game) => classic.search(&game, request.context.limits, true),
        Err(message) => ExecutionResult::Failure {
            failure: failure(FailureKind::InvalidRequest, message),
        },
    }
}

/// Serve request lines until the end of input, one response line for each,
/// as `mshogi internal-search` does.
pub fn serve(
    program: PathBuf,
    args: Vec<OsString>,
    mut input: impl BufRead,
    mut output: impl Write,
) -> io::Result<()> {
    let mut server = Server::new(program, args);
    let mut served = false;
    loop {
        let mut bytes = Vec::new();
        input.read_until(b'\n', &mut bytes)?;
        if bytes.is_empty() {
            return if served {
                Ok(())
            } else {
                Err(io::Error::new(io::ErrorKind::InvalidData, "no request"))
            };
        }
        let Some(request) = bytes.strip_suffix(b"\n") else {
            return Err(io::Error::new(
                io::ErrorKind::InvalidData,
                "missing newline after internal request",
            ));
        };
        let response = server.respond(request)?;
        let mut text = serde_json::to_vec(&response).map_err(io::Error::other)?;
        text.push(b'\n');
        output.write_all(&text)?;
        output.flush()?;
        served = true;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Every legal action survives encoding and decoding with its effect.
    fn round_trip<G: ClassicGame>(game: &G::Game) -> usize {
        let legal = G::legal(game);
        for choice in &legal {
            let text = encode::<G>(game, choice).expect("encodable");
            let mut next = game.clone();
            play::<G>(&mut next, choice).unwrap();
            let after = signature::<G>(&next);
            let decoded = decode::<G>(game, &text, &after).expect("decodable");
            let mut other = game.clone();
            play::<G>(&mut other, &decoded).unwrap();
            assert_eq!(signature::<G>(&other), after, "{text}");
            assert_eq!(G::ends(&decoded), G::ends(choice));
        }
        legal.len()
    }
    /// Play `plies` legal actions with a rotating index, checking every
    /// tenth position.
    fn walk<G: ClassicGame>(mut game: G::Game, plies: usize) {
        for ply in 1..=plies {
            let legal = G::legal(&game);
            if legal.is_empty() || G::concluded(&game) {
                break;
            }
            let choice = legal[(ply * 7 + 3) % legal.len()].clone();
            play::<G>(&mut game, &choice).unwrap();
            if ply % 10 == 0 {
                round_trip::<G>(&game);
            }
        }
    }

    #[test]
    fn chu_actions_round_trip_through_the_classic_notation() {
        let game = chu::Game::standard();
        assert_eq!(round_trip::<Chu>(&game), 36);
        let sig = signature::<Chu>(&game);
        assert_eq!(sig.len(), 144);
        // Classic index 0 is file 1 rank a: the second player's Lance.
        assert_eq!(&sig[..1], "w");
        assert_eq!(sig.matches('b').count(), 46);
        walk::<Chu>(game, 40);
    }

    #[test]
    fn tenjiku_actions_round_trip_through_the_classic_notation() {
        for profile in tenjiku::Profile::ALL {
            let game = tenjiku::Game::standard(profile);
            assert!(round_trip::<Tenjiku>(&game) > 0);
            assert_eq!(signature::<Tenjiku>(&game).matches('w').count(), 78);
            walk::<Tenjiku>(game, 10);
        }
    }

    #[test]
    fn notation_is_strict() {
        assert_eq!(
            parse_move("7j-7h", 12),
            Some((vec![(7, 10), (7, 8)], false))
        );
        assert_eq!(
            parse_move("10c-10d-10c+", 12),
            Some((vec![(10, 3), (10, 4), (10, 3)], true))
        );
        for bad in [
            "",
            "7j",
            "7j-",
            "13a-1a",
            "7m-7l",
            "7j-7h-7g-7f",
            "j7-7h",
            "7j--7h",
            "7j-7h++",
        ] {
            assert_eq!(parse_move(bad, 12), None, "{bad}");
        }
        assert_eq!(label((16, 16)), "16p");
        assert_eq!(
            route_squares((1, 1), &[(1, 2), (1, 3), (1, 4)], |c| c != (1, 4)).unwrap_err(),
            "the classic notation has one visited square; this route captures twice before its end"
        );
        assert_eq!(
            route_squares((1, 1), &[(1, 2), (1, 3), (1, 4)], |c| c == (1, 3)).unwrap(),
            vec![(1, 1), (1, 3), (1, 4)]
        );
        // The origin is vacated while the piece moves: no capture there.
        assert_eq!(
            route_squares((1, 1), &[(1, 2), (1, 1), (2, 2)], |c| c == (1, 1)).unwrap(),
            vec![(1, 1), (2, 2)]
        );
    }

    #[test]
    fn a_tenjiku_route_through_the_zone_names_its_zone_landing() {
        let square = |file, rank| tenjiku::Square::new(file, rank).unwrap();
        let piece = |id, side, base| tenjiku::Piece::new(id, side, base, false).unwrap();
        let (sente, gote) = (tenjiku::Side::Sente, tenjiku::Side::Gote);
        // A Sente Lion on rank f; rank e is the first rank of its zone.
        let position = tenjiku::Position::from_diagram(
            tenjiku::Profile::AdamsModern,
            &[
                (square(8, 6), piece(0, sente, tenjiku::Base::Ln)),
                (square(16, 16), piece(1, sente, tenjiku::Base::K)),
                (square(1, 1), piece(2, gote, tenjiku::Base::K)),
                (square(2, 1), piece(3, gote, tenjiku::Base::P)),
            ],
            sente,
            tenjiku::RootMetadata::diagram(0),
        )
        .unwrap();
        let game = tenjiku::Game::from_root(position).unwrap();
        let route = |route: &[tenjiku::Square], promote| tenjiku::Action {
            kind: tenjiku::ActionKind::Travel,
            from: square(8, 6),
            route: route.to_vec(),
            promote,
            target: None,
        };
        let text = |action| encode::<Tenjiku>(&game, &action).unwrap();
        // The direct route, and a route that stays outside the zone.
        assert_eq!(text(route(&[square(7, 6)], false)), "8f-7f");
        assert_eq!(text(route(&[square(8, 7), square(7, 6)], false)), "8f-7f");
        // Through rank e: the zone landing of lowest index (7e before 8e).
        assert_eq!(
            text(route(&[square(8, 5), square(7, 6)], false)),
            "8f-7e-7f"
        );
        assert_eq!(
            text(route(&[square(7, 5), square(7, 6)], true)),
            "8f-7e-7f+"
        );
        // A pass through the zone.
        assert_eq!(
            text(route(&[square(9, 5), square(8, 6)], false)),
            "8f-7e-8f"
        );
        assert_eq!(text(route(&[square(9, 7), square(8, 6)], false)), "8f-8f");
        round_trip::<Tenjiku>(&game);
    }

    #[test]
    fn decoding_refuses_an_unknown_effect() {
        let game = chu::Game::standard();
        let legal = Chu::legal(&game);
        let text = encode::<Chu>(&game, &legal[0]).unwrap();
        let board = signature::<Chu>(&game);
        assert!(decode::<Chu>(&game, &text, &board).is_none());
        assert!(decode::<Chu>(&game, "1a-1b", &board).is_none());
    }
}
