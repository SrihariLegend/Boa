# PK Network Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Wire in a zero-weight PK network (256→64→32→2 MLP) that replaces `pawn_structure()` + `king_safety()` eval components, caches output in the pawn hash table.

**Architecture:** New `src/eval/pk_network.rs` module with static weights, feature extraction, forward pass, and cache wrapper. Existing `pawn_structure()` and `king_safety()` are stubbed to `(0, 0)`. The eval pipeline calls `pk_evaluate()` instead. Probe events added for diagnostics.

**Tech Stack:** Pure Rust — no new dependencies. f32 arithmetic, static arrays, RefCell cache.

## Global Constraints

- All initial weights are zero — network contributes nothing until trained
- Cache key must fold king squares via `king_sq_hash()` to avoid stale hits
- Output from `pk_evaluate()` is always White's perspective before caching
- Nothing is deleted — old functions stubbed to `(0, 0)` for tuner/diagnostics compatibility
- `EvalParams` and `EvalOptions` struct layout unchanged (serialization compatibility)
- PAWN_CACHE_SIZE: 1024 → 4096

---

## File Structure

| File | Responsibility |
|------|---------------|
| `src/eval/pk_network.rs` | **New** — weights, `pk_features()`, `pk_forward()`, `pk_evaluate()` |
| `src/eval/mod.rs` | Add `mod pk_network`, pub-use `pk_network::pk_evaluate` |
| `src/eval/types.rs` | Replace pawn_structure + king_safety blocks with `pk_evaluate()` call; add `pk_network_*` fields to `EvalBreakdown`, zero out deprecated fields |
| `src/eval/pawns.rs` | `PAWN_CACHE_SIZE` 1024 → 4096; stub `pawn_structure()` body to `(0, 0)` |
| `src/eval/king.rs` | Stub `king_safety()` body to `(0, 0)`; keep `chebyshev_distance()` |
| `src/probe/events.rs` | Add `PkNetworkEvent` struct with typ `"pk"` fields |
| `src/probe/mod.rs` | Add `PkNetwork(PkNetworkEvent)` variant to `ProbeEvent` enum; add `"pk"` legend to `meta_json()` |

---

### Task 1: Create `src/eval/pk_network.rs`

**Files:**
- Create: `src/eval/pk_network.rs`

**Interfaces:**
- Produces:
  - `pub fn pk_features(board: &Board) -> [f32; 256]`
  - `pub fn pk_forward(features: &[f32; 256]) -> (i32, i32)`
  - `pub fn pk_evaluate(board: &Board, cache: &RefCell<PawnEvalCache>) -> (i32, i32)`
- Consumes: `Board`, `Color`, `PieceType`, `PawnEvalCache`, `NO_SQUARE` from crate types (already available)

- [ ] **Step 1: Write the module**

Create `src/eval/pk_network.rs`:

```rust
// ============================================================
// PK Network — small MLP evaluating pawn structure + king safety.
//
// 256 inputs → 64 hidden (ReLU) → 32 hidden (ReLU) → 2 outputs (mg, eg)
// Output is cached in the pawn hash table.  Weights are zero-initialised;
// a separate Python training pipeline produces the trained arrays.
//
// Spec: docs/superpowers/specs/2026-07-26-pk-network-design.md
// ============================================================

use crate::board::Board;
use crate::eval::PawnEvalCache;
use crate::types::*;
use std::cell::RefCell;

// ---- Weights ----

// Layer 1: 256 → 64
static L1_WEIGHTS: [f32; 256 * 64] = [0.0; 16384]; // row-major: [neuron][input]
static L1_BIASES:  [f32; 64]       = [0.0; 64];

// Layer 2: 64 → 32
static L2_WEIGHTS: [f32; 64 * 32]  = [0.0; 2048];  // row-major: [neuron][input]
static L2_BIASES:  [f32; 32]       = [0.0; 32];

// Output: 32 → 2
static OUT_WEIGHTS: [f32; 32 * 2]  = [0.0; 64];    // [0..32]=mg weights, [32..64]=eg weights
static OUT_BIASES:  [f32; 2]       = [0.0; 2];

// Total: 18,594 f32 ≈ 74 KB

// ---- Feature extraction ----

/// Extract 256 f32 features.  Always from the perspective of the side to move,
/// mirrored so the network evaluates as if it were White.
///
/// Slot layout:
///   [0..64]    — our pawns (one-hot per square, rank-relative)
///   [64..128]  — their pawns (one-hot per square, rank-relative)
///   [128..192] — our king square (one-hot)
///   [192..256] — their king square (one-hot)
pub fn pk_features(board: &Board) -> [f32; 256] {
    let mut features = [0.0f32; 256];

    let flip = if board.side == Color::Black { 56usize } else { 0usize };

    let (our_pawns, their_pawns, our_king, their_king) = if board.side == Color::White {
        (
            board.pieces[0][PieceType::Pawn as usize],
            board.pieces[1][PieceType::Pawn as usize],
            board.king_sq[0],
            board.king_sq[1],
        )
    } else {
        (
            board.pieces[1][PieceType::Pawn as usize],
            board.pieces[0][PieceType::Pawn as usize],
            board.king_sq[1],
            board.king_sq[0],
        )
    };

    // Pawns: iterate only set bits via trailing_zeros + bb &= bb - 1
    let mut bb = our_pawns;
    while bb != 0 {
        let sq = bb.trailing_zeros() as usize;
        features[sq ^ flip] = 1.0;
        bb &= bb - 1;
    }
    bb = their_pawns;
    while bb != 0 {
        let sq = bb.trailing_zeros() as usize;
        features[64 + (sq ^ flip)] = 1.0;
        bb &= bb - 1;
    }

    // Kings: one-hot
    if our_king != NO_SQUARE {
        features[128 + (our_king as usize ^ flip)] = 1.0;
    }
    if their_king != NO_SQUARE {
        features[192 + (their_king as usize ^ flip)] = 1.0;
    }

    features
}

// ---- Forward pass ----

#[inline]
fn relu(x: f32) -> f32 {
    if x > 0.0 { x } else { 0.0 }
}

/// Forward pass. Returns (mg, eg) in centipawns from the **side-to-move**
/// perspective.  Caller converts to White's perspective if needed.
pub fn pk_forward(features: &[f32; 256]) -> (i32, i32) {
    // Layer 1: 256 → 64, ReLU
    let mut h1 = [0.0f32; 64];
    for n in 0..64 {
        let base = n * 256;
        let mut sum = L1_BIASES[n];
        for i in 0..256 {
            sum += features[i] * L1_WEIGHTS[base + i];
        }
        h1[n] = relu(sum);
    }

    // Layer 2: 64 → 32, ReLU
    let mut h2 = [0.0f32; 32];
    for n in 0..32 {
        let base = n * 64;
        let mut sum = L2_BIASES[n];
        for i in 0..64 {
            sum += h1[i] * L2_WEIGHTS[base + i];
        }
        h2[n] = relu(sum);
    }

    // Output: 32 → 2, linear (no activation)
    let mut mg = OUT_BIASES[0];
    let mut eg = OUT_BIASES[1];
    for i in 0..32 {
        mg += h2[i] * OUT_WEIGHTS[i];       // OUT_WEIGHTS[0 * 32 + i]
        eg += h2[i] * OUT_WEIGHTS[32 + i];   // OUT_WEIGHTS[1 * 32 + i]
    }

    (mg.round() as i32, eg.round() as i32)
}

// ---- Cache wrapper ----

#[inline]
fn king_sq_hash(sq: Square) -> u64 {
    (sq as u64).wrapping_mul(0x9E3779B97F4A7C15)
}

/// Evaluate the PK network for a position, with pawn-hash caching.
/// Returns (mg, eg) from **White's perspective**.
///
/// The cache key folds in king squares alongside pawn_hash so that
/// king moves (which don't change pawn_hash) produce cache misses.
pub fn pk_evaluate(board: &Board, cache: &RefCell<PawnEvalCache>) -> (i32, i32) {
    let our_king = board.king_sq[board.side as usize];
    let their_king = board.king_sq[board.side.flip() as usize];
    let key = board.pawn_hash
        ^ king_sq_hash(our_king)
        ^ king_sq_hash(their_king);

    if let Some(cached) = cache.borrow().probe(key) {
        return cached;
    }

    let features = pk_features(board);
    let (mg, eg) = pk_forward(&features);

    // Convert side-to-move perspective → White's perspective before caching.
    // Accumulators in mod.rs are always White-relative.
    let sign = if board.side == Color::White { 1 } else { -1 };
    let result = (mg * sign, eg * sign);

    cache.borrow_mut().store(key, result.0, result.1);
    result
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_pk_features_startpos() {
        let board = Board::startpos();
        let feats = pk_features(&board);
        // Should have 256 elements
        assert_eq!(feats.len(), 256);
        // White has 8 pawns, should be in our_pawns slot
        let our_pawn_count: usize = feats[0..64].iter().map(|&f| f as usize).sum();
        assert_eq!(our_pawn_count, 8);
        // Black has 8 pawns, should be in their_pawns slot
        let their_pawn_count: usize = feats[64..128].iter().map(|&f| f as usize).sum();
        assert_eq!(their_pawn_count, 8);
        // White king on e1
        assert_eq!(feats[128 + 4], 1.0); // e1 = square 4
        // Black king on e8
        assert_eq!(feats[192 + 4], 1.0); // e8 = square 4, mirrored for White STM
    }

    #[test]
    fn test_pk_features_black_perspective() {
        let board = Board::from_fen(
            "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR b KQkq - 0 1"
        ).unwrap();
        let feats = pk_features(&board);
        // Now Black's pawns are "our pawns"
        let our_pawn_count: usize = feats[0..64].iter().map(|&f| f as usize).sum();
        assert_eq!(our_pawn_count, 8);
        // Black king on e8, mirrored to e1 (square 4)
        assert_eq!(feats[128 + 4], 1.0);
    }

    #[test]
    fn test_pk_forward_zero_weights_returns_zero() {
        let features = [0.0f32; 256];
        let (mg, eg) = pk_forward(&features);
        assert_eq!(mg, 0);
        assert_eq!(eg, 0);
    }

    #[test]
    fn test_pk_evaluate_startpos_returns_zero() {
        let board = Board::startpos();
        let cache = RefCell::new(PawnEvalCache::new());
        let (mg, eg) = pk_evaluate(&board, &cache);
        assert_eq!(mg, 0);
        assert_eq!(eg, 0);
    }
}
```

- [ ] **Step 2: Run tests to verify compilation and pass**

```sh
cargo test -q -- eval::pk_network 2>&1 | tail -20
```

Expected: compile OK, all 4 tests pass (zero weights return 0).

- [ ] **Step 3: Commit**

```sh
git add src/eval/pk_network.rs
git commit -m "eval: add PK network module with zero-weight forward pass

256→64→32→2 MLP replacing pawn_structure + king_safety.
Feature extraction uses perspective trick (always evaluates as White),
pawn hash caching with king squares folded into key.

Co-Authored-By: Claude <noreply@anthropic.com>"
```

---

### Task 2: Bump Pawn Cache Size and Stub pawn_structure

**Files:**
- Modify: `src/eval/pawns.rs`

**Interfaces:**
- Modifies: `PAWN_CACHE_SIZE` constant
- Modifies: `pawn_structure()` return to `(0, 0)`
- Consumes: nothing new

- [ ] **Step 1: Change PAWN_CACHE_SIZE**

In `src/eval/pawns.rs`, line 299, change:
```rust
const PAWN_CACHE_SIZE: usize = 1024;
```
to:
```rust
const PAWN_CACHE_SIZE: usize = 4096;
```

- [ ] **Step 2: Stub pawn_structure()**

In `src/eval/pawns.rs`, find function `pub(in crate::eval) fn pawn_structure(board: &Board) -> (i32, i32)` starting at line 167. Replace its body:

```rust
pub(in crate::eval) fn pawn_structure(board: &Board) -> (i32, i32) {
    // Replaced by PK network — see pk_network::pk_evaluate().
    // Stubbed to (0, 0) to keep tuner/diagnostics compiling.
    let _ = board;
    (0, 0)
}
```

The `let _ = board;` silences the unused-parameter warning without renaming the parameter (which would change the function signature that diagnostics code may call by name).

- [ ] **Step 3: Build check**

```sh
cargo check 2>&1 | tail -10
```

Expected: compile OK, no warnings.

- [ ] **Step 4: Run pawn eval tests**

```sh
cargo test -q -- eval::tests 2>&1 | tail -20
```

Expected: existing eval tests still pass (they now get 0 for pawn_structure but the tests' assertions may or may not check that — note any failures and investigate if they're pawn-specific).

- [ ] **Step 5: Commit**

```sh
git add src/eval/pawns.rs
git commit -m "eval: bump pawn cache to 4096, stub pawn_structure for PK network

PAWN_CACHE_SIZE 1024->4096 (64 KB). pawn_structure() returns (0, 0);
replaced by pk_network::pk_evaluate().

Co-Authored-By: Claude <noreply@anthropic.com>"
```

---

### Task 3: Stub king_safety

**Files:**
- Modify: `src/eval/king.rs`

**Interfaces:**
- Modifies: `king_safety()` to return `(0, 0)`
- Keeps: `chebyshev_distance()` (used by search correction history)

- [ ] **Step 1: Stub king_safety()**

In `src/eval/king.rs`, find function `pub(in crate::eval) fn king_safety(board: &Board, ctx: &EvalContext) -> (i32, i32)` starting at line 10. Replace its body:

```rust
pub(in crate::eval) fn king_safety(board: &Board, ctx: &EvalContext) -> (i32, i32) {
    // Replaced by PK network — see pk_network::pk_evaluate().
    // Stubbed to (0, 0) to keep tuner/diagnostics compiling.
    let _ = (board, ctx);
    (0, 0)
}
```

Keep `chebyshev_distance()` at the bottom of the file intact — it's used elsewhere.

- [ ] **Step 2: Build check**

```sh
cargo check 2>&1 | tail -10
```

Expected: compile OK, no warnings about unused code in king.rs (the stubs suppress the function-level warnings; helpers like `enemy_is_safe` inside the old body are gone and won't trigger).

- [ ] **Step 3: Commit**

```sh
git add src/eval/king.rs
git commit -m "eval: stub king_safety for PK network

king_safety() returns (0, 0); replaced by pk_network::pk_evaluate().
chebyshev_distance() kept — used by search correction history.

Co-Authored-By: Claude <noreply@anthropic.com>"
```

---

### Task 4: Integrate PK Network into Eval Pipeline

**Files:**
- Modify: `src/eval/mod.rs`
- Modify: `src/eval/types.rs`

**Interfaces:**
- Produces: `pub(crate) use pk_network::pk_evaluate;` (exported from mod.rs)
- Modifies: `evaluate_breakdown()` to call `pk_evaluate()` instead of `pawn_structure()` + `king_safety()`
- Modifies: `EvalBreakdown` struct — adds `pk_network_*` fields, zeros deprecated fields

- [ ] **Step 1: Add module and pub-use in mod.rs**

In `src/eval/mod.rs`, after `mod pawns;` (line 24), add:
```rust
mod pk_network;
```

In `src/eval/mod.rs`, in the `pub(crate) use` block (lines 40-42), add:
```rust
pub(crate) use pk_network::pk_evaluate;
```

The relevant section will look like:
```rust
pub(crate) use mobility::side_mobility;
pub(crate) use pawns::PawnEvalCache;
pub(crate) use pk_network::pk_evaluate;
pub use types::{evaluate, evaluate_breakdown, EvalContext};
```

- [ ] **Step 2: Add pk_network fields to EvalBreakdown**

In `src/eval/types.rs`, add three new fields to `EvalBreakdown` after the `mobility_black` field (after line 28). Insert:

```rust
    pub pk_network_mg: i32,
    pub pk_network_eg: i32,
    pub pk_network_cp: i32,
```

The struct now has these fields before the existing pawn/king safety fields (which will be zeroed in Step 3).

- [ ] **Step 3: Replace eval component blocks in evaluate_breakdown()**

In `src/eval/types.rs`, in `evaluate_breakdown()`, replace the pawn_structure probe block (lines 70-85) AND the king_safety block (lines 87-90) with the single PK network block:

Remove:
```rust
    let (pawn_mg, pawn_eg) = {
        let probe_result = ctx.pawn_cache.borrow().probe(board.pawn_hash);
        if let Some(cached) = probe_result {
            cached
        } else {
            let result = pawn_structure(board);
            ctx.pawn_cache
                .borrow_mut()
                .store(board.pawn_hash, result.0, result.1);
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
```

Insert in its place:
```rust
    // 3. PK network (replaces pawn_structure + king_safety)
    let (pk_mg, pk_eg) = pk_network::pk_evaluate(board, &ctx.pawn_cache);
    mg_score += pk_mg;
    eg_score += pk_eg;
```

- [ ] **Step 4: Update EvalBreakdown construction to use new fields**

In the same function, in the `EvalBreakdown { ... }` construction, update the fields:

Replace the `pawn_structure_mg/eg/cp` lines with `0` values (the fields still exist, they just report zero):
```rust
        pawn_structure_mg: 0,
        pawn_structure_eg: 0,
        pawn_structure_cp: 0,
```

Replace the `king_safety_mg/eg/cp` lines with `0`:
```rust
        king_safety_mg: 0,
        king_safety_eg: 0,
        king_safety_cp: 0,
```

Insert the new PK network fields (between `mobility_black` and `pk_network_*` — actually insert after mobility_black, before the old pawn_structure fields):
```rust
        pk_network_mg: pk_mg,
        pk_network_eg: pk_eg,
        pk_network_cp: blend_phase(pk_mg, pk_eg, phase),
```

- [ ] **Step 5: Update the sample_probe! Eval event call**

In the same function, update the `sample_probe!` call (around lines 137-168). The EvalEvent struct now needs `pk_*` fields replacing the deprecated `pa_*` and `ks_*` fields. But we haven't added those to EvalEvent yet (that's Task 5). For now, set the old fields to 0 in the probe call:

In the `sample_probe!` block, change:
```rust
            pawn_structure_mg: pawn_mg,
            pawn_structure_eg: pawn_eg,
            pawn_structure_cp: result.pawn_structure_cp,
```
to:
```rust
            pawn_structure_mg: 0,
            pawn_structure_eg: 0,
            pawn_structure_cp: 0,
```

And change:
```rust
            king_safety_mg: ks_mg,
            king_safety_eg: ks_eg,
            king_safety_cp: result.king_safety_cp,
```
to:
```rust
            king_safety_mg: 0,
            king_safety_eg: 0,
            king_safety_cp: 0,
```

Add after the mobility_black line (`mobility_black: mobility_black,`):
```rust
            pk_network_mg: pk_mg,
            pk_network_eg: pk_eg,
            pk_network_cp: result.pk_network_cp,
```

Note: The EvalEvent struct in `src/probe/events.rs` needs the corresponding `pk_*` fields — that's done in Task 5. For now the `sample_probe!` macro with those field names will fail to compile UNLESS we also do the EvalEvent changes. To keep tasks independent, add the pk_network fields to EvalEvent as part of THIS step (a small change) and do the full PkNetworkEvent struct + enum variant in Task 5.

**Actually, let's restructure to keep the build clean:** The `sample_probe!` call in `evaluate_breakdown()` references `EvalEvent` fields. If we add `pk_network_*` fields to the macro call, we must also add them to the `EvalEvent` struct. Do that now:

In `src/probe/events.rs`, in `EvalEvent` (around line 99), add after `mobility_black`:
```rust
    #[cfg_attr(feature = "probes", serde(rename = "pk_mg"))]
    pub pk_network_mg: i32,
    #[cfg_attr(feature = "probes", serde(rename = "pk_eg"))]
    pub pk_network_eg: i32,
    #[cfg_attr(feature = "probes", serde(rename = "pk_cp"))]
    pub pk_network_cp: i32,
```

And in `meta_json()` in `src/probe/mod.rs`, add to the `"ev"` legend:
```
"pk_mg":"pk_network_mg","pk_eg":"pk_network_eg","pk_cp":"pk_network_cp"
```

(These go in the `"ev":{...}` block, alongside the existing `"pa_mg"`, `"ks_mg"` etc.)

- [ ] **Step 6: Build check**

```sh
cargo check 2>&1 | tail -20
```

Expected: compile OK. If there are unused-import warnings for `pawn_structure` or `king_safety` in `mod.rs`, they can be ignored (the functions are still imported via `pub(in crate::eval) use pawns::*` etc. — they just happen to return zero now).

- [ ] **Step 7: Run full test suite**

```sh
cargo test -q 2>&1 | tail -30
```

Expected: all tests pass. If any test asserts specific pawn_structure or king_safety values, it will fail — note which tests and update their expected values to 0.

- [ ] **Step 8: Commit**

```sh
git add src/eval/mod.rs src/eval/types.rs src/probe/events.rs src/probe/mod.rs
git commit -m "eval: integrate PK network into eval pipeline

Replace pawn_structure() + king_safety() calls with single
pk_network::pk_evaluate() call. Add pk_network_* fields to
EvalBreakdown and EvalEvent; deprecated pawn_structure and
king_safety fields now always report 0.

Co-Authored-By: Claude <noreply@anthropic.com>"
```

---

### Task 5: Add PkNetwork Probe Event

**Files:**
- Modify: `src/probe/events.rs`
- Modify: `src/probe/mod.rs`

**Interfaces:**
- Produces: `PkNetworkEvent` struct, `ProbeEvent::PkNetwork` variant
- Consumes: nothing from other tasks

- [ ] **Step 1: Add PkNetworkEvent struct to events.rs**

In `src/probe/events.rs`, after the EvalEvent struct (after line 152), add:

```rust
// ============================================================
// PK Network — typ:"pk" — per-eval PK network details
// ============================================================
#[cfg_attr(feature = "probes", derive(Serialize))]
pub struct PkNetworkEvent {
    #[cfg_attr(feature = "probes", serde(rename = "mg"))]
    pub pk_mg: i32,
    #[cfg_attr(feature = "probes", serde(rename = "eg"))]
    pub pk_eg: i32,
    #[cfg_attr(feature = "probes", serde(rename = "cp"))]
    pub pk_cp: i32,
    #[cfg_attr(feature = "probes", serde(rename = "ch"))]
    pub cache_hit: bool,
}
```

- [ ] **Step 2: Add variant to ProbeEvent enum**

In the `ProbeEvent` enum (after line 784, before the `Finish` variant), add:

```rust
    #[cfg_attr(feature = "probes", serde(rename = "pk"))]
    PkNetwork(PkNetworkEvent),
```

- [ ] **Step 3: Add field legend to meta_json()**

In `src/probe/mod.rs`, in the `meta_json()` function, add to the JSON string a `"pk"` entry. Find the section near the end of the JSON string (after `"re":{"d":"depth"}` and before the closing `}}`), insert:

```json
,"pk":{"mg":"pk_mg","eg":"pk_eg","cp":"pk_cp","ch":"cache_hit"}
```

The exact insertion point is after `"re":{"d":"depth"}` — change:
```
"re":{"d":"depth"}}}
```
to:
```
"re":{"d":"depth"},"pk":{"mg":"pk_mg","eg":"pk_eg","cp":"pk_cp","ch":"cache_hit"}}}
```

- [ ] **Step 4: Add probe! call in pk_evaluate()**

In `src/eval/pk_network.rs`, in `pk_evaluate()`, after computing the result, add a probe event. After the `cache.borrow_mut().store(...)` line, add:

```rust
    use crate::probe;

    crate::sample_probe!(
        32,
        PkNetwork,
        PkNetworkEvent {
            pk_mg: result.0,
            pk_eg: result.1,
            pk_cp: crate::eval::types::blend_phase(result.0, result.1, phase),
            cache_hit: false,
        }
    );
```

Wait — we don't have `phase` available in `pk_evaluate()`. And we don't want to compute phase just for a probe. Simplify: don't include `pk_cp` in the probe event, or compute a quick phase.

Actually, let's keep the probe event simple — just mg/eg/cache_hit. The blended cp can be computed offline from mg/eg + the phase field in the Eval event.

Also, for the cache-hit case, we should emit a probe too (otherwise we only see misses). But the hit rate in sample_probe will be biased. Let's just probe on both hits and misses with moderate sampling:

Updated: Add the probe call inside `pk_evaluate()`, using a boolean:

```rust
    let cache_hit = cache.borrow().probe(key).is_some();
    if cache_hit {
        if let Some(cached) = cache.borrow().probe(key) {
            crate::sample_probe!(
                64,
                PkNetwork,
                PkNetworkEvent {
                    pk_mg: cached.0,
                    pk_eg: cached.1,
                    cache_hit: true,
                }
            );
            return cached;
        }
    }

    let features = pk_features(board);
    let (mg, eg) = pk_forward(&features);
    let sign = if board.side == Color::White { 1 } else { -1 };
    let result = (mg * sign, eg * sign);

    cache.borrow_mut().store(key, result.0, result.1);

    crate::sample_probe!(
        32,
        PkNetwork,
        PkNetworkEvent {
            pk_mg: result.0,
            pk_eg: result.1,
            cache_hit: false,
        }
    );

    result
```

Hmm, this double-probes the cache. Better to restructure slightly:

```rust
pub fn pk_evaluate(board: &Board, cache: &RefCell<PawnEvalCache>) -> (i32, i32) {
    let our_king = board.king_sq[board.side as usize];
    let their_king = board.king_sq[board.side.flip() as usize];
    let key = board.pawn_hash
        ^ king_sq_hash(our_king)
        ^ king_sq_hash(their_king);

    if let Some(cached) = cache.borrow().probe(key) {
        crate::sample_probe!(
            64,
            PkNetwork,
            PkNetworkEvent {
                pk_mg: cached.0,
                pk_eg: cached.1,
                cache_hit: true,
            }
        );
        return cached;
    }

    let features = pk_features(board);
    let (mg, eg) = pk_forward(&features);

    let sign = if board.side == Color::White { 1 } else { -1 };
    let result = (mg * sign, eg * sign);

    cache.borrow_mut().store(key, result.0, result.1);

    crate::sample_probe!(
        32,
        PkNetwork,
        PkNetworkEvent {
            pk_mg: result.0,
            pk_eg: result.1,
            cache_hit: false,
        }
    );

    result
}
```

- [ ] **Step 5: Remove pk_cp from PkNetworkEvent and the meta legend**

Since we simplified — the probe only has mg, eg, cache_hit. Update Step 1's struct:

```rust
pub struct PkNetworkEvent {
    #[cfg_attr(feature = "probes", serde(rename = "mg"))]
    pub pk_mg: i32,
    #[cfg_attr(feature = "probes", serde(rename = "eg"))]
    pub pk_eg: i32,
    #[cfg_attr(feature = "probes", serde(rename = "ch"))]
    pub cache_hit: bool,
}
```

And Step 3's legend:
```json
,"pk":{"mg":"pk_mg","eg":"pk_eg","ch":"cache_hit"}
```

- [ ] **Step 6: Build check with probes feature**

```sh
cargo check --features probes 2>&1 | tail -20
```

Expected: compile OK. No unused imports, no missing variants.

- [ ] **Step 7: Build check without probes (default)**

```sh
cargo check 2>&1 | tail -10
```

Expected: compile OK. The `#[cfg(feature = "probes")]` gates on structs, enum variants, and macro expansions work correctly.

- [ ] **Step 8: Commit**

```sh
git add src/probe/events.rs src/probe/mod.rs src/eval/pk_network.rs
git commit -m "probe: add PkNetwork probe event for PK network diagnostics

PkNetworkEvent with typ 'pk' tracks pk_mg, pk_eg, and cache_hit.
Sampled at 1/64 for hits and 1/32 for misses to characterize
cache behaviour.

Co-Authored-By: Claude <noreply@anthropic.com>"
```

---

### Task 6: Full Verification

**Files:**
- None (test-only)

- [ ] **Step 1: Run full test suite**

```sh
cargo test -q 2>&1 | tail -40
```

Expected: all tests pass. Zero unexpected failures. If any test asserted specific pawn_structure or king_safety eval values, they should now expect 0.

- [ ] **Step 2: Verify engine starts and speaks UCI**

```sh
echo -e "uci\nisready\nquit" | cargo run --release -q 2>&1 | tail -10
```

Expected: `uciok`, `readyok`, engine exits cleanly.

- [ ] **Step 3: Verify search runs at fixed depth**

```sh
echo -e "position startpos\ngo depth 6" | timeout 30 cargo run --release -q 2>&1 | tail -3
```

Expected: `bestmove` with a legal move. The engine plays without pawn structure or king safety eval — the move quality will be worse than before, but the engine should not panic, hang, or produce `bestmove 0000`.

- [ ] **Step 4: Quick self-play sanity check**

```sh
cargo build --release -q 2>&1
# Run a 2-game match against the previous build
```

Expected: zero-weight engine loses but produces legal games. No crashes, no hangs, no illegal move claims.

- [ ] **Step 5: Review diff for any missed integration points**

```sh
git diff HEAD~5 --stat
```

Check that all files in the spec's "Files Changed" table are accounted for.

- [ ] **Step 6: Final commit if any test fixes were needed**

```sh
git add -A
git diff --cached --stat
git commit -m "test: update test expectations for PK network integration

Co-Authored-By: Claude <noreply@anthropic.com>"
```
