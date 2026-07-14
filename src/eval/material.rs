use super::*;

/// Compute game phase from non-pawn material.
pub(in crate::eval) fn compute_phase(board: &Board) -> i32 {
    let w = board.non_pawn_material(Color::White);
    let b = board.non_pawn_material(Color::Black);
    game_phase(w + b)
}

/// Returns phase-aware piece value for a piece type.
pub(in crate::eval) fn piece_value(pt: PieceType) -> (i32, i32) {
    let p = crate::eval::params::get_params();
    match pt {
        PieceType::Pawn   => (p.PAWN_MG,   p.PAWN_EG),
        PieceType::Knight => (p.KNIGHT_MG, p.KNIGHT_EG),
        PieceType::Bishop => (p.BISHOP_MG, p.BISHOP_EG),
        PieceType::Rook   => (p.ROOK_MG,   p.ROOK_EG),
        PieceType::Queen  => (p.QUEEN_MG,  p.QUEEN_EG),
        PieceType::King   => (0, 0),
        PieceType::None   => (0, 0),
    }
}

/// Material + PST evaluation. Returns ((material_mg, material_eg), (pst_mg, pst_eg)).
/// Pure piece-value accumulation with PST — no imbalance polynomial.
/// Per synthesis §10.1: no top HCE engine has material imbalance.
pub(in crate::eval) fn material_and_pst(board: &Board) -> ((i32, i32), (i32, i32)) {
    let mut mat_mg = 0i32;
    let mut mat_eg = 0i32;
    let mut pst_mg_total = 0i32;
    let mut pst_eg_total = 0i32;

    for c in [Color::White, Color::Black] {
        let sign = if c == Color::White { 1 } else { -1 };
        let ci = c as usize;
        for pt_u8 in 0..6u8 {
            let pt = PieceType::from_u8(pt_u8);
            let mut pieces = board.pieces[ci][pt_u8 as usize];
            while pieces != 0 {
                let sq = bb_pop_lsb(&mut pieces);
                let (pv_mg, pv_eg) = piece_value(pt);
                let (pst_mg, pst_eg) = pst_value(pt, sq, c);
                mat_mg += sign * pv_mg;
                mat_eg += sign * pv_eg;
                pst_mg_total += sign * pst_mg;
                pst_eg_total += sign * pst_eg;
            }
        }
    }

    ((mat_mg, mat_eg), (pst_mg_total, pst_eg_total))
}
