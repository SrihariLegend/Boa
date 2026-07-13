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

/// Material + PST evaluation.  Returns ((material_mg, material_eg), (pst_mg, pst_eg)).
/// Material now includes the quadratic polynomial imbalance.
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

    let (imb_mg, imb_eg) = material_imbalance(board);
    ((mat_mg + imb_mg, mat_eg + imb_eg), (pst_mg_total, pst_eg_total))
}

// ============================================================
// Quadratic polynomial material imbalance (Stockfish-style)
//
// Piece count encoding: [bishop_pair_bool, pawns, knights, bishops, rooks, queens]
// ============================================================

fn piece_counts(board: &Board, ci: usize) -> [i32; 6] {
    let bp = (board.pieces[ci][PieceType::Bishop as usize].count_ones() > 1) as i32;
    [
        bp,
        board.pieces[ci][PieceType::Pawn   as usize].count_ones() as i32,
        board.pieces[ci][PieceType::Knight as usize].count_ones() as i32,
        board.pieces[ci][PieceType::Bishop as usize].count_ones() as i32,
        board.pieces[ci][PieceType::Rook   as usize].count_ones() as i32,
        board.pieces[ci][PieceType::Queen  as usize].count_ones() as i32,
    ]
}

fn qo(idx: usize, ours: &[i32; 36]) -> i32 {
    ours[idx]
}

/// Compute material imbalance bonus for one color using the quadratic polynomial.
fn imbalance_for(color: Color, counts: &[i32; 6], them: &[i32; 6]) -> (i32, i32) {
    let p = crate::eval::params::get_params();
    let mut mg = 0i32;
    let mut eg = 0i32;

    for pt1 in 0..6 {
        let c1 = counts[pt1];
        if c1 == 0 { continue; }
        let mut v_mg = 0i32;
        let mut v_eg = 0i32;
        for pt2 in 0..=pt1 {
            let idx = pt1 * 6 + pt2;
            v_mg += qo(idx, &p.QUADRATIC_OURS_MG) * counts[pt2]
                  + qo(idx, &p.QUADRATIC_THEIRS_MG) * them[pt2];
            v_eg += qo(idx, &p.QUADRATIC_OURS_EG) * counts[pt2]
                  + qo(idx, &p.QUADRATIC_THEIRS_EG) * them[pt2];
        }
        mg += c1 * v_mg;
        eg += c1 * v_eg;
    }

    (mg, eg)
}

pub(in crate::eval) fn material_imbalance(board: &Board) -> (i32, i32) {
    let wc = piece_counts(board, 0);
    let bc = piece_counts(board, 1);
    let (w_mg, w_eg) = imbalance_for(Color::White, &wc, &bc);
    let (b_mg, b_eg) = imbalance_for(Color::Black, &bc, &wc);
    ((w_mg - b_mg) / 16, (w_eg - b_eg) / 16)
}
