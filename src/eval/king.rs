use super::*;
// ============================================================
// King safety — quadratic danger formula
// mg_penalty = max(danger, 0)² / DIVISOR_MG
// eg_penalty = max(danger, 0) / DIVISOR_EG
//
// Spec: docs/superpowers/specs/2026-07-13-boa-hce-eval-design.md Section 3
// ============================================================

pub(in crate::eval) fn king_safety(board: &Board, ctx: &EvalContext) -> (i32, i32) {
    // Replaced by PK network -- see pk_network::pk_evaluate().
    // Stubbed to (0, 0) to keep tuner/diagnostics compiling.
    let _ = (board, ctx);
    (0, 0)
}

pub(in crate::eval) fn chebyshev_distance(a: Square, b: Square) -> u8 {
    let df = (sq_file(a) as i8 - sq_file(b) as i8).unsigned_abs();
    let dr = (sq_rank(a) as i8 - sq_rank(b) as i8).unsigned_abs();
    df.max(dr)
}
