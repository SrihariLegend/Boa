use super::*;
// ============================================================
// Threats — per-victim tables (attacker × victim)
// ============================================================

pub(in crate::eval) fn threats(board: &Board, ctx: &EvalContext) -> (i32, i32) {
    let p = crate::eval::params::get_params();
    let mut mg = 0i32;
    let mut eg = 0i32;

    let white_pawns = board.pieces[Color::White as usize][PieceType::Pawn as usize];
    let black_pawns = board.pieces[Color::Black as usize][PieceType::Pawn as usize];
    let white_pawn_attacks = pawn_attacks_white(white_pawns);
    let black_pawn_attacks = pawn_attacks_black(black_pawns);

    for &color in &[Color::White, Color::Black] {
        let sign = if color == Color::White { 1 } else { -1 };
        let ci = color as usize;
        let ti = color.flip() as usize;

        let our_pawn_attacks = if color == Color::White {
            white_pawn_attacks
        } else {
            black_pawn_attacks
        };
        let their_pawn_attacks = if color == Color::Black {
            white_pawn_attacks
        } else {
            black_pawn_attacks
        };
        let occ = board.occ_all;

        let their_pieces = board.pieces[ti][PieceType::Knight as usize]
            | board.pieces[ti][PieceType::Bishop as usize]
            | board.pieces[ti][PieceType::Rook as usize]
            | board.pieces[ti][PieceType::Queen as usize];

        // 1. Pawn threats on enemy pieces
        let mut pawn_threats = our_pawn_attacks & their_pieces;
        while pawn_threats != 0 {
            let tsq = bb_pop_lsb(&mut pawn_threats);
            let victim = piece_type(board.sq_piece[tsq as usize]);
            let idx = victim_to_threat_idx(victim);
            mg += sign * p.THREAT_BY_PAWN_MG[idx];
            eg += sign * p.THREAT_BY_PAWN_EG[idx];
        }

        // 2. Pawn push threats
        let our_pawns = board.pieces[ci][PieceType::Pawn as usize];
        let pushable = if color == Color::White {
            (our_pawns << 8) & !occ
        } else {
            (our_pawns >> 8) & !occ
        };
        let push_attacks = if color == Color::White {
            pawn_attacks_white(pushable)
        } else {
            pawn_attacks_black(pushable)
        };
        let push_count = (push_attacks & their_pieces).count_ones() as i32;
        mg += sign * push_count * p.THREAT_PAWN_PUSH_MG;
        eg += sign * push_count * p.THREAT_PAWN_PUSH_EG;

        // 3. Minor pieces threatening enemy pieces
        let mut our_minors = board.pieces[ci][PieceType::Knight as usize]
            | board.pieces[ci][PieceType::Bishop as usize];
        while our_minors != 0 {
            let sq = bb_pop_lsb(&mut our_minors);
            if bb(sq) & their_pawn_attacks != 0 {
                continue;
            }
            let pt = piece_type(board.sq_piece[sq as usize]);
            let atk = if pt == PieceType::Knight {
                ctx.atk.knight[sq as usize]
            } else {
                ctx.atk.bishop_attacks(sq, occ)
            };
            let mut threats = atk & their_pieces;
            while threats != 0 {
                let tsq = bb_pop_lsb(&mut threats);
                let victim = piece_type(board.sq_piece[tsq as usize]);
                let idx = victim_to_threat_idx(victim);
                mg += sign * p.THREAT_BY_MINOR_MG[idx];
                eg += sign * p.THREAT_BY_MINOR_EG[idx];
            }
        }

        // 4. Rook threats
        let mut our_rooks = board.pieces[ci][PieceType::Rook as usize];
        while our_rooks != 0 {
            let sq = bb_pop_lsb(&mut our_rooks);
            let atk = ctx.atk.rook_attacks(sq, occ);
            let mut threats = atk & their_pieces;
            while threats != 0 {
                let tsq = bb_pop_lsb(&mut threats);
                let victim = piece_type(board.sq_piece[tsq as usize]);
                let idx = victim_to_threat_idx(victim);
                mg += sign * p.THREAT_BY_ROOK_MG[idx];
                eg += sign * p.THREAT_BY_ROOK_EG[idx];
            }
        }

        // 5. Queen threats
        let mut our_queens = board.pieces[ci][PieceType::Queen as usize];
        while our_queens != 0 {
            let sq = bb_pop_lsb(&mut our_queens);
            let atk = ctx.atk.queen_attacks(sq, occ);
            let mut threats = atk & their_pieces;
            while threats != 0 {
                let tsq = bb_pop_lsb(&mut threats);
                let victim = piece_type(board.sq_piece[tsq as usize]);
                let idx = victim_to_threat_idx(victim);
                mg += sign * p.THREAT_BY_QUEEN_MG[idx];
                eg += sign * p.THREAT_BY_QUEEN_EG[idx];
            }
        }

        // 6. OUR hanging pieces — pieces we have that are attacked by enemy
        // and undefended. Penalize heavily — losing material is bad.
        let our_pieces = board.pieces[ci][PieceType::Knight as usize]
            | board.pieces[ci][PieceType::Bishop as usize]
            | board.pieces[ci][PieceType::Rook as usize]
            | board.pieces[ci][PieceType::Queen as usize];
        let our_undefended = our_pieces
            & !(if color == Color::White {
                white_pawn_attacks
            } else {
                black_pawn_attacks
            });
        // Count enemy non-pawn attacks on our undefended pieces
        let enemy_non_pawn_attacks = {
            let mut atk = 0u64;
            let mut en_pieces = board.pieces[ti][PieceType::Knight as usize];
            while en_pieces != 0 {
                let esq = bb_pop_lsb(&mut en_pieces);
                atk |= ctx.atk.knight[esq as usize];
            }
            let mut eb_pieces = board.pieces[ti][PieceType::Bishop as usize];
            while eb_pieces != 0 {
                let esq = bb_pop_lsb(&mut eb_pieces);
                atk |= ctx.atk.bishop_attacks(esq, occ);
            }
            let mut er_pieces = board.pieces[ti][PieceType::Rook as usize];
            while er_pieces != 0 {
                let esq = bb_pop_lsb(&mut er_pieces);
                atk |= ctx.atk.rook_attacks(esq, occ);
            }
            let mut eq_pieces = board.pieces[ti][PieceType::Queen as usize];
            while eq_pieces != 0 {
                let esq = bb_pop_lsb(&mut eq_pieces);
                atk |= ctx.atk.queen_attacks(esq, occ);
            }
            atk
        };
        let our_hanging = our_undefended & (their_pawn_attacks | enemy_non_pawn_attacks);
        // Use spec-derived hanging piece values
        let mut hang_bb = our_hanging;
        while hang_bb != 0 {
            let tsq = bb_pop_lsb(&mut hang_bb);
            let pt = piece_type(board.sq_piece[tsq as usize]);
            match pt {
                PieceType::Pawn => {
                    mg -= sign * p.HANGING_PAWN_MG;
                    eg -= sign * p.HANGING_PAWN_EG;
                }
                PieceType::Knight | PieceType::Bishop => {
                    mg -= sign * p.HANGING_MINOR_MG;
                    eg -= sign * p.HANGING_MINOR_EG;
                }
                PieceType::Rook | PieceType::Queen => {
                    mg -= sign * p.HANGING_MAJOR_MG;
                    eg -= sign * p.HANGING_MAJOR_EG;
                }
                _ => {}
            }
        }

        // 7. THEIR hanging pieces
        let their_undefended = their_pieces & !their_pawn_attacks;
        let mut hanging = our_pawn_attacks & their_undefended;
        while hanging != 0 {
            let tsq = bb_pop_lsb(&mut hanging);
            let victim = piece_type(board.sq_piece[tsq as usize]);
            match victim {
                PieceType::Pawn => {
                    mg += sign * p.HANGING_PAWN_MG;
                    eg += sign * p.HANGING_PAWN_EG;
                }
                PieceType::Knight | PieceType::Bishop => {
                    mg += sign * p.HANGING_MINOR_MG;
                    eg += sign * p.HANGING_MINOR_EG;
                }
                PieceType::Rook | PieceType::Queen => {
                    mg += sign * p.HANGING_MAJOR_MG;
                    eg += sign * p.HANGING_MAJOR_EG;
                }
                _ => {}
            }
        }
    }

    (mg, eg)
}

fn victim_to_threat_idx(pt: PieceType) -> usize {
    match pt {
        PieceType::Pawn => 0,
        PieceType::Knight => 1,
        PieceType::Bishop => 2,
        PieceType::Rook => 3,
        PieceType::Queen => 4,
        _ => 0,
    }
}
