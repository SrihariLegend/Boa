use super::*;

// ============================================================
// Space — handled implicitly via mobility + outposts.
// Per synthesis §8: Polaris reaches 3023 without space evaluation.
// Per spec §9: "Unchanged (implicit via mobility + outposts)."
// ============================================================

pub(in crate::eval) fn space(_board: &Board, _ctx: &EvalContext) -> (i32, i32) {
    (0, 0)
}
