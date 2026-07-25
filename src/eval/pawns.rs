use super::*;
// Pawn structure evaluation — rescaled for new piece values

pub(in crate::eval) fn ranks_ahead(color: Color, rank: u8, file_mask: Bb) -> Bb {
    let mut mask = 0u64;
    if color == Color::White {
        for r in (rank + 1)..8 {
            mask |= BB_RANKS[r as usize];
        }
    } else {
        for r in 0..rank {
            mask |= BB_RANKS[r as usize];
        }
    }
    mask & file_mask
}

pub(in crate::eval) fn ranks_behind_inclusive(color: Color, rank: u8, file_mask: Bb) -> Bb {
    let mut mask = 0u64;
    if color == Color::White {
        for r in 0..=rank {
            mask |= BB_RANKS[r as usize];
        }
    } else {
        for r in rank..8 {
            mask |= BB_RANKS[r as usize];
        }
    }
    mask & file_mask
}

pub(in crate::eval) struct PassedPawnContext {
    pub sq: Square,
    pub rank: u8,
    pub file: u8,
    pub file_bb: Bb,
    pub adj_files: Bb,
    pub our_pawns: Bb,
    pub their_pawns: Bb,
    pub promo_dist: u8,
}

pub(in crate::eval) fn passed_pawn_bonuses(
    board: &Board,
    color: Color,
    passed: PassedPawnContext,
) -> (i32, i32) {
    let p = crate::eval::params::get_params();
    let mut mg = 0i32;
    let mut eg = 0i32;
    let ci = color as usize;
    let ti = color.flip() as usize;
    let sign = if color == Color::White { 1 } else { -1 };
    let adv = (7 - passed.promo_dist) as usize;

    mg += sign * p.PASSED_PAWN_BONUS_MG[adv.min(7)];
    eg += sign * p.PASSED_PAWN_BONUS_EG[adv.min(7)];

    let path_mask = ranks_ahead(color, passed.rank, passed.file_bb);
    if board.occ_all & path_mask == 0 {
        mg += sign * p.PASSER_PATH_CLEAR_BONUS_MG;
        eg += sign * p.PASSER_PATH_CLEAR_BONUS_EG;
    }

    let advance_sq = if color == Color::White {
        passed.sq + 8
    } else {
        passed.sq - 8
    };
    if (0..=63).contains(&advance_sq) && board.occ_all & bb(advance_sq) == 0 {
        mg += sign * p.PASSER_SAFE_ADVANCE_MG[adv.min(7)];
        eg += sign * p.PASSER_SAFE_ADVANCE_EG[adv.min(7)];
    }

    let our_king = board.king_sq[ci];
    let their_king = board.king_sq[ti];
    if our_king != NO_SQUARE && their_king != NO_SQUARE {
        let our_dist = chebyshev_distance(our_king, passed.sq);
        let their_dist = chebyshev_distance(their_king, passed.sq);
        eg += sign * (4i32 - our_dist as i32).max(0) * p.PASSER_KING_PROXIMITY_EG;
        eg += sign * (their_dist as i32 - 3).max(0) * p.PASSER_ENEMY_KING_DIST_EG;
    }

    let supported = if color == Color::White {
        pawn_attacks_white(passed.our_pawns) & bb(passed.sq) != 0
    } else {
        pawn_attacks_black(passed.our_pawns) & bb(passed.sq) != 0
    };
    if supported {
        mg += sign * p.PASSER_SUPPORTED_BONUS_MG;
        eg += sign * p.PASSER_SUPPORTED_BONUS_EG;
    }

    if (0..=63).contains(&advance_sq) && (board.occ_all & bb(advance_sq) != 0) {
        mg += sign * p.PASSER_BLOCKED_PENALTY_MG;
        eg += sign * p.PASSER_BLOCKED_PENALTY_EG;
    }

    let mut adj_pawns = passed.adj_files & passed.our_pawns;
    while adj_pawns != 0 {
        let adj_sq = bb_pop_lsb(&mut adj_pawns);
        let adj_file_bb = BB_FILES[sq_file(adj_sq) as usize];
        let adj_rank = sq_rank(adj_sq);
        let adj_ahead = ranks_ahead(
            color,
            adj_rank,
            adj_file_bb | BB_FILES[passed.file as usize],
        );
        if passed.their_pawns & adj_ahead == 0 {
            mg += sign * p.CONNECTED_PASSER_BONUS_MG;
            eg += sign * p.CONNECTED_PASSER_BONUS_EG;
            break;
        }
    }

    let rooks = board.pieces[ci][PieceType::Rook as usize];
    let behind_mask = ranks_behind_inclusive(color, passed.rank, passed.file_bb);
    if rooks & behind_mask != 0 {
        mg += sign * p.ROOK_BEHIND_PASSER_BONUS_MG;
        eg += sign * p.ROOK_BEHIND_PASSER_BONUS_EG;
    }

    let cap_mg = match passed.promo_dist {
        0 | 1 => 600, // 7th rank (or 8th if somehow evaluated)
        2 => 350,     // 6th rank
        3 => 250,     // 5th rank
        _ => 150,     // 4th rank and below
    };
    let cap_eg = cap_mg + (cap_mg / 4);

    if sign > 0 {
        (mg.min(cap_mg), eg.min(cap_eg))
    } else {
        (mg.max(-cap_mg), eg.max(-cap_eg))
    }
}

pub(in crate::eval) fn is_backward_pawn(
    color: Color,
    sq: Square,
    rank: u8,
    adj_files: Bb,
    our_pawns: Bb,
    their_pawn_attacks_bb: Bb,
) -> bool {
    if our_pawns & adj_files == 0 {
        return false;
    }
    let advance_sq = if color == Color::White {
        if rank >= 7 {
            return false;
        }
        sq + 8
    } else {
        if rank == 0 {
            return false;
        }
        sq - 8
    };
    if bb(advance_sq) & their_pawn_attacks_bb == 0 {
        return false;
    }
    let support_mask = ranks_behind_inclusive(color, rank, adj_files) & !BB_RANKS[rank as usize];
    our_pawns & support_mask == 0
}

pub(in crate::eval) fn pawn_structure(board: &Board) -> (i32, i32) {
    let p = crate::eval::params::get_params();
    let mut mg = 0i32;
    let mut eg = 0i32;

    for &color in &[Color::White, Color::Black] {
        let sign = if color == Color::White { 1 } else { -1 };
        let ci = color as usize;
        let ti = color.flip() as usize;
        let our_pawns = board.pieces[ci][PieceType::Pawn as usize];
        let their_pawns = board.pieces[ti][PieceType::Pawn as usize];

        let their_pawn_attacks_bb = if color == Color::White {
            pawn_attacks_black(their_pawns)
        } else {
            pawn_attacks_white(their_pawns)
        };

        let mut pawns = our_pawns;
        while pawns != 0 {
            let sq = bb_pop_lsb(&mut pawns);
            let file = sq_file(sq);
            let rank = sq_rank(sq);
            let file_bb = BB_FILES[file as usize];
            let left_file = if file > 0 {
                BB_FILES[(file - 1) as usize]
            } else {
                0
            };
            let right_file = if file < 7 {
                BB_FILES[(file + 1) as usize]
            } else {
                0
            };
            let adj_files = left_file | right_file;

            if (our_pawns & file_bb).count_ones() > 1 {
                mg += sign * p.DOUBLED_PAWN_MG;
                eg += sign * p.DOUBLED_PAWN_EG;
            }

            if our_pawns & adj_files == 0 {
                mg += sign * p.ISOLATED_PAWN_MG;
                eg += sign * p.ISOLATED_PAWN_EG;
            }

            let ahead_mask = ranks_ahead(color, rank, file_bb | adj_files);
            let promo_dist = if color == Color::White {
                7 - rank
            } else {
                rank
            };
            if their_pawns & ahead_mask == 0 && our_pawns & ranks_ahead(color, rank, file_bb) == 0 {
                let passed = PassedPawnContext {
                    sq,
                    rank,
                    file,
                    file_bb,
                    adj_files,
                    our_pawns,
                    their_pawns,
                    promo_dist,
                };
                let (pmg, peg) = passed_pawn_bonuses(board, color, passed);
                mg += pmg;
                eg += peg;

                // Unstoppable passer
                if promo_dist <= 5 && board.non_pawn_material(color.flip()) == 0 {
                    let promo_sq = if color == Color::White {
                        (file as Square) + 56
                    } else {
                        file as Square
                    };
                    let their_king = board.king_sq[ti];
                    if their_king != NO_SQUARE {
                        let king_dist = chebyshev_distance(their_king, promo_sq) as u8;
                        let advance_dist = promo_dist + if board.side == color { 0 } else { 1 };
                        if advance_dist < king_dist {
                            mg += sign * p.UNSTOPPABLE_PASSER_BONUS_MG;
                            eg += sign * p.UNSTOPPABLE_PASSER_BONUS_EG;
                        }
                    }
                }
            } else {
                // Candidate passer
                let own_file_ahead = ranks_ahead(color, rank, file_bb);
                if their_pawns & own_file_ahead == 0 && our_pawns & own_file_ahead == 0 {
                    let mut is_candidate = true;
                    if left_file != 0
                        && (their_pawns & ranks_ahead(color, rank, left_file)).count_ones()
                            > (our_pawns & ranks_ahead(color, rank, left_file)).count_ones()
                    {
                        is_candidate = false;
                    }
                    if right_file != 0
                        && is_candidate
                        && (their_pawns & ranks_ahead(color, rank, right_file)).count_ones()
                            > (our_pawns & ranks_ahead(color, rank, right_file)).count_ones()
                    {
                        is_candidate = false;
                    }
                    if is_candidate && promo_dist > 0 {
                        let idx = (7 - promo_dist).min(7) as usize;
                        mg += sign * p.CANDIDATE_PASSER_BONUS_MG[idx];
                        eg += sign * p.CANDIDATE_PASSER_BONUS_EG[idx];
                    }
                }
            }

            if is_backward_pawn(color, sq, rank, adj_files, our_pawns, their_pawn_attacks_bb) {
                mg += sign * p.BACKWARD_PAWN_MG;
                eg += sign * p.BACKWARD_PAWN_EG;
            }
        }

        let protected = if color == Color::White {
            pawn_attacks_white(our_pawns) & our_pawns
        } else {
            pawn_attacks_black(our_pawns) & our_pawns
        };
        mg += sign * protected.count_ones() as i32 * p.PAWN_CHAIN_MG;
        eg += sign * protected.count_ones() as i32 * p.PAWN_CHAIN_EG;

        let phalanx = (our_pawns & !BB_FILE_H) & (our_pawns >> 1);
        mg += sign * phalanx.count_ones() as i32 * p.PAWN_PHALANX_MG;
        eg += sign * phalanx.count_ones() as i32 * p.PAWN_PHALANX_EG;
    }
    (mg, eg)
}

// PawnEvalCache
const PAWN_CACHE_SIZE: usize = 1024;
pub struct PawnEvalCache {
    entries: Box<[(u64, (i32, i32)); PAWN_CACHE_SIZE]>,
}
impl PawnEvalCache {
    pub fn new() -> Self {
        Self {
            entries: Box::new([(0u64, (0i32, 0i32)); PAWN_CACHE_SIZE]),
        }
    }
    pub fn probe(&self, key: u64) -> Option<(i32, i32)> {
        let idx = (key as usize) & (PAWN_CACHE_SIZE - 1);
        let (sk, sc) = self.entries[idx];
        if sk == key {
            Some(sc)
        } else {
            None
        }
    }
    pub fn store(&mut self, key: u64, mg: i32, eg: i32) {
        let idx = (key as usize) & (PAWN_CACHE_SIZE - 1);
        self.entries[idx] = (key, (mg, eg));
    }
}
