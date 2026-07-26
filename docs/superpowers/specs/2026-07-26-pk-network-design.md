# Boa PK Network — Design Spec

A small neural network that evaluates pawn structure and king safety
interactions, replacing the hand-crafted `pawn_structure()` and `king_safety()`
eval components.  Output is cached in the pawn hash table and amortised across
the search tree.

---

## 1. Architecture Overview

### 1.1 What changes

```
Before:  material + pst + mobility + pawn_structure + king_safety + space + threats   (7 components)
After:   material + pst + mobility + pk_network            + space + threats            (6 components)
```

`pawn_structure()` and `king_safety()` are stubbed to `(0, 0)` — kept in the
codebase so diagnostics and the tuner compile without surgery.  The
`PawnEvalCache` is repurposed to store the PK network output.

### 1.2 New module

```
src/eval/pk_network.rs
├── static weights & biases (six arrays, ~74 KB total)
├── pk_features(board) → [f32; 256]        // feature extraction
├── pk_forward(&[f32; 256]) → (i32, i32)   // forward pass
└── pk_evaluate(board, cache) → (i32, i32) // probe → infer → store → return
```

### 1.3 Network shape

```
256 inputs → 64 hidden (ReLU) → 32 hidden (ReLU) → 2 outputs (mg, eg, no activation)
Weights:  (256×64 + 64) + (64×32 + 32) + (32×2 + 2) = 18,594 f32 ≈ 74 KB
Multiply-adds per inference: ~37,000
```

### 1.4 Performance model

| Event | Cost | Frequency |
|-------|------|-----------|
| Cache hit | array index + compare | ~90–95% of eval calls |
| Cache miss (inference) | ~37K FLOPs | ~5–10% of eval calls |

Weights are embedded at compile time via static arrays.  No file I/O at
runtime.  Initial weights are all-zero (network contributes nothing); a
separate Python training pipeline produces the trained weight arrays.

---

## 2. Feature Extraction

### 2.1 Input encoding

The 256 features encode four concepts, always from the perspective of the side
to move.  When it is Black's turn everything is vertically mirrored (`sq ^ 56`)
so the network always evaluates as if it were White.

| Slot      | Bits | Content                                      |
|-----------|------|----------------------------------------------|
| 0–63      | 64   | Our pawns (1.0 per square, rank-relative)    |
| 64–127    | 64   | Their pawns (1.0 per square, rank-relative)  |
| 128–191   | 64   | Our king square (one-hot)                    |
| 192–255   | 64   | Their king square (one-hot)                  |

### 2.2 Pawn swap

When `board.side == Black`, the pawn slots are also swapped: Black's pawns go
into slots 0–63 ("our pawns"), White's pawns into 64–127 ("their pawns").

### 2.3 Rust implementation

```rust
/// Extract 256 f32 features.  Always from the perspective of the side to move,
/// mirrored so the network evaluates as if it were White.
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
```

### 2.4 Color enum invariant

`pk_features` relies on `Color::White == 0` and `Color::Black == 1` so that
`board.pieces[0]` is White and `board.pieces[1]` is Black.  This is verified by
the enum definition in `src/types/piece.rs`:

```rust
pub enum Color {
    White = 0,
    Black = 1,
}
```

### 2.5 Feature philosophy

256 binary features are intentionally minimal.  No passed-pawn masks, no
file-open flags, no material counters.  The network learns these patterns from
raw bitboards during training.  Additional features are added only when a
trained network demonstrably underperforms on positions where those features
obviously matter.

---

## 3. Forward Pass and Weight Layout

### 3.1 Output units

The network outputs are trained against eval targets in **centipawns** — the
same unit as every other eval component in Boa.  Internally the forward pass
uses `f32`; results are rounded to `i32` at the boundary.

### 3.2 Weight arrays

Six static arrays, initially all-zero.  After training, a Python script
generates a Rust source file with the trained values that replaces the zeroed
initialisers.

```rust
// Layer 1: 256 → 64
static L1_WEIGHTS: [f32; 256 * 64] = [0.0; 16384]; // row-major: [neuron][input]
static L1_BIASES:  [f32; 64]       = [0.0; 64];

// Layer 2: 64 → 32
static L2_WEIGHTS: [f32; 64 * 32]  = [0.0; 2048];  // row-major: [neuron][input]
static L2_BIASES:  [f32; 32]       = [0.0; 32];

// Output: 32 → 2
static OUT_WEIGHTS: [f32; 32 * 2]  = [0.0; 64];    // row-major: [output][input]
static OUT_BIASES:  [f32; 2]       = [0.0; 2];
// Total: 18,594 f32 ≈ 74 KB
```

Row-major indexing: `weights[neuron_index * input_count + input_index]`.

### 3.3 Forward pass

```rust
#[inline]
fn relu(x: f32) -> f32 {
    if x > 0.0 { x } else { 0.0 }
}

/// Forward pass. Returns (mg, eg) in centipawns from the side-to-move
/// perspective (caller converts to White's perspective if needed).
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
        mg += h2[i] * OUT_WEIGHTS[i];       // weights[0 * 32 + i]
        eg += h2[i] * OUT_WEIGHTS[32 + i];   // weights[1 * 32 + i]
    }

    (mg.round() as i32, eg.round() as i32)
}
```

### 3.4 Optimisation stance

No SIMD, no quantisation, no sparsity optimisation in the first implementation.
The network is tiny, runs only on cache misses, and correctness is paramount.
Profile after training before optimising — the naive loop-based implementation
may already be fast enough.

---

## 4. Pawn Cache Extension

### 4.1 Key fix

The cache was keyed on `board.pawn_hash` (pawns only).  Since the network
output depends on king positions, king squares must be folded into the key.

```rust
#[inline]
fn king_sq_hash(sq: Square) -> u64 {
    (sq as u64).wrapping_mul(0x9E3779B97F4A7C15)
}
// key = board.pawn_hash ^ king_sq_hash(our_king) ^ king_sq_hash(their_king)
```

This avoids pulling `Zobrist` into the eval context.  `NO_SQUARE` is just
another u64 value — no special handling needed.

### 4.2 Size bump

```rust
const PAWN_CACHE_SIZE: usize = 4096;  // was 1024
```

At 16 bytes per entry (u64 key + two i32 values), 4096 entries = 64 KB.

### 4.3 Struct

Unchanged shape — still `(u64, (i32, i32))` entries, direct-mapped:

```rust
pub struct PawnEvalCache {
    entries: Box<[(u64, (i32, i32)); PAWN_CACHE_SIZE]>,
}
```

---

## 5. pk_evaluate — Cache Wrapper

```rust
/// Evaluate the PK network for a position, with pawn-hash caching.
/// Returns (mg, eg) from **White's perspective**.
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
```

**Critical invariant:** The cached value is always from White's perspective, so
the caller can unconditionally `mg_score += pk_mg` regardless of side to move.

---

## 6. Eval Pipeline Integration

### 6.1 Modified `evaluate_breakdown()` in `src/eval/types.rs`

The two blocks that computed `pawn_structure` and `king_safety` are replaced by
a single call:

```rust
// 3. PK network (replaces pawn_structure + king_safety)
let (pk_mg, pk_eg) = pk_network::pk_evaluate(board, &ctx.pawn_cache);
mg_score += pk_mg;
eg_score += pk_eg;
```

No per-component scaling — the network is trained to output centipawns directly.

### 6.2 Modified `EvalBreakdown`

Three new fields; the old pawn_structure and king_safety fields always report 0:

```rust
pub struct EvalBreakdown {
    // ... existing fields ...

    // Replaces pawn_structure + king_safety
    pub pk_network_mg: i32,
    pub pk_network_eg: i32,
    pub pk_network_cp: i32,

    // Deprecated — always 0, kept for struct compatibility
    pub pawn_structure_mg: i32,   // = 0
    pub pawn_structure_eg: i32,   // = 0
    pub pawn_structure_cp: i32,   // = 0
    pub king_safety_mg: i32,      // = 0
    pub king_safety_eg: i32,      // = 0
    pub king_safety_cp: i32,      // = 0

    // ... remaining fields unchanged ...
}
```

### 6.3 What stays

| Item | Fate |
|------|------|
| `pawn_structure()` | Body → `(0, 0)`. Kept for tuner/diagnostics compilation |
| `king_safety()`    | Body → `(0, 0)`. Same reason |
| All helpers in `pawns.rs`, `king.rs` | Stay (dead code, harmless, cleanup later) |
| `EvalParams` pawn/KS fields | Stay (breaking struct layout breaks serialization) |
| `EvalOptions::pawn_structure_scale` / `king_safety_scale` | Stay as dead fields |
| `EvalBreakdown` pawn/KS fields | Stay, always report 0 |

### 6.4 What's deleted

Nothing.  Dead-code removal is a separate cleanup PR after the PK network is
proven with trained weights.

---

## 7. Verification Strategy

### 7.1 Zero-weight integration test

With zeroed weights, `pk_forward` returns `(0, 0)`.  The engine plays without
pawn structure or king safety evaluation.  The integration is verified if:

- The engine compiles and runs
- It is noticeably weaker at depth 1 but converges at depth 8+ (the search
  compensates for the missing eval signal)
- No panics, no cache corruption, no sign errors

### 7.2 Self-play sanity check

Run a short self-play match with zero weights against a known baseline.  The
zero-weight engine should lose badly (missing two eval components) but should
not hang, crash, or produce illegal moves.

### 7.3 Training pipeline (separate work item)

The Python training pipeline is out of scope for this implementation phase but
the design anticipates it:

1. Generate positions from self-play or PGN files
2. Label each position with an engine eval (centipawns, White-relative)
3. Extract features using a Python reimplementation of `pk_features()`
4. Train a PyTorch MLP (256→64→32→2, ReLU, MSE loss)
5. Export weights to a Rust source file that replaces the zeroed static arrays

The critical constraint: Python feature extraction must be **bit-for-bit
identical** to the Rust implementation.  Any mismatch silently degrades
performance.

---

## 8. Files Changed

| File | Change |
|------|--------|
| `src/eval/pk_network.rs` | **New** — features, forward pass, cache wrapper, weights |
| `src/eval/mod.rs` | Add `mod pk_network`; pub-use `pk_network::pk_evaluate` |
| `src/eval/types.rs` | Replace pawn_structure + king_safety blocks with `pk_evaluate()` call; add pk_network fields to `EvalBreakdown` |
| `src/eval/pawns.rs` | `PAWN_CACHE_SIZE` 1024 → 4096; stub `pawn_structure()` |
| `src/eval/king.rs` | Stub `king_safety()` |
| `src/probe/events.rs` | Add `PkNetworkEvent` probe event |
| `src/probe/mod.rs` | Add PK network variant to `ProbeEvent`; add field legend to `meta_json()` |

---

## 9. Non-Goals

- Training pipeline (separate work stream)
- SIMD or quantisation of the forward pass
- Dead-code removal of old pawn/KS evaluation
- UCI option changes (old scales remain as no-ops)
