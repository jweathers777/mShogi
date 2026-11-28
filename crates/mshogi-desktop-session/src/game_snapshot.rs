//! Read-only projection of a selected game and its engine observations.
use super::*;

impl DesktopController {
    pub(crate) fn game_snapshot<G: SessionGame>(&self) -> SharedSnapshot {
        let state = G::state(&self.session).expect("rules owner");
        let game = state.selected();
        let profile = G::game_profile(game);
        let turn = G::side_to_move(game);
        let sides: Vec<_> = G::SIDES.map(|s| side(profile, G::tagged_side(s))).into();
        let files: Vec<_> = (1..=G::BOARD_SIZE).rev().map(|n| n.to_string()).collect();
        let ranks: Vec<_> = (b'a'..b'a' + G::BOARD_SIZE)
            .map(|n| char::from(n).to_string())
            .collect();
        let historical = state.viewed.is_some();
        let ended = G::concluded(game);
        let settings = state.document.settings();
        let human = state.document.human();
        let mut snapshot = SharedSnapshot {
            moves: self.present_moves(G::events(game)),
            xiangqi: None,
            tori: None,
            chu: None,
            tenjiku: None,
            open_token: self.shared_open_token(),
            document: self.shared_document(),
            io: self.io_state.clone(),
            capacity: self.runtime.capacity.clone(),
            token: self.shared_token(),
            game: G::KIND,
            profile,
            edition: G::edition(game),
            play_mode: settings.play_mode,
            local_actor: side(
                profile,
                G::tagged_side(settings.play_mode.actor(human, turn)),
            ),
            human: side(profile, G::tagged_side(human)),
            turn: side(profile, G::tagged_side(turn)),
            sides: sides.clone(),
            board: BoardDescriptor {
                intersections: None,
                files: files.clone(),
                ranks: ranks.clone(),
                label: G::BOARD_LABEL.into(),
                initial_focus: G::INITIAL_FOCUS.into(),
            },
            orientations: vec![
                Orientation {
                    side: sides[0].clone(),
                    files: files.clone(),
                    ranks: ranks.clone(),
                },
                Orientation {
                    side: sides[1].clone(),
                    files: files.into_iter().rev().collect(),
                    ranks: ranks.into_iter().rev().collect(),
                },
            ],
            pieces: G::pieces(game),
            hands: G::hands(game),
            choices: state.choices.clone(),
            capabilities: CommandCapabilities {
                board_action: !historical
                    && (!settings.play_mode.is_two_humans() || !state.paused)
                    && !ended
                    && settings.play_mode.owns(human, turn),
                drops: G::HANDS,
                promotion: true,
                take_back: !historical && state.take_back_target().is_some(),
                undo: !historical && G::last_command_start(&state.game).is_some(),
                engine_turn: !settings.play_mode.is_two_humans(),
                move_analysis: true,
                claims: false,
                declaration: !historical
                    && !ended
                    && G::can_declare(&state.game, settings.play_mode.actor(human, turn)),
                resign: !historical && !ended,
                hands: G::HANDS,
                history: true,
                save: true,
            },
            status: state.status.clone(),
            events: G::presented_events(&state.game),
            event_index: G::events(game),
            board_ply: G::board_ply(game),
            play_limits: G::PLAY_LIMITS,
            historical,
            paused: state.paused,
            close_requires_save: self.close_requires_save(),
            phase: state.phase,
            execution_purpose: state.pending.as_ref().map(|p| match p.purpose {
                ExecutionPurpose::EngineTurn {} => "engine_turn",
                ExecutionPurpose::MoveAnalysis { .. } => "move_analysis",
            }),
            diagnostic: state.diagnostic.clone(),
            declaration_advice: G::declaration_advice(game),
            context: G::context(game).expect("admitted game record"),
            analysis: state.analysis.as_ref().map(|o| PresentedObservation {
                observation: o.clone(),
                historical: false,
                application_error: None,
            }),
            observations: state
                .observations
                .iter()
                .map(|o| PresentedObservation {
                    observation: o.clone(),
                    historical: !state.current_observations.contains(&o.context.request_id),
                    application_error: None,
                })
                .collect(),
            search_observations: state
                .observations
                .iter()
                .enumerate()
                .map(|(i, o)| display_observation(i, o, state))
                .collect(),
            score_meaning: G::SCORE_MEANING,
            chess: None,
            chess_match: None,
        };
        G::present_in(&mut snapshot, state.presentation.clone());
        G::finish_snapshot(&mut snapshot, state);
        snapshot
    }
}

/// Display label of a shared-search stop reason.
fn stop_label(status: mshogi_engine::StopReason) -> &'static str {
    match status {
        mshogi_engine::StopReason::Complete => "Complete",
        mshogi_engine::StopReason::NodeLimit => "Node limit reached",
        mshogi_engine::StopReason::Stopped => "Search stopped",
        mshogi_engine::StopReason::Unresolved => "Unresolved, unscored",
    }
}

/// Telemetry of a result of a game on the shared search core; `label` names
/// each choice of the reported line.
pub(in crate::shared) fn engine_telemetry<E: EngineGame>(
    result: &EngineResult<E>,
    label: impl Fn(&E::Choice) -> String,
) -> TelemetryView {
    let t = result.telemetry();
    TelemetryView {
        score: t.score_label(),
        completed_depth: t.completed_depth,
        nodes: t.nodes,
        variation: t.principal_variation.iter().map(label).collect(),
        status: stop_label(t.status),
    }
}
pub(in crate::shared) fn display_observation<G: SessionGame>(
    index: usize,
    o: &ExecutionObservation,
    state: &GameSession<G>,
) -> PresentedSearchObservation {
    let record = &o.context.game;
    let telemetry = G::engine_result(&o.result).map(G::telemetry);
    PresentedSearchObservation {
        selective_depth: None,
        observation_index: index,
        purpose: if matches!(o.context.purpose, ExecutionPurpose::EngineTurn {}) {
            "engine_turn"
        } else {
            "move_analysis"
        },
        event_index: record.event_count(),
        board_ply: o.context.game.known_board_actions(),
        perspective: side(record.profile(), G::tagged_side(G::context_side(record))).label,
        engine: "mShogi",
        score: telemetry.as_ref().and_then(|t| t.score.clone()),
        completed_depth: telemetry.as_ref().map(|t| t.completed_depth),
        nodes: telemetry.as_ref().map(|t| t.nodes),
        // Complete route strings retain every landing and promotion; exact typed PV remains in Technical Details.
        variation: telemetry
            .as_ref()
            .map_or_else(Vec::new, |t| t.variation.clone()),
        status: match telemetry.as_ref().map(|t| t.status) {
            Some(status) => status,
            None => match &o.result {
                ExecutionResult::Failure { failure }
                    if failure.kind == mshogi_engine::FailureKind::Search =>
                {
                    "Search could not complete · unscored"
                }
                _ => "Engine failure · unscored",
            },
        },
        historical: !state.current_observations.contains(&o.context.request_id),
        selected: state.analysis.as_ref() == Some(o),
    }
}
