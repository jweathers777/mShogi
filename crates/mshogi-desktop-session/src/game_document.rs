//! The saved game document of every game on the generic session (MSH-217,
//! reduced in MSH-228). It holds the game, not an audit trail: the current
//! game record (start position and every command), the human's side and
//! the settings. Opening a document parses the record, which replays and
//! checks every command in the rules core.
use crate::game_adapter::{GameAdapter, GameFailure, GameResource, RecordFailure};
use crate::{document, *};
use mshogi_core::game::RulesProfile;
use serde::{Deserialize, Serialize};
use std::fmt;
use std::marker::PhantomData;

/// Saved settings of a document, in the same shape for every game.
#[derive(Clone, Copy, Debug, Eq, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct GameSettings<S> {
    /// Selected Chess model. An absent value selects the classical evaluator.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub chess_model: Option<mshogi_engine::ChessModelId>,
    /// Persisted ownership of the two participants.
    pub play_mode: crate::PlayMode,
    /// Game side displayed at the bottom.
    pub orientation: S,
    /// Limits that the analysis form starts with; Analyze remembers the last ones.
    pub analysis_defaults: crate::AnalysisOperation,
}
/// The settings of game `G`.
pub type SettingsOf<G> = GameSettings<<G as GameAdapter>::Side>;
impl<S> GameSettings<S> {
    /// The same settings with another orientation type.
    pub fn map<T>(self, f: impl FnOnce(S) -> T) -> GameSettings<T> {
        GameSettings {
            chess_model: self.chess_model,
            play_mode: self.play_mode,
            orientation: f(self.orientation),
            analysis_defaults: self.analysis_defaults,
        }
    }
}

#[derive(Serialize)]
#[serde(bound(serialize = ""))]
struct Payload<G: GameAdapter> {
    record: G::Record,
    human: G::Side,
    settings: SettingsOf<G>,
}
impl<G: GameAdapter> Clone for Payload<G> {
    fn clone(&self) -> Self {
        Self {
            record: self.record.clone(),
            human: self.human,
            settings: self.settings,
        }
    }
}

#[derive(Clone, Debug)]
/// A refused document operation, separate from a game outcome.
pub struct GameDocumentError {
    /// Bounded technical diagnostic.
    pub diagnostic: String,
    /// Capacity facts when a limit refused the operation.
    pub resource: Option<ResourceFailure>,
    /// The caller stopped the operation.
    pub stopped: bool,
}
impl fmt::Display for GameDocumentError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.diagnostic)
    }
}
impl std::error::Error for GameDocumentError {}
impl From<OperationFailure> for GameDocumentError {
    fn from(e: OperationFailure) -> Self {
        Self {
            diagnostic: e.diagnostic,
            resource: e.resource,
            stopped: false,
        }
    }
}
impl From<GameDocumentError> for OperationFailure {
    fn from(e: GameDocumentError) -> Self {
        Self {
            diagnostic: e.diagnostic,
            resource: e.resource,
        }
    }
}

/// Error helpers of game `G`: diagnostics name the game and resources its scope.
pub(crate) struct Errors<G>(PhantomData<G>);
impl<G: GameAdapter> Errors<G> {
    pub(crate) fn invalid(e: impl fmt::Display) -> GameDocumentError {
        GameDocumentError {
            diagnostic: document::diagnostic(format!("Invalid {} document: {e}", G::NAME)),
            resource: None,
            stopped: false,
        }
    }
    fn stopped() -> GameDocumentError {
        GameDocumentError {
            diagnostic: format!("{} document operation stopped before acceptance.", G::NAME),
            resource: None,
            stopped: true,
        }
    }
    fn check(stopped: &mut impl FnMut() -> bool) -> Result<(), GameDocumentError> {
        if stopped() {
            Err(Self::stopped())
        } else {
            Ok(())
        }
    }
    fn capacity(category: ResourceCategory, diagnostic: String) -> GameDocumentError {
        let mut fact = ResourceFact::unknown().with_scope(G::SCOPE);
        fact.category = category;
        OperationFailure::resource(ResourceFailure::new(fact, diagnostic)).into()
    }
    fn record(error: RecordFailure) -> GameDocumentError {
        match error {
            RecordFailure::Stopped => Self::stopped(),
            RecordFailure::Capacity(diagnostic) => {
                Self::capacity(ResourceCategory::Unknown, diagnostic)
            }
            RecordFailure::Invalid(diagnostic) => Self::invalid(diagnostic),
        }
    }
    pub(crate) fn from_game_failure(error: GameFailure) -> GameDocumentError {
        let (resource, diagnostic) = match error {
            GameFailure::Stopped => return Self::stopped(),
            GameFailure::Invalid(diagnostic) => return Self::invalid(diagnostic),
            GameFailure::Capacity(resource, diagnostic) => (resource, diagnostic),
        };
        let category = match resource {
            GameResource::EncodedBytes => ResourceCategory::GameRootBytes,
            GameResource::Counter => ResourceCategory::Unknown,
        };
        Self::capacity(category, diagnostic)
    }
}

/// An accepted, validated game document.
pub struct ValidatedGameDocument<G: GameAdapter> {
    payload: Payload<G>,
    bytes: Vec<u8>,
}
impl<G: GameAdapter> Clone for ValidatedGameDocument<G> {
    fn clone(&self) -> Self {
        Self {
            payload: self.payload.clone(),
            bytes: self.bytes.clone(),
        }
    }
}
impl<G: GameAdapter> fmt::Debug for ValidatedGameDocument<G> {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("ValidatedGameDocument")
            .field("game", &G::NAME)
            .field("bytes", &self.bytes.len())
            .finish_non_exhaustive()
    }
}
impl<G: GameAdapter> ValidatedGameDocument<G> {
    /// A document for a game record; the human plays `human`.
    pub fn new(record: G::Record, human: G::Side) -> Result<Self, GameDocumentError> {
        Self::new_with_mode(record, human, crate::PlayMode::default(), &mut || false)
    }
    pub(crate) fn new_with_mode(
        record: G::Record,
        human: G::Side,
        play_mode: crate::PlayMode,
        stopped: &mut impl FnMut() -> bool,
    ) -> Result<Self, GameDocumentError> {
        Errors::<G>::check(stopped)?;
        Self::accept(Payload {
            record,
            human,
            settings: GameSettings {
                chess_model: (G::KIND == mshogi_core::game::GameKind::Chess)
                    .then(mshogi_engine::ChessModelId::promoted),
                play_mode,
                orientation: human,
                analysis_defaults: G::ANALYSIS_DEFAULTS,
            },
        })
    }
    /// Read a saved document: strict fields, then the game record parse,
    /// which replays and checks every command.
    pub fn decode(
        bytes: &[u8],
        stopped: &mut impl FnMut() -> bool,
    ) -> Result<Self, GameDocumentError> {
        Self::decode_with_game(bytes, stopped).map(|(document, _)| document)
    }
    /// Keep the game already reconstructed while checking the file.
    pub(crate) fn decode_with_game(
        bytes: &[u8],
        stopped: &mut impl FnMut() -> bool,
    ) -> Result<(Self, G::Game), GameDocumentError> {
        type E<G> = Errors<G>;
        E::<G>::check(stopped)?;
        document::reject_duplicates(bytes).map_err(E::<G>::invalid)?;
        let e = document::DocumentEnvelope::parse(bytes).map_err(E::<G>::invalid)?;
        if e.game_kind != G::KIND {
            return Err(E::<G>::invalid("wrong desktop game"));
        }
        #[derive(Deserialize)]
        #[serde(deny_unknown_fields, bound(deserialize = ""))]
        struct Wire<G: GameAdapter> {
            record: Box<serde_json::value::RawValue>,
            human: G::Side,
            settings: SettingsOf<G>,
        }
        let w: Wire<G> = serde_json::from_str(e.payload.get()).map_err(E::<G>::invalid)?;
        let result = G::parse_record(w.record.get(), stopped);
        E::<G>::check(stopped)?;
        let (record, game) = result.map_err(E::<G>::record)?;
        let document = Self::accept(Payload {
            record,
            human: w.human,
            settings: w.settings,
        })?;
        Ok((document, game))
    }
    fn accept(payload: Payload<G>) -> Result<Self, GameDocumentError> {
        type E<G> = Errors<G>;
        if payload.settings.chess_model.is_some() && G::KIND != mshogi_core::game::GameKind::Chess {
            return Err(E::<G>::invalid("Chess models apply only to Chess"));
        }
        crate::game_adapter::analysis_limits::<G>(payload.settings.analysis_defaults)
            .map_err(E::<G>::invalid)?;
        let bytes = document::encode(G::KIND, &payload).map_err(E::<G>::invalid)?;
        Ok(Self { payload, bytes })
    }
    /// The saved bytes.
    pub fn bytes(&self) -> &[u8] {
        &self.bytes
    }
    /// The game record: start position and every command.
    pub fn record(&self) -> &G::Record {
        &self.payload.record
    }
    /// The immutable rules profile.
    pub fn profile(&self) -> RulesProfile {
        G::profile(self.record())
    }
    /// The side the local human plays.
    pub fn human(&self) -> G::Side {
        self.payload.human
    }
    /// The saved settings.
    pub fn settings(&self) -> &SettingsOf<G> {
        &self.payload.settings
    }
    /// This document with one more command, admitted by the rules core.
    pub fn with_command(
        &self,
        actor: G::Side,
        command: G::Command,
        stopped: &mut impl FnMut() -> bool,
    ) -> Result<Self, GameDocumentError> {
        type E<G> = Errors<G>;
        let mut game = G::to_game(self.record(), stopped).map_err(E::<G>::record)?;
        G::submit(&mut game, actor, command, stopped).map_err(E::<G>::from_game_failure)?;
        self.with_game(&game)
    }
    /// This document cut back to the first `event_index` events (Undo, Take back).
    pub fn with_rewind(
        &self,
        event_index: usize,
        stopped: &mut impl FnMut() -> bool,
    ) -> Result<Self, GameDocumentError> {
        type E<G> = Errors<G>;
        let game = G::to_game(self.record(), stopped).map_err(E::<G>::record)?;
        if event_index >= G::events(&game) {
            return Err(E::<G>::invalid("rewind must remove an event"));
        }
        let prefix = G::record_prefix(&game, event_index, stopped).map_err(E::<G>::record)?;
        let mut p = self.payload.clone();
        p.record = prefix;
        Self::accept(p)
    }
    /// This document with new settings; the play mode stays the document's.
    pub fn with_settings(&self, settings: SettingsOf<G>) -> Result<Self, GameDocumentError> {
        if settings.play_mode != self.payload.settings.play_mode {
            return Err(Errors::<G>::invalid(
                "participant mode can only be selected for a new game",
            ));
        }
        let mut p = self.payload.clone();
        p.settings = settings;
        Self::accept(p)
    }
    /// This document holding the record of `game`.
    pub(crate) fn with_game(&self, game: &G::Game) -> Result<Self, GameDocumentError> {
        let mut p = self.payload.clone();
        p.record = G::from_game(game).map_err(Errors::<G>::record)?;
        Self::accept(p)
    }
}

#[cfg(test)]
#[path = "game_document_tests.rs"]
mod tests;
