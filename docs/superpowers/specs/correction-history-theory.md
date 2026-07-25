# Correction History — Theory and Implementation

## Overview

Correction History is Boa's runtime statistical learning system. It detects
systematic biases in the static evaluation function and corrects them online
during search. Unlike NNUE (which replaces the eval), Correction History
complements it — raw static eval is computed as usual, then a table lookup adds
a bias correction learned from previous search results.

The core insight: if position type X always produces eval +50 but search
consistently returns +20, there's a +30 eval hole. Correction History learns
this +30 bias so future positions of type X get corrected automatically.

## Key Design

Correction operates at the *position-type* level, keyed by Zobrist hashes of
subsets of the board (pawn structure, non-pawn piece configuration). This
provides generalization across similar positions without learning per-position.

The system has four correction sources:

| Source | Key | What it captures |
|--------|-----|------------------|
| **Pawn correction** | `pawn_hash % 16384` | Static pawn structure bias |
| **Non-pawn (White)** | `non_pawn_hash(White) % 16384` | White piece placement bias |
| **Non-pawn (Black)** | `non_pawn_hash(Black) % 16384` | Black piece placement bias |
| **Continuation correction** | (prev1, prev2) piece×to pairs | Sequential move-pattern bias |

## Constants

```
CORRHIST_LIMIT       = 1024   // maximum abs value stored per entry
CORRHIST_DIVISOR     = 128    // correction / 128 = centipawn adjustment
CORRHIST_GRAVITY     = 1024   // gravity for damped update
PAWN_CORR_SIZE       = 16384  // pawn correction buckets
NONPAWN_CORR_SIZE    = 16384  // non-pawn correction buckets
CONT_CORR_SIZE       = 384    // continuation correction dimension (6 pieces × 64 squares)
CORR_W1 = 3                   // pawn correction weight
CORR_W2 = 3                   // non-pawn correction weight (each color)
CORR_W3 = 3                   // continuation correction weight
```

The weights were reduced 10× from initial values (30/35/27) after testing showed
the original values produced average corrections of 68 cp, flipping 40% of RFP
decisions and causing -69 Elo regression.

## Hash Computation

### Pawn hash

Uses the Zobrist key already maintained by the board. Pawn structure changes
infrequently (only on pawn moves), making this a stable position-type signal:

```rust
pawn_idx = board.pawn_hash as usize % PAWN_CORR_SIZE
```

### Non-pawn hash

Computed per-color from the Zobrist keys of non-pawn pieces (N, B, R, Q, K).
Two separate hashes — one per color — so the system can distinguish "White's
pieces are well-placed" from "Black's pieces are well-placed":

```rust
fn non_pawn_hash(board, z, color) -> u64 {
    let mut h = 0;
    for pt in [Knight, Bishop, Rook, Queen, King] {
        for each piece of pt owned by color:
            h ^= z.piece_sq[color][pt][square];
    }
    h
}
```

These hashes are cached in `PlyInfo.non_pawn_hashes` to avoid recomputing twice
per node (once for `compute_correction`, once for `update_correction`).

## Correction Computation

Called once per node before any pruning decision:

```rust
fn compute_correction(ctx, board, ply) -> i32 {
    let stm = board.side;

    // Primary corrections
    let mut corr = CORR_W1 * ctx.pawn_corr[stm][pawn_idx]
                 + CORR_W2 * ctx.nonpawn_corr_w[stm][np_idx_w]
                 + CORR_W2 * ctx.nonpawn_corr_b[stm][np_idx_b];

    // Continuation correction (if ply >= 2)
    if ply >= 2 {
        let (prev1, prev2) = previous two moves' (piece_type, to_sq);
        corr += CORR_W3 * ctx.cont_corr[stm][prev1][prev2];
    }

    corr
}
```

The corrected eval used by search:
```
corrected_eval = raw_static_eval + correction / CORRHIST_DIVISOR
```

## Correction Update

Called once per node AFTER search returns `best_score`. The update learns the
difference between the search result and the raw static eval:

```rust
fn update_correction(ctx, board, depth, best_score, raw_eval, ply, bound) {
    // Guard: only update at depth ≥ 4 (shallow depths are tactical noise)
    if depth < 4: return;

    // Compute error: search result minus raw eval
    let mut diff = best_score - raw_eval;

    // Clamp by bound type to avoid updating noise in the wrong direction
    if bound == Lower:  diff = diff.max(0);  // search ≥ beta: eval was too low
    if bound == Upper:  diff = diff.min(0);  // search ≤ alpha: eval was too high

    // Skip negligible errors (|diff| < 5 cp)
    // Skip mate scores (would inject massive spikes for unrelated positions)

    // Bonus scales with depth (deeper = more reliable signal)
    let bonus = (diff * depth / 4).clamp(-CORRHIST_LIMIT/4, CORRHIST_LIMIT/4);

    // Damped update: new = old + bonus - (old * |bonus|) / GRAVITY
    // This is a form of exponential moving average with gravity-controlled
    // decay. Large corrections overshoot less; small corrections accumulate.

    for each table (pawn, nonpawn_w, nonpawn_b, cont):
        old = table[index];
        table[index] = old + bonus - (old * abs(bonus)) / CORRHIST_GRAVITY;
}
```

The damped update formula is the key innovation:
```
new = old + bonus - (old × |bonus|) / GRAVITY
```

When `|old|` is small, the gravity term is negligible and the update is nearly
linear. When `|old|` is large, gravity pulls it back, preventing runaway
correction values from a single noisy search result. Over many samples, this
converges to the true systematic bias.

## Continuation Correction

A 2D table indexed by the previous move's (piece_type × 64 + to_sq) and the
move before that's same encoding. This captures sequential patterns like "after
knight-f3 and bishop-c4, the eval tends to be overoptimistic by 15 cp."

The table is `[2][384][384]` where 384 = 6 pieces × 64 squares. Two copies
(one per side to move) since the same move sequence can mean different things
depending on whose turn it is.

## Integration with Search

1. At the start of `alpha_beta()`, after static eval is computed:
   - `compute_correction()` is called
   - `corrected_eval = raw_eval + correction / CORRHIST_DIVISOR`
   - The corrected eval feeds into all pruning decisions (FFP, RFP, null move,
     improving flag, LMR)

2. After the search loop completes and `best_score` is determined:
   - `update_correction()` is called with the actual best_score vs raw_eval
   - Note: uses `raw_eval` (not `corrected_eval`) — the correction learns the
     TOTAL eval error, not the residual after correction

3. Correction value is stored per-ply in `PlyInfo.correction_value` for probe
   diagnostics.

## Table Layout

```
pawn_corr:        [2][16384]  i32   // [side_to_move][pawn_hash % 16384]
nonpawn_corr_w:   [2][16384]  i32   // [side_to_move][non_pawn_hash(White) % 16384]
nonpawn_corr_b:   [2][16384]  i32   // [side_to_move][non_pawn_hash(Black) % 16384]
cont_corr:        [2][384][384] i32  // [side_to_move][prev1_piece_to][prev2_piece_to]
```

All tables are per-thread (allocated in `SearchContext`), so no synchronization
is needed. Total size: ~1.3 MB per thread.

The correction tables are initialized to zero and persist for the entire game.
They are NOT cleared between moves — the learning is continuous and adapts to
the specific opponent/position type over the course of the game. They ARE
cleared on "ucinewgame" to start fresh for each game.

## Historical Tuning Notes

- Initial implementation used weights 30/35/27 → corrections averaged 68 cp →
  flipped 40% of RFP decisions → **-69 Elo**
- Reduced to weights 3/3/3 → corrections average ~8-12 cp → stable ±0 baseline
- The system provides a small but reliable Elo gain in SPRT testing when properly
  tuned (typically +5-15 Elo at fast time controls)
- Mate score filtering is critical — without it, a single forced mate path can
  corrupt the tables for an entire position type bucket
