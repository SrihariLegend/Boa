// ---- Game phase ----
// Linear interpolation between midgame and endgame evaluation

/// Total non-pawn material when all pieces are on the board:
/// 2 × (2×Knight + 2×Bishop + 2×Rook + Queen) tuned to piece values.
/// We use this as the denominator for phase interpolation.
pub(super) const TOTAL_NON_PAWN_MATERIAL: i32 = 2 * (2 * 387 + 2 * 410 + 2 * 563 + 1111);

pub fn game_phase(non_pawn_material: i32) -> i32 {
    (non_pawn_material * 256 / TOTAL_NON_PAWN_MATERIAL).min(256)
}
