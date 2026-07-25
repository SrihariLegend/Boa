use super::*;
// ============================================================
// Mobility and piece activity evaluation
// Uses non-linear lookup tables from EvalParams.
// ============================================================

/// Rook file bonus.
pub(in crate::eval) fn rook_file_bonus(file_bb: Bb, our_pawns: Bb, their_pawns: Bb) -> (i32, i32) {
    let p = crate::eval::params::get_params();
    if our_pawns & file_bb != 0 {
        return (0, 0);
    }
    if their_pawns & file_bb == 0 {
        (p.ROOK_OPEN_FILE_BONUS_MG, p.ROOK_OPEN_FILE_BONUS_EG)
    } else {
        (
            p.ROOK_SEMI_OPEN_FILE_BONUS_MG,
            p.ROOK_SEMI_OPEN_FILE_BONUS_EG,
        )
    }
}

pub(in crate::eval) fn mobility_and_activity(board: &Board, ctx: &EvalContext) -> (i32, i32) {
    let mut mg = 0i32;
    let mut eg = 0i32;
    let p = crate::eval::params::get_params();

    for &color in &[Color::White, Color::Black] {
        let sign = if color == Color::White { 1 } else { -1 };
        let ci = color as usize;
        let occ = board.occ_all;
        let our_occ = board.occ[ci];

        let their_pawn_attacks = if color == Color::White {
            pawn_attacks_black(board.pieces[Color::Black as usize][PieceType::Pawn as usize])
        } else {
            pawn_attacks_white(board.pieces[Color::White as usize][PieceType::Pawn as usize])
        };

        // Knights
        let mut knights = board.pieces[ci][PieceType::Knight as usize];
        while knights != 0 {
            let sq = bb_pop_lsb(&mut knights);
            let atk = ctx.atk.knight[sq as usize];
            let mob = (atk & !our_occ & !their_pawn_attacks).count_ones() as usize;
            let mob = mob.min(8);
            mg += sign * p.KNIGHT_MOBILITY_MG[mob];
            eg += sign * p.KNIGHT_MOBILITY_EG[mob];
            mg += sign * outpost_bonus(sq, color, their_pawn_attacks, board, true);
        }

        // Bishops
        let mut bishops = board.pieces[ci][PieceType::Bishop as usize];
        while bishops != 0 {
            let sq = bb_pop_lsb(&mut bishops);
            let atk = ctx.atk.bishop_attacks(sq, occ);
            let mob = (atk & !our_occ & !their_pawn_attacks).count_ones() as usize;
            let mob = mob.min(13);
            mg += sign * p.BISHOP_MOBILITY_MG[mob];
            eg += sign * p.BISHOP_MOBILITY_EG[mob];
            mg += sign * outpost_bonus(sq, color, their_pawn_attacks, board, false);

            // Bishop same-color pawn penalty (synthesis §10.4: keep)
            let our_pawns_b = board.pieces[ci][PieceType::Pawn as usize];
            let is_light = (bb(sq) & BB_LIGHT_SQUARES) != 0;
            let same_color_pawns = if is_light {
                (our_pawns_b & BB_LIGHT_SQUARES).count_ones() as i32
            } else {
                (our_pawns_b & BB_DARK_SQUARES).count_ones() as i32
            };
            mg += sign * same_color_pawns * p.BISHOP_PAWNS_SAME_COLOR_MG;
            eg += sign * same_color_pawns * p.BISHOP_PAWNS_SAME_COLOR_EG;
        }

        // Bishop pair
        if board.pieces[ci][PieceType::Bishop as usize].count_ones() >= 2 {
            mg += sign * p.BISHOP_PAIR_BONUS_MG;
            eg += sign * p.BISHOP_PAIR_BONUS_EG;
        }

        // Rooks
        let mut rooks = board.pieces[ci][PieceType::Rook as usize];
        while rooks != 0 {
            let sq = bb_pop_lsb(&mut rooks);
            let atk = ctx.atk.rook_attacks(sq, occ);
            let mob = (atk & !our_occ & !their_pawn_attacks).count_ones() as usize;
            let mob = mob.min(14);
            mg += sign * p.ROOK_MOBILITY_MG[mob];
            eg += sign * p.ROOK_MOBILITY_EG[mob];

            let file_bb = BB_FILES[sq_file(sq) as usize];
            let our_pawns_f = board.pieces[ci][PieceType::Pawn as usize];
            let their_pawns_f = board.pieces[color.flip() as usize][PieceType::Pawn as usize];
            let (rk_mg, rk_eg) = rook_file_bonus(file_bb, our_pawns_f, their_pawns_f);
            mg += sign * rk_mg;
            eg += sign * rk_eg;

            let seventh_rank = if color == Color::White {
                BB_RANK_7
            } else {
                BB_RANK_2
            };
            if bb(sq) & seventh_rank != 0 {
                mg += sign * p.ROOK_ON_SEVENTH_BONUS_MG;
                eg += sign * p.ROOK_ON_SEVENTH_BONUS_EG;
            }

            // Trapped rook penalty
            if mob <= 4 {
                let rank = sq_rank(sq);
                let file = sq_file(sq);
                let base_rank = if color == Color::White { 0 } else { 7 };
                if rank == base_rank || rank == base_rank + 1 {
                    let king_sq = board.king_sq[ci];
                    if king_sq != NO_SQUARE {
                        let k_file = sq_file(king_sq);
                        if (file < k_file && k_file < 4) || (file > k_file && k_file > 3) {
                            mg += sign * p.TRAPPED_ROOK_PENALTY_MG;
                            eg += sign * p.TRAPPED_ROOK_PENALTY_EG;
                        }
                    }
                }
            }

            // Rook X-ray Queen
            let enemy_queens = board.pieces[color.flip() as usize][PieceType::Queen as usize];
            if enemy_queens != 0 {
                let pseudo_atk = ctx.atk.rook_attacks(sq, 0);
                if (pseudo_atk & enemy_queens) != 0 {
                    mg += sign * p.ROOK_XRAY_QUEEN_BONUS_MG;
                    eg += sign * p.ROOK_XRAY_QUEEN_BONUS_EG;
                }
            }
        }

        // Queens
        let mut queens = board.pieces[ci][PieceType::Queen as usize];
        while queens != 0 {
            let sq = bb_pop_lsb(&mut queens);
            let atk = ctx.atk.queen_attacks(sq, occ);
            let mob = (atk & !our_occ & !their_pawn_attacks).count_ones() as usize;
            let mob = mob.min(27);
            mg += sign * p.QUEEN_MOBILITY_MG[mob];
            eg += sign * p.QUEEN_MOBILITY_EG[mob];
        }
    }

    (mg, eg)
}

pub(in crate::eval) fn outpost_bonus(
    sq: Square,
    color: Color,
    their_pawn_attacks: Bb,
    board: &Board,
    is_knight: bool,
) -> i32 {
    let p = crate::eval::params::get_params();
    if bb(sq) & their_pawn_attacks != 0 {
        return 0;
    }
    let r = sq_rank(sq);
    let in_outpost_zone = if color == Color::White {
        (3..=5).contains(&r)
    } else {
        (2..=4).contains(&r)
    };
    if !in_outpost_zone {
        return 0;
    }
    let file = sq_file(sq);
    let adj_files = (if file > 0 {
        BB_FILES[(file - 1) as usize]
    } else {
        0
    }) | (if file < 7 {
        BB_FILES[(file + 1) as usize]
    } else {
        0
    });
    let their_pawns = board.pieces[color.flip() as usize][PieceType::Pawn as usize];
    let is_true_outpost = if color == Color::White {
        let mask = ranks_behind_inclusive(Color::Black, r, adj_files);
        their_pawns & mask == 0
    } else {
        let mask = ranks_behind_inclusive(Color::White, r, adj_files);
        their_pawns & mask == 0
    };
    if !is_true_outpost {
        return 0;
    }
    let our_pawn_attacks = if color == Color::White {
        pawn_attacks_white(board.pieces[color as usize][PieceType::Pawn as usize])
    } else {
        pawn_attacks_black(board.pieces[color as usize][PieceType::Pawn as usize])
    };
    if our_pawn_attacks & bb(sq) != 0 {
        if is_knight {
            p.OUTPOST_SUPPORTED
        } else {
            p.BISHOP_OUTPOST_SUPPORTED
        }
    } else {
        if is_knight {
            p.OUTPOST_UNSUPPORTED
        } else {
            p.BISHOP_OUTPOST_UNSUPPORTED
        }
    }
}

pub(crate) fn side_mobility(board: &Board, ctx: &EvalContext, color: Color) -> u32 {
    let ci = color as usize;
    let oi = color.flip() as usize;
    let occ = board.occ_all;
    let our_occ = board.occ[ci];
    let mut mobility = 0u32;

    // Pawns
    let pawns = board.pieces[ci][PieceType::Pawn as usize];
    if color == Color::White {
        mobility += ((pawns << 8) & !occ).count_ones();
        mobility += (((pawns << 8) & !occ & BB_RANK_3) << 8 & !occ).count_ones();
        mobility += ((pawns << 9) & !BB_FILE_A & board.occ[oi]).count_ones();
        mobility += ((pawns << 7) & !BB_FILE_H & board.occ[oi]).count_ones();
    } else {
        mobility += ((pawns >> 8) & !occ).count_ones();
        mobility += (((pawns >> 8) & !occ & BB_RANK_6) >> 8 & !occ).count_ones();
        mobility += ((pawns >> 7) & !BB_FILE_A & board.occ[oi]).count_ones();
        mobility += ((pawns >> 9) & !BB_FILE_H & board.occ[oi]).count_ones();
    }

    // Knights
    let mut knights = board.pieces[ci][PieceType::Knight as usize];
    while knights != 0 {
        let sq = bb_pop_lsb(&mut knights);
        mobility += (ctx.atk.knight[sq as usize] & !our_occ).count_ones();
    }
    // Bishops
    let mut bishops = board.pieces[ci][PieceType::Bishop as usize];
    while bishops != 0 {
        let sq = bb_pop_lsb(&mut bishops);
        mobility += (ctx.atk.bishop_attacks(sq, occ) & !our_occ).count_ones();
    }
    // Rooks
    let mut rooks = board.pieces[ci][PieceType::Rook as usize];
    while rooks != 0 {
        let sq = bb_pop_lsb(&mut rooks);
        mobility += (ctx.atk.rook_attacks(sq, occ) & !our_occ).count_ones();
    }
    // Queens
    let mut queens = board.pieces[ci][PieceType::Queen as usize];
    while queens != 0 {
        let sq = bb_pop_lsb(&mut queens);
        mobility += (ctx.atk.queen_attacks(sq, occ) & !our_occ).count_ones();
    }
    // King
    let king_sq = board.king_sq[ci];
    if king_sq != NO_SQUARE {
        mobility += (ctx.atk.king[king_sq as usize] & !our_occ).count_ones();
    }
    mobility
}
