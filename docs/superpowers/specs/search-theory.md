# Search Theory — Boa Engine Reference

> Boa is a UCI chess engine written in Rust. This document is an exact
> engineering reference for the alpha-beta search implementation. Every
> formula, constant, and decision path is captured so that a reconstructing
> implementor can reimplement identically.

---

## 1. Alpha-Beta Framework

### 1.1. Negamax with Alpha-Beta

The engine uses a standard negamax framework with alpha-beta pruning.
The main search function signature is:

```rust
fn alpha_beta(
    board: &mut Board,
    ctx: &mut SearchContext,
    node: SearchNode,
    pv: &mut Vec<Move>,
) -> Score
```

Where `SearchNode` contains:

| Field | Type | Meaning |
|-------|------|---------|
| `alpha` | `Score` | Lower bound (negative for opponent's perspective) |
| `beta` | `Score` | Upper bound (negative for opponent's perspective) |
| `depth` | `i32` | Remaining depth in half-moves |
| `ply` | `usize` | Distance from root |
| `is_pv` | `bool` | Principal variation node (alpha != beta - 1) |
| `excluded_move` | `Option<Move>` | Move excluded from search (singular extension) |

### 1.2. Principal Variation Search (PVS)

PVS is used in the move loop:

- **First move** (moves_searched == 0): Full-window search at full depth:
  ```
  search(alpha=-beta, beta=-alpha, depth=depth-1+extension)
  ```

- **Subsequent moves**: Zero-window search at reduced (or adjusted) depth:
  ```
  search(alpha=-alpha-1, beta=-alpha, depth=new_depth)
  ```
  Where `new_depth = max(depth - 1 + extension - reduction, 0)`.

  If the zero-window search fails high (score > alpha), and either the score
  is below beta or there was a reduction, a **re-search** is performed at
  full width (or an adjusted research depth):
  ```
  re-search(alpha=-beta, beta=-alpha, depth=research_depth)
  ```

  The re-search depth is adjusted based on how much the reduced search
  exceeded alpha:
  ```
  let mut research_depth = depth - 1 + extension;
  if reduction > 0 && best_score > -SCORE_INF + 1000 {
      if s > best_score + 50 {
          research_depth += 1;           // very promising — search deeper
      } else if s < best_score + 10 {
          research_depth = max(research_depth - 1, 1);  // marginal — shallower
      }
  }
  // Never exceed the original depth + extension:
  if research_depth > depth + extension {
      research_depth = depth + extension;
  }
  ```

### 1.3. Aspiration Windows

Used in the iterative deepening loop.

**Initial window:**
```
ASPIRATION_DELTA = 25 cp
ASPIRATION_MIN_DEPTH = 4
```
Below depth 4, no aspiration is used (full `[-SCORE_INF, SCORE_INF]` window).

For depth >= 4, based on the previous iteration's score:
```
alpha = max(prev_score - delta, -SCORE_INF)
beta  = min(prev_score + delta,  SCORE_INF)
```

**Fail-low (score <= alpha):**
```
beta  = (alpha + beta) / 2
alpha = max(alpha - delta * 2^window_expand, -SCORE_INF)
```

**Fail-high (score >= beta):**
```
beta  = min(beta + delta * 2^window_expand, SCORE_INF)
```

**Max expansions:** `ASPIRATION_MAX_EXPANSIONS = 4`

After exhausting expansions (or if alpha <= -SCORE_INF and beta >= SCORE_INF),
fall through to a full `[-SCORE_INF, SCORE_INF]` re-search.

---

## 2. Search Stack

### 2.1. PlyInfo Structure

Per ply, `ctx.stack[ply]` stores:

| Field | Type | Description |
|-------|------|-------------|
| `current_move` | `Move` | The move made at this ply (set before recursing) |
| `is_tactical` | `bool` | Whether the move was a capture or promotion |
| `static_eval` | `Option<Score>` | Raw (uncorrected) static eval at this ply |
| `lmr_reduction` | `i32` | LMR reduction applied at this ply (probe tracking) |
| `cont_entry` | `Option<(usize, usize)>` | `(piece_type, to_sq)` for continuation history. Set for quiet moves, cleared (None) for captures/promotions |
| `correction_value` | `Option<i32>` | Correction value computed at this ply |
| `non_pawn_hashes` | `Option<(u64, u64)>` | Cached non-pawn hashes (White, Black) computed once |

### 2.2. Stack Size

The stack is fixed at 128 entries: `[PlyInfo; 128]`

### 2.3. Indexing

- `stack[ply]` refers to the current node's state (stored before recursing)
- `stack[ply - 1]` is the parent's move (previous ply) — used for counter move,
  continuation history, prior-move fail-low reward
- `stack[ply - 2]` is two plies back — used for `is_improving()` check and cont2 history
- `stack[ply - 4]`, `stack[ply - 6]` used for cont4, cont6 history
- Killers: `ctx.killers[ply][0]` and `ctx.killers[ply][1]` indexed by ply

---

## 3. Move Ordering

### 3.1. Score Formula

Moves are scored by `score_moves()` which calls `score_single_move()` for each.
The scoring tiers (from highest to lowest) are:

| Score Range | Move Type |
|-------------|-----------|
| `2_000_000` | TT move (hash best) |
| `1_800_000 + promo_piece_value` | Promotions |
| `1_000_000 + cap_val*10 - mov_val + cap_hist_bonus` | Captures (MVV-LVA + capture history) |
| `900_000` | Killer slot 0 |
| `800_000` | Killer slot 1 |
| `750_000` | Counter move |
| `below 750k` | Quiet moves scored by history heuristic sum |

### 3.2. Capture Scoring (MVV-LVA + Capture History)

For each capture:
```
score = 1_000_000 + cap_val * 10 - mov_val + cap_history / CAP_HISTORY_DIVISOR
```
where:
- `cap_val` = material value of captured piece (or 100 for en-passant)
- `mov_val` = material value of moving piece
- `cap_history` = `ctx.cap_history[side][mover_pt][to][cap_pt]`
- `CAP_HISTORY_DIVISOR = 16`

Material values come from `piece_type(X).material_value()` which uses
standard piece values (P=100, N=320, B=330, R=500, Q=900, K=20000).

### 3.3. History Tables

There are several history tables:

#### Butterfly History
```
ctx.history: [[[i32; 64]; 6]; 2]  // [color][piece_type][to_sq]
```
Initialized to -5 for all entries. Updated with gravity formula.

#### Capture History
```
ctx.cap_history: [[[[i32; 6]; 64]; 6]; 2]  // [color][mover_pt][to_sq][cap_pt]
```
Initialized to -700 for all entries.

#### Continuation History
Four tables:
```
ctx.cont1: Box<[[[[i32; 64]; 6]; 64]; 6]>  // [prev_piece][prev_to][piece][to]
ctx.cont2: Box<[[[[i32; 64]; 6]; 64]; 6]>
ctx.cont4: Box<[[[[i32; 64]; 6]; 64]; 6]>
ctx.cont6: Box<[[[[i32; 64]; 6]; 64]; 6]>
```
All initialized to -552.

#### Pawn History
```
ctx.pawn_history: Box<[[[i32; 64]; 6]; 1024]>  // [pawn_hash % 1024][piece_type][to_sq]
```
Initialized to -5.

#### Quiet Move Style-of-Move Scoring

For quiet moves, the score is the sum of:
```
score = (killer_bonus | counter_bonus)
      + butterfly_history[us][mover_pt][to]
      + pawn_history[pawn_hash % 1024][mover_pt][to] / 2
      + cont1[pp][pto][mover_pt][to]
      + (cont2[pp2][pto2][mover_pt][to] * 7) / 10
      + cont4[pp4][pto4][mover_pt][to] / 4
      + cont6[pp6][pto6][mover_pt][to] / 4
```

Weights for continuation offsets: offset-1: 1.0x, offset-2: 0.7x, offset-4: 0.25x, offset-6: 0.25x.

### 3.4. Killer Moves

Two killers per ply, updated on beta cutoff:
```
if ctx.killers[ply][0] != m:
    ctx.killers[ply][1] = ctx.killers[ply][0];
    ctx.killers[ply][0] = m;
```
Initialized to `MOVE_NONE` (all zeros).

### 3.5. Counter Move

```
ctx.counter: [[Move; 64]; 64]  // [from_sq][to_sq] -> reply move
```
Updated on beta cutoff: `ctx.counter[prev_from][prev_to] = current_move`.

### 3.6. Update Rules

#### History Bonus Formula (beta cutoff quiet moves)
```
fn history_delta(depth: i32, is_strong_cutoff: bool) -> i32 {
    let d = depth + if is_strong_cutoff { 1 } else { 0 };
    min(175 * d + 15, 1409)
}
```
`is_strong_cutoff` = `best_score > beta + 75`.

#### History Malus Formula (searched failed quiet moves)
```
fn history_malus(depth: i32) -> i32 {
    -clamp(196 * depth - 25, -1047, 1047)
}
```
Malus is always negative. The formula gives maluses of approximately -171, -367, -563, -759 per depth 1-4, clamped at -1047.

#### Gravity Update Formula
All history tables use the same gravity formula:
```
new = old + delta - old * abs(delta) / HISTORY_GRAVITY
```
where `HISTORY_GRAVITY = 16384`.

This formula asymptotically approaches +/- `HISTORY_GRAVITY` for sustained
bonus/malus sequences.

#### Beta Cutoff Updates
On a beta cutoff in `handle_beta_cutoff()`:
1. If capture: update `cap_history` only with `history_delta(depth, true)`
2. If quiet:
   - Update killers
   - Add history score (butterfly + gravity)
   - Update pawn history (gravity, same bonus)
   - Update cont1 (gravity, same bonus)
   - Update cont2 (gravity, bonus/2)
   - Update cont4 (gravity, bonus/4)
   - Update cont6 (gravity, bonus/4)
   - Update counter-move

#### Fail-Low Prior Move Update (Reckless-style)
When a cut node or PV node fails low (bound == Upper and ply > 0):
```
let factor = min(88 + 17 * moves_searched, 229);
let bonus = factor * min(180 * depth - 37, 2414) / 128;
```
The prior move (the move that led to this node) gets this bonus added to
its history score.

#### Failed Move Updates (Quiet)
For quiet moves that fail to beat alpha:
```
add_history_score(ctx, side, piece, m, history_malus(depth))
```
Plus malus updates to pawn_history, cont1, cont2 (half), cont4 (quarter), cont6 (quarter).
All use the gravity formula.

---

## 4. Quiescence Search

### 4.1. Entry Points

Two paths into quiescence:

1. **Depth exhausted, not in check**: `alpha_beta` drops into quiescence at `depth <= 0`
   when `in_check == false`.

2. **Depth exhausted while in check**: depth is bumped to 1 (line 128 of alpha_beta.rs),
   so the normal search continues — quiescence is bypassed for in-check positions
   at the leaf.

### 4.2. In-Check Quiescence

When the side to move is in check:
- All legal moves are generated (not just captures)
- No stand-pat (cannot stand pat while in check)
- No ply cap other than `MAX_PLY` (evasion sequences terminate naturally)
- No delta pruning, no SEE pruning
- TT cutoff is checked first
- TT stored with depth 0

### 4.3. Normal Quiescence (Captures Only)

**Stand-pat:**
```
stand_pat = evaluate(board)
```

**TT refinements to stand-pat:** If a TT entry exists, and its score is a
tighter bound, use it:
- `Bound::Upper` and `tt_score < stand_pat` => use tt_score
- `Bound::Lower` and `tt_score > stand_pat` => use tt_score  
- `Bound::Exact` => use tt_score
- Mate scores are excluded from this refinement

**Beta cutoff:** If `best_score >= beta`, return immediately.

**Alpha update:** If `best_score > alpha`, set `alpha = best_score`.

**Move generation:** `gen_captures(board, ctx.atk)` — only captures.

**Move ordering:** `score_captures()` — MVV-LVA + cap_history (same formula as
full search, without the `1_000_000` offset).

### 4.4. Delta Pruning

```
if stand_pat + cap_value + DELTA_PRUNING_MARGIN < alpha -> skip
```
`DELTA_PRUNING_MARGIN = 200 cp`

For promotions: `cap_value` includes the promotion gain
(`promo_piece_value - PAWN_VALUE`).

### 4.5. SEE-Based QSearch Pruning

When `options.search.see == true && options.search.see_qsearch_pruning == true`:
- If `see < 0` AND the move is not a promotion: skip (prune)
- If `see >= 0` or the move IS a promotion: search it

SEE pruning is gated by the `see` and `see_qsearch_pruning` config flags.
It is not an unconditional hard-coded behavior.

---

## 5. Transposition Table Usage

### 5.1. Lookup

At the start of each `alpha_beta` node, `try_tt_cutoff()` is called:

```rust
fn try_tt_cutoff(ctx, hash, depth, alpha, beta, is_pv, excluded_move, ply)
    -> (tt_move, Option<cutoff_score>, Option<TtEntry>)
```

### 5.2. TT Cutoff Conditions

A TT cutoff is returned when:
1. Entry exists AND
2. Entry's move is not the excluded move AND
3. Not a PV node AND
4. Entry's depth >= current depth AND
5. One of these bound conditions holds:
   - `Bound::Exact` => always cutoff
   - `Bound::Lower` and `tt_score >= beta` => cutoff
   - `Bound::Upper` and `tt_score <= alpha` => cutoff

For PV nodes, the TT entry is returned for its move but never causes a cutoff.

### 5.3. TT-Based Move Ordering

The TT best move is returned and used as `tt_move` in `score_moves()`:
`tt_move` gets score `2_000_000`, ordering it first.

### 5.4. Storing Results

At the end of each node:
```
ctx.tt.store(
    hash,
    score_to_tt(best_score, ply),  // mate scores adjusted for distance
    best_move,                      // MOVE_NONE if none found
    min(depth, 127) as i8,         // stored depth
    bound,                          // Upper / Lower / Exact
    static_eval as i16,
)
```

Mate scores are stored with distance-to-root adjustment via `score_to_tt(s, ply)`
and retrieved with `score_from_tt(s, ply)`.

### 5.5. TT History Bonus on Cutoff

When a non-PV node produces a TT cutoff with a quiet TT move at `depth > 3`:
```
let bonus = history_delta(depth, true);  // is_strong_cutoff = true
add_history_score(ctx, side, piece, tt_move, bonus);
```

---

## 6. Null Move Pruning

### 6.1. Entry Conditions

Null move is attempted when ALL of:
- `!in_check`
- `!is_pv`
- `depth >= NULL_MOVE_MIN_DEPTH` (3)
- `static_eval - corr_margin >= beta` where `corr_margin = abs(corr) * corr_w_nmp() / 512`
  and `corr_w_nmp() = 1` (adjustable via `BOA_CORR_W_NMP` env var)
- `ply >= nmp_min_ply` (not suppressed by a recent failed verification)
- Side to move has non-pawn material (zugzwang guard): `non_pawn & !Pawn & !King != 0`
- Previous move was not null (`ctx.stack[ply-1].current_move != MOVE_NONE`)
- `!nmp_in_progress` (no verification search currently running)

### 6.2. R Value Formula (Adaptive, Reckless-style)

```
let eval_margin = min(max((static_eval - beta), 0) / 128, 4);
let mut r = 3 + depth / 4 + eval_margin;
if improving {
    r += 1;
}
r = max(r, 3);
```

Where `improving` is: `ctx.stack[ply - 2].static_eval < static_eval`
(only at ply >= 2, otherwise false).

Base reduction: `R = max(3 + depth/4 + eval_margin + (improving ? 1 : 0), 3)`.

### 6.3. Search

```
null_depth = depth - r
null_score = -alpha_beta(board, ctx, SearchNode{
    alpha: -beta,
    beta: -beta + 1,
    depth: null_depth,
    ply: ply + 1,
    is_pv: false,
    excluded_move: None,
})
```

A null move is `board.make_null_move(ctx.z)` which swaps side to move and
clears the en-passant square with no piece movement.

### 6.4. Verification Search

Performed when `null_score >= beta` AND `depth >= 8`.

**TT shortcut:** If the TT has a `Bound::Lower` entry at `depth >= depth - r`
with `tt_score >= beta`, skip verification and return beta directly.

**Verification search:**
```
v_depth = max(depth - r, 1)
v_score = alpha_beta(board, ctx, SearchNode{
    alpha: beta - 1,
    beta: beta,
    depth: v_depth,
    ply: ply,
    is_pv: false,
    excluded_move: None,
})
```

- If `v_score < beta`: verification failed
  - Set `nmp_min_ply = ply + 3 * max(depth - r, 1) / 4` (suppress NMP for
    this many plies)
  - Return `None` (no cutoff)
- If `v_score >= beta`: verification passed
  - Set `nmp_min_ply = 0` (clear suppression)
  - Return `Some(beta)`

---

## 7. Forward Futility Pruning (FFP)

### 7.1. Eligibility

A quiet move is eligible for FFP when ALL of:
- `options.search.forward_futility_pruning == true`
- `!is_pv`
- `depth` in [1, FFP_MAX_DEPTH] (FFP_MAX_DEPTH = 4)
- `!in_check`
- `!is_capture`
- `!is_promo`
- `!is_mate_score(alpha)`
- `!is_mate_score(static_eval)`
- `m != tt_move`
- `!is_killer`
- `!is_counter`

### 7.2. Margin Formula

```rust
pub fn ffp_margin(input: FfpInput) -> i32 {
    let base_gain = FFP_MARGIN_PER_DEPTH * input.depth;
    //                    50 * depth

    let idx = clamp(input.move_index, 1, FFP_MAX_RANK) as f64;
    //                             60
    let u_idx = clamp(1.0 - 2.0 * ln(idx) / ln(FFP_MAX_RANK), -1.0, 1.0);

    let u_hist = clamp(input.history_score as f64 / FFP_HISTORY_NORMALIZER, -1.0, 1.0);
    //                                                 32768

    let search_uncertainty = FFP_W_IDX * u_idx + FFP_W_HIST * u_hist;
    //                         40.0               20.0

    let depth_frac = clamp((depth - 1) as f64 / (FFP_MAX_DEPTH - 1) as f64, 0.0, 1.0);
    //                                                  3

    let corr_term = abs(input.corr_val) * corr_w_ffp() / 512;
    //                                       1

    round(base_gain + search_uncertainty * depth_frac) + corr_term
}
```

Where `FFP_HISTORY_NORMALIZER = 32768`, `FFP_MAX_RANK = 60`.

### 7.3. Prune Condition

```
estimated_gain = ffp_margin(input)
required_gain = alpha - static_eval
pruned = estimated_gain + FFP_BUFFER < required_gain
```

`FFP_BUFFER = 0`.

---

## 8. Reverse Futility Pruning (RFP)

### 8.1. Eligibility

Applied when ALL of:
- `!in_check`
- `!is_pv`
- `depth <= RFP_MAX_DEPTH` (8)
- `static_eval - margin >= beta`
- `!is_mate_score(static_eval)`
- `!is_mate_score(beta)`

### 8.2. Margin Formula

```
base_margin = RFP_MARGIN_PER_DEPTH * depth^2 / 2
//                60 * d² / 2 = 30 * d²

corr_margin = corr_w_rfp() * abs(corr_val) / 512
//               2

margin = base_margin + corr_margin
```

So `margin = 30*d² + 2*|corr|/512` approximately.

At depth 8: margin = 30 * 64 = 1920 cp.

### 8.3. Return Value

If pruned: `Some(static_eval - margin)` — the returned score is clamped below
by `static_eval - margin` rather than returning beta directly, which gives a
more refined upper bound than a hard beta cutoff.

---

## 9. Late Move Reductions (LMR)

### 9.1. Eligibility

LMR is applied when ALL of:
- `moves_searched >= LMR_FULL_DEPTH_MOVES` (3)
- `depth >= LMR_MIN_DEPTH` (3)
- `!is_capture`
- `!is_promo`
- `!in_check`

### 9.2. Base Reduction Formula

```
move_count = moves_searched - LMR_FULL_DEPTH_MOVES + 2
//               = moves_searched - 1
// The +2 ensures move_count >= 2, so ln(move_count) > 0 always.

depth_ln = ln(depth)
move_ln = ln(move_count)

base_reduction = floor(0.5 + depth_ln * move_ln / LMR_LOG_DIVISOR)
//                                            2.0
```

### 9.3. Adjustments

Applied sequentially after base reduction:

| Condition | Adjustment |
|-----------|------------|
| History bonus | `reduction -= clamp(history_score / 4096, ...)` |
| Correction | `reduction -= clamp(abs(corr_val) / 256, 0, 2)` |
| PV node | `reduction = (reduction * 3 + 3) / 4; reduction -= 1` |
| Cut node | `reduction = (reduction * 23 + 10) / 20; reduction += 1` |
| Gives check | `reduction -= 1` |
| Is killer or counter | `reduction -= 1` |
| Improving | `reduction -= 1` |

**History bonus normalization:** `LMR_HISTORY_NORMALIZER = 4096`.
The history_score input is clamped to `[-HISTORY_GRAVITY, HISTORY_GRAVITY]`
before being passed to LMR.

### 9.4. Clamping

```
final_reduction = clamp(reduction, 0, depth - 2)
```

So reductions never exceed `depth - 2`, ensuring at least 2 plies are always
searched.

### 9.5. Node-Type Scaling

Controlled by `LMR_NODE_TYPE_SCALING = true`:
- PV: less reduction (`(reduction * 3 + 3) / 4 - 1`)
- Cut node: more reduction (`(reduction * 23 + 10) / 20 + 1`)
- Otherwise: no scaling

### 9.6. Re-Search Logic

When the reduced search produces `s > alpha`:
- If `s < beta` or `reduction > 0`:
  - Re-search at full depth (or adjusted research depth, see section 1.2)

---

## 10. Internal Iterative Deepening (IID)

### 10.1. When Triggered

IID runs when ALL of:
- No TT move at this node (`tt_move == MOVE_NONE`)
- `depth >= IID_MIN_DEPTH` (5)
- `!in_check`
- `!is_cut_node` (cut nodes usually get TT hit from sibling) [NOT: it says `!is_cut_node`]
  - Actually: the code says `!is_cut_node`, meaning IID does NOT run at cut nodes.

### 10.2. IID Search

```
iid_depth = depth - IID_REDUCTION
//                 5 - 2 = 3 at threshold
```

The history hash is temporarily popped to prevent false repetition detection.
A full `alpha_beta` search is run at the reduced depth with the same bounds.
After the search completes, the TT is re-probed for a candidate move.

### 10.3. IID Statistics

Tracked as `ctx.stats.iid_triggers` and `ctx.stats.iid_successes`.

---

## 11. Time Management

### 11.1. Hard/Soft Bounds

```
fn time_for_move(side: Color) -> (soft_budget: u64, hard_limit: u64)
```

**Soft budget:**
```
usable = max(time - MOVE_OVERHEAD_MS, MIN_MOVE_TIME_MS)
//            time - 30 ms           10 ms

mtg = if moves_to_go > 0 { moves_to_go } else { DEFAULT_MOVES_TO_GO }
//                                                      30

soft = clamp(usable / mtg + inc / 2, MIN_MOVE_TIME_MS, usable)
//                                    10 ms
```

**Hard limit:**
```
hard = min(soft * HARD_TIME_MULTIPLIER, usable)
//                   5
hard = max(hard, MIN_MOVE_TIME_MS)
```

The hard limit never exceeds `usable` (clock minus overhead), preventing
time-forfeit on a single move.

### 11.2. Time Check During Search

`ctx.should_stop()` checks at 4096-node intervals (`ctx.nodes & 4095 == 0`):
1. Stop flag (from UCI input thread via `AtomicBool`)
2. `move_time` limit (fixed per-move time)
3. Node limit

The hard budget is set as `ctx.limits.move_time` at the start of `search_single`.
Time checks during the main search are only via `should_stop()`.

### 11.3. Per-Iteration Time Decisions

After each iteration, several factors determine whether to stop:

**PV Stability:**
```
same_best_move = depth > 1 && best_move == prev_best_move;
pv_stability = if same_best_move { min(pv_stability + 1, 10) } else { 0 }
stability_factor = 1.3 - 0.05 * pv_stability
```

**Score Delta Factor:**
```
score_delta = prev_score - score  (positive = losing ground)
score_factor = clamp(0.75 + 0.05 * score_delta / 100.0, 0.75, 1.5)
```

**Node Distribution Factor:**
```
not_best_pct = 1.0 - (best_move_node_count / total_nodes)
node_factor = 0.55 + 2.0 * not_best_pct
```

**Combined:**
```
combined_factor = stability_factor * score_factor * node_factor
adjusted_time = clamp(soft_budget * combined_factor, MIN_MOVE_TIME_MS, hard_limit)
```

**Soft stop:** `elapsed >= adjusted_time`
**Hard stop:** `elapsed + estimated_next_iteration_time > hard_limit`

Where `estimated_next_iteration_time = iteration_time * branching_factor` and
`branching_factor = iteration_nodes / prev_iteration_nodes`.

Additionally, stop immediately on mate score.

### 11.4. Slow-Mover / Ponder

There is no explicit slow-mover or ponder logic. The time allocation is purely
formulaic from the UCI time/inc/movestogo parameters.

### 11.5. Move Overhead

`MOVE_OVERHEAD_MS = 30` — subtracted from available time before budgeting.
This reserves ~30ms per move for GUI/process latency.

---

## 12. Iterative Deepening Loop

### 12.1. Main Loop

```
for depth in 1..=limits.max_depth {
    ctx.root_depth = depth;
    score = aspiration_search(board, ctx, depth, prev_score, &mut root_pv);
    if ctx.stopped { break; }
    // UCI info output
    // Time management checks
    // Update prev_* values
}
```

### 12.2. Aspiration Widening

See section 1.3.

### 12.3. Time Checks Between Iterations

After each iteration (see section 11.3), a combined stability/score/node-factor
decision is made. If soft time is reached or hard time would be exceeded by
another iteration, the loop breaks.

### 12.4. Fallback Best Move

If the search was stopped before any iteration completed (best_move still MOVE_NONE),
a fallback picks the first legal move from the root position:

```
let list = gen_moves(board, ctx.atk);
for each move: if legal, use as best_move
```

---

## 13. Root Search

### 13.1. Entry Point

```rust
pub fn search(board: &mut Board, ctx: &mut SearchContext) -> SearchResult
```

If `options.search.lazy_smp == true && threads > 1 && nodes == 0`, delegates to
`lazy_smp_search`. Otherwise calls `search_single`.

### 13.2. Lazy SMP

Multiple worker threads share the same TT:
1. Worker 0 is the "main" thread using `search_single` directly
2. Workers 1..N are spawned via `std::thread::scope`
3. Each worker creates its own `SearchContext` (separate history, killer, etc.)
4. Non-primary workers set `ctx.smp_worker_id = worker_id`
5. At ply 0, non-primary workers add a large bonus to a different root move:
   ```
   if ply == 0 && smp_worker_id > 0 && list.count > 1 {
       idx = smp_worker_id % list.count;
       list.scores[idx] += 3_000_000;  // dominates all other scores
   }
   ```
6. When the main thread finishes, it sets `stop_flag = true` and joins all workers
7. Total nodes = sum across all workers

No special care for TT collisions (Lazy SMP = cheap, shared TT).

### 13.3. Root Move Ordering

Root moves are scored via `score_moves()` just like internal nodes.
The TT move from the root TT entry is ordered first if present.

Per-worker root move diversity is achieved via the `3_000_000` bonus (see above).

### 13.4. Multi-PV

Multi-PV is not implemented. The engine returns a single best move.

### 13.5. Best-Move Selection

The best move is `root_pv[0]` from the last completed iteration.
If no root PV was produced (stopped before iteration 1 completes), falls back
to the first legal move.

---

## 14. SEE (Static Exchange Evaluation)

### 14.1. Algorithm

Iterative (not recursive), using a gain array:

```
gain[0] = captured_value + promotion_gain
For each depth:
    1. Find least-valuable attacker of the attacking side at the target square
    2. Remove attacker from occupancy
    3. Place attacker piece on target square (captured pieces already removed)
    4. If the next mover has attackers:
       gain[depth+1] = victim_value - gain[depth]
    5. Flip side, loop

After loop:
    For depth descending: gain[depth] = -max(gain[depth+1], -gain[depth])
```

### 14.2. Initial Setup

```
mover_type = piece_type(mover)
moved_type = if promotion { promo_piece } else { mover_type }
captured_value = material value of captured piece (or 100 for en-passant)
promotion_gain = if promotion: moved_type.material_value() - PAWN_VALUE else 0
```

The board pieces and occupancy are copied to local arrays for manipulation.
The actual board is not modified during SEE.

### 14.3. Least-Valuable Attacker (LVA) Selection

```
fn least_valuable_attacker(target, color, occ, pieces, atk, king_sq)
    -> Option<(Square, PieceType)>
```

Iterates piece types Pawn -> Knight -> Bishop -> Rook -> Queen -> King.
For each:
1. Find attackers of that type for the given color
2. Fast path: first attacker is usually not pinned — return immediately
3. Slow path: if the first attacker IS pinned, scan remaining attackers
4. For King: always assume it's not pinned (kings are never pinned by definition)

### 14.4. Pin Detection

```
fn is_pinned(king_sq, sq, color, occ, pieces, atk, target_sq) -> bool
```

A piece is absolutely pinned if removing it from its square would reveal
an enemy sliding piece attacking the king — UNLESS the piece is moving
along the same ray toward the pinner (i.e., capturing the pinner or staying
on the critical line).

Algorithm:
1. Fast early exit: check if piece shares a line (rank/file/diagonal) with king
   (>99% of calls return false here)
2. If moving along the same line toward the pinner or along the pin line: not pinned
3. Otherwise, check if removing the piece reveals a slider attacking the king
   (the expensive magic bitboard path — <1% of calls)

### 14.5. Usage

SEE is used in:
1. **QSearch pruning** (when enabled): prune captures with SEE < 0 (non-promotions)
2. **ProbCut**: check if capture's SEE >= prob_beta - static_eval
3. **Move ordering**: SEE is NOT used directly in move ordering — captures use
   MVV-LVA + cap history instead. SEE is only used for pruning decisions.

---

## 15. Singular Extensions and Multi-Cut

### 15.1. Singular Extension Entry Conditions

Performed when ALL of:
- `depth >= 8`
- `m == tt_move`
- `excluded_move.is_none()`
- `ply > 0`
- `!in_check`
- TT entry exists with `entry.depth >= depth - 3`
- TT bound is `Lower` or `Exact`
- TT score is not a mate score

### 15.2. Singular Test

```
singular_beta = tt_score - depth / 2

singular_score = alpha_beta(board, ctx, SearchNode{
    alpha: singular_beta - 1,
    beta: singular_beta,
    depth: (depth - 1) / 2,
    ply: ply,
    is_pv: false,
    excluded_move: Some(tt_move),
})
```

### 15.3. Extension Amount

If `singular_score < singular_beta`:
```
extension = 1

// Multi-level (Reckless-style):
double_margin = depth / 2 + depth          // 1.5 * depth
triple_margin = depth / 2 + depth * 3 / 2  // 2.0 * depth

if singular_score < singular_beta - double_margin:
    extension += 1
if singular_score < singular_beta - triple_margin:
    extension += 1
```

Max extension = 3 (from singular alone, before recapture extension).

Cap: `ply < ctx.root_depth + 8` — prevents search explosion at deep plies.

### 15.4. Multi-Cut

If `singular_score >= singular_beta` AND `singular_beta >= beta`:
```
// multi-cut
return beta
```
The non-tt-move searches all failed to beat the enhanced beta, so the
node is a cut node — return beta immediately (multi-cut pruning).

### 15.5. Recapture Extension

Applied when ALL of:
- `is_pv`
- `ply > 0`
- `is_capture` (current move)
- Previous move (at ply-1) was tactical (`is_tactical == true`)
- Current move captures to the SAME square as the previous move

Effect: `extension += 1`

### 15.6. Threat Extension

Applied when ALL of:
- `ply > 0`
- Previous move had `ctx.stack[ply-1].lmr_reduction >= 3`
- `!improving`
- `depth >= 2`

Effect: `depth += 1`

### 15.7. Check Extension

Applied when:
- Side to move is in check
- `ply < ply_limit` where `ply_limit = ctx.root_depth as usize + 2`

Effect: `depth += 1`

### 15.8. ProbCut

Applied when ALL of:
- `!is_pv`
- `!in_check`
- `depth >= 5`
- `!is_mate_score(beta)`

**ProbCut beta:** `prob_beta = beta + 150`

**TT validity check:** Only run ProbCut if the TT does NOT contain an
`Upper` bound entry at depth >= depth-4 with score < prob_beta.

**Search:** For each capture where `SEE >= prob_beta - static_eval`:
- Up to all qualifying captures are tried (not limited)
- Zero-window search at `depth - 4`: search(alpha=-prob_beta, beta=-prob_beta+1)
- If any returns `score >= prob_beta`: cutoff, return `prob_beta`

---

## 16. Complete Constants Reference

### Aspiration Window

| Constant | Value | Description |
|----------|-------|-------------|
| `ASPIRATION_DELTA` | `25` | Initial half-width (cp) |
| `ASPIRATION_MIN_DEPTH` | `4` | Minimum depth for aspiration |
| `ASPIRATION_MAX_EXPANSIONS` | `4` | Max window expansions before full re-search |

### Correction History

| Constant | Value | Description |
|----------|-------|-------------|
| `CORRHIST_LIMIT` | `1024` | Max absolute value per entry |
| `CORRHIST_DIVISOR` | `128` | Correction applied as raw / 128 |
| `CORRHIST_GRAVITY` | `1024` | Gravity for correction updates |
| `PAWN_CORR_SIZE` | `16384` | Pawn correction buckets |
| `NONPAWN_CORR_SIZE` | `16384` | Non-pawn correction buckets |
| `CONT_CORR_SIZE` | `384` | Continuation correction (6*64) |
| `CORR_W1` | `3` | Pawn correction weight |
| `CORR_W2` | `3` | Non-pawn correction weight |
| `CORR_W3` | `3` | Continuation correction weight |
| `corr_w_rfp()` | `2` (env: `BOA_CORR_W_RFP`) | RFP correction weight |
| `corr_w_nmp()` | `1` (env: `BOA_CORR_W_NMP`) | NMP correction weight |
| `corr_w_ffp()` | `1` (env: `BOA_CORR_W_FFP`) | FFP correction weight |

### Reverse Futility Pruning

| Constant | Value | Description |
|----------|-------|-------------|
| `RFP_MAX_DEPTH` | `8` | Max depth for RFP |
| `RFP_MARGIN_PER_DEPTH` | `60` | Margin multiplier (quadratic: 60 * d² / 2) |

### Forward Futility Pruning

| Constant | Value | Description |
|----------|-------|-------------|
| `FFP_MAX_DEPTH` | `4` | Max remaining depth |
| `FFP_MARGIN_PER_DEPTH` | `50` | Base margin per depth: `50 * depth` |
| `FFP_W_IDX` | `40.0` | Move-index uncertainty weight |
| `FFP_W_HIST` | `20.0` | History-score uncertainty weight |
| `FFP_HISTORY_NORMALIZER` | `32768` | History normalization divisor |
| `FFP_BUFFER` | `0` | Safety buffer |
| `FFP_MAX_RANK` | `60` | Max move index for log-scaled uncertainty |

### Null Move Pruning

| Constant | Value | Description |
|----------|-------|-------------|
| `NULL_MOVE_MIN_DEPTH` | `3` | Min depth for NMP |

### Late Move Reductions

| Constant | Value | Description |
|----------|-------|-------------|
| `LMR_FULL_DEPTH_MOVES` | `3` | Moves before LMR starts |
| `LMR_MIN_DEPTH` | `3` | Minimum depth for LMR |
| `LMR_LOG_DIVISOR` | `2.0` | Log product divisor |
| `LMR_HISTORY_NORMALIZER` | `4096` | History normalization for LMR |
| `LMR_NODE_TYPE_SCALING` | `true` | Enable PV/cut node type scaling |

### Quiescence Search

| Constant | Value | Description |
|----------|-------|-------------|
| `DELTA_PRUNING_MARGIN` | `200` | CP margin for delta pruning |

### History

| Constant | Value | Description |
|----------|-------|-------------|
| `HISTORY_GRAVITY` | `16384` | Gravity constant (all history tables) |
| `CAP_HISTORY_DIVISOR` | `16` | Weight of capture history in ordering |

### Time Management

| Constant | Value | Description |
|----------|-------|-------------|
| `DEFAULT_MOVES_TO_GO` | `30` | Assumed remaining moves |
| `MIN_MOVE_TIME_MS` | `10` | Minimum time allocation (ms) |
| `HARD_TIME_MULTIPLIER` | `5` | Hard limit = soft * 5 |
| `MOVE_OVERHEAD_MS` | `30` | GUI/process latency reserve (ms) |

### Internal Iterative Deepening

| Constant | Value | Description |
|----------|-------|-------------|
| `IID_MIN_DEPTH` | `5` | Minimum depth for IID |
| `IID_REDUCTION` | `2` | Depth reduction for IID sub-search |

### Singular Extension

| Constant | Value | Description |
|----------|-------|-------------|
| Min depth | `8` | Minimum depth for singular extension test |
| TT depth requirement | `depth - 3` | TT entry must be at least this deep |
| Searched depth | `(depth - 1) / 2` | Half-ish depth for the singular search |
| Singular margin | `depth / 2` | `singular_beta = tt_score - depth/2` |
| Double margin | `depth / 2 + depth` | `= 1.5 * depth` for double extension |
| Triple margin | `depth / 2 + depth * 3/2` | `= 2.0 * depth` for triple extension |
| Ply cap | `ctx.root_depth + 8` | Prevents explosion at deep plies |

### ProbCut

| Constant | Value | Description |
|----------|-------|-------------|
| Min depth | `5` | Minimum depth |
| Beta offset | `+150` | `prob_beta = beta + 150` |
| Depth reduction | `4` | `depth - 4` subsearch |

### Razoring

| Condition | Value | Description |
|-----------|-------|-------------|
| Max depth | `4` | Only at shallow depths |
| Margin | `static_eval + 150*depth <= alpha` | Margin per depth ply |

### Check Extension

| Cap | `root_depth + 2` | Absolute ply limit for check extensions |

### Threat Extension

| Condition | Value | Description |
|-----------|-------|-------------|
| LMR threshold | `>= 3` | Previous move must have had LMR >= 3 |
| Improving | `false` | Only when not improving |
| Min depth | `>= 2` | Minimum current depth |

### History Bonus/Malus

| Formula | Value Range |
|---------|-------------|
| `history_delta(d, strong)` | `min(175 * (d + strong), 1409)` — strong = 0|1 |
| `history_malus(d)` | `-clamp(196*d - 25, -1047, 1047)` |

### Prior-Move Fail-Low Reward

| Formula | Bounds |
|---------|--------|
| `factor = min(88 + 17 * moves_searched, 229)` | [88, 229] |
| `bonus = factor * min(180*d - 37, 2414) / 128` | variable |

### Search Termination

| Constant | Value |
|----------|-------|
| `MAX_PLY` | (external constant, effectively the stack size of 128) |

### Correction History Update

| Condition | Value |
|-----------|-------|
| Min depth | `depth >= 4` |
| Min diff | `abs(diff) >= 5` |
| Mate score exclusion | Yes |
| Bonus formula | `clamp(diff * depth / 4, -256, 256)` (`CORRHIST_LIMIT / 4`) |

---

## 16b. Implicit Engine Constants

| Constant | Value | Notes |
|----------|-------|-------|
| `SCORE_INF` | `1_000_000` | Used as +/- infinity bound |
| `SCORE_MATE` | `1_000_000` | Also 1_000_000 for mate scores |
| `SCORE_DRAW` | `0` | Draw score before contempt |
| Piece: P / N / B / R / Q / K | 100 / 320 / 330 / 500 / 900 / 20_000 | `material_value()` |
| Max depth stored in TT | `127` | `depth.min(127)` |

---

## Search Flow Summary

```
search()
  ├─ lazy_smp (optional: parallel root search with shared TT)
  └─ search_single()
       ├─ Time budget computation
       └─ Iterative deepening loop (depth 1..=max_depth)
            └─ aspiration_search()
                 └─ alpha_beta()
                      ├─ Stop check
                      ├─ MAX_PLY guard → evaluate
                      ├─ Draw detection (50-move, insufficient material, repetition)
                      ├─ Syzygy probe
                      ├─ Mate distance pruning
                      ├─ Check extension (if in check)
                      ├─ TT probe → try_tt_cutoff
                      ├─ IID (if no TT move, depth >= 5, !in_check, !cut_node)
                      ├─ Static eval + correction
                      ├─ Improving detection
                      ├─ Threat extension
                      ├─ RFP
                      ├─ Razoring
                      ├─ Null move pruning
                      ├─ Move generation + ordering
                      ├─ Lazy SMP root bonus
                      ├─ ProbCut
                      ├─ Move loop:
                      │   ├─ Singular extension / multi-cut
                      │   ├─ Recapture extension
                      │   ├─ FFP
                      │   ├─ History/continuation pruning
                      │   ├─ LMR computation
                      │   ├─ PVS search (first move full, rest zero-window)
                      │   ├─ Re-search on reduction fail-high
                      │   ├─ Failed-move history updates
                      │   ├─ Beta cutoff → history updates
                      │   └─ Best score tracking
                      ├─ Failed-low prior-move bonus
                      ├─ Correction history update
                      └─ TT store
```
