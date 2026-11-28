//! The game-tagged state used for both private admission and the installed game.
use super::*;

pub(crate) enum ActiveGame {
    Chess(Box<shared::chess::ChessSession>),
    Tenjiku(Box<shared::tenjiku::TenjikuSession>),
    Chu(Box<shared::chu::ChuSession>),
    Tori(Box<shared::tori::ToriSession>),
    Xiangqi(Box<shared::xiangqi::XiangqiSession>),
    Shogi(Box<shared::shogi::ShogiSession>),
}

// The game tag selects the concrete GameSession<G> once per operation.
macro_rules! with_state {
    ($game:expr, $state:ident => $body:expr) => {
        match $game {
            ActiveGame::Chess($state) => $body,
            ActiveGame::Shogi($state) => $body,
            ActiveGame::Xiangqi($state) => $body,
            ActiveGame::Tori($state) => $body,
            ActiveGame::Chu($state) => $body,
            ActiveGame::Tenjiku($state) => $body,
        }
    };
}

impl ActiveGame {
    pub(super) fn kind(&self) -> GameKind {
        self.profile().game()
    }
    pub(super) fn profile(&self) -> RulesProfile {
        with_state!(self, state => state.document.profile())
    }
    pub(super) fn has_pending_work(&self) -> bool {
        with_state!(self, state => state.pending.is_some())
    }
    pub(super) fn prepare_install(&mut self) {
        with_state!(self, state => state.prepare_install())
    }
    pub(super) fn clear_browse_intent(&mut self) {
        with_state!(self, state => state.browse_stop = None)
    }
    pub(super) fn pause(&mut self, diagnostic: Option<String>) {
        with_state!(self, state => {
            state.retire();
            state.paused = true;
            if let Some(message) = diagnostic {
                state.diagnostic = Some(message);
            }
        });
    }
    pub(super) fn refuse_completed_work(&mut self, resource: bool) {
        with_state!(self, state => state.refuse_completed_work(resource))
    }

    pub(super) fn chess(&self) -> Option<&shared::chess::ChessSession> {
        match self {
            Self::Chess(state) => Some(state),
            _ => None,
        }
    }
    pub(super) fn chess_mut(&mut self) -> Option<&mut shared::chess::ChessSession> {
        match self {
            Self::Chess(state) => Some(state),
            _ => None,
        }
    }

    pub(super) fn shogi(&self) -> Option<&shared::shogi::ShogiSession> {
        match self {
            Self::Shogi(state) => Some(state),
            _ => None,
        }
    }
    pub(super) fn shogi_mut(&mut self) -> Option<&mut shared::shogi::ShogiSession> {
        match self {
            Self::Shogi(state) => Some(state),
            _ => None,
        }
    }
    pub(super) fn xiangqi(&self) -> Option<&shared::xiangqi::XiangqiSession> {
        match self {
            Self::Xiangqi(state) => Some(state),
            _ => None,
        }
    }
    pub(super) fn xiangqi_mut(&mut self) -> Option<&mut shared::xiangqi::XiangqiSession> {
        match self {
            Self::Xiangqi(state) => Some(state),
            _ => None,
        }
    }
    pub(super) fn chu(&self) -> Option<&shared::chu::ChuSession> {
        match self {
            Self::Chu(state) => Some(state),
            _ => None,
        }
    }
    pub(super) fn chu_mut(&mut self) -> Option<&mut shared::chu::ChuSession> {
        match self {
            Self::Chu(state) => Some(state),
            _ => None,
        }
    }
    pub(super) fn tenjiku(&self) -> Option<&shared::tenjiku::TenjikuSession> {
        match self {
            Self::Tenjiku(state) => Some(state),
            _ => None,
        }
    }
    pub(super) fn tenjiku_mut(&mut self) -> Option<&mut shared::tenjiku::TenjikuSession> {
        match self {
            Self::Tenjiku(state) => Some(state),
            _ => None,
        }
    }
    pub(super) fn tori(&self) -> Option<&shared::tori::ToriSession> {
        match self {
            Self::Tori(state) => Some(state),
            _ => None,
        }
    }
    pub(super) fn tori_mut(&mut self) -> Option<&mut shared::tori::ToriSession> {
        match self {
            Self::Tori(state) => Some(state),
            _ => None,
        }
    }
    pub(super) fn selected_game(&self) -> &AdjudicatedGame {
        self.chess().expect("Chess document").selected().game()
    }
}
