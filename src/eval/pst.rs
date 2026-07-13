use super::*;
// ============================================================
// Piece-square tables — file-symmetric (32 entries per piece)
//
// Index: rank * 4 + min(file, 7 - file)
// Files e-h are mirrored from a-d at access time.
// Values stored in crate::eval::params::EvalParams.
// ============================================================

/// Get the file-symmetric PSQT index for a square.
/// Files a-d map to 0-3 directly.  Files e-h mirror to 3-0.
#[inline(always)]
fn psqt_index(sq: Square) -> usize {
    let rank = sq_rank(sq);
    let file = sq_file(sq);
    let sym_file = if file < 4 { file } else { 7 - file };
    (rank as usize) * 4 + (sym_file as usize)
}

pub(in crate::eval) fn pst_value(pt: PieceType, sq: Square, color: Color) -> (i32, i32) {
    let idx = if color == Color::White {
        psqt_index(sq)
    } else {
        // Flip rank for black's perspective
        let r = 7 - sq_rank(sq);
        let f = sq_file(sq);
        let sf = if f < 4 { f } else { 7 - f };
        (r as usize) * 4 + (sf as usize)
    };
    let p = crate::eval::params::get_params();
    match pt {
        PieceType::Pawn   => (p.PST_PAWN_MG[idx],   p.PST_PAWN_EG[idx]),
        PieceType::Knight => (p.PST_KNIGHT_MG[idx], p.PST_KNIGHT_EG[idx]),
        PieceType::Bishop => (p.PST_BISHOP_MG[idx], p.PST_BISHOP_EG[idx]),
        PieceType::Rook   => (p.PST_ROOK_MG[idx],   p.PST_ROOK_EG[idx]),
        PieceType::Queen  => (p.PST_QUEEN_MG[idx],  p.PST_QUEEN_EG[idx]),
        PieceType::King   => (p.PST_KING_MG[idx],   p.PST_KING_EG[idx]),
        PieceType::None   => (0, 0),
    }
}
