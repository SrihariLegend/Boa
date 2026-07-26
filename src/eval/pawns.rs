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
    // Replaced by PK network — see pk_network::pk_evaluate().
    // Stubbed to (0, 0) to keep tuner/diagnostics compiling.
    let _ = board;
    (0, 0)
}

// ============================================================
// Pawn evaluation cache
// ============================================================

const PAWN_CACHE_SIZE: usize = 4096;

/// Direct-mapped cache for `pawn_structure()` results, keyed by `board.pawn_hash`.
/// Pawn structures change rarely during search so hit rates are very high (~95%+).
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
