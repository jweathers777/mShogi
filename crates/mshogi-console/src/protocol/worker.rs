//! Owns the search thread, current request and history-bound timed table.
use super::{Controls, Dialect, History, Position};
use mshogi_engine::EngineResult;
use mshogi_search::alphabeta::{Searcher, timing::RequestTime};
use std::{
    io,
    sync::{
        Arc, Condvar, Mutex,
        atomic::{AtomicBool, Ordering},
    },
    thread::{self, JoinHandle},
    time::{Duration, Instant},
};

// An Arc identifies the exact request, including its immutable game, timing,
// hash size and generation. Retiring it makes every late completion stale.
struct Request<D: Dialect> {
    position: Arc<Position<D>>,
    controls: Controls,
    generation: u64,
    hash: usize,
    model: D::Model,
    stop: AtomicBool,
    started: Instant,
}
// Keep only the history needed to check the next timed search. The worker
// can release the old game as soon as it finishes the request.
struct TimedTable<D: Dialect> {
    engine: Searcher<D::Position>,
    hash: usize,
    generation: u64,
    history: Arc<History<D>>,
}

fn search<D: Dialect>(
    request: &Request<D>,
    retained: &mut Option<TimedTable<D>>,
) -> Result<EngineResult<D>, String> {
    let timing = RequestTime::new(request.controls.time);
    // Every request observes a resize or new game, including fixed work.
    if retained
        .as_ref()
        .is_some_and(|t| t.hash != request.hash || t.generation != request.generation)
    {
        *retained = None;
    }
    let position = &request.position;
    let mut fresh;
    let engine = if request.controls.time.is_some() {
        let table = retained.get_or_insert_with(|| TimedTable {
            engine: Searcher::new(request.hash),
            hash: request.hash,
            generation: request.generation,
            history: Arc::clone(&position.history),
        });
        if !position.history.extends(&table.history) {
            table.engine.clear();
        }
        table.history = Arc::clone(&position.history);
        &mut table.engine
    } else {
        fresh = Searcher::new(request.hash);
        &mut fresh
    };
    D::search_with_evaluator(
        &position.game,
        request.controls.limits,
        timing.remaining(),
        engine,
        (D::evaluator(&request.model), |p| {
            D::configure(&request.model, p)
        }),
        || request.stop.load(Ordering::Acquire),
    )
}
struct Completion<D: Dialect> {
    request: Arc<Request<D>>,
    result: Result<EngineResult<D>, String>,
}
struct Mailbox<D: Dialect> {
    pending: Option<Arc<Request<D>>>,
    completed: Option<Completion<D>>,
    shutdown: bool,
}
pub(super) struct Worker<D: Dialect> {
    current: Option<Arc<Request<D>>>,
    shared: Arc<(Mutex<Mailbox<D>>, Condvar)>,
    handle: JoinHandle<()>,
}
impl<D: Dialect> Worker<D> {
    pub(super) fn new() -> io::Result<Self> {
        let state: Mailbox<D> = Mailbox {
            pending: None,
            completed: None,
            shutdown: false,
        };
        let shared = Arc::new((Mutex::new(state), Condvar::new()));
        let work = Arc::clone(&shared);
        let handle = thread::Builder::new()
            .name(format!("mshogi-{}-search", D::GAME))
            .spawn(move || {
                let (lock, wake) = &*work;
                let mut retained = None;
                loop {
                    let request = {
                        let mut mailbox = wake
                            .wait_while(lock.lock().unwrap(), |m| {
                                m.pending.is_none() && !m.shutdown
                            })
                            .unwrap();
                        if mailbox.shutdown {
                            return;
                        }
                        mailbox.pending.take().unwrap()
                    };
                    let result = search(&request, &mut retained);
                    lock.lock().unwrap().completed = Some(Completion { request, result });
                }
            })?;
        Ok(Self {
            current: None,
            shared,
            handle,
        })
    }

    pub(super) fn submit(
        &mut self,
        position: Arc<Position<D>>,
        controls: Controls,
        generation: u64,
        hash: usize,
        model: D::Model,
    ) {
        let request = Arc::new(Request {
            position,
            controls,
            generation,
            hash,
            model,
            stop: AtomicBool::new(false),
            started: Instant::now(),
        });
        self.current = Some(Arc::clone(&request));
        let mut mailbox = self.shared.0.lock().unwrap();
        mailbox.pending = Some(request);
        mailbox.completed = None;
        self.shared.1.notify_one();
    }

    pub(super) fn stop(&self) {
        if let Some(request) = &self.current {
            request.stop.store(true, Ordering::Release);
        }
    }

    pub(super) fn take_result(&mut self) -> Option<(Duration, Result<EngineResult<D>, String>)> {
        let done = self.shared.0.lock().unwrap().completed.take()?;
        if !self
            .current
            .as_ref()
            .is_some_and(|request| Arc::ptr_eq(request, &done.request))
        {
            return None;
        }
        self.current = None;
        Some((done.request.started.elapsed(), done.result))
    }

    pub(super) fn retire(&mut self) {
        self.stop();
        self.current = None;
        let mut mailbox = self.shared.0.lock().unwrap();
        mailbox.pending = None;
        mailbox.completed = None;
    }

    pub(super) fn shutdown(self) {
        self.shared.0.lock().unwrap().shutdown = true;
        self.shared.1.notify_one();
        let _ = self.handle.join();
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::protocol::{default_limits, parse_go};
    use mshogi_core::shogi::Side;
    use mshogi_engine::game::Shogi;
    #[test]
    fn fixed_work_releases_an_incompatible_timed_table() {
        let mut request = Request::<Shogi> {
            position: Arc::new(Position::start()),
            controls: parse_go::<Shogi>(
                &["movetime", "1"],
                default_limits::<Shogi>(),
                false,
                Side::Sente,
            )
            .unwrap(),
            generation: 0,
            hash: 1,
            model: None,
            stop: AtomicBool::new(true),
            started: Instant::now(),
        };
        let timed = request.controls;
        let fixed = parse_go::<Shogi>(
            &["nodes", "0"],
            default_limits::<Shogi>(),
            false,
            Side::Sente,
        )
        .unwrap();
        let mut retained = None;
        super::search(&request, &mut retained).unwrap();
        request.controls = fixed;
        super::search(&request, &mut retained).unwrap();
        assert!(retained.is_some());
        request.hash = 2;
        super::search(&request, &mut retained).unwrap();
        assert!(retained.is_none());
        request.controls = timed;
        super::search(&request, &mut retained).unwrap();
        request.controls = fixed;
        request.generation += 1;
        super::search(&request, &mut retained).unwrap();
        assert!(retained.is_none());
    }
}
