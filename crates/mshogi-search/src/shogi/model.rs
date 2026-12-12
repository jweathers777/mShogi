//! Standard Shogi features for the shared integer network.
use crate::learned::{Accumulator, Model};
use mshogi_core::shogi::PROFILE_ID;
use std::sync::Arc;

/// Model feature identity. Gote rotates the board by 180 degrees.
pub const MAP: &str = "mshogi.shogi.board-hand-2344.v1";
const BOARD: usize = 2 * 14 * 81;
const HAND_OFFSETS: [usize; 7] = [0, 2, 4, 8, 12, 16, 20];
const HAND: usize = 38;
/// Two board ownership planes per face, plus one positive count per hand kind.
pub const INPUTS: usize = BOARD + 2 * HAND;
/// Two kings and at most 38 other pieces on the board or in hand.
pub const MAX_ACTIVE: usize = 40;

/// A model whose shape and feature identity match the Shogi search position.
#[derive(Clone, Debug)]
pub struct ShogiModel(Arc<Model>);

impl ShogiModel {
    /// Verify the SHA-256, profile, feature identity, shape and arithmetic bounds.
    pub fn load(bytes: &[u8], expected: &str) -> Result<Self, String> {
        let model = Model::from_bytes(bytes, expected, PROFILE_ID, &[MAP])?;
        let shape = model.shape();
        if shape.inputs != INPUTS || shape.max_active != MAX_ACTIVE || shape.royal_buckets != 1 {
            return Err("Shogi model dimensions do not match its feature map".into());
        }
        Ok(Self(Arc::new(model)))
    }

    /// Verified file identity.
    pub fn identity(&self) -> &str {
        self.0.identity()
    }

    pub(super) fn accumulator(&self) -> Accumulator {
        Accumulator::new(self.0.clone())
    }
}

pub(super) fn board_change<const ADD: bool>(
    acc: &mut Accumulator,
    side: usize,
    face: usize,
    square: usize,
) {
    for perspective in 0..2 {
        let relative = if perspective == 0 {
            square
        } else {
            80 - square
        };
        let row = ((side ^ perspective) * 14 + face) * 81 + relative;
        acc.change::<ADD>(perspective, row);
    }
}

pub(super) fn hand_change<const ADD: bool>(
    acc: &mut Accumulator,
    side: usize,
    kind: usize,
    count: usize,
) {
    if count > 0 {
        for perspective in 0..2 {
            let row = BOARD + (side ^ perspective) * HAND + HAND_OFFSETS[kind] + count - 1;
            acc.change::<ADD>(perspective, row);
        }
    }
}

/// Positive hand counts and promoted board faces describe the phase of a drop
/// game even though the total material inventory stays constant.
#[derive(Clone)]
pub(super) struct Neural {
    pub acc: Accumulator,
    pub phase: u8,
}

impl Neural {
    pub fn bucket(&self) -> usize {
        usize::from(self.phase.min(7)) * self.acc.model().shape().output_buckets / 8
    }
}
