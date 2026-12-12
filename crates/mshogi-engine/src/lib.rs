//! Lossless internal engine protocol and bounded off-path process supervision.
//!
//! This is distinct from UCI: claims and incomplete searches are not board moves.
//! The authoritative host must check the entire echoed context immediately before
//! accepting a choice. Cancellation invalidates publication, even after completion.

mod adapter;
mod analysis;
pub use adapter::{
    CLASSIC_EVALUATOR_ID, CLASSIC_SEARCH_ID, EngineGame, EngineResult, EngineTelemetry, NoPending,
    Pending,
};
pub use analysis::*;
mod bridge;
mod chess_model;
pub mod game;
pub mod incremental;
mod server;
pub use chess_model::{ChessModelId, model_resource};
mod shared;
pub use bridge::{BridgeOptions, EngineBridge, SubmitError};
pub use game::{
    ChuResult, ChuTelemetry, ShogiChoice, ShogiResult, ShogiTelemetry, TenjikuResult,
    TenjikuTelemetry, ToriResult, ToriTelemetry, XiangqiChoice, XiangqiResult, XiangqiTelemetry,
};
use mshogi_core::chess::{Action, ChessOutcome, ClaimRequest, Color, DrawClaim};
use mshogi_search::search::{SearchChoice, SearchDecision, SearchResult, SearchStatus};
use serde::{Deserialize, Serialize};
pub use server::{serve, serve_once};
pub use shared::*;

/// Current internal protocol version.
pub const PROTOCOL_VERSION: u32 = 7;
/// Maximum retained stderr bytes per child.
pub const MAX_STDERR_BYTES: usize = 4096;

/// Explicit finite work limits; an optional time budget is nondeterministic.
#[derive(Clone, Copy, Debug, Eq, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct WorkLimits {
    /// Maximum nominal completed depth; selective continuations have their own
    /// recorded path bound.
    pub depth: u16,
    /// Maximum attempted node visits, including discarded iterations.
    pub nodes: u64,
    /// Optional per-request hard thinking budget, in milliseconds.
    /// Omitted for deterministic fixed work.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub time_ms: Option<u64>,
}
/// Serializable draw claim, including an optional unplayed intended move.
#[derive(Clone, Copy, Debug, Eq, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct EngineClaim {
    /// Player making the claim.
    pub actor: Color,
    /// Claimable draw rule.
    pub reason: DrawClaim,
    /// Complete intended action; claiming does not play it.
    pub intended: Option<Action>,
}
impl From<ClaimRequest> for EngineClaim {
    fn from(value: ClaimRequest) -> Self {
        Self {
            actor: value.actor,
            reason: value.reason,
            intended: value.intended,
        }
    }
}
impl From<EngineClaim> for ClaimRequest {
    fn from(value: EngineClaim) -> Self {
        Self {
            actor: value.actor,
            reason: value.reason,
            intended: value.intended,
        }
    }
}
/// One complete continuation choice.
#[derive(Clone, Copy, Debug, Eq, PartialEq, Serialize, Deserialize)]
#[serde(tag = "kind", rename_all = "snake_case", deny_unknown_fields)]
pub enum EngineChoice {
    /// Complete legal board action.
    Move {
        /// Complete action.
        action: Action,
    },
    /// Claim remains separate from moving its intended action.
    Claim {
        /// Exact claim request.
        claim: EngineClaim,
    },
}
impl From<SearchChoice> for EngineChoice {
    fn from(value: SearchChoice) -> Self {
        match value {
            SearchChoice::Move(action) => Self::Move { action },
            SearchChoice::Claim(claim) => Self::Claim {
                claim: claim.into(),
            },
        }
    }
}
/// Actual execution stop reason, not a chess outcome.
#[derive(Clone, Copy, Debug, Eq, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum StopReason {
    /// Requested depth completed or the root was concluded.
    Complete,
    /// Node budget exhausted.
    NodeLimit,
    /// External stop observed.
    Stopped,
    /// A required adjudication paused the search without a score (Xiangqi).
    Unresolved,
}
impl From<SearchStatus> for StopReason {
    fn from(status: SearchStatus) -> Self {
        match status {
            SearchStatus::Complete => Self::Complete,
            SearchStatus::NodeLimit => Self::NodeLimit,
            SearchStatus::Stopped => Self::Stopped,
            SearchStatus::Unresolved => Self::Unresolved,
        }
    }
}
/// Observations from the last fully completed iteration.
#[derive(Clone, Debug, Eq, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Telemetry {
    /// Verified model used by the search. Absent for the classical evaluator.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub chess_model: Option<ChessModelId>,
    /// Root side-to-move heuristic perspective in centipawn units (pawn=100).
    /// Mate scores use the MATE_SCORE distance convention.
    pub score: Option<i32>,
    /// Last completed depth; zero means no completed iteration.
    pub completed_depth: u16,
    /// Deepest actually visited board ply, including extensions/quiescence.
    pub selective_depth: u16,
    /// All attempted node visits, including discarded iterations.
    pub nodes: u64,
    /// Continuation from the completed iteration, potentially ending in a claim.
    pub principal_variation: Vec<EngineChoice>,
    /// Observed completion/limit/stop reason.
    pub status: StopReason,
}
impl Telemetry {
    /// Admitted board-ply bound for a continuation, absent beyond the
    /// path limit. A terminal claim may add one command without playing its
    /// intended move.
    pub fn variation_depth_bound(&self) -> Option<u16> {
        (self.selective_depth <= mshogi_search::search::MAX_DEPTH).then_some(self.selective_depth)
    }

    fn valid_selective_shape(&self) -> bool {
        let Some(bound) = self.variation_depth_bound() else {
            return false;
        };
        let board_plies = self
            .principal_variation
            .iter()
            .filter(|choice| matches!(choice, EngineChoice::Move { .. }))
            .count();
        self.status != StopReason::Unresolved
            && self.score.is_some() == (self.completed_depth > 0)
            && self.score.is_none_or(|score| {
                score.unsigned_abs() <= mshogi_search::search::MATE_SCORE.unsigned_abs()
            })
            && board_plies <= usize::from(bound)
            && self.principal_variation.len() <= usize::from(bound) + 1
            && self
                .principal_variation
                .iter()
                .enumerate()
                .all(|(i, choice)| {
                    !matches!(choice, EngineChoice::Claim { .. })
                        || i + 1 == self.principal_variation.len()
                })
            && (self.completed_depth == 0 || self.nodes > 0)
            && (self.completed_depth > 0 || self.principal_variation.is_empty())
    }
}
/// Explicit process, transport, context or search failure.
#[derive(Clone, Copy, Debug, Eq, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum FailureKind {
    /// Invalid version, identity, limits or game history.
    InvalidRequest,
    /// Search failed without publishing a partial score.
    Search,
    /// Child executable could not be launched.
    Start,
    /// A pipe or transport operation failed.
    Io,
    /// Child exited unsuccessfully.
    UnexpectedExit,
    /// Output was malformed, incomplete JSON, or contained extra data.
    MalformedResponse,
    /// Child exited successfully without a response.
    MissingResponse,
    /// Child failed to respond/exit within its watchdog.
    Timeout,
    /// Echoed complete context differed from the submitted request.
    ContextMismatch,
    /// Child could not be observed reaped within the cleanup watchdog.
    Cleanup,
}
/// No score or chess conclusion is attached to a failure.
#[derive(Clone, Debug, Eq, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct EngineFailure {
    /// Machine-readable failure category.
    pub kind: FailureKind,
    /// Bounded diagnostic message.
    pub message: String,
}
/// Lossless decision or explicit lack of a usable decision.
#[derive(Clone, Debug, Eq, PartialEq, Serialize, Deserialize)]
#[serde(tag = "kind", rename_all = "snake_case", deny_unknown_fields)]
pub enum ChessResult {
    /// Apply this complete board action through the authoritative host.
    Move {
        /// Action.
        action: Action,
        /// Real search observations.
        telemetry: Telemetry,
    },
    /// Apply this claim through the authoritative host, not its intended move.
    Claim {
        /// Claim.
        claim: EngineClaim,
        /// Real search observations.
        telemetry: Telemetry,
    },
    /// Rules-owned root was already concluded.
    Finished {
        /// Established rules outcome.
        outcome: ChessOutcome,
        /// Real search observations.
        telemetry: Telemetry,
    },
    /// No full iteration completed; no fallback action or score is invented.
    Incomplete {
        /// Actual incomplete work observations.
        telemetry: Telemetry,
    },
    /// Process/search failure, never a chess win or draw.
    Failure {
        /// Categorized diagnostic.
        failure: EngineFailure,
    },
}
impl EngineFailure {
    /// Failure with a message truncated to the retained bound.
    pub fn new(kind: FailureKind, message: impl ToString) -> Self {
        let mut message = message.to_string();
        if message.len() > MAX_STDERR_BYTES {
            let mut end = MAX_STDERR_BYTES;
            while !message.is_char_boundary(end) {
                end -= 1;
            }
            message.truncate(end);
        }
        Self { kind, message }
    }
}
impl ChessResult {
    /// Search observations, when the engine ran successfully.
    pub fn telemetry(&self) -> Option<&Telemetry> {
        match self {
            Self::Move { telemetry, .. }
            | Self::Claim { telemetry, .. }
            | Self::Finished { telemetry, .. }
            | Self::Incomplete { telemetry } => Some(telemetry),
            Self::Failure { .. } => None,
        }
    }

    /// Check the decision, continuation shape and work against the submitted budget.
    /// The caller checks the game identity and admits the line through the rules.
    pub fn matches_limits(&self, limits: WorkLimits) -> bool {
        self.telemetry()
            .is_none_or(|t| t.completed_depth <= limits.depth && t.nodes <= limits.nodes)
            && self.valid_shape()
    }

    /// Check the reported decision and search observations before admitting a match command.
    pub fn valid_shape(&self) -> bool {
        let (telemetry, decision_matches) = match self {
            Self::Move { action, telemetry } => (
                telemetry,
                telemetry.principal_variation.first()
                    == Some(&EngineChoice::Move { action: *action }),
            ),
            Self::Claim { claim, telemetry } => (
                telemetry,
                telemetry.principal_variation.first()
                    == Some(&EngineChoice::Claim { claim: *claim }),
            ),
            Self::Finished { telemetry, .. } => {
                (telemetry, telemetry.principal_variation.is_empty())
            }
            Self::Incomplete { telemetry } => (
                telemetry,
                telemetry.completed_depth == 0 && telemetry.status != StopReason::Complete,
            ),
            Self::Failure { failure } => return failure.message.len() <= MAX_STDERR_BYTES,
        };
        decision_matches && telemetry.valid_selective_shape()
    }

    pub(crate) fn failure(kind: FailureKind, message: impl ToString) -> Self {
        Self::Failure {
            failure: EngineFailure::new(kind, message),
        }
    }
    pub(crate) fn searched(
        result: SearchResult,
        selective_depth: u16,
        chess_model: Option<ChessModelId>,
    ) -> Self {
        let telemetry = Telemetry {
            chess_model,
            score: result.score,
            completed_depth: result.completed_depth,
            selective_depth,
            nodes: result.nodes,
            principal_variation: result
                .principal_variation
                .into_iter()
                .map(Into::into)
                .collect(),
            status: result.status.into(),
        };
        match result.decision {
            Some(SearchDecision::Choose(SearchChoice::Move(action))) => {
                Self::Move { action, telemetry }
            }
            Some(SearchDecision::Choose(SearchChoice::Claim(claim))) => Self::Claim {
                claim: claim.into(),
                telemetry,
            },
            Some(SearchDecision::Finished(outcome)) => Self::Finished { outcome, telemetry },
            None => Self::Incomplete { telemetry },
        }
    }
}
