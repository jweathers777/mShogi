//! Optional controls and counters for diagnostic search builds.
use super::{SearchPosition, Searcher, Selectivity};

/// Settings for the score-dependent margins. The normal policy uses all.
#[derive(Clone, Copy, Debug)]
pub struct Settings {
    /// Positive multiplier of static evaluation only.
    pub scale: f64,
    /// Use the normal aspiration window.
    pub aspiration: bool,
    /// Allow shallow futility pruning.
    pub futility: bool,
    /// Allow razoring.
    pub razoring: bool,
    /// Allow quiescence delta pruning.
    pub delta: bool,
    /// Use the improving comparison in late-move pruning and reduction.
    pub improving: bool,
    /// Use the singular search score threshold.
    pub singular: bool,
}
impl Default for Settings {
    fn default() -> Self {
        Self {
            scale: 1.0,
            aspiration: true,
            futility: true,
            razoring: true,
            delta: true,
            improving: true,
            singular: true,
        }
    }
}
impl Settings {
    /// Keep a scaled nonterminal evaluation inside the native output bound.
    pub fn scaled(&self, score: i32) -> i32 {
        (f64::from(score) * self.scale)
            .round()
            .clamp(-20_000.0, 20_000.0) as i32
    }
}
/// Counts for a single fresh-table search.
#[derive(Clone, Copy, Debug, Default)]
pub struct Counts {
    /// Admitted quiescence nodes.
    pub qnodes: u64,
    /// Failed aspiration searches followed by a wider window.
    pub aspiration_retries: u64,
    /// Quiet moves skipped at shallow depth.
    pub futility: u64,
    /// Nodes returned after razoring.
    pub razoring: u64,
    /// Stand-pat cutoffs.
    pub stand_pat: u64,
    /// Tactical moves skipped by the delta bound.
    pub delta: u64,
}
impl<P: SearchPosition> Searcher<P> {
    /// Install diagnostic settings on a fresh game searcher.
    pub fn with_study(mut self, settings: Settings) -> Self {
        self.study = settings;
        self.with_selectivity(Selectivity {
            razoring: settings.razoring,
            improving: settings.improving,
            singular_extension: settings.singular,
            ..Selectivity::default()
        })
    }

    /// Recorded counters for this searcher.
    pub fn study_counts(&self) -> Counts {
        self.counts
    }
}
