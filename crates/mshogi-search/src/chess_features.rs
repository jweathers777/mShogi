//! Sparse Chess piece-square inputs for training and native evaluation.
use mshogi_core::chess::{Color, Piece, PieceKind, Position, Square};

/// Piece-square inputs with one weight set.
pub const ENCODING: &str = "mshogi.chess.piece-square-768.v1";
/// Piece-square inputs with four own-King buckets, mirrored so that the own
/// King is on files a-d.
pub const KING_MIRROR_4: &str = "mshogi.chess.king4-mirror-768.v1";
/// Feature maps that the native evaluator accepts.
pub const FEATURE_MAPS: [&str; 2] = [ENCODING, KING_MIRROR_4];
/// Inputs per perspective in one royal bucket.
pub const INPUTS: usize = 768;

/// Royal-bucket layout of a feature map.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Layout {
    /// One weight set.
    PieceSquare,
    /// Own-King rank groups 1, 2, 3-4 and 5-8, files mirrored to a-d.
    KingMirror4,
}
impl Layout {
    /// Layout of a feature-map identity.
    pub fn from_map(map: &str) -> Option<Self> {
        match map {
            ENCODING => Some(Self::PieceSquare),
            KING_MIRROR_4 => Some(Self::KingMirror4),
            _ => None,
        }
    }
    /// Feature-map identity.
    pub fn map(self) -> &'static str {
        match self {
            Self::PieceSquare => ENCODING,
            Self::KingMirror4 => KING_MIRROR_4,
        }
    }
    /// Number of input weight sets.
    pub fn royal_buckets(self) -> usize {
        match self {
            Self::PieceSquare => 1,
            Self::KingMirror4 => 4,
        }
    }
    /// Bucket and file mirror of a perspective (White = 0) with its own King
    /// on a board square (a1 = 0).
    pub fn key(self, perspective: usize, king: usize) -> (usize, bool) {
        match self {
            Self::PieceSquare => (0, false),
            Self::KingMirror4 => {
                let relative = king ^ (56 * perspective);
                let bucket = match relative / 8 {
                    0 => 0,
                    1 => 1,
                    2 | 3 => 2,
                    _ => 3,
                };
                (bucket, relative % 8 >= 4)
            }
        }
    }
}

/// Index of one piece for one perspective (a1 = 0, Black reverses ranks).
pub fn index(perspective: Color, piece: Piece, square: Square) -> u16 {
    board_index(
        usize::from(perspective == Color::Black),
        usize::from(piece.color == Color::Black),
        kind_index(piece.kind),
        usize::from(square.rank() * 8 + square.file()),
        false,
    ) as u16
}

/// Pawn, knight, bishop, rook, queen and king as 0 to 5.
fn kind_index(kind: PieceKind) -> usize {
    match kind {
        PieceKind::Pawn => 0,
        PieceKind::Knight => 1,
        PieceKind::Bishop => 2,
        PieceKind::Rook => 3,
        PieceKind::Queen => 4,
        PieceKind::King => 5,
    }
}

/// Shared indexing for the rules encoder and the search board (White = 0).
/// `mirror` reflects files a-h.
#[inline]
pub(crate) fn board_index(
    perspective: usize,
    color: usize,
    kind: usize,
    square: usize,
    mirror: bool,
) -> usize {
    (6 * usize::from(color != perspective) + kind) * 64
        + (square ^ (56 * perspective) ^ (7 * usize::from(mirror)))
}

/// Mover-first active inputs of a layout, each offset by its perspective's
/// royal bucket (`bucket * INPUTS + feature`), sorted.
pub fn encode_layout(position: &Position, layout: Layout) -> [Vec<u32>; 2] {
    let mover = position.side_to_move();
    let white = |c: Color| usize::from(c == Color::Black);
    let mut kings = [0; 2];
    let mut pieces = Vec::with_capacity(32);
    for rank in 0..8 {
        for file in 0..8 {
            let square = Square::new(file, rank).unwrap();
            if let Some(piece) = position.piece_at(square) {
                let kind = kind_index(piece.kind);
                let sq = usize::from(rank * 8 + file);
                if piece.kind == PieceKind::King {
                    kings[white(piece.color)] = sq;
                }
                pieces.push((white(piece.color), kind, sq));
            }
        }
    }
    let mut inputs = [Vec::new(), Vec::new()];
    for (slot, perspective) in [white(mover), 1 - white(mover)].into_iter().enumerate() {
        let (bucket, mirror) = layout.key(perspective, kings[perspective]);
        inputs[slot] = pieces
            .iter()
            .map(|&(color, kind, sq)| {
                (bucket * INPUTS + board_index(perspective, color, kind, sq, mirror)) as u32
            })
            .collect();
        inputs[slot].sort_unstable();
    }
    inputs
}

/// Two sorted active-index lists in mover-first order.
pub fn encode(position: &Position) -> [Vec<u16>; 2] {
    let mover = position.side_to_move();
    let mut inputs = [Vec::new(), Vec::new()];
    for rank in 0..8 {
        for file in 0..8 {
            let square = Square::new(file, rank).unwrap();
            if let Some(piece) = position.piece_at(square) {
                inputs[0].push(index(mover, piece, square));
                inputs[1].push(index(mover.opponent(), piece, square));
            }
        }
    }
    for indices in &mut inputs {
        indices.sort_unstable();
    }
    inputs
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn asymmetric_piece_squares_for_both_movers() {
        // White Ka1, Pb2, Black Kh8, Nc6. From Black, c6 maps to c3.
        let white = vec![9, 320, 490, 767];
        let black = vec![82, 327, 433, 760];
        for (turn, expected) in [("w", [&white, &black]), ("b", [&black, &white])] {
            let fen = format!("7k/8/2n5/8/8/8/1P6/K7 {turn} - - 0 1");
            assert_eq!(
                encode(&Position::from_fen(&fen).unwrap()).each_ref(),
                expected
            );
        }
    }
}
