//! Chess use of the generic learned evaluator: model loading, the selected
//! evaluator and the two perspective accumulators of the search board.
use crate::chess_bitboard::KING;
use crate::chess_eval;
use crate::chess_features::{self, Layout};
use crate::learned::{self, Accumulator};
use mshogi_core::CHESS_MATCH_PROFILE_ID;
use std::sync::{Arc, LazyLock};

pub use crate::learned::Model;

/// Maximum complete size of an export.
pub const MAX_BYTES: usize = learned::MAX_BYTES;
/// Largest number of pieces, and so of active inputs per perspective.
const MAX_PIECES: usize = 32;

/// Verify a Chess export against its expected SHA-256.
pub fn load(bytes: &[u8], expected: &str) -> Result<Model, String> {
    let model = Model::from_bytes(
        bytes,
        expected,
        CHESS_MATCH_PROFILE_ID,
        &chess_features::FEATURE_MAPS,
    )?;
    let shape = model.shape();
    let layout = Layout::from_map(model.feature_map()).expect("an accepted feature map");
    if shape.inputs != chess_features::INPUTS
        || shape.royal_buckets != layout.royal_buckets()
        || shape.max_active != MAX_PIECES
    {
        return Err("Chess model dimensions do not match its feature map".into());
    }
    Ok(model)
}

/// SHA-256 of the qualified 64M export used by new Chess engines.
pub const DEFAULT_MODEL_SHA256: &str =
    "0b519af78e92491197dca8bbbafe3564620a4de2604e5421f25c9d2114cf2b49";
static DEFAULT_MODEL: LazyLock<Arc<Model>> = LazyLock::new(|| {
    let bytes = include_bytes!(
        "../../../desktop/src-tauri/models/0b519af78e92491197dca8bbbafe3564620a4de2604e5421f25c9d2114cf2b49.nnue"
    );
    Arc::new(load(bytes, DEFAULT_MODEL_SHA256).expect("verified built-in Chess model"))
});

/// Selected classical or verified learned evaluator.
#[derive(Clone, Debug)]
pub enum Evaluator {
    /// Classical Texel evaluator, including the specialized endgames.
    Classical,
    /// Use the model above the five-piece classical endgame boundary.
    Learned(Arc<Model>),
}
impl Evaluator {
    /// Evaluator for a new product Chess game or search session.
    pub fn promoted() -> Self {
        Self::Learned(Arc::clone(&DEFAULT_MODEL))
    }
    /// Effective identity in configuration and observations.
    pub fn identity(&self) -> &str {
        match self {
            Self::Classical => chess_eval::EVALUATOR_ID,
            Self::Learned(m) => m.identity(),
        }
    }
}

/// Accumulators of one search board.
///
/// With royal buckets, a King move can change its own perspective's bucket or
/// mirror. That perspective is then marked stale: later changes skip it, and
/// the board rebuilds it once the move or take-back is complete.
#[derive(Clone)]
pub(crate) struct Neural {
    acc: Accumulator,
    layout: Layout,
    key: [(usize, bool); 2],
    stale: [bool; 2],
    output_buckets: usize,
}

impl Neural {
    pub fn new(model: Arc<Model>) -> Self {
        let layout = Layout::from_map(model.feature_map()).expect("an accepted feature map");
        let output_buckets = model.shape().output_buckets;
        Self {
            acc: Accumulator::new(model),
            layout,
            key: [(0, false); 2],
            stale: [true; 2],
            output_buckets,
        }
    }

    /// Add or remove one piece for both perspectives.
    #[inline]
    pub fn change<const ADD: bool>(&mut self, color: usize, kind: usize, sq: usize) {
        for perspective in 0..2 {
            if ADD && kind == KING && color == perspective && !self.stale[perspective] {
                self.stale[perspective] = self.layout.key(perspective, sq) != self.key[perspective];
            }
            if !self.stale[perspective] {
                let (_, mirror) = self.key[perspective];
                let feature = chess_features::board_index(perspective, color, kind, sq, mirror);
                self.acc.change::<ADD>(perspective, feature);
            }
        }
    }

    pub fn is_stale(&self) -> bool {
        self.stale[0] || self.stale[1]
    }

    /// Rebuild each stale perspective from the 64 board codes (`color * 6 +
    /// kind`, or 12 for an empty square) and the two King squares.
    pub fn rebuild(&mut self, board: &[u8; 64], kings: [usize; 2]) {
        for (perspective, &king) in kings.iter().enumerate() {
            if !self.stale[perspective] {
                continue;
            }
            let key = self.layout.key(perspective, king);
            self.key[perspective] = key;
            self.acc.reset(perspective, key.0);
            for (sq, &code) in board.iter().enumerate() {
                if code < 12 {
                    let (color, kind) = (usize::from(code) / 6, usize::from(code) % 6);
                    let feature = chess_features::board_index(perspective, color, kind, sq, key.1);
                    self.acc.change::<true>(perspective, feature);
                }
            }
            self.stale[perspective] = false;
        }
    }

    /// Side-to-move score in centipawns of a position with `pieces` pieces.
    pub fn score(&self, mover: usize, pieces: usize) -> i32 {
        debug_assert!(!self.is_stale());
        let bucket = learned::count_bucket(pieces, MAX_PIECES, self.output_buckets);
        self.acc.score(mover, bucket)
    }

    #[cfg(test)]
    pub fn accumulator(&self) -> &Accumulator {
        &self.acc
    }
}

#[cfg(test)]
pub(crate) mod tests {
    use super::*;
    pub(crate) use crate::learned::tests::digest;
    pub(crate) const FILE: &[u8] = include_bytes!("../../../tools/learning/fixture/synthetic.nnue");

    pub(crate) fn fixture() -> Evaluator {
        let answers: serde_json::Value = serde_json::from_str(include_str!(
            "../../../tools/learning/fixture/synthetic-vectors.json"
        ))
        .unwrap();
        Evaluator::Learned(Arc::new(
            load(FILE, answers["model_sha256"].as_str().unwrap()).unwrap(),
        ))
    }

    #[test]
    fn bundled_qualified_model_matches_its_original_reference_scores() {
        let bytes = include_bytes!(
            "../../../desktop/src-tauri/models/b392c294f3829c2a636484d7d9526e1c3ae99e256d7a41af317ec72e4fced8dc.nnue"
        );
        let answers: serde_json::Value = serde_json::from_str(include_str!(
            "../../../tools/learning/fixture/f1-vectors.json"
        ))
        .unwrap();
        let model = Evaluator::Learned(Arc::new(
            load(bytes, answers["model_sha256"].as_str().unwrap()).unwrap(),
        ));
        for case in answers["positions"].as_array().unwrap() {
            let fen = case["fen"].as_str().unwrap();
            let position = mshogi_core::chess::Position::from_fen(fen).unwrap();
            let mut board = crate::chess_bitboard::ChessPosition::from_position(&position);
            board.set_evaluator(&model);
            assert_eq!(
                i64::from(board.learned_score()),
                case["score_cp"].as_i64().unwrap(),
                "{fen}"
            );
        }
    }

    #[test]
    fn rejects_models_for_another_game_or_shape() {
        assert!(load(FILE, &"1".repeat(64)).unwrap_err().contains("SHA-256"));
        let shape = learned::Shape {
            inputs: chess_features::INPUTS,
            width: 8,
            activation: learned::Activation::Clipped,
            royal_buckets: 1,
            output_buckets: 1,
            bypass: false,
            max_active: MAX_PIECES,
        };
        let build = |shape: learned::Shape, map: &str| {
            let rows = vec![0; shape.royal_buckets * shape.inputs * shape.width];
            let bytes = crate::learned::tests::encode(
                shape,
                CHESS_MATCH_PROFILE_ID,
                map,
                &rows,
                &[0; 8],
                &[],
                &[0; 16],
                &[0],
            );
            load(&bytes, &digest(&bytes))
        };
        assert!(build(shape, chess_features::ENCODING).is_ok());
        assert!(
            build(shape, "mshogi.shogi.example.v1")
                .unwrap_err()
                .contains("feature map")
        );
        // The King-bucket map needs four weight sets, and Chess has 32 pieces.
        for wrong in [
            (shape, chess_features::KING_MIRROR_4),
            (
                learned::Shape {
                    royal_buckets: 4,
                    ..shape
                },
                chess_features::ENCODING,
            ),
            (
                learned::Shape {
                    max_active: 31,
                    ..shape
                },
                chess_features::ENCODING,
            ),
        ] {
            assert!(build(wrong.0, wrong.1).unwrap_err().contains("dimensions"));
        }
    }
}
