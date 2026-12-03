//! Classic adapter (MSH-295) against a scripted classic-protocol child that
//! uses the current rules. Normal play and every fault reach the host as an
//! exact result or a typed failure, never as a substitute move.
use mshogi_core::{
    chu,
    game::{CanonicalRecord, RulesProfile},
    tenjiku,
};
use mshogi_engine::{
    BridgeOptions, ChuResult, EngineBridge, ExecutionContext, ExecutionPurpose, ExecutionRequest,
    ExecutionResponse, ExecutionResult, FailureKind, PROTOCOL_VERSION, StopReason, TenjikuResult,
    WorkLimits, incremental::Client,
};
use mshogi_runner::classic::Server;
use mshogi_runner::experiments::{
    Config, Opening, Player, ProfileLimits, Split, ValidatedReport, run, standard_root,
};
use std::{
    path::PathBuf,
    sync::Arc,
    sync::atomic::{AtomicU32, Ordering},
    time::{Duration, Instant},
};

const FIXTURE: &str = env!("CARGO_BIN_EXE_mshogi-classic-fixture");
const ADAPTER: &str = env!("CARGO_BIN_EXE_mshogi-classic");

fn limits(time_ms: Option<u64>) -> WorkLimits {
    WorkLimits {
        depth: 64,
        nodes: 5_000_000,
        time_ms,
    }
}
fn request(game: CanonicalRecord, id: u64, limits: WorkLimits) -> Arc<ExecutionRequest> {
    Arc::new(ExecutionRequest {
        protocol: PROTOCOL_VERSION,
        context: ExecutionContext {
            chess_model: None,
            purpose: ExecutionPurpose::EngineTurn {},
            request_id: id,
            session_version: id,
            game,
            limits,
        },
    })
}
fn chu_record(game: &chu::Game) -> CanonicalRecord {
    CanonicalRecord::chu(chu::GameRecord::from_game(game).unwrap())
}
fn server(mode: &str) -> Server {
    Server::new(PathBuf::from(FIXTURE), vec![mode.into()])
}
/// One exchange through the transport client that the bridge uses.
fn exchange(
    server: &mut Server,
    client: &mut Client,
    request: &Arc<ExecutionRequest>,
) -> Result<ExecutionResponse, (FailureKind, String)> {
    let bytes = client.encode(request).unwrap();
    let response = server.respond(&bytes).unwrap();
    client.decode(&serde_json::to_vec(&response).unwrap())
}
fn chu_choice(response: &ExecutionResponse) -> (chu::Action, StopReason, Option<i32>) {
    match &response.observation.result {
        ExecutionResult::Chu {
            result: ChuResult::Choice { choice, telemetry },
        } => (choice.clone(), telemetry.status, telemetry.score),
        other => panic!("not a Chu choice: {other:?}"),
    }
}
fn failure(response: &ExecutionResponse) -> (FailureKind, String) {
    match &response.observation.result {
        ExecutionResult::Failure { failure } => (failure.kind, failure.message.clone()),
        other => panic!("not a failure: {other:?}"),
    }
}
fn submit(game: &mut chu::Game, action: chu::Action) {
    game.submit(chu::GameRequest {
        expected: game.context(),
        actor: game.position().side_to_move(),
        command: chu::GameCommand::Play { action },
    })
    .unwrap();
}

#[test]
fn timed_play_sends_each_action_once_and_admits_the_classic_choice() {
    let mut server = server("good");
    let mut client = Client::default();
    let mut game = chu::Game::standard();
    for id in 1..=6 {
        let request = request(chu_record(&game), id, limits(Some(500)));
        let response = exchange(&mut server, &mut client, &request).unwrap();
        assert!(response.matches(&request));
        let (action, status, score) = chu_choice(&response);
        // The classic win score is outside the heuristic range.
        assert_eq!((status, score), (StopReason::Stopped, Some(999_743)));
        submit(&mut game, action);
    }
    assert_eq!(game.events().len(), 6);
}

#[test]
fn fixed_work_starts_fresh_and_reports_a_complete_search() {
    let mut server = server("good");
    let mut client = Client::default();
    let mut game = chu::Game::standard();
    for id in 1..=3 {
        let request = request(chu_record(&game), id, limits(None));
        let response = exchange(&mut server, &mut client, &request).unwrap();
        let (action, status, _) = chu_choice(&response);
        assert_eq!(status, StopReason::Complete);
        submit(&mut game, action);
    }
}

#[test]
fn tenjiku_profiles_play_through_the_adapter() {
    for profile in tenjiku::Profile::ALL {
        let mut server = server("good");
        let mut client = Client::default();
        let game = tenjiku::Game::standard(profile);
        let record = CanonicalRecord::tenjiku(tenjiku::GameRecord::from_game(&game).unwrap());
        let response = exchange(
            &mut server,
            &mut client,
            &request(record, 1, limits(Some(500))),
        )
        .unwrap();
        assert!(matches!(
            response.observation.result,
            ExecutionResult::Tenjiku {
                result: TenjikuResult::Choice { .. }
            }
        ));
    }
}

#[test]
fn faults_are_typed_failures() {
    let mut game = chu::Game::standard();
    let first = game.legal_actions()[0].clone();
    submit(&mut game, first);
    for (mode, kind, text) in [
        (
            "wrong-start",
            FailureKind::Search,
            "classic divergence: start position differs at 1a",
        ),
        (
            "refuse-play",
            FailureKind::Search,
            "refused history action 1",
        ),
        (
            "wrong-board",
            FailureKind::Search,
            "board after history action 1",
        ),
        (
            "wrong-state",
            FailureKind::Search,
            "classic divergence: state after the start differs",
        ),
        (
            "eof-on-play",
            FailureKind::UnexpectedExit,
            "without a reply to \"play",
        ),
        (
            "eof-on-go",
            FailureKind::UnexpectedExit,
            "without a reply to \"go",
        ),
        (
            "die-on-go",
            FailureKind::UnexpectedExit,
            "fixture died during a search",
        ),
        (
            "malformed-go",
            FailureKind::MalformedResponse,
            "classic reply to \"go",
        ),
        (
            "divergent-move",
            FailureKind::Search,
            "no current action has the effect",
        ),
        (
            "overcap",
            FailureKind::Search,
            "classic work outside the request",
        ),
        (
            "other-rules",
            FailureKind::MalformedResponse,
            "classic reply to \"new",
        ),
    ] {
        let mut server = server(mode);
        let mut client = Client::default();
        let request = request(chu_record(&game), 1, limits(Some(500)));
        let response = exchange(&mut server, &mut client, &request).unwrap();
        let (found, message) = failure(&response);
        assert_eq!(found, kind, "{mode}: {message}");
        assert!(message.contains(text), "{mode}: {message}");
        // A failure retires the child; the next request starts a new one.
        let again = exchange(&mut server, &mut client, &request);
        assert!(again.is_ok(), "{mode}: {again:?}");
    }
}

#[test]
fn no_completed_iteration_is_incomplete_and_unscored() {
    let mut server = server("nomove");
    let mut client = Client::default();
    let request = request(chu_record(&chu::Game::standard()), 1, limits(Some(500)));
    let response = exchange(&mut server, &mut client, &request).unwrap();
    assert!(matches!(
        &response.observation.result,
        ExecutionResult::Chu {
            result: ChuResult::Incomplete { telemetry }
        } if telemetry.score.is_none() && telemetry.completed_depth == 0
    ));
}

#[test]
fn a_zero_node_budget_is_incomplete_without_a_search() {
    let mut server = server("die-on-go");
    let mut client = Client::default();
    let mut zero = limits(None);
    zero.nodes = 0;
    let request = request(chu_record(&chu::Game::standard()), 1, zero);
    let response = exchange(&mut server, &mut client, &request).unwrap();
    assert!(matches!(
        &response.observation.result,
        ExecutionResult::Chu {
            result: ChuResult::Incomplete { telemetry }
        } if telemetry.status == StopReason::NodeLimit && telemetry.nodes == 0
    ));
}

#[test]
fn invalid_requests_are_refused() {
    let mut server = Server::new(PathBuf::from("/definitely/missing/classic"), vec![]);
    let mut client = Client::default();
    let chu = request(chu_record(&chu::Game::standard()), 1, limits(Some(500)));
    let response = exchange(&mut server, &mut client, &chu).unwrap();
    assert_eq!(failure(&response).0, FailureKind::Start);
    let tori = standard_root(RulesProfile::ToriModernV1).unwrap().record;
    let response = exchange(
        &mut server,
        &mut client,
        &request(tori, 2, limits(Some(500))),
    )
    .unwrap();
    assert_eq!(failure(&response).0, FailureKind::InvalidRequest);
    assert!(server.respond(b"{not json").is_err());
}

static DIRECTORY: AtomicU32 = AtomicU32::new(0);
/// A temporary directory with the adapter and, beside it under the classic
/// engine name, the fixture. Dropping it removes the directory.
struct Installed(PathBuf);
impl Installed {
    fn adapter(&self) -> PathBuf {
        self.0
            .join(format!("mshogi-classic{}", std::env::consts::EXE_SUFFIX))
    }
}
impl Drop for Installed {
    fn drop(&mut self) {
        // A hung fixture can still hold its file on Windows.
        let _ = std::fs::remove_dir_all(&self.0);
    }
}
fn installed(mode: &str) -> Installed {
    let dir = std::env::temp_dir().join(format!(
        "mshogi-classic-test-{}-{}",
        std::process::id(),
        DIRECTORY.fetch_add(1, Ordering::Relaxed)
    ));
    std::fs::create_dir_all(&dir).unwrap();
    let suffix = std::env::consts::EXE_SUFFIX;
    let adapter = dir.join(format!("mshogi-classic{suffix}"));
    std::fs::copy(ADAPTER, &adapter).unwrap();
    std::fs::copy(FIXTURE, dir.join(format!("mshogi-classic-engine{suffix}"))).unwrap();
    std::fs::write(dir.join("fixture-mode"), mode).unwrap();
    Installed(dir)
}
fn bridge_result(mode: &str, watchdog: Duration) -> ExecutionResult {
    let installed = installed(mode);
    let bridge = EngineBridge::with_options(
        installed.adapter(),
        BridgeOptions {
            watchdog,
            cleanup: Duration::from_millis(500),
        },
    )
    .unwrap();
    let request = request(chu_record(&chu::Game::standard()), 1, limits(Some(200)));
    bridge.submit((*request).clone()).unwrap();
    let deadline = Instant::now() + Duration::from_secs(30);
    loop {
        if let Some(response) = bridge.poll() {
            assert!(response.matches(&request));
            return response.observation.result;
        }
        assert!(Instant::now() < deadline, "no bridge result");
        std::thread::sleep(Duration::from_millis(5));
    }
}

#[test]
fn bridge_supervises_the_adapter_process() {
    assert!(matches!(
        bridge_result("good", Duration::from_secs(10)),
        ExecutionResult::Chu {
            result: ChuResult::Choice { .. }
        }
    ));
    let ExecutionResult::Failure { failure } = bridge_result("die-on-go", Duration::from_secs(10))
    else {
        panic!("process death must be a failure")
    };
    assert_eq!(failure.kind, FailureKind::UnexpectedExit);
    let ExecutionResult::Failure { failure } =
        bridge_result("hang-on-go", Duration::from_millis(1500))
    else {
        panic!("a hung search must be a failure")
    };
    // On Windows the hung fixture outlives the killed adapter and holds the
    // inherited pipes, so the bridge reports the cleanup instead. Either way
    // the request is an unscored failure.
    assert!(
        matches!(failure.kind, FailureKind::Timeout | FailureKind::Cleanup),
        "{failure:?}"
    );
}

fn classic_game(mode: &str) -> mshogi_runner::experiments::ValidatedReport {
    let installed = installed(mode);
    let adapter = installed.adapter().to_str().unwrap().to_owned();
    let profile = RulesProfile::ChuJcsa2019V1;
    let player = |id: &str| Player {
        chess_model: None,
        id: id.into(),
        executable: adapter.clone(),
        build_provenance: "classic adapter test with the scripted fixture".into(),
        limits: vec![ProfileLimits {
            profile,
            work: WorkLimits {
                depth: 64,
                nodes: 5_000_000,
                time_ms: None,
            },
        }],
        clock: None,
    };
    let config = Config {
        schema: 1,
        id: "classic-adapter".into(),
        protocol: "MSH-295 adapter test".into(),
        seed: 1,
        rounds: 1,
        swapped: Some(false),
        max_steps: 6,
        wall_budget_ms: 60_000,
        watchdog_ms: 10_000,
        cleanup_ms: 250,
        clock: Some(mshogi_runner::FischerClock {
            base_ms: 10_000,
            increment_ms: 100,
        }),
        players: vec![player("classic-a"), player("classic-b")],
        openings: vec![Opening {
            id: "chu-standard".into(),
            group: "chu-standard".into(),
            root: standard_root(profile).unwrap(),
            split: Split::Test,
            provenance: "standard root".into(),
        }],
    };
    let report = run(&config).unwrap();
    ValidatedReport::from_json(&report.to_json().unwrap()).unwrap()
}

#[test]
fn runner_plays_and_replays_a_clocked_classic_game() {
    let report = classic_game("good");
    let game = &report.games[0];
    assert_eq!(game.stop, "step_limit");
    assert_eq!(game.steps.len(), 6);
    assert!(
        game.steps
            .iter()
            .all(|step| step.applied && step.clock.is_some())
    );
}

#[test]
fn runner_records_a_divergence_as_an_unscored_failure() {
    let report = classic_game("divergent-move");
    let game = &report.games[0];
    assert_eq!(game.steps.len(), 1);
    assert!(!game.steps[0].applied);
    assert_eq!(game.score_first_twice, None);
    assert_ne!(game.stop, "step_limit");
    let Some(observation) = &game.steps[0].observation else {
        panic!("the failure is evidence")
    };
    assert!(matches!(
        &observation.result,
        ExecutionResult::Failure { failure } if failure.message.contains("classic divergence")
    ));
}
