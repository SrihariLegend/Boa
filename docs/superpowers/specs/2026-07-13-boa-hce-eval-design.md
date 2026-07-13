# Boa HCE Evaluation — Design Specification

**Based on deep analysis of Stash, Weiss, Clockwork, Drofa, and Polaris
(June 2026 source).**

**Related documents:**
- `docs/TOP_HCE_SYNTHESIS.md` — universal patterns across 5 HCE engines + Stockfish 16
- `docs/HCE_ENGINEERING_AUDIT.md` — Boa's gaps vs. the top engines
- `docs/superpowers/specs/2026-06-30-boa-engineering-architecture.md` — Layer 6

---

## Design Principles

1. **Magnitude before nuance.**  Piece values and mobility tables must produce
   scores at the same scale as top engines before adding sophisticated terms.
2. **Remove what nobody has.**  Material imbalance tables exist in zero of the
   5 top HCE engines.  Remove them.
3. **Nonlinear everywhere.**  Mobility, king safety, and threat detection all
   use nonlinear transformations.  Linearity is Boa's single biggest design
   flaw.
4. **Tune with Adam, not SPSA.**  Every top engine uses mini-batch gradient
   descent.  SPSA with 1000+ params is too noisy.
5. **Dynamic training data.**  Quiet-filtered positions exclude the tactical
   positions where Boa is weakest.  Use CCRL/TCEC games without filtering.

---

## Section 1: Piece Values and Material

### 1.1 — New piece values

Replace the flat `material_value()` with phase-aware values:

| Piece  | MG  | EG  |
|--------|-----|-----|
| Pawn   | 100 | 120 |
| Knight | 380 | 380 |
| Bishop | 400 | 410 |
| Rook   | 520 | 650 |
| Queen  | 1050| 1300|
| King   | 0   | 0   |

These are ~10-15% above Stash's values (the most conservative of the top 5),
ensuring a wide score range.

### 1.2 — Keep and rescale material imbalance

Keep `material_imbalance()` — Stockfish 16's classical eval proves the concept
with its quadratic polynomial system.  Boa's simpler named-imbalance approach
(bishop pair, knight pair, rook pair, bishop-vs-knight, exchange, Q-vs-minors)
captures the key interactions.  Rescale the values to match the new piece value scale.

Function signature stays:
```rust
fn material_imbalance(board) -> (i32, i32)  // added to material in material_and_pst()
```

### 1.3 — PSQT file symmetry

Reduce PST storage from 6 × 64 = 384 entries to 6 × 32 = 192 entries
(files a-d, mirror for e-h).  Reduces tunable params by 192.

---

## Section 2: Mobility Tables

### 2.1 — Non-linear lookup tables

Replace linear mobility with lookup tables matching the universal shape:

**Knight (9 entries):**
```
[-60, -30, 0, 15, 30, 45, 55, 65, 70] MG
[-20,  0, 5, 15, 25, 35, 45, 55, 60] EG
```

**Bishop (14 entries):**
```
[-60, -30, -5, 10, 25, 35, 45, 55, 60, 65, 70, 75, 80, 80] MG
[-20, -5,   5, 15, 30, 40, 55, 65, 70, 75, 80, 85, 85, 80] EG
```

**Rook (15 entries):**
```
[-80, -30, 5, 20, 30, 40, 50, 60, 70, 80, 85, 90, 95, 100, 105] MG
[-30,  5,  20, 35, 50, 65, 80, 90, 100, 110, 120, 130, 135, 140, 140] EG
```

**Queen (28 entries):**
```
[-100, -50, -20, 0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55,
   60, 65, 70, 75, 80, 85, 90, 95, 100, 100, 95, 90, 85] MG
[-50, -20, 0, 20, 40, 60, 80, 100, 120, 140, 160, 180, 200, 220,
  240, 255, 270, 280, 290, 300, 305, 310, 310, 305, 300, 290, 280, 270] EG
```

The shape: negative at 0, steep initial slope (0→4 gives 30-50 cp), gradual
middle, peak near max then slight decline.  All tunable.

---

## Section 3: King Safety

### 3.1 — Quadratic MG formula

Adopt Stash's proven approach:

```rust
let raw_bonus = attack_score + weak_square_bonus + check_bonus
               + pawn_storm_penalty + open_file_penalty;

// Quadratic MG: small attacks → near zero, large → explode
let mg_penalty = max(raw_bonus.mg, 0).pow(2) / 256;

// Linear EG: king safety matters less in endgame
let eg_penalty = max(raw_bonus.eg, 0) / 16;
```

### 3.2 — Per-piece attack weights

| Piece  | Attack Weight | Check Weight |
|--------|--------------|--------------|
| Knight | 40           | 60           |
| Bishop | 25           | 30           |
| Rook   | 30           | 80           |
| Queen  | 15           | 50           |

### 3.3 — Safe/unsafe check distinction

A check is "safe" if the checking square is not attacked by the opponent AND
is defended by us.  Safe checks get double the check weight.

### 3.4 — Pawn shield (corrected)

```rust
// 3 files around king (king file ± 1)
// shield_bonus = sum over files of SHELTER_TABLE[edge_distance][pawn_rank]
// storm_penalty = sum over files of STORM_TABLE[edge_distance][enemy_pawn_rank]
```

SHELTER_TABLE and STORM_TABLE are 3×8 lookup tables (edge distance: same
file, adjacent, outer × rank 0-7).  All positive for shelter (bonus when
friendly pawns are closer to king) and negative for storm (penalty when
enemy pawns are close).

### 3.5 — King open file

Penalty per adjacent file without friendly pawns: S(-25, -10).
Encoded as a simple bitboard check:
```rust
for file_offset in [-1, 0, 1]:
    if our_pawns & file_bb == 0:
        penalty += KING_OPEN_FILE
```

### 3.6 — Expanded safety table

The old 7-entry KING_SAFETY_TABLE is replaced by the quadratic formula.
No lookup table needed.

---

## Section 4: Threats

### 4.1 — Per-victim threat tables

Replace single multipliers with 5×5 tables (attacker × victim, no king):

**ThreatByPawn[5]** (pawn threatening: knight, bishop, rook, queen, pawn):
```
[50, 45, 110, 100, 15] MG
[40, 35, 55, 50, 10]  EG
```

**ThreatByMinor[5]** (knight/bishop threatening):
```
[10, 15, 100, 80, 5] MG    // minor→rook is huge
[20, 25, 50, 40, 3]  EG
```

**ThreatByRook[5]**:
```
[5, 10, 20, 120, 0] MG     // rook→queen is huge
[15, 20, 40, 60, 0]  EG
```

**ThreatByQueen[5]**:
```
[2, 5, 10, 10, 0] MG       // queen threatens everyone
[5, 10, 20, 20, 0] EG
```

### 4.2 — Hanging pieces

Keep existing logic but use proper params:
```
HANGING_PAWN = S(30, 50)
HANGING_MINOR = S(45, 35)
HANGING_MAJOR = S(60, 20)
```

### 4.3 — Pawn push threats

Keep existing logic.  Values: `THREAT_PAWN_PUSH = S(30, 20)`.

---

## Section 5: Passed Pawns

### 5.1 — Rescale rank bonuses

| Rank  | Boa MG (old) | New MG | Boa EG (old) | New EG |
|-------|-------------|--------|-------------|--------|
| 2     | 2           | 0      | 3           | 0      |
| 3     | 1           | 0      | 9           | 5      |
| 4     | 1           | 5      | 5           | 15     |
| 5     | 9           | 20     | 21          | 50     |
| 6     | 16          | 60     | 44          | 120    |
| 7     | 38          | 120    | 79          | 260    |
| 8     | 69          | 200    | 122         | 450    |

### 5.2 — Add safe advance bonus

When the square in front of a passer is empty and not attacked by enemy:
```
PASSER_SAFE_ADVANCE[rank] — additional bonus
```

### 5.3 — Keep existing features

Connected passer, rook behind passer, supported passer, blocked penalty,
king proximity — all stay.  Candidate passer stays.  Unstoppable passer
stays (fix the unused-parens warning).

---

## Section 6: Endgame Knowledge

### 6.1 — Proper pawn-ramp scaling

Replace coarse OCB thresholds with the universal quadratic formula:

```rust
let strong_pawns = board.pieces[strong][PAWN].count_ones();
let scale = 128 - (8 - strong_pawns).pow(2);  // quadratic
// 8 pawns: 128, 5 pawns: 119, 3 pawns: 103, 1 pawn: 79, 0: handled below
```

### 6.2 — OCB scaling (refined)

```rust
if is_ocb:
    if only_bishops:  scale = min(scale, 28 + 21 * passer_count)
    else:             scale = min(scale, 44 + 9 * (our_pieces + their_pieces))
```

### 6.3 — Pawnless draw detection (keep existing)

Boa's current pawnless draw logic is correct.  Keep it.

### 6.4 — KPK bitbase (optional, later phase)

A KPK bitbase is worth 5-10 Elo.  Implement after the main eval is stable.

---

## Section 7: Tuning Infrastructure

### 7.1 — Switch from SPSA to mini-batch gradient descent

Replace `tune_eval.py` (SPSA) with `tune_eval_gd.py` using:

- **Optimizer:** Adam (β₁=0.9, β₂=0.999, lr=0.001)
- **Batch size:** 16,384 positions
- **Loss:** Sigmoid MSE with K = 2.0 (current K = 1/400 = 0.0025 is wrong —
  that K is for Elo-to-probability conversion, not for eval-to-result sigmoid.
  For centipawn scores, use K ≈ 2.0-2.5)
- **Dataset:** CCRL 40/40 games or TCEC games, converted via
  `tools/convert_pgn_to_epd.py`
- **No quiet filtering** — Boa's weakness is in dynamic positions

### 7.2 — Parameter count reduction

From 1,036 → ~600 by:
- File-symmetric PSQTs (384 → 192 scalars)
- Removing material imbalance (18 scalars)
- Removing PAWN_SHIELD_BASE (1 scalar — folded into table)
- Removing KS_QUEENLESS_REDUCTION (2 scalars — now implicit in attack weights)

### 7.3 — Phased tuning

1. **Phase 1:** Tune piece values only (10 params, 500 iterations)
2. **Phase 2:** Tune PSQTs (384 params, 1000 iterations)
3. **Phase 3:** Tune mobility tables (132 params, 500 iterations)
4. **Phase 4:** Tune pawn + passer terms (60 params, 500 iterations)
5. **Phase 5:** Tune king safety + threats (80 params, 500 iterations)
6. **Phase 6:** Joint fine-tuning (all params, 500 iterations, lr=0.0001)

---

## Section 8: Files Modified

| File | Change |
|------|--------|
| `src/eval/material.rs` | Remove `material_imbalance()`. New phase-aware piece values. |
| `src/eval/pst.rs` | File-symmetric PSQTs (32 entries, mirror for e-h). Rescaled values. |
| `src/eval/mobility.rs` | Replace linear lookups with non-linear tables. |
| `src/eval/mobility_tables.rs` | Remove (tables now in params). |
| `src/eval/king.rs` | Quadratic formula. Safe/unsafe checks. 3-file shelter+storm. King open file. Proper weights. |
| `src/eval/pawns.rs` | Rescale passer bonuses. Add safe advance. Fix warnings. |
| `src/eval/threats.rs` | 5×5 attacker-victim tables. Hanging piece params. |
| `src/eval/types.rs` | Wire updated components. Update EvalBreakdown fields. |
| `src/eval/params.rs` | Updated params (removed imbalance, expanded king safety, new threat tables). |
| `src/eval/space.rs` | Unchanged (implicit via mobility). |
| `src/config/options.rs` | Unchanged. |
| `tools/tune_eval_gd.py` | **New** — Adam-based tuner. |
| `tools/gen_params.py` | Updated field list. |
| `tools/bake_params.py` | Updated field list. |

---

## Section 9: Verification

1. `cargo test -q` — all 53 tests pass
2. Position sanity checks:
   - Startpos: ~15-20 cp (tempo)
   - K vs K: 0 + tempo
   - Italian opening: near equal
   - K+P(7th) vs K: 500-800 cp
   - Down a knight: ~-350 to -400 cp
3. King safety: non-zero for positions with Q+B+R near exposed king
4. SPRT: 1+0.01s, 2000 games, vs previous Boa version
