use super::*;
// ============================================================
// King safety — quadratic danger formula
// mg_penalty = max(danger, 0)² / DIVISOR_MG
// eg_penalty = max(danger, 0) / DIVISOR_EG
//
// Spec: docs/superpowers/specs/2026-07-13-boa-hce-eval-design.md Section 3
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
        if king_sq == NO_SQUARE {
            continue;
        }

        let king_file = sq_file(king_sq);
        let king_rank = sq_rank(king_sq);
        let king_zone = ctx.atk.king[king_sq as usize] | bb(king_sq);
        let occ = board.occ_all;

        let our_pawn_attacks = if color == Color::White {
            pawn_attacks_white(board.pieces[ci][PieceType::Pawn as usize])
        } else {
            pawn_attacks_black(board.pieces[ci][PieceType::Pawn as usize])
        };
        let their_pawn_attacks = if color == Color::White {
            pawn_attacks_black(board.pieces[ti][PieceType::Pawn as usize])
        } else {
            pawn_attacks_white(board.pieces[ti][PieceType::Pawn as usize])
        };

        let enemy_is_safe = |sq: Square| -> bool {
            let sq_bb = bb(sq);
            if their_pawn_attacks & sq_bb != 0 {
                return true;
            }
            if our_pawn_attacks & sq_bb != 0 {
                return false;
            }
            true
        };

        // ---- Shelter ----
        let mut shelter_mg = 0i32;
        for file_offset in -1i32..=1i32 {
            let f = king_file as i32 + file_offset;
            if !(0..=7).contains(&f) {
                continue;
            }
            let file_bb = BB_FILES[f as usize];
            let edge_dist = if f <= 1 || f >= 6 {
                0
            } else if f == 2 || f == 5 {
                1
            } else {
                2
            };
            let our_pawns_on_file = board.pieces[ci][PieceType::Pawn as usize] & file_bb;
            let shelter_rank: usize = if our_pawns_on_file != 0 {
                let pawn_rank = if color == Color::White {
                    sq_rank(our_pawns_on_file.trailing_zeros() as u8)
                } else {
                    sq_rank(63 - our_pawns_on_file.leading_zeros() as u8)
                };
                (king_rank as i32 - pawn_rank as i32).unsigned_abs() as usize
            } else {
                7
            };
            let s_idx = edge_dist * 8 + shelter_rank.min(7);
            shelter_mg += p.KS_SHELTER_MG[s_idx];
        }
        mg += sign * shelter_mg;

        // ---- Attack units and checks ----
        let mut attack_units = 0i32;
        let mut safe_checks = [0i32; 4];
        let mut unsafe_checks = [0i32; 4];
        let attack_weights = [
            p.KS_ATTACK_KNIGHT,
            p.KS_ATTACK_BISHOP,
            p.KS_ATTACK_ROOK,
            p.KS_ATTACK_QUEEN,
        ];
        let safe_check_weights = [
            p.KS_SAFE_CHECK_KNIGHT,
            p.KS_SAFE_CHECK_BISHOP,
            p.KS_SAFE_CHECK_ROOK,
            p.KS_SAFE_CHECK_QUEEN,
        ];
        let unsafe_check_weights = [
            p.KS_UNSAFE_CHECK_KNIGHT,
            p.KS_UNSAFE_CHECK_BISHOP,
            p.KS_UNSAFE_CHECK_ROOK,
            p.KS_UNSAFE_CHECK_QUEEN,
        ];

        let count_atks = |atk: Bb, weight: i32| -> i32 {
            let mut u = 0;
            if atk & king_zone != 0 {
                u += weight;
            }
            let outer = {
                let mut outer_bb = 0u64;
                let mut zone = king_zone;
                while zone != 0 {
                    let s = bb_pop_lsb(&mut zone);
                    outer_bb |= ctx.atk.king[s as usize];
                }
                outer_bb & !king_zone
            };
            if atk & outer != 0 {
                u += weight / 2;
            }
            u
        };

        // Knights
        let mut pieces = board.pieces[ti][PieceType::Knight as usize];
        while pieces != 0 {
            let sq = bb_pop_lsb(&mut pieces);
            let atk = ctx.atk.knight[sq as usize];
            let weight = if enemy_is_safe(sq) {
                attack_weights[0]
            } else {
                attack_weights[0] / 2
            };
            attack_units += count_atks(atk, weight);
            if atk & bb(king_sq) != 0 {
                if enemy_is_safe(sq) {
                    safe_checks[0] += 1;
                } else {
                    unsafe_checks[0] += 1;
                }
            }
        }
        // Bishops
        pieces = board.pieces[ti][PieceType::Bishop as usize];
        while pieces != 0 {
            let sq = bb_pop_lsb(&mut pieces);
            let atk = ctx.atk.bishop_attacks(sq, occ);
            let weight = if enemy_is_safe(sq) {
                attack_weights[1]
            } else {
                attack_weights[1] / 2
            };
            attack_units += count_atks(atk, weight);
            if atk & bb(king_sq) != 0 {
                if enemy_is_safe(sq) {
                    safe_checks[1] += 1;
                } else {
                    unsafe_checks[1] += 1;
                }
            }
        }
        // Rooks
        pieces = board.pieces[ti][PieceType::Rook as usize];
        while pieces != 0 {
            let sq = bb_pop_lsb(&mut pieces);
            let atk = ctx.atk.rook_attacks(sq, occ);
            let weight = if enemy_is_safe(sq) {
                attack_weights[2]
            } else {
                attack_weights[2] / 2
            };
            attack_units += count_atks(atk, weight);
            if atk & bb(king_sq) != 0 {
                if enemy_is_safe(sq) {
                    safe_checks[2] += 1;
                } else {
                    unsafe_checks[2] += 1;
                }
            }
        }
        // Queens
        pieces = board.pieces[ti][PieceType::Queen as usize];
        while pieces != 0 {
            let sq = bb_pop_lsb(&mut pieces);
            let atk = ctx.atk.queen_attacks(sq, occ);
            let weight = if enemy_is_safe(sq) {
                attack_weights[3]
            } else {
                attack_weights[3] / 2
            };
            attack_units += count_atks(atk, weight);
            if atk & bb(king_sq) != 0 {
                if enemy_is_safe(sq) {
                    safe_checks[3] += 1;
                } else {
                    unsafe_checks[3] += 1;
                }
            }
        }

        // No attackers? Only shelter + centralization.
        let total_checks: i32 = safe_checks.iter().sum::<i32>() + unsafe_checks.iter().sum::<i32>();
        if attack_units == 0 && total_checks == 0 {
            let cd = (3 - king_file as i32)
                .abs()
                .min((4 - king_file as i32).abs())
                + (3 - king_rank as i32)
                    .abs()
                    .min((4 - king_rank as i32).abs());
            eg += sign * (3 - cd).max(0) * p.KING_CENTRALIZATION_EG;
            continue;
        }

        // ---- Assemble danger ----
        let mut danger_mg = attack_units;
        for i in 0..4 {
            danger_mg += safe_checks[i] * safe_check_weights[i];
            danger_mg += unsafe_checks[i] * unsafe_check_weights[i];
        }

        // Open file near king
        let their_majors = board.pieces[ti][PieceType::Rook as usize]
            | board.pieces[ti][PieceType::Queen as usize];
        if their_majors != 0 {
            for fo in -1i32..=1i32 {
                let fv = king_file as i32 + fo;
                if (0..=7).contains(&fv)
                    && board.pieces[ci][PieceType::Pawn as usize] & BB_FILES[fv as usize] == 0
                {
                    danger_mg += p.KS_OPEN_FILE_MG;
                }
            }
        }

        // Queenless reduction
        if board.pieces[ti][PieceType::Queen as usize] == 0 {
            danger_mg -= p.KS_QUEENLESS_REDUCTION_MG;
        }

        danger_mg += p.KS_CONSTANT_MG;

        // Quadratic MG, linear EG
        let mg_penalty = if danger_mg > 0 {
            danger_mg * danger_mg / 512
        } else {
            0
        };
        let eg_penalty = if danger_mg > 0 {
            danger_mg / 64
        } else {
            0
        };

        mg -= sign * mg_penalty;
        eg -= sign * eg_penalty;

        // Centralization
        let cd = (3 - king_file as i32)
            .abs()
            .min((4 - king_file as i32).abs())
            + (3 - king_rank as i32)
                .abs()
                .min((4 - king_rank as i32).abs());
        eg += sign * (3 - cd).max(0) * p.KING_CENTRALIZATION_EG;
    }

    (mg, eg)
}

pub(in crate::eval) fn chebyshev_distance(a: Square, b: Square) -> u8 {
    let df = (sq_file(a) as i8 - sq_file(b) as i8).unsigned_abs();
    let dr = (sq_rank(a) as i8 - sq_rank(b) as i8).unsigned_abs();
    df.max(dr)
}
