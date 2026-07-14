use super::*;
use crate::probe;

/// Try null-move pruning. Returns Some(score) if we can cut off.
///
/// When correction is large (eval unreliable), the entry threshold is
/// tightened by |corr| * CORR_W_NMP / 512 — requiring eval to be further
/// above beta before attempting null move.
pub(in crate::search) fn try_null_move(
    board: &mut Board,
    ctx: &mut SearchContext,
    beta: Score,
    depth: i32,
    ply: usize,
    static_eval: Score,
    corr_val: i32,
) -> Option<Score> {
    let corr_margin = (corr_w_nmp() * corr_val.abs()) / 512;
    if depth < NULL_MOVE_MIN_DEPTH || static_eval - corr_margin < beta {
        return None;
    }
    // nmp_min_ply: suppress null move for a few plies after a failed verification
    if (ply as i32) < ctx.nmp_min_ply {
        return None;
    }
    // Material check: skip null move in pawn endgames (zugzwang danger).
    // non_pawn_material for the side to move (excluding king and pawns).
    let our_non_pawn = board.occ[board.side as usize]
        & !board.pieces[board.side as usize][PieceType::Pawn as usize]
        & !board.pieces[board.side as usize][PieceType::King as usize];
    if our_non_pawn == 0 {
        return None;
    }
    ctx.stats.null_move_tries += 1;

    let improving = if ply >= 2 {
        ctx.stack[ply - 2].static_eval.unwrap_or(static_eval) < static_eval
    } else {
        false
    };

    // ---- Adaptive reduction (Reckless-style) ----
    // Base: 3 + depth/4, adjusted by improving and eval margin.
    let eval_margin = ((static_eval - beta).max(0) / 128).min(4);
    let mut r = 3 + depth / 4 + eval_margin;
    if improving {
        r += 1; // less reduction when improving (position is getting better)
    }
    if r < 3 {
        r = 3;
    }

    let null_depth = depth - r;
    let undo = board.make_null_move(ctx.z);

    if ply < 128 {
        ctx.stack[ply].current_move = MOVE_NONE;
        ctx.stack[ply].cont_entry = None;
    }

    let mut null_pv = Vec::new();
    let null_score = -alpha_beta(
        board,
        ctx,
        SearchNode {
            alpha: -beta,
            beta: -beta + 1,
            depth: null_depth,
            ply: ply + 1,
            is_pv: false,
            excluded_move: None,
        },
        &mut null_pv,
    );
    board.unmake_null_move(&undo);

    let pruned = null_score >= beta;
    let mut verified = pruned;

    // Verify null-move cutoffs at depth >= 8 (lowered from 14 — with
    // adaptive R the search is shallower and needs verification earlier).
    if pruned && depth >= 8 {
        // If the TT says this is an upper bound (position is worse than
        // beta), skip verification — the null-move cutoff is spurious.
        if let Some(tt_entry) = ctx.tt.probe(board.hash) {
            let tt_s = score_from_tt(tt_entry.score, ply);
            if tt_entry.depth >= (depth - r) as i8
                && tt_entry.bound == Bound::Lower
                && tt_s >= beta
            {
                ctx.nmp_min_ply = 0;
                return Some(beta);
            }
        }

        ctx.nmp_in_progress = true;
        let v_depth = (depth - r).max(1);
        let mut v_pv = Vec::new();

        ctx.history_hashes.pop(); // prevent false repetition detection
        let v_score = alpha_beta(
            board,
            ctx,
            SearchNode {
                alpha: beta - 1,
                beta,
                depth: v_depth,
                ply,
                is_pv: false,
                excluded_move: None,
            },
            &mut v_pv,
        );
        ctx.history_hashes.push(board.hash);

        ctx.nmp_in_progress = false;
        if v_score < beta {
            verified = false;
            // Suppress null move for a few plies after a failed verification
            ctx.nmp_min_ply = ply as i32 + 3 * (depth - r).max(1) / 4;
        } else {
            ctx.nmp_min_ply = 0;
        }
    }

    probe!(
        NullMove,
        NullMoveEvent {
            depth: depth,
            static_eval: static_eval,
            beta: beta,
            reduction: r,
            null_move_score: null_score,
            pruned: verified,
        }
    );
    if verified {
        ctx.stats.null_move_cutoffs += 1;
        return Some(beta);
    }
    None
}
