//! Sparse Chess piece-square inputs for training and native evaluation.
use mshogi_core::chess::{Color, Piece, PieceKind, Position, Square};

/// Version of the ordered mover/opponent sparse input pair.
pub const ENCODING: &str = "mshogi.chess.piece-square-768.v1";

/// Index of one piece for one perspective (a1 = 0, Black reverses ranks).
pub fn index(perspective: Color, piece: Piece, square: Square) -> u16 {
    let kind = match piece.kind {
        PieceKind::Pawn => 0,
        PieceKind::Knight => 1,
        PieceKind::Bishop => 2,
        PieceKind::Rook => 3,
        PieceKind::Queen => 4,
        PieceKind::King => 5,
    };
    board_index(
        usize::from(perspective == Color::Black),
        usize::from(piece.color == Color::Black),
        kind,
        usize::from(square.rank() * 8 + square.file()),
    ) as u16
}

/// Shared indexing for the rules encoder and the search board (White = 0).
pub(crate) fn board_index(perspective: usize, color: usize, kind: usize, square: usize) -> usize {
    (6 * usize::from(color != perspective) + kind) * 64 + (square ^ (56 * perspective))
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
