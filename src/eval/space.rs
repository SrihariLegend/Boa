use super::*;

// ============================================================
// Space Evaluation
// Rewards controlling the center of the board with pawns and 
// pieces safely stationed behind those pawns.
// This prevents the "Hypermodern Squeeze Bug" where the engine
// pushes h4/a4 endlessly just to inflate Rook mobility.
// ============================================================

pub(in crate::eval) fn space(board: &Board, _ctx: &EvalContext) -> (i32, i32) {
    let p = crate::eval::params::get_params();

    // Space is only relevant in closed or semi-closed positions.
    let white_pawns = board.pieces[Color::White as usize][PieceType::Pawn as usize];
    let black_pawns = board.pieces[Color::Black as usize][PieceType::Pawn as usize];
    let total_pawns = (white_pawns | black_pawns).count_ones();
    
    if total_pawns < 8 {
        return (0, 0); // Open game, space doesn't matter
    }

    let center_files = 0x0000_3C3C_3C3C_0000u64; // Files c, d, e, f

    // White cares about space on ranks 2,3,4,5
    let white_space_mask = center_files & 0x0000_003C_3C3C_3C00u64;
    // Black cares about space on ranks 4,5,6,7
    let black_space_mask = center_files & 0x003C_3C3C_3C00_0000u64;

    let w_pawn_attacks = crate::movegen::pawn_attacks_white(white_pawns);
    let b_pawn_attacks = crate::movegen::pawn_attacks_black(black_pawns);

    // Safe space is squares on our side of the board NOT attacked by enemy pawns, 
    // and NOT blocked by our own pawns.
    let w_space_sqs = white_space_mask & !b_pawn_attacks & !white_pawns;
    let b_space_sqs = black_space_mask & !w_pawn_attacks & !black_pawns;

    let w_space = w_space_sqs.count_ones() as i32;
    let b_space = b_space_sqs.count_ones() as i32;

    // Space is much more valuable when there are many pieces on the board to restrict
    let w_pieces = (board.occ[Color::White as usize] & !white_pawns).count_ones() as i32;
    let b_pieces = (board.occ[Color::Black as usize] & !black_pawns).count_ones() as i32;

    let w_score = w_space * w_pieces;
    let b_score = b_space * b_pieces;

    let mg = (w_score - b_score) * p.SPACE_WEIGHT_MG;
    let eg = (w_score - b_score) * p.SPACE_WEIGHT_EG;

    (mg, eg)
}
