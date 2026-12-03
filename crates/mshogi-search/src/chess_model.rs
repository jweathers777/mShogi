//! Verified integer Chess evaluator and its two perspective accumulators.
use crate::{chess_eval, chess_features};
use mshogi_core::CHESS_MATCH_PROFILE_ID;
use sha2::{Digest, Sha256};
use std::sync::Arc;

const INPUTS: usize = 768;
const MAX_WIDTH: usize = 1024;
const HEADER: usize = 44;
/// Maximum complete size of a version 1 export.
pub const MAX_BYTES: usize = HEADER
    + CHESS_MATCH_PROFILE_ID.len()
    + chess_features::ENCODING.len()
    + 2 * (INPUTS + 3) * MAX_WIDTH
    + 4;

/// Content-verified model shared by all search positions in one engine.
#[derive(Debug)]
pub struct Model {
    identity: String,
    width: usize,
    rows: Vec<i16>,
    bias: Vec<i16>,
    head: Vec<i16>,
    head_bias: i32,
}
impl Model {
    /// Verify the entire file against an independent expected digest and format.
    pub fn from_bytes(bytes: &[u8], expected: &str) -> Result<Self, String> {
        if bytes.len() < HEADER || bytes.len() > MAX_BYTES {
            return Err("invalid Chess model file length".into());
        }
        let identity = format!("{:x}", Sha256::digest(bytes));
        if identity != expected {
            return Err(format!(
                "Chess model SHA-256 mismatch: expected {expected}, read {identity}"
            ));
        }
        let field = |i| u32::from_le_bytes(bytes[i..i + 4].try_into().unwrap());
        if &bytes[..8] != b"MSHNNUE\0" || field(8) != 1 {
            return Err("unsupported Chess model magic or format version".into());
        }
        let width = field(16) as usize;
        if field(12) != INPUTS as u32 || !(1..=MAX_WIDTH).contains(&width) {
            return Err("invalid Chess model dimensions".into());
        }
        if [field(20), field(24), field(28), field(32)] != [127, 64, 8128, 20000] {
            return Err("invalid Chess model scales or score limit".into());
        }
        let profile_end = HEADER + usize::from(u16::from_le_bytes([bytes[40], bytes[41]]));
        let encoding_end = profile_end + usize::from(u16::from_le_bytes([bytes[42], bytes[43]]));
        if bytes.get(HEADER..profile_end) != Some(CHESS_MATCH_PROFILE_ID.as_bytes()) {
            return Err("incorrect Chess model rules profile".into());
        }
        if bytes.get(profile_end..encoding_end) != Some(chess_features::ENCODING.as_bytes()) {
            return Err("incorrect Chess model feature encoding".into());
        }
        let payload = 2 * (INPUTS + 3) * width + 4;
        if field(36) as usize != payload || bytes.len() != encoding_end + payload {
            return Err("invalid Chess model payload length".into());
        }
        let (weights, bias_bytes) = bytes[encoding_end..].split_at(payload - 4);
        let mut words = weights
            .as_chunks::<2>()
            .0
            .iter()
            .copied()
            .map(i16::from_le_bytes);
        Ok(Self {
            identity,
            width,
            rows: words.by_ref().take(INPUTS * width).collect(),
            bias: words.by_ref().take(width).collect(),
            head: words.collect(),
            head_bias: i32::from_le_bytes(bias_bytes.try_into().unwrap()),
        })
    }
    /// SHA-256 of the complete verified model.
    pub fn identity(&self) -> &str {
        &self.identity
    }
}

/// Selected classical or verified learned evaluator.
#[derive(Clone, Debug, Default)]
pub enum Evaluator {
    /// Classical Texel evaluator, including the specialized endgames.
    #[default]
    Classical,
    /// Use the model above the five-piece classical endgame boundary.
    Learned(Arc<Model>),
}
impl Evaluator {
    /// Effective identity in configuration and observations.
    pub fn identity(&self) -> &str {
        match self {
            Self::Classical => chess_eval::EVALUATOR_ID,
            Self::Learned(m) => m.identity(),
        }
    }
}

#[derive(Clone)]
pub(crate) struct Accumulator {
    model: Arc<Model>,
    sums: [Vec<i32>; 2],
}
impl Accumulator {
    pub fn new(model: Arc<Model>) -> Self {
        let sums = std::array::from_fn(|_| model.bias.iter().map(|&v| i32::from(v)).collect());
        Self { model, sums }
    }
    #[inline]
    pub fn change<const ADD: bool>(&mut self, color: usize, kind: usize, sq: usize) {
        for (perspective, sums) in self.sums.iter_mut().enumerate() {
            let start =
                chess_features::board_index(perspective, color, kind, sq) * self.model.width;
            let row = &self.model.rows[start..start + self.model.width];
            for (sum, &weight) in sums.iter_mut().zip(row) {
                if ADD {
                    *sum += i32::from(weight);
                } else {
                    *sum -= i32::from(weight);
                }
            }
        }
    }
    pub fn score(&self, mover: usize) -> i32 {
        let mut total = i64::from(self.model.head_bias);
        for (lanes, head) in [&self.sums[mover], &self.sums[1 - mover]]
            .into_iter()
            .zip(self.model.head.chunks_exact(self.model.width))
        {
            total += lanes
                .iter()
                .zip(head)
                .map(|(&v, &w)| i64::from(v.clamp(0, 127) * i32::from(w)))
                .sum::<i64>();
        }
        ((total + total.signum() * 4064) / 8128).clamp(-20000, 20000) as i32
    }
}

#[cfg(test)]
pub(crate) mod tests {
    use super::*;
    pub(crate) const FILE: &[u8] = include_bytes!("../../../tools/learning/fixture/synthetic.nnue");
    pub(crate) fn digest(bytes: &[u8]) -> String {
        format!("{:x}", Sha256::digest(bytes))
    }
    pub(crate) fn fixture() -> Evaluator {
        let answers: serde_json::Value = serde_json::from_str(include_str!(
            "../../../tools/learning/fixture/synthetic-vectors.json"
        ))
        .unwrap();
        Evaluator::Learned(Arc::new(
            Model::from_bytes(FILE, answers["model_sha256"].as_str().unwrap()).unwrap(),
        ))
    }
    #[test]
    fn rejects_wrong_digest_and_malformed_exports_even_with_matching_digest() {
        assert!(
            Model::from_bytes(FILE, &"1".repeat(64))
                .unwrap_err()
                .contains("SHA-256")
        );
        for (index, message) in [
            (0, "magic"),
            (8, "version"),
            (12, "dimensions"),
            (18, "dimensions"),
            (20, "scales"),
            (24, "scales"),
            (28, "scales"),
            (32, "scales"),
            (36, "payload"),
            (40, "profile"),
            (42, "encoding"),
            (44, "profile"),
            (44 + CHESS_MATCH_PROFILE_ID.len(), "encoding"),
        ] {
            let mut damaged = FILE.to_vec();
            damaged[index] ^= 1;
            assert!(
                Model::from_bytes(&damaged, &digest(&damaged))
                    .unwrap_err()
                    .contains(message),
                "field {index}"
            );
        }
        for bytes in [&FILE[..20], &FILE[..FILE.len() - 1], &[FILE, &[0]].concat()] {
            assert!(Model::from_bytes(bytes, &digest(bytes)).is_err());
        }
    }

    pub(crate) fn sums(acc: &Accumulator) -> &[Vec<i32>; 2] {
        &acc.sums
    }
}
