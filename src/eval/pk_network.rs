// ============================================================
// PK Network -- small MLP evaluating pawn structure + king safety.
//
// 256 inputs -> 64 hidden (ReLU) -> 32 hidden (ReLU) -> 2 outputs (mg, eg)
// Output is cached in the pawn hash table.  Weights are zero-initialised;
// a separate Python training pipeline produces the trained arrays.
//
// Spec: docs/superpowers/specs/2026-07-26-pk-network-design.md
// ============================================================

use crate::board::Board;
use crate::eval::PawnEvalCache;
use crate::types::*;
use std::cell::RefCell;

// ---- Weights (trained on 8M WDL-labeled positions) ----
include!("pk_weights.rs");

// ---- Feature extraction ----

/// Extract 256 f32 features.  Always from the perspective of the side to move,
/// mirrored so the network evaluates as if it were White.
///
/// Slot layout:
///   [0..64]    -- our pawns (one-hot per square, rank-relative)
///   [64..128]  -- their pawns (one-hot per square, rank-relative)
///   [128..192] -- our king square (one-hot)
///   [192..256] -- their king square (one-hot)
pub fn pk_features(board: &Board) -> [f32; 256] {
    let mut features = [0.0f32; 256];

    let flip = if board.side == Color::Black { 56usize } else { 0usize };

    let (our_pawns, their_pawns, our_king, their_king) = if board.side == Color::White {
        (
            board.pieces[0][PieceType::Pawn as usize],
            board.pieces[1][PieceType::Pawn as usize],
            board.king_sq[0],
            board.king_sq[1],
        )
    } else {
        (
            board.pieces[1][PieceType::Pawn as usize],
            board.pieces[0][PieceType::Pawn as usize],
            board.king_sq[1],
            board.king_sq[0],
        )
    };

    // Pawns: iterate only set bits via trailing_zeros + bb &= bb - 1
    let mut bb = our_pawns;
    while bb != 0 {
        let sq = bb.trailing_zeros() as usize;
        features[sq ^ flip] = 1.0;
        bb &= bb - 1;
    }
    bb = their_pawns;
    while bb != 0 {
        let sq = bb.trailing_zeros() as usize;
        features[64 + (sq ^ flip)] = 1.0;
        bb &= bb - 1;
    }

    // Kings: one-hot
    if our_king != NO_SQUARE {
        features[128 + (our_king as usize ^ flip)] = 1.0;
    }
    if their_king != NO_SQUARE {
        features[192 + (their_king as usize ^ flip)] = 1.0;
    }

    features
}

// ---- Forward pass ----

#[inline]
fn relu(x: f32) -> f32 {
    if x > 0.0 { x } else { 0.0 }
}

/// Forward pass. Returns (mg, eg) in centipawns from the **side-to-move**
/// perspective.  Caller converts to White's perspective if needed.
pub fn pk_forward(features: &[f32; 256]) -> (i32, i32) {
    // Layer 1: 256 -> 64, ReLU
    let mut h1 = [0.0f32; 64];
    for n in 0..64 {
        let base = n * 256;
        let mut sum = L1_BIASES[n];
        for i in 0..256 {
            sum += features[i] * L1_WEIGHTS[base + i];
        }
        h1[n] = relu(sum);
    }

    // Layer 2: 64 -> 32, ReLU
    let mut h2 = [0.0f32; 32];
    for n in 0..32 {
        let base = n * 64;
        let mut sum = L2_BIASES[n];
        for i in 0..64 {
            sum += h1[i] * L2_WEIGHTS[base + i];
        }
        h2[n] = relu(sum);
    }

    // Output: 32 -> 2, linear (no activation)
    let mut mg = OUT_BIASES[0];
    let mut eg = OUT_BIASES[1];
    for i in 0..32 {
        mg += h2[i] * OUT_WEIGHTS[i];       // OUT_WEIGHTS[0 * 32 + i]
        eg += h2[i] * OUT_WEIGHTS[32 + i];   // OUT_WEIGHTS[1 * 32 + i]
    }

    (mg.round() as i32, eg.round() as i32)
}

// ---- Cache wrapper ----

#[inline]
fn king_sq_hash(sq: Square) -> u64 {
    (sq as u64).wrapping_mul(0x9E3779B97F4A7C15)
}

/// Evaluate the PK network for a position, with pawn-hash caching.
/// Returns (mg, eg) from **White's perspective**.
///
/// The cache key folds in king squares alongside pawn_hash so that
/// king moves (which don't change pawn_hash) produce cache misses.
pub fn pk_evaluate(board: &Board, cache: &RefCell<PawnEvalCache>) -> (i32, i32) {
    let our_king = board.king_sq[board.side as usize];
    let their_king = board.king_sq[board.side.flip() as usize];
    let key = board.pawn_hash
        ^ king_sq_hash(our_king)
        ^ king_sq_hash(their_king);

    if let Some(cached) = cache.borrow().probe(key) {
        crate::sample_probe!(
            64,
            PkNetwork,
            PkNetworkEvent {
                pk_mg: cached.0,
                pk_eg: cached.1,
                cache_hit: true,
            }
        );
        return cached;
    }

    let features = pk_features(board);
    let (mg, eg) = pk_forward(&features);

    // Convert side-to-move perspective -> White's perspective before caching.
    // Accumulators in mod.rs are always White-relative.
    let sign = if board.side == Color::White { 1 } else { -1 };
    let result = (mg * sign, eg * sign);

    cache.borrow_mut().store(key, result.0, result.1);

    crate::sample_probe!(
        32,
        PkNetwork,
        PkNetworkEvent {
            pk_mg: result.0,
            pk_eg: result.1,
            cache_hit: false,
        }
    );

    result
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_pk_features_startpos() {
        let board = Board::startpos();
        let feats = pk_features(&board);
        // Should have 256 elements
        assert_eq!(feats.len(), 256);
        // White has 8 pawns, should be in our_pawns slot
        let our_pawn_count: usize = feats[0..64].iter().map(|&f| f as usize).sum();
        assert_eq!(our_pawn_count, 8);
        // Black has 8 pawns, should be in their_pawns slot
        let their_pawn_count: usize = feats[64..128].iter().map(|&f| f as usize).sum();
        assert_eq!(their_pawn_count, 8);
        // White king on e1
        assert_eq!(feats[128 + 4], 1.0); // e1 = square 4
        // Black king on e8 (square 60), no mirror needed for White STM
        assert_eq!(feats[192 + 60], 1.0);
    }

    #[test]
    fn test_pk_features_black_perspective() {
        let board = Board::from_fen(
            "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR b KQkq - 0 1"
        ).unwrap();
        let feats = pk_features(&board);
        // Now Black's pawns are "our pawns"
        let our_pawn_count: usize = feats[0..64].iter().map(|&f| f as usize).sum();
        assert_eq!(our_pawn_count, 8);
        // Black king on e8, mirrored to e1 (square 4)
        assert_eq!(feats[128 + 4], 1.0);
    }

    #[test]
    fn test_pk_forward_produces_output() {
        let features = [0.0f32; 256];
        let (mg, eg) = pk_forward(&features);
        // With trained weights, even all-zero input produces non-zero output
        // (the bias terms are non-zero).  Just verify it runs without panicking
        // and produces finite values.
        assert!(mg.abs() < 10_000, "mg={mg} should be reasonable");
        assert!(eg.abs() < 10_000, "eg={eg} should be reasonable");
    }

    #[test]
    fn test_pk_evaluate_startpos() {
        let board = Board::startpos();
        let cache = RefCell::new(PawnEvalCache::new());
        let (mg, eg) = pk_evaluate(&board, &cache);
        // Startpos is symmetric — PK eval from White's perspective should be
        // near zero (both sides have identical pawn structure and king safety).
        assert!(mg.abs() < 200, "startpos pk_mg={mg} should be near zero");
        assert!(eg.abs() < 200, "startpos pk_eg={eg} should be near zero");
    }
}
