//! Generic learned evaluator: one modular sparse network for every game.
//!
//! A game supplies a feature map: the active input of each piece for each
//! perspective, a royal bucket per perspective and an output bucket per
//! position. The network has independently selectable parts: width,
//! activation, linear bypass, royal (input) buckets and output buckets.
//! Accumulators use `i16` lanes. The loader proves from the weights that no
//! reachable sum can overflow, so the arithmetic below needs no checks.
use sha2::{Digest, Sha256};
use std::sync::Arc;

/// File magic of a learned-evaluation export.
pub const MAGIC: &[u8; 8] = b"MSHNNUE\0";
/// Format version of this module.
pub const VERSION: u32 = 2;
/// Integer units of one clipped lane.
pub const FIRST_SCALE: i32 = 127;
/// Head weight units per centipawn.
pub const HEAD_SCALE: i32 = 64;
/// Bypass units per centipawn of the mover-minus-opponent difference.
pub const BYPASS_SCALE: i32 = 64;
/// Largest static score in centipawns, safely inside the search mate band.
pub const OUTPUT_LIMIT: i32 = 20_000;
/// Largest accepted export.
pub const MAX_BYTES: usize = 64 << 20;
const HEADER: usize = 44;
const MAX_WIDTH: usize = 1024;
const MAX_INPUTS: usize = 1 << 17;
const MAX_BUCKETS: usize = 64;

/// Lane activation applied before the head.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Activation {
    /// clip(x, 0, 1)
    Clipped,
    /// clip(x, 0, 1) squared
    SquaredClipped,
}

/// Dimensions and selected components of one model.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Shape {
    /// Inputs per perspective in one royal bucket.
    pub inputs: usize,
    /// Lanes per perspective.
    pub width: usize,
    /// Lane activation.
    pub activation: Activation,
    /// Input weight sets selected by each perspective's royal piece.
    pub royal_buckets: usize,
    /// Head sets selected by the position.
    pub output_buckets: usize,
    /// Unclipped per-input values added to the score.
    pub bypass: bool,
    /// Largest number of simultaneously active inputs per perspective.
    pub max_active: usize,
}

/// Content-verified model shared by all search positions of one engine.
#[derive(Debug)]
pub struct Model {
    identity: String,
    feature_map: String,
    shape: Shape,
    rows: Vec<i16>,
    bias: Vec<i16>,
    bypass: Vec<i32>,
    head: Vec<i16>,
    head_bias: Vec<i32>,
}

impl Model {
    /// Verify the whole file against an expected digest, rules profile and
    /// one of the feature maps that the caller can encode.
    pub fn from_bytes(
        bytes: &[u8],
        expected: &str,
        profile: &str,
        feature_maps: &[&str],
    ) -> Result<Self, String> {
        if bytes.len() < HEADER || bytes.len() > MAX_BYTES {
            return Err("invalid learned model file length".into());
        }
        let identity = format!("{:x}", Sha256::digest(bytes));
        if identity != expected {
            return Err(format!(
                "learned model SHA-256 mismatch: expected {expected}, read {identity}"
            ));
        }
        let field = |i: usize| u32::from_le_bytes(bytes[i..i + 4].try_into().unwrap()) as usize;
        if &bytes[..8] != MAGIC || field(8) != VERSION as usize {
            return Err("unsupported learned model magic or format version".into());
        }
        let activation = match field(20) {
            0 => Activation::Clipped,
            1 => Activation::SquaredClipped,
            _ => return Err("unknown learned model activation".into()),
        };
        let shape = Shape {
            inputs: field(12),
            width: field(16),
            activation,
            royal_buckets: field(24),
            output_buckets: field(28),
            bypass: match field(32) {
                0 => false,
                1 => true,
                _ => return Err("invalid learned model bypass flag".into()),
            },
            max_active: field(36),
        };
        if !(1..=MAX_INPUTS).contains(&shape.inputs)
            || !(1..=MAX_WIDTH).contains(&shape.width)
            || !(1..=MAX_BUCKETS).contains(&shape.royal_buckets)
            || !(1..=MAX_BUCKETS).contains(&shape.output_buckets)
            || !(1..=shape.inputs).contains(&shape.max_active)
        {
            return Err("invalid learned model dimensions".into());
        }
        let profile_end = HEADER + usize::from(u16::from_le_bytes([bytes[40], bytes[41]]));
        let map_end = profile_end + usize::from(u16::from_le_bytes([bytes[42], bytes[43]]));
        if bytes.get(HEADER..profile_end) != Some(profile.as_bytes()) {
            return Err("incorrect learned model rules profile".into());
        }
        let feature_map = bytes
            .get(profile_end..map_end)
            .and_then(|b| std::str::from_utf8(b).ok())
            .filter(|m| feature_maps.contains(m))
            .ok_or("unsupported learned model feature map")?
            .to_owned();
        let (r, w, o) = (shape.royal_buckets, shape.width, shape.output_buckets);
        let row_words = r * shape.inputs * w;
        let bypass_words = if shape.bypass {
            r * shape.inputs * o
        } else {
            0
        };
        let payload = 2 * (row_words + w + 2 * w * o) + 4 * (bypass_words + o);
        if bytes.len() != map_end + payload {
            return Err("invalid learned model payload length".into());
        }
        let mut at = map_end;
        let mut words16 = |n: usize| {
            let v = bytes[at..at + 2 * n]
                .as_chunks::<2>()
                .0
                .iter()
                .map(|b| i16::from_le_bytes(*b))
                .collect::<Vec<_>>();
            at += 2 * n;
            v
        };
        let rows = words16(row_words);
        let bias = words16(w);
        let head_start = at + 4 * bypass_words;
        let bypass = bytes[at..head_start]
            .as_chunks::<4>()
            .0
            .iter()
            .map(|b| i32::from_le_bytes(*b))
            .collect();
        let head = bytes[head_start..head_start + 4 * w * o]
            .as_chunks::<2>()
            .0
            .iter()
            .map(|b| i16::from_le_bytes(*b))
            .collect();
        let head_bias = bytes[head_start + 4 * w * o..]
            .as_chunks::<4>()
            .0
            .iter()
            .map(|b| i32::from_le_bytes(*b))
            .collect();
        let model = Self {
            identity,
            feature_map,
            shape,
            rows,
            bias,
            bypass,
            head,
            head_bias,
        };
        model.check_bounds()?;
        Ok(model)
    }

    /// Prove that no sum of at most `max_active` inputs can overflow.
    fn check_bounds(&self) -> Result<(), String> {
        let Shape {
            inputs,
            width,
            royal_buckets,
            output_buckets,
            max_active,
            ..
        } = self.shape;
        let top = |values: &mut Vec<i64>| -> i64 {
            let n = max_active.min(values.len());
            values.select_nth_unstable_by(n.saturating_sub(1), |a, b| b.cmp(a));
            values[..n].iter().sum()
        };
        let mut column = Vec::with_capacity(inputs);
        for bucket in 0..royal_buckets {
            let rows = &self.rows[bucket * inputs * width..][..inputs * width];
            for lane in 0..width {
                column.clear();
                column.extend(
                    rows[lane..]
                        .iter()
                        .step_by(width)
                        .map(|&v| i64::from(v).abs()),
                );
                if i64::from(self.bias[lane]).abs() + top(&mut column) > i64::from(i16::MAX) {
                    return Err(format!(
                        "learned model lane {lane} can overflow its accumulator"
                    ));
                }
            }
            if self.shape.bypass {
                let rows =
                    &self.bypass[bucket * inputs * output_buckets..][..inputs * output_buckets];
                for out in 0..output_buckets {
                    column.clear();
                    column.extend(
                        rows[out..]
                            .iter()
                            .step_by(output_buckets)
                            .map(|&v| i64::from(v).abs()),
                    );
                    if top(&mut column) > i64::from(i32::MAX) {
                        return Err("learned model bypass can overflow".into());
                    }
                }
            }
        }
        let peak = i64::from(FIRST_SCALE).pow(self.exponent());
        for half in self.head.chunks_exact(width) {
            let bound: i64 = half.iter().map(|&w| peak * i64::from(w).abs()).sum();
            if bound > i64::from(i32::MAX) {
                return Err("learned model head can overflow its readout".into());
            }
        }
        Ok(())
    }

    fn exponent(&self) -> u32 {
        match self.shape.activation {
            Activation::Clipped => 1,
            Activation::SquaredClipped => 2,
        }
    }

    /// Integer readout units per centipawn.
    fn divisor(&self) -> i64 {
        i64::from(FIRST_SCALE).pow(self.exponent()) * i64::from(HEAD_SCALE)
    }

    /// SHA-256 of the complete verified file.
    pub fn identity(&self) -> &str {
        &self.identity
    }
    /// Feature map that the file declares.
    pub fn feature_map(&self) -> &str {
        &self.feature_map
    }
    /// Dimensions and components.
    pub fn shape(&self) -> Shape {
        self.shape
    }
}

/// Output bucket of a position with `count` pieces out of `max`.
#[inline]
pub fn count_bucket(count: usize, max: usize, buckets: usize) -> usize {
    (count.saturating_sub(1) * buckets / max).min(buckets - 1)
}

/// Two perspective sums, maintained incrementally by the game's position.
#[derive(Clone)]
pub struct Accumulator {
    model: Arc<Model>,
    sums: [Vec<i16>; 2],
    bypass: [Vec<i32>; 2],
    bucket: [usize; 2],
}

impl Accumulator {
    /// Both perspectives empty, in royal bucket 0.
    pub fn new(model: Arc<Model>) -> Self {
        let o = if model.shape.bypass {
            model.shape.output_buckets
        } else {
            0
        };
        let sums = std::array::from_fn(|_| model.bias.clone());
        Self {
            sums,
            bypass: std::array::from_fn(|_| vec![0; o]),
            bucket: [0; 2],
            model,
        }
    }

    /// Model that this accumulator sums.
    pub fn model(&self) -> &Model {
        &self.model
    }

    /// Empty one perspective and select its royal bucket.
    pub fn reset(&mut self, perspective: usize, bucket: usize) {
        assert!(
            bucket < self.model.shape.royal_buckets,
            "royal bucket out of range"
        );
        self.bucket[perspective] = bucket;
        self.sums[perspective].copy_from_slice(&self.model.bias);
        self.bypass[perspective].fill(0);
    }

    /// Add or remove one active input of one perspective.
    #[inline]
    pub fn change<const ADD: bool>(&mut self, perspective: usize, feature: usize) {
        let Shape {
            inputs,
            width,
            output_buckets,
            ..
        } = self.model.shape;
        let row = (self.bucket[perspective] * inputs + feature) * width;
        let weights = &self.model.rows[row..row + width];
        for (sum, &w) in self.sums[perspective].iter_mut().zip(weights) {
            if ADD {
                *sum += w;
            } else {
                *sum -= w;
            }
        }
        if self.model.shape.bypass {
            let row = (self.bucket[perspective] * inputs + feature) * output_buckets;
            let values = &self.model.bypass[row..row + output_buckets];
            for (sum, &v) in self.bypass[perspective].iter_mut().zip(values) {
                if ADD {
                    *sum += v;
                } else {
                    *sum -= v;
                }
            }
        }
    }

    /// Side-to-move score in centipawns.
    pub fn score(&self, mover: usize, output_bucket: usize) -> i32 {
        let model = &*self.model;
        let width = model.shape.width;
        let head = &model.head[output_bucket * 2 * width..][..2 * width];
        let mut total = i64::from(model.head_bias[output_bucket]);
        for (lanes, half) in [&self.sums[mover], &self.sums[1 - mover]]
            .into_iter()
            .zip(head.chunks_exact(width))
        {
            let part: i32 = match model.shape.activation {
                Activation::Clipped => lanes
                    .iter()
                    .zip(half)
                    .map(|(&v, &w)| i32::from(v.clamp(0, FIRST_SCALE as i16)) * i32::from(w))
                    .sum(),
                Activation::SquaredClipped => lanes
                    .iter()
                    .zip(half)
                    .map(|(&v, &w)| {
                        let c = i32::from(v.clamp(0, FIRST_SCALE as i16));
                        c * c * i32::from(w)
                    })
                    .sum(),
            };
            total += i64::from(part);
        }
        let divisor = model.divisor();
        if model.shape.bypass {
            // Each perspective's sum is proven to fit in i32; their difference may not.
            let difference = i64::from(self.bypass[mover][output_bucket])
                - i64::from(self.bypass[1 - mover][output_bucket]);
            total += difference * (divisor / i64::from(BYPASS_SCALE));
        }
        let rounded = (total.abs() + divisor / 2) / divisor * total.signum();
        rounded.clamp(-i64::from(OUTPUT_LIMIT), i64::from(OUTPUT_LIMIT)) as i32
    }

    /// Lane sums, for exact incremental-versus-rebuild comparisons.
    pub fn state(&self) -> (&[Vec<i16>; 2], &[Vec<i32>; 2], [usize; 2]) {
        (&self.sums, &self.bypass, self.bucket)
    }
}

#[cfg(test)]
pub(crate) mod tests {
    use super::*;

    /// Build an export from parts, as the trainer writes it.
    #[allow(clippy::too_many_arguments)]
    pub(crate) fn encode(
        shape: Shape,
        profile: &str,
        feature_map: &str,
        rows: &[i16],
        bias: &[i16],
        bypass: &[i32],
        head: &[i16],
        head_bias: &[i32],
    ) -> Vec<u8> {
        let mut out = MAGIC.to_vec();
        let activation = match shape.activation {
            Activation::Clipped => 0,
            Activation::SquaredClipped => 1,
        };
        for v in [
            VERSION as usize,
            shape.inputs,
            shape.width,
            activation,
            shape.royal_buckets,
            shape.output_buckets,
            usize::from(shape.bypass),
            shape.max_active,
        ] {
            out.extend((v as u32).to_le_bytes());
        }
        out.extend((profile.len() as u16).to_le_bytes());
        out.extend((feature_map.len() as u16).to_le_bytes());
        out.extend(profile.as_bytes());
        out.extend(feature_map.as_bytes());
        rows.iter()
            .chain(bias)
            .for_each(|v| out.extend(v.to_le_bytes()));
        bypass.iter().for_each(|v| out.extend(v.to_le_bytes()));
        head.iter().for_each(|v| out.extend(v.to_le_bytes()));
        head_bias.iter().for_each(|v| out.extend(v.to_le_bytes()));
        out
    }

    pub(crate) fn digest(bytes: &[u8]) -> String {
        format!("{:x}", Sha256::digest(bytes))
    }

    fn shape(activation: Activation, bypass: bool) -> Shape {
        Shape {
            inputs: 6,
            width: 3,
            activation,
            royal_buckets: 2,
            output_buckets: 2,
            bypass,
            max_active: 3,
        }
    }

    fn small(activation: Activation, bypass: bool, weight: i16) -> Vec<u8> {
        let s = shape(activation, bypass);
        let rows: Vec<i16> = (0..s.royal_buckets * s.inputs * s.width)
            .map(|i| (((i * 37 % 23) as i32 - 11) * i32::from(weight) / 11) as i16)
            .collect();
        let bypass_rows: Vec<i32> = if bypass {
            (0..s.royal_buckets * s.inputs * s.output_buckets)
                .map(|i| (i as i32 * 53 % 401) - 200)
                .collect()
        } else {
            Vec::new()
        };
        let head: Vec<i16> = (0..2 * s.width * s.output_buckets)
            .map(|i| (i as i16 * 7 % 13) - 6)
            .collect();
        encode(
            s,
            "p",
            "m",
            &rows,
            &[5, -3, 40],
            &bypass_rows,
            &head,
            &[9, -17],
        )
    }

    /// Exact reference arithmetic, written independently of the accumulator.
    fn reference(
        bytes: &[u8],
        active: [&[usize]; 2],
        buckets: [usize; 2],
        mover: usize,
        out: usize,
    ) -> i64 {
        let m = Model::from_bytes(bytes, &digest(bytes), "p", &["m"]).unwrap();
        let s = m.shape;
        let mut total = i128::from(m.head_bias[out]);
        let power = if s.activation == Activation::Clipped {
            1
        } else {
            2
        };
        for (half, p) in [mover, 1 - mover].into_iter().enumerate() {
            for lane in 0..s.width {
                let mut x = i128::from(m.bias[lane]);
                for &f in active[p] {
                    x += i128::from(m.rows[(buckets[p] * s.inputs + f) * s.width + lane]);
                }
                let c = x.clamp(0, 127);
                total +=
                    c.pow(power) * i128::from(m.head[out * 2 * s.width + half * s.width + lane]);
            }
        }
        let d = 127i128.pow(power) * 64;
        if s.bypass {
            let sum = |p: usize| -> i128 {
                active[p]
                    .iter()
                    .map(|&f| {
                        i128::from(m.bypass[(buckets[p] * s.inputs + f) * s.output_buckets + out])
                    })
                    .sum()
            };
            total += (sum(mover) - sum(1 - mover)) * d / 64;
        }
        let r = (total.abs() + d / 2) / d * total.signum();
        r.clamp(-20_000, 20_000) as i64
    }

    #[test]
    fn incremental_scores_match_the_exact_reference_for_every_component() {
        let active: [&[usize]; 2] = [&[0, 2, 5], &[1, 4]];
        for activation in [Activation::Clipped, Activation::SquaredClipped] {
            for bypass in [false, true] {
                let bytes = small(activation, bypass, 30);
                let model =
                    Arc::new(Model::from_bytes(&bytes, &digest(&bytes), "p", &["m"]).unwrap());
                for buckets in [[0, 1], [1, 0]] {
                    let mut acc = Accumulator::new(model.clone());
                    for p in 0..2 {
                        acc.reset(p, buckets[p]);
                        for &f in active[p] {
                            acc.change::<true>(p, f);
                        }
                    }
                    // A temporary extra input must cancel exactly.
                    acc.change::<true>(0, 3);
                    acc.change::<false>(0, 3);
                    for mover in 0..2 {
                        for out in 0..2 {
                            assert_eq!(
                                i64::from(acc.score(mover, out)),
                                reference(&bytes, active, buckets, mover, out),
                                "{activation:?} bypass={bypass} buckets={buckets:?} mover={mover} out={out}"
                            );
                        }
                    }
                }
            }
        }
    }

    #[test]
    fn rejects_models_whose_reachable_sums_can_overflow() {
        let s = Shape {
            inputs: 3,
            width: 1,
            activation: Activation::Clipped,
            royal_buckets: 1,
            output_buckets: 1,
            bypass: false,
            max_active: 3,
        };
        let load = |s: Shape, head: &[i16]| {
            let b = encode(
                s,
                "p",
                "m",
                &[11_000, -11_000, 11_000],
                &[0],
                &[],
                head,
                &[0],
            );
            Model::from_bytes(&b, &digest(&b), "p", &["m"])
        };
        // Three active inputs of 11,000 exceed i16 in the worst case.
        assert!(load(s, &[1, 1]).unwrap_err().contains("overflow"));
        // The same weights are safe when only two inputs can be active.
        assert!(load(Shape { max_active: 2, ..s }, &[1, 1]).is_ok());
        // A squared readout with large head weights is rejected.
        let wide = Shape {
            width: 512,
            activation: Activation::SquaredClipped,
            max_active: 1,
            inputs: 1,
            ..s
        };
        let b = encode(
            wide,
            "p",
            "m",
            &[0; 512],
            &[0; 512],
            &[],
            &[300; 1024],
            &[0],
        );
        assert!(
            Model::from_bytes(&b, &digest(&b), "p", &["m"])
                .unwrap_err()
                .contains("head")
        );
    }

    #[test]
    fn rejects_wrong_identity_profile_map_and_layout() {
        let bytes = small(Activation::Clipped, true, 30);
        let ok = |b: &[u8]| Model::from_bytes(b, &digest(b), "p", &["m"]);
        assert!(
            Model::from_bytes(&bytes, &"1".repeat(64), "p", &["m"])
                .unwrap_err()
                .contains("SHA-256")
        );
        assert!(
            Model::from_bytes(&bytes, &digest(&bytes), "q", &["m"])
                .unwrap_err()
                .contains("profile")
        );
        assert!(
            Model::from_bytes(&bytes, &digest(&bytes), "p", &["n"])
                .unwrap_err()
                .contains("feature map")
        );
        for (index, message) in [
            (0, "magic"),
            (8, "version"),
            (12, "length"),
            (16, "length"),
            (20, "activation"),
            (24, "dimensions"),
            (28, "dimensions"),
            (32, "bypass"),
        ] {
            let mut damaged = bytes.clone();
            damaged[index] ^= 2;
            let err = ok(&damaged).unwrap_err();
            assert!(err.contains(message), "field {index}: {err}");
        }
        for b in [
            &bytes[..20],
            &bytes[..bytes.len() - 1],
            &[&bytes[..], &[0]].concat(),
        ] {
            assert!(ok(b).is_err());
        }
    }

    #[test]
    fn output_buckets_split_piece_counts_evenly() {
        let buckets: Vec<usize> = (2..=32).map(|n| count_bucket(n, 32, 8)).collect();
        assert_eq!(buckets.first(), Some(&0));
        assert_eq!(buckets.last(), Some(&7));
        assert_eq!(count_bucket(32, 32, 1), 0);
        assert!(buckets.windows(2).all(|w| w[0] <= w[1]));
    }
}
