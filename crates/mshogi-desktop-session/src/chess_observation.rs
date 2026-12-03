//! Validate Chess search evidence.
use super::*;
use crate::persistence::check;

pub(crate) fn validate_result(
    result: &ChessResult,
    context: &ExecutionContext,
    game: &AdjudicatedGame,
    stopped: &mut impl FnMut() -> bool,
) -> Result<(), String> {
    use mshogi_engine::EngineChoice;
    check(stopped)?;
    if !result.matches_limits(context.limits) {
        return Err("Chess decision or search observations disagree with the request.".into());
    }
    if let ChessResult::Finished { outcome, .. } = result
        && game.outcome() != Some(*outcome)
    {
        return Err("Finished observation disagrees with game root outcome.".into());
    }
    let Some(telemetry) = result.telemetry() else {
        return Ok(());
    };
    if telemetry.principal_variation.is_empty() {
        return Ok(());
    }
    let mut continuation = game.clone();
    for choice in &telemetry.principal_variation {
        check(stopped)?;
        match choice {
            EngineChoice::Move { action } => {
                continuation.apply(*action).map_err(|e| e.to_string())?
            }
            EngineChoice::Claim { claim } => {
                continuation
                    .claim((*claim).into())
                    .map_err(|e| e.to_string())?;
            }
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn accepts_the_matching_legal_continuation() {
        let game =
            AdjudicatedGame::from_fen("7k/8/5KQ1/8/8/8/8/8 w - - 0 1", ClaimPolicy::ExplicitOnly)
                .unwrap();
        let context = ExecutionContext {
            chess_model: None,
            request_id: 1,
            session_version: 1,
            game: CanonicalRecord::chess(game.record()),
            limits: WorkLimits {
                depth: 1,
                nodes: 1,
                time_ms: None,
            },
            purpose: mshogi_engine::ExecutionPurpose::EngineTurn {},
        };
        let result = ChessResult::Move {
            action: "g6g7".parse().unwrap(),
            telemetry: mshogi_engine::Telemetry {
                chess_model: None,
                score: Some(999_999),
                completed_depth: 1,
                selective_depth: 1,
                nodes: 1,
                principal_variation: vec![mshogi_engine::EngineChoice::Move {
                    action: "g6g7".parse().unwrap(),
                }],
                status: mshogi_engine::StopReason::Complete,
            },
        };
        assert!(validate_result(&result, &context, &game, &mut || false).is_ok());
        let mut invalid = result;
        let ChessResult::Move { action, .. } = &mut invalid else {
            unreachable!()
        };
        *action = "g6g5".parse().unwrap();
        assert!(validate_result(&invalid, &context, &game, &mut || false).is_err());
    }
}
