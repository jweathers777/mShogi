//! Training-only fixed-node self-play generator. It writes one packed binary
//! shard of labelled positions for a contiguous range of games.
//!
//! `selfplay OPENINGS.jsonl OUT.shard --games FIRST..END --nodes N
//! [--random-plies R] [--seed S] [--max-plies P] [--threads T] [--model FILE.nnue] [--histories FILE.jsonl]`
//!
//! Game `g` starts from opening line `g % lines`, then plays between 0 and R
//! uniformly random legal moves from a generator seeded by `S` and `g`. The
//! output depends only on the arguments, not on the thread count, so that
//! nested datasets are prefixes of one fixed game order.
mod chess;
mod chu;
mod shogi;

use serde_json::{Value, json};
use std::{
    collections::BTreeMap,
    io::{BufRead, Write},
    sync::{Mutex, atomic::AtomicUsize, atomic::Ordering},
    time::Instant,
};

type Error = Box<dyn std::error::Error + Send + Sync>;
type Result<T> = std::result::Result<T, Error>;

/// Shard file identity; the header JSON names the game's record layout.
const MAGIC: &[u8; 8] = b"MSHSHRD\0";
const VERSION: u32 = 1;

struct Settings {
    nodes: u64,
    random_plies: u32,
    max_plies: usize,
    seed: u64,
    keep_histories: bool,
}

/// One finished game: packed position records and named counts.
#[derive(Default)]
struct GameOut {
    records: Vec<u8>,
    counts: BTreeMap<&'static str, u64>,
    moves: Option<Vec<String>>,
    history: Option<Value>,
}

impl GameOut {
    fn count(&mut self, name: &'static str, n: u64) {
        *self.counts.entry(name).or_default() += n;
    }
}

/// SplitMix64: a small fixed generator, independent of any crate version.
struct Rng(u64);
impl Rng {
    fn new(seed: u64, game: u64) -> Self {
        Self(seed ^ game.wrapping_mul(0x9E37_79B9_7F4A_7C15))
    }
    fn next(&mut self) -> u64 {
        self.0 = self.0.wrapping_add(0x9E37_79B9_7F4A_7C15);
        let mut z = self.0;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        z ^ (z >> 31)
    }
    fn below(&mut self, n: u64) -> u64 {
        self.next() % n
    }
}

fn flag<'a>(args: &'a [String], name: &str) -> Option<&'a str> {
    args.iter()
        .position(|a| a == name)
        .and_then(|i| args.get(i + 1))
        .map(String::as_str)
}

fn main() -> Result<()> {
    let args: Vec<String> = std::env::args().skip(1).collect();
    if let [op, count, seed] = args.as_slice()
        && op == "--shogi-openings"
    {
        return shogi::openings(count.parse()?, seed.parse()?);
    }
    if let [op, count, seed] = args.as_slice()
        && op == "--chu-openings"
    {
        return chu::openings(count.parse()?, seed.parse()?);
    }
    if args.as_slice() == ["--chu-replay"] {
        return chu::replay();
    }
    let usage = "expected OPENINGS OUT --games FIRST..END --nodes N";
    let openings = args.first().ok_or(usage)?;
    args.get(1).ok_or(usage)?;
    let (first, end) = flag(&args, "--games")
        .and_then(|r| r.split_once(".."))
        .ok_or(usage)?;
    let (first, end): (usize, usize) = (first.parse()?, end.parse()?);
    let parse = |name, default: u64| -> Result<u64> {
        Ok(flag(&args, name)
            .map(str::parse)
            .transpose()?
            .unwrap_or(default))
    };
    let settings = Settings {
        nodes: flag(&args, "--nodes").ok_or(usage)?.parse()?,
        random_plies: parse("--random-plies", 0)? as u32,
        max_plies: parse("--max-plies", 512)? as usize,
        seed: parse("--seed", 0)?,
        keep_histories: flag(&args, "--histories").is_some(),
    };
    let threads = parse(
        "--threads",
        std::thread::available_parallelism().map_or(1, |n| n.get() as u64),
    )? as usize;
    if end <= first || settings.nodes == 0 || threads == 0 || end > u32::MAX as usize {
        return Err(usage.into());
    }
    let model = flag(&args, "--model")
        .map(|path| -> Result<_> {
            let id = std::path::Path::new(path)
                .file_stem()
                .ok_or("model file name")?
                .to_string_lossy()
                .into_owned();
            Ok((std::fs::read(path)?, id))
        })
        .transpose()?;
    let lines: Vec<Value> = std::io::BufReader::new(std::fs::File::open(openings)?)
        .lines()
        .map(|l| Ok(serde_json::from_str(&l?)?))
        .collect::<Result<_>>()?;
    if lines.is_empty() {
        return Err("empty opening catalog".into());
    }
    match flag(&args, "--game").unwrap_or("chess") {
        "chess" => {
            run::<chess::Player>(&args, lines, model.as_ref(), first..end, threads, &settings)
        }
        "chu" => run::<chu::Player>(&args, lines, model.as_ref(), first..end, threads, &settings),
        "shogi" => {
            run::<shogi::Player>(&args, lines, model.as_ref(), first..end, threads, &settings)
        }
        _ => Err("unsupported self-play game".into()),
    }
}

trait GamePlayer: Sized {
    type Opening: Sync;
    type Evaluator: Sync;
    const PROFILE: &'static str;
    const PACKING: &'static str;
    const RECORD: usize;
    fn parse(line: &Value) -> Result<Self::Opening>;
    fn evaluator(model: Option<&(Vec<u8>, String)>) -> Result<Self::Evaluator>;
    fn identity(evaluator: &Self::Evaluator) -> &str;
    fn new(evaluator: &Self::Evaluator) -> Self;
    fn play(
        &mut self,
        opening: &Self::Opening,
        line: u32,
        game: u32,
        rng: &mut Rng,
        settings: &Settings,
    ) -> Result<GameOut>;
}

fn run<P: GamePlayer>(
    args: &[String],
    lines: Vec<Value>,
    model: Option<&(Vec<u8>, String)>,
    games: std::ops::Range<usize>,
    threads: usize,
    settings: &Settings,
) -> Result<()> {
    let (first, end) = (games.start, games.end);
    let out = &args[1];
    let openings = lines.iter().map(P::parse).collect::<Result<Vec<_>>>()?;
    let evaluator = P::evaluator(model)?;
    let start = Instant::now();
    let next = AtomicUsize::new(first);
    let results = Mutex::new(BTreeMap::new());
    std::thread::scope(|scope| -> Result<()> {
        let workers: Vec<_> = (0..threads)
            .map(|_| {
                scope.spawn(|| -> Result<()> {
                    let mut player = P::new(&evaluator);
                    loop {
                        let game = next.fetch_add(1, Ordering::Relaxed);
                        if game >= end {
                            return Ok(());
                        }
                        let opening = &openings[game % openings.len()];
                        let mut rng = Rng::new(settings.seed, game as u64);
                        let played = player
                            .play(
                                opening,
                                (game % openings.len()) as u32,
                                game as u32,
                                &mut rng,
                                settings,
                            )
                            .map_err(|e| format!("game {game}: {e}"))?;
                        results.lock().unwrap().insert(game, played);
                    }
                })
            })
            .collect();
        for worker in workers {
            worker.join().map_err(|_| "worker panicked")??;
        }
        Ok(())
    })?;
    let seconds = start.elapsed().as_secs_f64();

    let results = results.into_inner().unwrap();
    let mut counts = BTreeMap::<&str, u64>::new();
    let mut body = Vec::new();
    let mut histories = flag(args, "--histories")
        .map(std::fs::File::create)
        .transpose()?
        .map(std::io::BufWriter::new);
    // Per-game work lets a training prefix stop at a common node budget.
    let mut game_work = Vec::with_capacity(end - first);
    for (number, game) in results {
        game_work.push([
            game.counts.get("nodes").copied().unwrap_or_default(),
            game.counts.get("searches").copied().unwrap_or_default(),
        ]);
        if let (Some(writer), Some(moves)) = (&mut histories, game.moves) {
            writeln!(writer, "{}", json!({"game": number, "moves": moves}))?;
        }
        if let (Some(writer), Some(history)) = (&mut histories, game.history) {
            writeln!(writer, "{history}")?;
        }
        body.extend_from_slice(&game.records);
        for (k, v) in game.counts {
            *counts.entry(k).or_default() += v;
        }
    }
    if let Some(writer) = &mut histories {
        writer.flush()?;
    }
    let header = json!({
        "profile": P::PROFILE, "packing": P::PACKING, "record_bytes": P::RECORD,
        "positions": body.len() / P::RECORD, "games": [first, end], "openings": lines.len(),
        "evaluator": P::identity(&evaluator), "nodes": settings.nodes,
        "random_plies": settings.random_plies, "max_plies": settings.max_plies,
        "seed": settings.seed, "counts": counts, "game_work": game_work,
    });
    let text = serde_json::to_vec(&header)?;
    let mut file = std::io::BufWriter::new(std::fs::File::create(out)?);
    file.write_all(MAGIC)?;
    file.write_all(&VERSION.to_le_bytes())?;
    file.write_all(&(text.len() as u32).to_le_bytes())?;
    file.write_all(&text)?;
    file.write_all(&body)?;
    file.flush()?;
    let mut summary = header;
    summary["seconds"] = json!(seconds);
    summary["threads"] = json!(threads);
    println!("{summary}");
    Ok(())
}
