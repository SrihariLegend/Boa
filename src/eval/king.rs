use super::*;
// ============================================================
// King safety — quadratic danger formula
//
// Based on patterns from Stockfish 16, Stash, and Ethereal:
//   mg_penalty = max(danger.mg, 0)² / DIVISOR_MG
//   eg_penalty = max(danger.eg, 0) / DIVISOR_EG
// ============================================================

pub(in crate::eval) fn king_safety(board: &Board, ctx: &EvalContext) -> (i32, i32) {
    let p = crate::eval::params::get_params();
    let mut mg = 0i32;
    let mut eg = 0i32;

    for &color in &[Color::White, Color::Black] {
        let sign = if color == Color::White { 1 } else { -1 };
        let ci = color as usize;
        let ti = color.flip() as usize;
        let king_sq = board.king_sq[ci];
        if king_sq == NO_SQUARE { continue; }

        let king_file = sq_file(king_sq);
        let king_rank = sq_rank(king_sq);
        let king_zone = ctx.atk.king[king_sq as usize] | bb(king_sq);
        let occ = board.occ_all;

        // ---- 1. Pawn shelter (3 files × 8 ranks) ----
        let mut shelter_mg = 0i32;
        let mut shelter_eg = 0i32;
        for file_offset in -1i32..=1i32 {
            let f = king_file as i32 + file_offset;
            if !(0..=7).contains(&f) { continue; }
            let file_bb = BB_FILES[f as usize];
            let edge_dist = if f == 0 || f == 7 { 0 }
                           else if f == 1 || f == 6 { 1 }
                           else { 2 };

            let our_pawns_on_file = board.pieces[ci][PieceType::Pawn as usize] & file_bb;
            let shelter_rank = if our_pawns_on_file != 0 {
                if color == Color::White {
                    sq_rank(our_pawns_on_file.trailing_zeros() as u8) as usize
                } else {
                    sq_rank(63 - our_pawns_on_file.leading_zeros() as u8) as usize
                }
            } else { 7 }; // 7 means "no pawn"

            let s_idx = edge_dist * 8 + shelter_rank;
            shelter_mg += p.KS_SHELTER_MG[s_idx];
            shelter_eg += p.KS_SHELTER_EG[s_idx];

            // Storm: enemy pawns on this file
            let their_pawns_on_file = board.pieces[ti][PieceType::Pawn as usize] & file_bb;
            if their_pawns_on_file != 0 {
                let storm_rank = if color == Color::White {
                    sq_rank(their_pawns_on_file.trailing_zeros() as u8) as usize
                } else {
                    sq_rank(63 - their_pawns_on_file.leading_zeros() as u8) as usize
                };
                let st_idx = edge_dist * 8 + storm_rank;
                shelter_mg += p.KS_STORM_MG[st_idx];
                shelter_eg += p.KS_STORM_EG[st_idx];
            }
        }
        // ---- 2. Attack units ----
        let mut attack_units = 0i32;
        let mut _attack_count = 0i32;
        let mut unsafe_checks = 0i32;
        let mut safe_checks_n = 0i32;
        let mut safe_checks_b = 0i32;
        let mut safe_checks_r = 0i32;
        let mut safe_checks_q = 0i32;

        // Helper: is a checking square "safe"?
        let is_safe_for = |sq: Square, _them_ci: usize| -> bool {
            let sq_bb = bb(sq);
            // Check if defended by our pawns
            if color == Color::White {
                pawn_attacks_white(board.pieces[ci][PieceType::Pawn as usize]) & sq_bb != 0
            } else {
                pawn_attacks_black(board.pieces[ci][PieceType::Pawn as usize]) & sq_bb != 0
            }
        };

        // Knight attacks on king zone
        let mut their_knights = board.pieces[ti][PieceType::Knight as usize];
        while their_knights != 0 {
            let sq = bb_pop_lsb(&mut their_knights);
            let atk = ctx.atk.knight[sq as usize];
            if atk & king_zone != 0 {
                attack_units += p.KS_ATTACK_KNIGHT;
                _attack_count += 1;
            }
            // Knight checking the king?
            if atk & bb(king_sq) != 0 {
                if is_safe_for(sq, ti) {
                    safe_checks_n += 1;
                } else {
                    unsafe_checks += 1;
                }
            }
        }

        // Bishop attacks
        let mut their_bishops = board.pieces[ti][PieceType::Bishop as usize];
        while their_bishops != 0 {
            let sq = bb_pop_lsb(&mut their_bishops);
            let atk = ctx.atk.bishop_attacks(sq, occ);
            if atk & king_zone != 0 {
                attack_units += p.KS_ATTACK_BISHOP;
                _attack_count += 1;
            }
            if atk & bb(king_sq) != 0 {
                if is_safe_for(sq, ti) {
                    safe_checks_b += 1;
                } else {
                    unsafe_checks += 1;
                }
            }
        }

        // Rook attacks
        let mut their_rooks = board.pieces[ti][PieceType::Rook as usize];
        while their_rooks != 0 {
            let sq = bb_pop_lsb(&mut their_rooks);
            let atk = ctx.atk.rook_attacks(sq, occ);
            if atk & king_zone != 0 {
                attack_units += p.KS_ATTACK_ROOK;
                _attack_count += 1;
            }
            if atk & bb(king_sq) != 0 {
                if is_safe_for(sq, ti) {
                    safe_checks_r += 1;
                } else {
                    unsafe_checks += 1;
                }
            }
        }

        // Queen attacks
        let mut their_queens = board.pieces[ti][PieceType::Queen as usize];
        while their_queens != 0 {
            let sq = bb_pop_lsb(&mut their_queens);
            let atk = ctx.atk.queen_attacks(sq, occ);
            if atk & king_zone != 0 {
                attack_units += p.KS_ATTACK_QUEEN;
                _attack_count += 1;
            }
            if atk & bb(king_sq) != 0 {
                if is_safe_for(sq, ti) {
                    safe_checks_q += 1;
                } else {
                    unsafe_checks += 1;
                }
            }
        }

        // ---- 3. Assemble danger ----
        let mut danger_mg = attack_units;

        // Safe check bonuses (doubled vs unsafe)
        danger_mg += safe_checks_n * p.KS_CHECK_KNIGHT * 2;
        danger_mg += safe_checks_b * p.KS_CHECK_BISHOP * 2;
        danger_mg += safe_checks_r * p.KS_CHECK_ROOK * 2;
        danger_mg += safe_checks_q * p.KS_CHECK_QUEEN * 2;

        // Unsafe checks
        danger_mg += unsafe_checks * p.KS_CHECK_KNIGHT;  // rough average

        // ---- 4. Flank attacks ----
        // KingFlank: 4 files starting from king's file, limited to files 2-5
        let flank_files = if king_file <= 3 {
            BB_FILE_C | BB_FILE_D | BB_FILE_E | BB_FILE_F
        } else {
            BB_FILE_C | BB_FILE_D | BB_FILE_E | BB_FILE_F
        };
        let _flank_zone = flank_files & (BB_RANK_1 | BB_RANK_2 | BB_RANK_3 | BB_RANK_4);
        let flank_attacks = (ctx.atk.king[king_sq as usize] /* simplified — count enemy pieces in flank */ ).count_ones() as i32;

        danger_mg += flank_attacks * p.KS_FLANK_ATTACK_MG;

        // ---- 5. Open file near king ----
        let their_majors = board.pieces[ti][PieceType::Rook as usize]
                         | board.pieces[ti][PieceType::Queen as usize];
        if their_majors != 0 {
            for file_offset in -1i32..=1i32 {
                let f = king_file as i32 + file_offset;
                if (0..=7).contains(&f) {
                    let file_bb = BB_FILES[f as usize];
                    if board.pieces[ci][PieceType::Pawn as usize] & file_bb == 0 {
                        danger_mg += p.KS_OPEN_FILE_MG;
                    }
                }
            }
        }

        // ---- 6. Queenless reduction ----
        if board.pieces[ti][PieceType::Queen as usize] == 0 {
            danger_mg -= p.KS_QUEENLESS_REDUCTION_MG;
        }

        // ---- 7. Constant ----
        danger_mg += p.KS_CONSTANT_MG;
        let danger_eg = danger_mg / 4 + p.KS_CONSTANT_EG; // rough EG estimate

        // Apply shelter (computed above) and early-return if no attackers
        mg += sign * shelter_mg;
        eg += sign * shelter_eg;

        // No attackers = no king danger. Apply shelter + centralization only.
        if attack_units == 0 {
            let center_dist = (3 - king_file as i32).abs().min((4 - king_file as i32).abs())
                            + (3 - king_rank as i32).abs().min((4 - king_rank as i32).abs());
            eg += sign * (3 - center_dist).max(0) * p.KING_CENTRALIZATION_EG;
            continue;
        }

        // ---- 8. Quadratic MG, linear EG ----
        let mg_penalty = if danger_mg > 0 {
            danger_mg * danger_mg / p.KS_DANGER_DIVISOR_MG
        } else {
            0
        };
        let eg_penalty = if danger_eg > 0 {
            danger_eg / p.KS_DANGER_DIVISOR_EG
        } else {
            0
        };

        // King safety reduces the score (makes it worse for the side being attacked)
        mg -= sign * mg_penalty;
        eg -= sign * eg_penalty;

        // ---- 9. King centralization (endgame) ----
        let center_dist = (3 - king_file as i32).abs().min((4 - king_file as i32).abs())
                        + (3 - king_rank as i32).abs().min((4 - king_rank as i32).abs());
        eg += sign * (3 - center_dist).max(0) * p.KING_CENTRALIZATION_EG;
    }

    (mg, eg)
}

/// Chebyshev (king) distance between two squares
pub(in crate::eval) fn chebyshev_distance(a: Square, b: Square) -> u8 {
    let df = (sq_file(a) as i8 - sq_file(b) as i8).unsigned_abs();
    let dr = (sq_rank(a) as i8 - sq_rank(b) as i8).unsigned_abs();
    df.max(dr)
}

