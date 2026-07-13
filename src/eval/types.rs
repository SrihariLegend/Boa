use super::*;
use crate::sample_probe;
use std::cell::RefCell;
// ============================================================
// Section 3: Main evaluation
// ============================================================

pub struct EvalContext<'a> {
    pub atk: &'a AttackTables,
    pub options: &'a EngineOptions,
    pub pawn_cache: &'a RefCell<PawnEvalCache>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct EvalBreakdown {
    pub phase: i32,
    pub material_mg: i32,
    pub material_eg: i32,
    pub material_cp: i32,
    pub pst_mg: i32,
    pub pst_eg: i32,
    pub pst_cp: i32,
    pub mobility_mg: i32,
    pub mobility_eg: i32,
    pub mobility_cp: i32,
    pub mobility_white: u32,
    pub mobility_black: u32,
    pub pawn_structure_mg: i32,
    pub pawn_structure_eg: i32,
    pub pawn_structure_cp: i32,
    pub king_safety_mg: i32,
    pub king_safety_eg: i32,
    pub king_safety_cp: i32,
    pub space_mg: i32,
    pub space_eg: i32,
    pub space_cp: i32,
    pub threats_mg: i32,
    pub threats_eg: i32,
    pub threats_cp: i32,
    pub white_score: i32,
    pub side_to_move_score: i32,
}

/// Evaluate the position. Returns score in centipawns from the perspective of the side to move.
pub fn evaluate(board: &Board, ctx: &EvalContext) -> Score {
    evaluate_breakdown(board, ctx).side_to_move_score
}

pub fn evaluate_breakdown(board: &Board, ctx: &EvalContext) -> EvalBreakdown {
    let phase = compute_phase(board);

    let mut mg_score = 0i32;
    let mut eg_score = 0i32;

    let ((mat_mg, mat_eg), (pst_mg, pst_eg)) = material_and_pst(board);
    let (mat_mg, mat_eg) = scale_score_pair((mat_mg, mat_eg), ctx.options.eval.material_scale);
    mg_score += mat_mg;
    eg_score += mat_eg;
    let (pst_mg, pst_eg) = scale_score_pair((pst_mg, pst_eg), ctx.options.eval.pst_scale);
    mg_score += pst_mg;
    eg_score += pst_eg;

    let (mob_mg, mob_eg) = mobility_and_activity(board, ctx);
    let (mob_mg, mob_eg) = scale_score_pair((mob_mg, mob_eg), ctx.options.eval.mobility_scale);
    let mobility_white = side_mobility(board, ctx, Color::White);
    let mobility_black = side_mobility(board, ctx, Color::Black);
    mg_score += mob_mg;
    eg_score += mob_eg;

    let (pawn_mg, pawn_eg) = {
        let probe_result = ctx.pawn_cache.borrow().probe(board.pawn_hash);
        if let Some(cached) = probe_result {
            cached
        } else {
            let result = pawn_structure(board);
            ctx.pawn_cache.borrow_mut().store(board.pawn_hash, result.0, result.1);
            result
        }
    };
    let (pawn_mg, pawn_eg) =
        scale_score_pair((pawn_mg, pawn_eg), ctx.options.eval.pawn_structure_scale);
    mg_score += pawn_mg;
    eg_score += pawn_eg;

    let (ks_mg, ks_eg) = king_safety(board, ctx);
    let (ks_mg, ks_eg) = scale_score_pair((ks_mg, ks_eg), ctx.options.eval.king_safety_scale);
    mg_score += ks_mg;
    eg_score += ks_eg;

    let (sp_mg, sp_eg) = space(board, ctx);
    let (sp_mg, sp_eg) = scale_score_pair((sp_mg, sp_eg), ctx.options.eval.space_scale);
    mg_score += sp_mg;
    eg_score += sp_eg;

    let (th_mg, th_eg) = threats(board, ctx);
    let (th_mg, th_eg) = scale_score_pair((th_mg, th_eg), ctx.options.eval.threats_scale);
    mg_score += th_mg;
    eg_score += th_eg;

    let score = blend_phase(mg_score, eg_score, phase);
    let score = endgame_scale(board, score);
    let score = score * ctx.options.eval.global_scale / 100;

    let tempo = crate::eval::params::get_params().TEMPO_BONUS;
    let side_sign = if board.side == Color::White { 1 } else { -1 };
    let result = EvalBreakdown {
        phase,
        material_mg: mat_mg,
        material_eg: mat_eg,
        material_cp: blend_phase(mat_mg, mat_eg, phase),
        pst_mg,
        pst_eg,
        pst_cp: blend_phase(pst_mg, pst_eg, phase),
        mobility_mg: mob_mg,
        mobility_eg: mob_eg,
        mobility_cp: blend_phase(mob_mg, mob_eg, phase),
        mobility_white,
        mobility_black,
        pawn_structure_mg: pawn_mg,
        pawn_structure_eg: pawn_eg,
        pawn_structure_cp: blend_phase(pawn_mg, pawn_eg, phase),
        king_safety_mg: ks_mg,
        king_safety_eg: ks_eg,
        king_safety_cp: blend_phase(ks_mg, ks_eg, phase),
        space_mg: sp_mg,
        space_eg: sp_eg,
        space_cp: blend_phase(sp_mg, sp_eg, phase),
        threats_mg: th_mg,
        threats_eg: th_eg,
        threats_cp: blend_phase(th_mg, th_eg, phase),
        white_score: score,
        side_to_move_score: score * side_sign + tempo,
    };

    sample_probe!(
        16,
        Eval,
        EvalEvent {
            phase: phase,
            material_mg: mat_mg,
            material_eg: mat_eg,
            material_cp: result.material_cp,
            pst_mg: pst_mg,
            pst_eg: pst_eg,
            pst_cp: result.pst_cp,
            mobility_mg: mob_mg,
            mobility_eg: mob_eg,
            mobility_cp: result.mobility_cp,
            mobility_white: mobility_white,
            mobility_black: mobility_black,
            pawn_structure_mg: pawn_mg,
            pawn_structure_eg: pawn_eg,
            pawn_structure_cp: result.pawn_structure_cp,
            king_safety_mg: ks_mg,
            king_safety_eg: ks_eg,
            king_safety_cp: result.king_safety_cp,
            space_mg: sp_mg,
            space_eg: sp_eg,
            space_cp: result.space_cp,
            threats_mg: th_mg,
            threats_eg: th_eg,
            threats_cp: result.threats_cp,
            white_score: score,
            side_to_move_score: result.side_to_move_score,
        }
    );

    result
}

pub(in crate::eval) fn blend_phase(mg: i32, eg: i32, phase: i32) -> i32 {
    (mg * phase + eg * (256 - phase)) / 256
}

// Endgame scale factor logic
pub(in crate::eval) fn endgame_scale(board: &Board, score: Score) -> Score {
    if score.abs() < 10 {
        return score; // Don't bother scaling dead drawn scores
    }
    let strong_side = if score > 0 { Color::White } else { Color::Black };
    let weak_side = strong_side.flip();

    let strong_pawns = board.pieces[strong_side as usize][PieceType::Pawn as usize].count_ones() as i32;
    let _weak_pawns = board.pieces[weak_side as usize][PieceType::Pawn as usize].count_ones() as i32;

    let mut scale = 128; // out of 128 (1.0)

    // Opposite-colored bishops and few/no pawns are very drawish
    if board.pieces[0][PieceType::Bishop as usize].count_ones() == 1
        && board.pieces[1][PieceType::Bishop as usize].count_ones() == 1
    {
        let wb = board.pieces[0][PieceType::Bishop as usize];
        let bb = board.pieces[1][PieceType::Bishop as usize];
        let wb_is_light = (wb & crate::types::BB_LIGHT_SQUARES) != 0;
        let bb_is_light = (bb & crate::types::BB_LIGHT_SQUARES) != 0;
        if wb_is_light != bb_is_light {
            // It's OCB
            if strong_pawns == 0 {
                scale = 32; // Super drawish
            } else if strong_pawns <= 2 {
                scale = 64; // Very drawish
            } else {
                scale = 96; // Somewhat drawish
            }
        }
    }

    // Pawnless endgames are often drawn unless significant material advantage
    if strong_pawns == 0 {
        // Evaluate material difference
        let strong_non_pawns = board.pieces[strong_side as usize][PieceType::Knight as usize].count_ones() +
                               board.pieces[strong_side as usize][PieceType::Bishop as usize].count_ones() +
                               board.pieces[strong_side as usize][PieceType::Rook as usize].count_ones() +
                               board.pieces[strong_side as usize][PieceType::Queen as usize].count_ones();
        
        let weak_non_pawns = board.pieces[weak_side as usize][PieceType::Knight as usize].count_ones() +
                             board.pieces[weak_side as usize][PieceType::Bishop as usize].count_ones() +
                             board.pieces[weak_side as usize][PieceType::Rook as usize].count_ones() +
                             board.pieces[weak_side as usize][PieceType::Queen as usize].count_ones();

        if strong_non_pawns == weak_non_pawns {
            scale = 16; // E.g., R vs R, N vs N, B vs B
        } else if strong_non_pawns - weak_non_pawns == 1 {
            // E.g., B+N vs B. Depends heavily on the pieces. Just cut in half for now.
            scale = scale.min(64);
        }
    }

    // Taper the scale so it only applies strongly to the endgame
    let phase = compute_phase(board); // 256 = midgame, 0 = endgame
    let phase_f = phase as f32 / 256.0;
    
    // Final scale blends between 128 (midgame) and the calculated scale (endgame)
    let final_scale = ((128.0 * phase_f) + (scale as f32 * (1.0 - phase_f))) as i32;

    score * final_scale / 128
}
