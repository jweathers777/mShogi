//! Chu model identity and mover-relative board features.
use crate::learned::{Accumulator, Model};
use mshogi_core::chu::{Base, LocalPosition, PROFILE_ID, Piece};
use std::sync::Arc;

/// Original identities, promoted origins, and both protected Lion identities.
pub const MAP: &str = "mshogi.chu.origin-protection-11808.v1";
/// Relative owner × 41 board identities × 144 squares.
pub const INPUTS: usize = 2 * 41 * 144;
/// Each player starts with 46 pieces and captures remove material.
pub const MAX_ACTIVE: usize = 92;

/// Content-verified Chu network.
#[derive(Clone, Debug)]
pub struct ChuModel(Arc<Model>);

impl ChuModel {
    /// Verify the export identity, rules profile, dimensions and arithmetic bounds.
    pub fn load(bytes: &[u8], expected: &str) -> Result<Self, String> {
        let model = Model::from_bytes(bytes, expected, PROFILE_ID, &[MAP])?;
        let shape = model.shape();
        if shape.inputs != INPUTS || shape.max_active != MAX_ACTIVE || shape.royal_buckets != 1 {
            return Err("Chu model dimensions do not match its feature map".into());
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

/// Packed board cell. Zero is empty. Codes 1..=41 belong to Sente, 42..=82 to Gote.
pub fn cell(piece: Piece, protected: bool) -> u8 {
    let base = piece.base as u8;
    let identity = if protected {
        debug_assert!(piece.is_lion());
        if piece.base == Base::Lion { 39 } else { 40 }
    } else if piece.promoted {
        // King is the only nonpromoting base before Dragon King. Lion and Free King follow.
        21 + base - u8::from(base > Base::King as u8)
    } else {
        base
    };
    1 + 41 * piece.side.index() as u8 + identity
}

pub(super) fn change<const ADD: bool>(acc: &mut Accumulator, cell: u8, at: usize) {
    let id = usize::from(cell - 1);
    acc.change::<ADD>(0, id * 144 + at);
    acc.change::<ADD>(1, ((1 - id / 41) * 41 + id % 41) * 144 + (143 - at));
}

/// Packed training input in native square order, with the current Lion rights.
pub fn packed_board(local: &LocalPosition) -> [u8; 144] {
    let mut board = [0; 144];
    for (at, piece) in local.position().pieces() {
        board[at.index()] = cell(piece, local.protection().protected_squares().contains(&at));
    }
    board
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::learned::{
        Activation, Shape,
        tests::{digest, encode},
    };

    #[test]
    fn loader_rejects_wrong_game_map_shape_and_overflow() {
        let shape = Shape {
            inputs: INPUTS,
            width: 1,
            activation: Activation::Clipped,
            royal_buckets: 1,
            output_buckets: 1,
            bypass: false,
            max_active: MAX_ACTIVE,
        };
        for (profile, map, active, weight, reason) in [
            ("another-game", MAP, MAX_ACTIVE, 0, "profile"),
            (PROFILE_ID, "another-map", MAX_ACTIVE, 0, "map"),
            (PROFILE_ID, MAP, 91, 0, "dimensions"),
            (PROFILE_ID, MAP, MAX_ACTIVE, 1000, "overflow"),
        ] {
            let bytes = encode(
                Shape {
                    max_active: active,
                    ..shape
                },
                profile,
                map,
                &vec![weight; INPUTS],
                &[0],
                &[],
                &[1, 1],
                &[0],
            );
            assert!(
                ChuModel::load(&bytes, &digest(&bytes))
                    .unwrap_err()
                    .contains(reason)
            );
        }
    }
}
