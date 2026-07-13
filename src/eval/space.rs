use super::*;

// ============================================================
// Section 8: Space
// ============================================================

pub(in crate::eval) fn space(board: &Board, _ctx: &EvalContext) -> (i32, i32) {
    let mut mg = 0i32;
    let mut eg = 0i32;

    // Space is evaluated by counting the number of central squares behind our pawns
    // that are controlled by us and not attacked by enemy pawns.

    // Center = C3..F6
    let center_mask = (BB_FILE_C | BB_FILE_D | BB_FILE_E | BB_FILE_F) 
        & (BB_RANK_3 | BB_RANK_4 | BB_RANK_5 | BB_RANK_6);

    for &color in &[Color::White, Color::Black] {
        let sign = if color == Color::White { 1 } else { -1 };
        
        let their_pawn_attacks = if color == Color::White {
            pawn_attacks_black(board.pieces[Color::Black as usize][PieceType::Pawn as usize])
        } else {
            pawn_attacks_white(board.pieces[Color::White as usize][PieceType::Pawn as usize])
        };

        let our_pawns = board.pieces[color as usize][PieceType::Pawn as usize];
        let blocked_by_own_pawns = our_pawns;
        
        let space_area = if color == Color::White {
            let behind_pawns = !ranks_ahead(Color::White, 5, 0xFFFFFFFFFFFFFFFF); // Behind rank 5
            center_mask & behind_pawns
        } else {
            let behind_pawns = !ranks_ahead(Color::Black, 2, 0xFFFFFFFFFFFFFFFF); // Behind rank 4
            center_mask & behind_pawns
        };

        // We use safe mobility of our pieces as an approximation of space control.
        let safe_squares = space_area & !their_pawn_attacks & !blocked_by_own_pawns;
        let mut space_score = 0;
        
        // Count safe central squares
        space_score += safe_squares.count_ones() as i32 * (crate::eval::params::get_params().SPACE_BONUS_PER_SQUARE_MG);

        mg += sign * space_score;
        eg += 0; // Space is generally less important in the endgame, often 0 or negative.
    }

    (mg, eg)
}
