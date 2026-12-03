//! Independently constructed terminal tactics and forged real-result admission.
mod support;
use mshogi_core::{game::*, tenjiku as t};
use mshogi_engine::*;
use std::io::Cursor;
fn game(profile: t::Profile) -> t::Game {
    let pieces = [
        (16, 16, t::Side::Sente, t::Base::K),
        (8, 8, t::Side::Sente, t::Base::R),
        (8, 3, t::Side::Gote, t::Base::K),
        (2, 2, t::Side::Gote, t::Base::P),
    ]
    .into_iter()
    .enumerate()
    .map(|(id, (f, r, s, b))| {
        (
            t::Square::new(f, r).unwrap(),
            t::Piece::new(id as u16, s, b, false).unwrap(),
        )
    })
    .collect::<Vec<_>>();
    t::Game::from_root(
        t::Position::from_diagram(
            profile,
            &pieces,
            t::Side::Sente,
            t::RootMetadata::diagram(0),
        )
        .unwrap(),
    )
    .unwrap()
}
fn context(g: &t::Game) -> ExecutionContext {
    ExecutionContext {
        chess_model: None,
        purpose: ExecutionPurpose::EngineTurn {},
        request_id: 1,
        session_version: 1,
        game: CanonicalRecord::tenjiku(t::GameRecord::from_game(g).unwrap()),
        limits: game::Tenjiku::PLAY_LIMITS,
    }
}
fn run(ctx: ExecutionContext) -> ExecutionObservation {
    let request = ExecutionRequest {
        protocol: PROTOCOL_VERSION,
        context: ctx,
    };
    let mut bytes = vec![];
    serve_once(
        Cursor::new(format!("{}\n", serde_json::to_string(&request).unwrap())),
        &mut bytes,
    )
    .unwrap();
    let response: ExecutionResponse = support::decode_response(&bytes, &request).unwrap();
    assert_eq!(response.matches(&request), request.context.valid_limits());
    response.observation
}
#[test]
fn actual_royal_capture_score_and_pv_validation_for_both_profiles() {
    for profile in t::Profile::ALL {
        let g = game(profile);
        let before = t::GameRecord::from_game(&g).unwrap();
        let ctx = context(&g);
        let observation = run(ctx.clone());
        let ExecutionResult::Tenjiku { result } = observation.result else {
            panic!("real result required")
        };
        let TenjikuResult::Choice {
            choice: action,
            telemetry,
        } = &result
        else {
            panic!("completed choice required")
        };
        assert_eq!(action.from, t::Square::new(8, 8).unwrap());
        assert_eq!(action.route.last(), Some(&t::Square::new(8, 3).unwrap()));
        assert_eq!(telemetry.score, Some(mshogi_search::tenjiku::WIN_SCORE - 1));
        assert_eq!(telemetry.perspective, t::Side::Sente);
        assert_eq!(telemetry.principal_variation, vec![action.clone()]);
        let mut branch = before.to_game().unwrap();
        for a in &telemetry.principal_variation {
            branch
                .submit(t::GameRequest {
                    expected: branch.context(),
                    actor: branch.position().side_to_move(),
                    command: t::GameCommand::Play { action: a.clone() },
                })
                .unwrap();
        }
        let mut polls = 0;
        result
            .validate_with_stop(&g, &mut || {
                polls += 1;
                false
            })
            .unwrap();
        for at in [1, polls / 2, polls - 1] {
            let mut n = 0;
            assert!(
                result
                    .validate_with_stop(&g, &mut || {
                        n += 1;
                        n >= at
                    })
                    .is_err()
            );
            assert_eq!(t::GameRecord::from_game(&g).unwrap(), before);
        }
        assert_eq!(t::GameRecord::from_game(&g).unwrap(), before);
        for field in 0..6 {
            let mut forged = result.clone();
            let TenjikuResult::Choice {
                choice: action,
                telemetry,
            } = &mut forged
            else {
                unreachable!()
            };
            match field {
                0 => telemetry.score = Some(mshogi_search::tenjiku::WIN_SCORE),
                1 => telemetry.perspective = t::Side::Gote,
                2 => telemetry.evaluator_id.push_str("forged"),
                3 => telemetry.principal_variation[0].route.clear(),
                4 => telemetry.completed_depth = 0,
                _ => action.route.clear(),
            }
            // Each forgery changes the identity, score, side, work or the
            // first choice of the line: the observation check refuses it.
            let observation =
                ExecutionObservation::new(ctx.clone(), ExecutionResult::Tenjiku { result: forged });
            assert!(!observation.matches(&ctx), "forgery {field}");
        }
        let mut terminal = before.to_game().unwrap();
        terminal
            .submit(t::GameRequest {
                expected: terminal.context(),
                actor: t::Side::Sente,
                command: t::GameCommand::Play {
                    action: action.clone(),
                },
            })
            .unwrap();
        assert_eq!(
            terminal.conclusion(),
            Some(t::Conclusion::RoyalCapture {
                winner: t::Side::Sente
            })
        );
        let ExecutionResult::Tenjiku { result: finished } = run(context(&terminal)).result else {
            panic!()
        };
        assert!(
            matches!(&finished,TenjikuResult::Finished{telemetry,..} if telemetry.score==Some(-mshogi_search::tenjiku::WIN_SCORE))
        );
        finished.validate(&terminal).unwrap();
    }
}
#[test]
fn zero_budget_publishes_a_legal_choice_and_limits_are_enforced() {
    for profile in t::Profile::ALL {
        let g = game(profile);
        let mut ctx = context(&g);
        let first = &g.legal_actions_with_stop(&mut || false).unwrap()[0];
        for (nodes, time_ms, status) in [
            (0, None, StopReason::NodeLimit),
            (512, Some(0), StopReason::Stopped),
        ] {
            ctx.limits.nodes = nodes;
            ctx.limits.time_ms = time_ms;
            let ExecutionResult::Tenjiku { result } = run(ctx.clone()).result else {
                panic!()
            };
            let TenjikuResult::Choice { choice, telemetry } = &result else {
                panic!("{result:?}")
            };
            assert_eq!(choice, first);
            assert_eq!(telemetry.principal_variation, std::slice::from_ref(first));
            assert_eq!(telemetry.score, None);
            assert_eq!(telemetry.completed_depth, 0);
            assert_eq!(telemetry.nodes, 0);
            assert_eq!(telemetry.status, status);
            result.validate(&g).unwrap();
        }
        ctx.limits.depth = game::Tenjiku::MAX_DEPTH + 1;
        assert!(!ctx.valid_limits());
        let refused = run(ctx.clone());
        assert!(!refused.matches(&ctx));
        assert!(
            matches!(refused.result,ExecutionResult::Failure{failure} if failure.kind==FailureKind::InvalidRequest)
        );
    }
}

#[test]
fn sourced_no_board_actions_is_an_unscored_search_failure_not_a_draw() {
    for profile in t::Profile::ALL {
        let entries = [
            (1, 1, t::Side::Sente, t::Base::K),
            (2, 1, t::Side::Sente, t::Base::P),
            (1, 2, t::Side::Sente, t::Base::L),
            (2, 2, t::Side::Sente, t::Base::N),
            (16, 16, t::Side::Gote, t::Base::K),
            (15, 14, t::Side::Gote, t::Base::P),
        ]
        .into_iter()
        .enumerate()
        .map(|(id, (f, r, s, b))| {
            (
                t::Square::new(f, r).unwrap(),
                t::Piece::new(id as u16, s, b, false).unwrap(),
            )
        })
        .collect::<Vec<_>>();
        let g = t::Game::from_root(
            t::Position::from_diagram(
                profile,
                &entries,
                t::Side::Sente,
                t::RootMetadata::diagram(0),
            )
            .unwrap(),
        )
        .unwrap();
        assert_eq!(g.status(), t::GameStatus::NoBoardActions);
        let before = t::GameRecord::from_game(&g).unwrap();
        let observation = run(context(&g));
        assert!(
            matches!(observation.result,ExecutionResult::Failure{failure} if failure.kind==FailureKind::Search)
        );
        assert_eq!(g.conclusion(), None);
        assert_eq!(t::GameRecord::from_game(&g).unwrap(), before);
    }
}
