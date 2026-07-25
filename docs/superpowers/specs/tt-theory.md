# Transposition Table (TT) — Engineering Reference

## 1. TT Entry Layout

### On-disk (packed) representation

Each entry occupies **two 64-bit words** (`ctrl` and `data`) in an `AtomicTtSlot`.
Three slots form one bucket (48 bytes total).

#### Ctrl word (u64) — bit layout

```
bits 31-0  : key            (upper 32 bits of the 64-bit Zobrist hash)
bits 39-32 : depth          (signed i8, stored as u8)
bits 47-40 : bound          (u8: 0=None, 1=Exact, 2=Lower, 3=Upper)
bits 63-48 : age            (u16 generation counter)
bit  63    : CTRL_BUSY flag (locked bit, see atomic_slot.rs)
```

The CTRL_BUSY flag at bit 63 overlaps with the age field's high bit. During a
locked store, the ctrl word is set to `CTRL_BUSY` (bit 63 = 1) while data is
being written, then atomically released to the final packed value.

#### Data word (u64) — bit layout

```
bits 31-0  : score          (i32, stored as u32 then sign-extended)
bits 47-32 : best_move      (u16, stored as the lower 16 bits of Move)
bits 63-48 : raw_eval       (i16 static evaluation, 0 = "not stored")
```

**Move compression:** The engine's `Move` type is `u32`, but only the lower 16
bits are ever set — the packed move format uses bits 0-5 (from), 6-11 (to),
12-13 (promo type), 14-15 (flags). The TT stores `(best as u64) << 32` and
extracts with `& 0xFFFF`, effectively a 16-bit truncation. This is safe because
moves never use bits 16-31.

**Score compression:** The full i32 score is stored, requiring no compression.
See Section 8 for mate-distance adjustments.

**raw_eval:** Zero means "not stored" — the search must call evaluate(). Non-zero
means the probe hit a position where static evaluation was computed; the caller
can reuse it without re-evaluating. Stored as i16, clamped naturally to the
i16 range (for reference: the engine's evaluation function produces values well
within ±32768 centipawns).

### In-memory (unpacked) `TtEntry` struct

```rust
pub struct TtEntry {
    pub key:      u32,    // upper 32 bits of Zobrist hash
    pub score:    i32,    // node-relative score (mates adjusted)
    pub best:     Move,   // best move from this position (u32, but only 16 bits used)
    pub depth:    i8,     // search depth of this entry
    pub bound:    Bound,  // enum { None=0, Exact=1, Lower=2, Upper=3 }
    pub age:      u16,    // generation counter
    pub raw_eval: i16,    // uncorrected static eval (0 = absent)
}
```

Unpacked size: **20 bytes** (due to alignment padding on the `i8 depth` and
`Bound` enum fields).

---

## 2. Packing / Unpacking

### `pack_ctrl(key: u32, depth: i8, bound: Bound, age: u16) -> u64`

```rust
(key as u64)
    | ((depth as u8 as u64) << 32)   // depth in bits 39-32
    | ((bound as u8 as u64) << 40)   // bound in bits 47-40
    | ((age as u64) << 48)           // age in bits 63-48 (overlaps CTRL_BUSY)
```

### `pack_data(score: Score, best: Move, raw_eval: i16) -> u64`

```rust
(score as u32 as u64)           // bits 31-0
    | ((best as u64) << 32)     // bits 47-32 (only lower 16 bits of Move)
    | ((raw_eval as u16 as u64) << 48)  // bits 63-48
```

### `unpack_entry(ctrl: u64, data: u64) -> TtEntry`

- **key:** `ctrl as u32` (lower 32 bits)
- **score:** `data as u32 as i32` (lower 32 bits sign-extended)
- **best:** `((data >> 32) & 0xFFFF) as Move`
- **raw_eval:** `((data >> 48) & 0xFFFF) as u16 as i16`
- **depth:** `((ctrl >> 32) & 0xFF) as u8 as i8`
- **bound:** match on `((ctrl >> 40) & 0xFF) as u8` → 1=Exact, 2=Lower, 3=Upper,
  else None
- **age:** `((ctrl >> 48) & 0xFFFF) as u16`

### Score compression tricks

None. The full i32 score is stored verbatim (after mate-distance conversion, see
Section 8). There is no scaling, clamping, or offset encoding.

---

## 3. Bucket Structure

- **Slots per bucket:** 3
- **Bucket size:** 48 bytes (3 × AtomicTtSlot, each being 2 × u64 = 16 bytes)
- **Indexing:** multiplication-based, not `hash & mask`

```rust
fn index(&self, hash: u64) -> usize {
    ((hash as u128 * self.num_buckets as u128) >> 64) as usize
}
```

This computes `(hash * N) >> 64`, which is equivalent to `hash % N` for
power-of-2 N but also produces uniform distribution for non-power-of-2 N. In
practice `num_buckets` is always a power of two, so the formula simplifies to
`hash >> (64 - log2(N))`.

The key stored in each entry is the **upper 32 bits** of the Zobrist hash
(`hash as u32`). Since the lower 32 bits determine the bucket index, the
upper 32 bits act as a signature to disambiguate collisions within a bucket.

---

## 4. Replacement Strategy

Hybrid depth-priority with age decay. The algorithm picks the slot with the
lowest "quality" score.

### Quality formula

```
quality = current.depth - 4 * age_distance
```

where `age_distance = (current_age - entry.age)`. Positive age_distance means
the entry is from an older search (more stale). The `-4 * age_distance` penalty
means entries from older generations are evicted more readily.

### Special cases (checked in order)

1. **CTRL_BUSY:** Skip the slot entirely — another thread is writing to it.
2. **Matching key:** If a slot already holds the same position key:
   - If the new depth is **shallower** than the stored depth, return without
     storing (don't overwrite deep data with shallow data). This naturally
     protects deeper searches.
   - If the new depth is >= the stored depth, select this slot for replacement
     (force quality to -i32::MAX).
3. **Depth-0 (qsearch) entries with depth > 0 incoming:** Set quality to
   `-i32::MAX + 1` — these should be evicted before any main-search entry,
   but after empty slots. This prevents qsearch-only data from blocking
   main-search storage.
4. **Empty slot (ctrl == 0):** Best possible quality (`-i32::MAX`). Selected
   immediately (break).

### Eviction tie-breaker

The first slot with the minimum quality wins. Within equal quality, the first
encountered slot in index order (0, 1, 2) is chosen.

### Backstop

If all 3 slots are busy (CTRL_BUSY set), the store is silently dropped.

---

## 5. Aging

### Generation counter

The table stores a single `AtomicU16` generation counter (`age`). Each call to
`new_search()` increments it:

```rust
pub fn new_search(&self) {
    self.age.fetch_add(1, Ordering::Relaxed);
}
```

This is called from the search root at the beginning of each new search.

### How age is stored

Every `store()` call saves the current `age` value into the entry's age field.

### Expiration

There is no explicit expiration or clearing between searches. Old entries decay
via the replacement quality formula: the `-4 * age_distance` term ensures
entries from older generations (where `age_distance` is large and positive) have
lower quality and are evicted first when a new entry needs a slot.

The `clear()` method resets all ctrl/data to 0 and sets age to 0, but should
only be called when no search threads are running (UCI `ucinewgame` context).

### hashfull calculation

```rust
pub fn hashfull(&self) -> usize {
    let age = self.age.load(Ordering::Relaxed);
    let count = self.buckets.iter()
        .take(1000)             // sample first 1000 buckets
        .flat_map(|b| b.entries.iter())
        .filter(|slot| {
            let ctrl = slot.ctrl.load(Ordering::Relaxed);
            if ctrl == 0 || ctrl & CTRL_BUSY != 0 { return false; }
            let entry = unpack_entry(ctrl, slot.data.load(Ordering::Relaxed));
            entry.age == age && entry.bound != Bound::None
        })
        .count();
    (count * 1000) / 3000     // 1000 buckets * 3 entries/bucket → permille
}
```

UCI standard: 0-1000 range (permille). Samples first 1000 buckets × 3 slots.

---

## 6. Bound Types

Defined as a `#[repr(u8)]` enum:

```rust
pub enum Bound {
    None  = 0,   // unused/empty slot
    Exact = 1,   // exact score (PV node)
    Lower = 2,   // score >= stored value (fail-high / cut node)
    Upper = 3,   // score <= stored value (fail-low / all node)
}
```

### When each bound is stored

The search stores at the end of every node:

```rust
ctx.tt.store(
    board.hash,
    score_to_tt(best_score, ply),
    best_move,
    depth.min(127) as i8,
    bound,          // the bound from the search node
    static_eval as i16,
);
```

- **Exact:** PV nodes or terminal nodes (depth <= 0 / qsearch encountering a
  draw repetition, mate, or 50-move rule).
- **Lower:** Fail-high nodes — the true score is >= best_score. The search
  raised alpha or cut.
- **Upper:** Fail-low nodes — the true score is <= best_score. All moves were
  searched and none exceeded alpha.

---

## 7. TT Cutoff Logic

Defined in `try_tt_cutoff()` in `src/search/tt_cutoff.rs`.

### Preconditions for cutoff

1. **Entry depth must be >= current depth** (except in PV nodes). If `is_pv`
   or `entry.depth < depth` (clamped to 127), return the TT move and entry but
   **do not** attempt a cutoff — smarter search reasoning may override.
2. **Excluded move check:** If the TT move matches the current excluded move
   (singular search), return the entry but suppress cutoff.
3. **Mate distance adjustment:** The stored score is converted from node-relative
   to root-relative via `score_from_tt(entry.score, ply)` before comparison.

### Cutoff conditions

```rust
let s = score_from_tt(entry.score, ply);
let cutoff = match entry.bound {
    Bound::Exact => true,              // always cut
    Bound::Lower => s >= beta,         // fails high enough
    Bound::Upper => s <= alpha,        // fails low enough
    _ => false,
};
```

- **Exact:** Always triggers a cutoff (the position is fully resolved).
- **Lower bound (fail-high):** Cutoff only if `s >= beta` (our score surpasses
  the opponent's window).
- **Upper bound (fail-low):** Cutoff only if `s <= alpha` (even the upper bound
  is below our interest threshold).
- **None:** Never triggers cutoff.

### Probability TT cutoff

There is a secondary probabilistic cutoff attempt (alpha_beta.rs line 358-369)
at depth >= 5 in non-PV, non-check nodes. Before doing a probCut search, the
code probes the TT: if the entry has depth >= (current_depth - 4), bound = Upper,
and the adjusted score < `beta + 150`, it skips probCut (the TT suggests it's
unlikely to succeed).

---

## 8. Mate Score Adjustment (Distance to Mate)

Mate-in-N scores depend on the ply at which the position is evaluated. Without
adjustment, the same position reached at different plies would store conflicting
scores.

### On store (`score_to_tt`)

```rust
pub fn score_to_tt(s: Score, ply: usize) -> Score {
    if s >= SCORE_MATE - MAX_PLY as Score {         // positive mate
        s + ply as Score
    } else if s <= -(SCORE_MATE - MAX_PLY as Score) { // negative mate
        s - ply as Score
    } else {
        s
    }
}
```

Constants: `SCORE_MATE = 900_000`, `MAX_PLY = 128`. A mate score is defined as
`|s| >= SCORE_MATE - MAX_PLY` (i.e., `|s| >= 899_872`).

For positive mates: `s + ply` makes the stored score smaller (further from mate)
at deeper plies. For negative mates (the opponent mates us): `s - ply` makes the
stored score more negative at deeper plies.

### On retrieval (`score_from_tt`)

```rust
pub fn score_from_tt(s: Score, ply: usize) -> Score {
    if s >= SCORE_MATE - MAX_PLY as Score {
        s - ply as Score
    } else if s <= -(SCORE_MATE - MAX_PLY as Score) {
        s + ply as Score
    } else {
        s
    }
}
```

The inverse: subtracts ply from positive mates, adds ply to negative mates.

### Why this works

The stored value represents "mate from this position" (node-relative). When
retrieved at a different ply, the adjustment converts it back to root-relative
for the current search depth. Example:

- White to move at root, finds mate-in-3 at ply 0. Score: 900_000 - 5 = 899_995.
- Reaches same position at ply 6 via a different line.
- Stored score from ply 0 was `899_995 + 0 = 899_995`.
- Retrieving at ply 6: `899_995 - 6 = 899_989` → still mate-in-3 from root
  (nodes: 6 already used, need 5 more).

---

## 9. Table Sizing

### Default size

The engine receives a size from the UCI `Hash` option. Default is engine-
configured (typically 16 or 64 MB).

### Allocation

```rust
pub fn new(size_mb: usize) -> Self {
    let entry_size = std::mem::size_of::<Bucket>();  // 48 bytes
    let num_buckets = (size_mb * 1024 * 1024 / entry_size).next_power_of_two();
    let mask = num_buckets - 1;
    TranspositionTable {
        buckets: std::iter::repeat_with(Bucket::empty)
            .take(num_buckets)
            .collect::<Vec<Bucket>>()
            .into_boxed_slice(),
        _mask: mask,
        num_buckets,
        age: AtomicU16::new(0),
        size_mb,
    }
}
```

- **Bucket size:** 48 bytes (3 slots × 2 u64s per slot)
- **Number of buckets:** `(size_mb * 1_048_576 / 48).next_power_of_two()` — this
  rounds DOWN (integer division) to the largest power-of-two that fits in the
  requested MB.
- **Mask:** `num_buckets - 1` (used only for archiving/verification; the actual
  index function is multiplication-based).
- **Total memory:** `num_buckets * 48 bytes`. For a 16 MB table:
  `16 * 1_048_576 / 48 ≈ 349,525` → next power of two = `262,144` buckets
  → `262,144 * 48 = 12,582,912 bytes (~12 MB)`.

### Power-of-2 constraint

Although the index function uses multiplication (not masking), `num_buckets` is
always a power of two. This is done so that the multiplication tricks (which
are equivalent to `>> (64 - log2(N))`) work cleanly.

---

## 10. Zobrist Hashing

### Seed generation (deterministic LCG)

```rust
let mut state: u64 = 0x246C_E2A1_9F27_B38F;
let mut next = || -> u64 {
    state ^= state << 13;
    state ^= state >> 7;
    state ^= state << 17;
    state
};
```

This is a XOR-shift PRNG, not an LCG. The seed `0x246CE2A19F27B38F` produces
deterministic keys across all runs and platforms.

### Table structure

```rust
pub struct Zobrist {
    pub piece_sq: [[[u64; 64]; 6]; 2], // 2 colors × 6 piece types × 64 squares = 768 keys
    pub side: u64,                       // 1 key for side-to-move flip
    pub castling: [u64; 16],            // 16 keys for castling rights bitmask (4 bits)
    pub ep_file: [u64; 8],              // 8 keys for en passant file (0-7)
}
```

Total: 768 + 1 + 16 + 8 = **793 random u64 seeds**.

### Hash computation

The board maintains a running `hash: u64` field, updated incrementally.

#### Initialization (from FEN)

```rust
// Step 1: Start at 0, populate piece keys for each piece on the board
board.hash ^= z.piece_sq[color][piece_type][square];

// Step 2: Side to move
board.hash ^= z.side;

// Step 3: Castling rights
board.hash ^= z.castling[board.castling as usize];

// Step 4: En passant (only when a capturable pawn exists — same filter as make_move)
board.hash ^= z.ep_file[sq_file(ep_sq) as usize];
```

#### Incremental update on `make_move`

1. **Clear old en passant hash:** `hash ^= z.ep_file[old_ep_file]` (if
   `ep_sq != NO_SQUARE`)
2. **Clear old castling hash:** `hash ^= z.castling[old_castling]`
3. **Capture:** If capturing, `remove_piece(captured_sq, z)` XORs out the
   captured piece: `hash ^= z.piece_sq[c][pt][sq]`
4. **Move piece:** `remove_piece(from, z)` then `put_piece(to, z)` — each XORs
   the appropriate piece_sq key
5. **Castling rook:** If castling, remove rook from origin and put at destination
6. **Update castling rights:** Apply mask, then `hash ^= z.castling[new_castling]`
7. **En passant:** If double-push with adjacent enemy pawn, set `ep_sq` and
   `hash ^= z.ep_file[ep_file]`
8. **Flip side to move:** `hash ^= z.side`

#### Unmake

`unmake_move` restores `self.hash = undo.hash` directly (the saved hash is
trusted, avoiding recomputation).

#### Null move

```rust
// Clear old EP
hash ^= z.ep_file[old_ep_file];
// Flip side
hash ^= z.side;
```

### Pawn hash

The board also maintains a separate `pawn_hash: u64`:

```rust
fn put_piece(&mut self, sq: Square, p: Piece, z: &Zobrist) {
    self.hash ^= z.piece_sq[c][pt][sq as usize];
    if PieceType::from(p) == PieceType::Pawn {
        self.pawn_hash ^= z.piece_sq[c][pt][sq as usize];
    }
}
// Same for remove_piece
```

This XORs the same Zobrist piece_sq keys into `pawn_hash`, but **only for
pawns**. The pawn_hash is used to key the pawn correction history table(s).

### Non-pawn hash (correction history)

Correction history computes its own non-pawn hash (not stored in Board):

```rust
fn non_pawn_hash(board: &Board, z: &Zobrist, color: Color) -> u64 {
    let mut h: u64 = 0;
    for pt in [Knight, Bishop, Rook, Queen, King] {
        let mut bb = board.pieces[color][pt];
        while bb != 0 {
            let sq = bb_lsb(bb);
            bb &= bb - 1;
            h ^= z.piece_sq[color][pt][sq];
        }
    }
    h
}
```

This is computed once per node and cached on the search stack to avoid
recomputation.

---

## 11. Correction History Integration

### How the TT stores raw_eval

Every `store()` call includes the current `static_eval` as `raw_eval: i16`:

```rust
ctx.tt.store(
    board.hash,
    score_to_tt(best_score, ply),
    best_move,
    depth.min(127) as i8,
    bound,
    static_eval as i16,     // <-- the uncorrected static eval
);
```

raw_eval is the **uncorrected** static evaluation (before correction history is
applied). Zero means "not stored" — evaluation was skipped (e.g., in-check
positions don't evaluate).

### How the search reuses TT raw_eval

At the top of each node, before pruning decisions, the search checks the TT
entry for a cached raw_eval:

```rust
static_eval = if let Some(re) = tt_entry {
    if re.raw_eval != 0 {
        re.raw_eval as Score   // reuse cached eval
    } else {
        evaluate(board, ...)   // compute from scratch
    }
} else {
    evaluate(board, ...)
};
```

If the TT entry has `raw_eval != 0`, the search reuses it, saving an evaluate()
call (and the associated pawn hash table lookup).

### Then correction is applied

```rust
let corr_val = compute_correction(ctx, board, ply);
static_eval += corr_val / CORRHIST_DIVISOR;  // CORRHIST_DIVISOR = 128
```

### Key design notes

- raw_eval stores the **pre-correction** value. This is essential because
  correction history learns `best_score - raw_eval` — if we stored the
  corrected eval, the update formula would learn the residual of a correction
  that was already applied, creating a feedback loop.
- raw_eval is only stored when depth > 0 or when the search actually called
  evaluate(). Zero is the sentinel for "not available."
- raw_eval is stored as `i16`, which limits the range to ±32768 cp. The
  engine's evaluation function comfortably stays within this range.
- The correction history itself uses separate Zobrist-based hash tables (pawn,
  non-pawn, continuation) — it is not stored inside the TT. Only the raw_eval
  shortcut crosses between the two systems.
