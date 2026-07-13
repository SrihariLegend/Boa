# Boa HCE Evaluation — Design Specification

**Based on deep analysis of 7 engines:** Stash, Weiss, Clockwork, Drofa,
Polaris, Ethereal 12.75 (all pure HCE), and Stockfish 16's classical eval
(June 2026 source).

**Related documents:**
- `docs/TOP_HCE_SYNTHESIS.md` — universal patterns across all 7 engines
- `docs/HCE_ENGINEERING_AUDIT.md` — Boa's gaps vs. the top engines
- `docs/superpowers/specs/2026-06-30-boa-engineering-architecture.md` — Layer 6

---

## Design Principles

1. **Magnitude before nuance.**  Piece values and mobility tables must produce
   scores at the same scale as top engines before adding sophisticated terms.

2. **Quadratic everywhere.**  King safety uses quadratic MG scaling (proven by
   Stockfish, Stash, and Ethereal — three independent implementations converging
   on the same formula).  Material imbalance uses Stockfish's quadratic polynomial
   (proven over 15 years of Fishtest validation).

3. **Nonlinear mobility.**  Every engine uses lookup tables with steep initial
   slope and diminishing returns.  Boa's linear tables are the outlier.

4. **Tune with Adam, not SPSA.**  Every top engine uses mini-batch gradient
   descent with 2-42M positions.  SPSA with 1000+ params is too noisy.

5. **Dynamic training data.**  Quiet-filtered positions exclude the tactical
   positions where Boa is weakest.  Use CCRL/TCEC games without filtering.

---

## Section 1: Piece Values and Material

### 1.1 — Phase-aware piece values

Replace the flat `material_value()` with MG/EG split, anchored in the range
proven by all 7 engines:

| Piece  | MG  | EG  | Stockfish 16 ref |
|--------|-----|-----|-----------------|
| Pawn   | 100 | 130 | 126 / 208       |
| Knight | 400 | 420 | 781 / 854       |
| Bishop | 420 | 450 | 825 / 915       |
| Rook   | 550 | 700 | 1276 / 1380     |
| Queen  | 1100| 1400| 2538 / 2682     |
| King   | 0   | 0   | 0 / 0           |

Boa's values are deliberately closer to Stash/Ethereal (~3000-3200 range)
than Stockfish (~3500+).  If the eval produces too-compressed scores,
the per-component UCI scales (Section 8) provide a tuning knob without
changing parameters.

### 1.2 — Quadratic polynomial material imbalance (Stockfish-style)

Replace Boa's simple named-imbalance approach with Stockfish's proven
quadratic polynomial system from `material.cpp`:

**Data structure:**
```rust
// Per-side piece counts: [bishop_pair_bool, pawns, knights, bishops, rooks, queens]
// 6 elements per side, indices 0-5
struct PieceCounts { counts: [i32; 6] }
```

**QuadraticOurs[6][6]** — how our piece of type `pt1` interacts with our
own piece of type `pt2`:

| pt1\pt2 | BishPair(0) | Pawn(1) | Knight(2) | Bishop(3) | Rook(4) | Queen(5) |
|---------|-------------|---------|-----------|-----------|---------|----------|
| BishPair| (1419,1455) | —       | —         | —         | —       | —        |
| Pawn    | (101, 28)   | (37,39) | —         | —         | —       | —        |
| Knight  | (57, 64)    | (249,187)| (-49,-62) | —         | —       | —        |
| Bishop  | (0, 0)      | (118,137)| (10, 27)  | (0, 0)    | —       | —        |
| Rook    | (-63, -68)  | (-5, 3) | (100, 81) | (132,118) | (-246,-244)| —     |
| Queen   | (-210, -211)| (37, 14) | (147,141) | (161,105) | (-158,-174)| (-9,-31)|

**QuadraticTheirs[6][6]** — how our piece of type `pt1` interacts with
enemy piece of type `pt2`:

| pt1\pt2 | BishPair(0) | Pawn(1) | Knight(2) | Bishop(3) | Rook(4) | Queen(5) |
|---------|-------------|---------|-----------|-----------|---------|----------|
| BishPair| —           | —       | —         | —         | —       | —        |
| Pawn    | (33, 30)    | —       | —         | —         | —       | —        |
| Knight  | (46, 18)    | (106,84)| —         | —         | —       | —        |
| Bishop  | (75, 35)    | (59, 44)| (60, 15)  | —         | —       | —        |
| Rook    | (26, 35)    | (6, 22) | (38, 39)  | (-12, -2) | —       | —        |
| Queen   | (97, 93)    | (100,163)| (-58,-91)| (112,192) | (276,225)| —       |

**Formula:**
```rust
fn imbalance(color: Color, counts: &PieceCounts, them: &PieceCounts) -> (i32, i32) {
    let mut bonus = (0, 0);
    for pt1 in 0..6 {
        let c1 = counts[pt1];
        if c1 == 0 { continue; }
        let mut v = (0, 0);
        for pt2 in 0..=pt1 {
            v += QuadraticOurs[pt1][pt2] * counts[pt2];
            v += QuadraticTheirs[pt1][pt2] * them[pt2];
        }
        bonus += c1 * v;
    }
    bonus
}

// Final score:
score = (imbalance(White) - imbalance(Black)) / 16;
```

This naturally captures: bishop pair (BishPair × BishPair = 1419/1455),
knight pair penalty (Knight × Knight = -49/-62), rook redundancy
(Rook × Rook = -246/-244), exchange (Rook × TheirKnight = 38/39),
queen-vs-rooks (Queen × TheirRook = 276/225), and every other pairwise
interaction — all in 66 tunable coefficients.

**Parameter count:** 66 coefficients × 2 (MG/EG) = 132 scalars for material
imbalance.  This replaces Boa's current 18 named-imbalance scalars.

### 1.3 — PSQT file symmetry

Reduce PST storage from 6 × 64 = 384 entries to 6 × 32 = 192 entries
(files a-d, mirror for e-h).  Reduces tunable params by 192.

---

## Section 2: Mobility Tables

### 2.1 — Non-linear lookup tables

Replace linear mobility with lookup tables matching the universal shape
(negative at 0, steep slope at 2-5, diminishing above 10):

**Knight (9 entries):**
```
[-60, -30, 0, 15, 30, 45, 55, 65, 70] MG
[-20,   0, 5, 15, 25, 35, 45, 55, 60] EG
```

**Bishop (14 entries):**
```
[-60, -30, -5, 10, 25, 35, 45, 55, 60, 65, 70, 75, 80, 80] MG
[-20,  -5,  5, 15, 30, 40, 55, 65, 70, 75, 80, 85, 85, 80] EG
```

**Rook (15 entries):**
```
[-80, -30, 5, 20, 30, 40, 50, 60, 70, 80, 85, 90, 95, 100, 105] MG
[-30,   5, 20, 35, 50, 65, 80, 90, 100,110,120,130, 135, 140]  EG
```

**Queen (28 entries):**
```
[-100, -50, -20, 0,  5, 10, 15, 20, 25, 30, 35, 40, 45, 50,
   55,  60,  65, 70, 75, 80, 85, 90, 95,100,100, 95, 90, 85] MG
[-50,  -20,   0, 20, 40, 60, 80,100,120,140,160,180,200,220,
  240, 255, 270,280,290,300,305,310,310,305,300,290,280,270] EG
```

All tunable.  Shape: negative at 0, steep initial slope (0→4 gives 30-50 cp),
gradual middle, peak near max then slight decline.

---

## Section 3: King Safety

### 3.1 — Quadratic MG formula (proven by SF16, Stash, Ethereal)

Three independent top engines converge on the same formula.  Boa adopts it:

```rust
let danger = attack_score + weak_square_bonus + check_bonus
           + pawn_storm_penalty + open_file_penalty
           - queenless_reduction
           + flank_attack_penalty
           + S(0, 37);  // constant offset

// Quadratic MG — small attacks → near zero, large → explode
// Divisor: SF16 uses 4096, Stash uses 256, Ethereal uses 720
// Boa uses 1024 (midpoint, tunable if needed)
let mg_penalty = max(danger.mg, 0).pow(2) / 1024;

// Linear EG — king safety matters less in endgame
let eg_penalty = max(danger.eg, 0) / 16;
```

### 3.2 — Per-piece attack weights (Stockfish-inspired)

| Piece  | Attack Weight | Check Weight | SF16 ref |
|--------|--------------|--------------|----------|
| Knight | 50           | 80           | 76 / 805-1292 |
| Bishop | 30           | 45           | 46 / 650-984  |
| Rook   | 35           | 100          | 45 / 1071-1886|
| Queen  | 15           | 60           | 14 / 730-1128 |

Queen has the *lowest* per-unit attack weight because queens always attack.
Knights have the highest because knight attacks on the king zone are rare
and therefore significant.

### 3.3 — Safe/unsafe check distinction

A check is "safe" if the checking square is not attacked by the opponent
AND is defended by us.  Safe checks get **double** the check weight.
This matches Stockfish's `SafeCheck` table where safe checks are worth
2-3× the base check values.

### 3.4 — King flank attack/defense (Stockfish-inspired)

```rust
// KingFlank: 4 files starting from king's file, limited to files 2-5,
// ranks 0-4 (the forward half for the defending color).
let flank_attack  = popcount(enemy_attacks & king_flank)
                  + popcount(enemy_double_attacks & king_flank);
let flank_defense = popcount(our_defense & king_flank);

danger += S(8, 0) * flank_attack;   // FlankAttacks
danger -= S(4, 0) * flank_defense;  // lower is better
```

### 3.5 — Pawn shield + storm (3-file lookup)

Replace the old single-scalar shield/storm with 3-file × 8-rank tables:

```
SHELTER_TABLE[edge_distance][rank]  // 3×8: bonus when friendly pawn is close to king
STORM_TABLE[edge_distance][rank]    // 3×8: penalty when enemy pawn is close to king
```

Edge distance: 0 = same file as king, 1 = adjacent file, 2 = outer (edge file).
Rank 0-7 = relative rank of the pawn (7 = no pawn on file).

Stockfish reference values for shelter (edge distance 0 = edge file):
```
Rank:  0      1      2      3      4      5      6      7(no pawn)
Mg:   -2     85     95     53     39     23     25      0
```

### 3.6 — Queenless reduction

```rust
if enemy_queens == 0 {
    danger -= S(200, 60);  // king attacks matter much less without queen
}
```

Stockfish uses -873 (MG) / 0 (EG).  Ethereal uses -237 / -259.  Boa uses a
moderate value tunable after the baseline is solid.

### 3.7 — King open file

Penalty per file adjacent to king without friendly pawns:
```rust
KING_OPEN_FILE = S(-25, -10)
```
Drofa and Polaris both have this.  Stockfish captures it implicitly via
flank attacks.

---

## Section 4: Threats

### 4.1 — Per-victim threat tables

Replace single multipliers with 5×5 tables (attacker × victim, no king):

**ThreatByPawn[5]** (pawn threatening: knight, bishop, rook, queen, pawn):
```
[50, 45, 110, 100, 15] MG     [40, 35, 55, 50, 10] EG
```

**ThreatByMinor[5]** (knight/bishop threatening):
```
[10, 15, 100, 80, 5] MG       [20, 25, 50, 40, 3] EG
```
Minor→rook = 100 is the largest bonus — this is a tactically dangerous
imbalance that every engine rewards heavily (Stash: 93, Clockwork: 202).

**ThreatByRook[5]**:
```
[5, 10, 20, 120, 0] MG        [15, 20, 40, 60, 0] EG
```
Rook→queen = 120 is the classic rook-xray-queen pattern.

**ThreatByQueen[5]**:
```
[2, 5, 10, 10, 0] MG          [5, 10, 20, 20, 0] EG
```
Queen threatening everything gets small per-unit bonuses — it's expected.

### 4.2 — Hanging pieces

```
HANGING_PAWN  = S(30, 50)
HANGING_MINOR = S(45, 35)
HANGING_MAJOR = S(60, 20)
```

### 4.3 — Pawn push threats

Keep existing logic.  Values: `THREAT_PAWN_PUSH = S(30, 20)`.

---

## Section 5: Passed Pawns

### 5.1 — Rescale rank bonuses

| Rank | Old MG | New MG | Old EG | New EG | SF16 ref |
|------|--------|--------|--------|--------|----------|
| 2    | 2      | 0      | 3      | 0      | 0        |
| 3    | 1      | 2      | 9      | 5      | 2, 38    |
| 4    | 1      | 5      | 5      | 15     | 15, 36   |
| 5    | 9      | 20     | 21     | 50     | 22, 50   |
| 6    | 16     | 60     | 44     | 120    | 64, 81   |
| 7    | 38     | 120    | 79     | 260    | 166, 184 |
| 8    | 69     | 200    | 122    | 450    | 284, 269 |

### 5.2 — Add safe advance bonus

When the square in front of a passer is empty and not attacked by enemy:
```
PASSER_SAFE_ADVANCE[rank] — additional bonus
```

### 5.3 — Keep existing features

Connected passer, rook behind passer, supported passer, blocked penalty,
king proximity (both friendly and enemy) — all stay.  Candidate passer
and unstoppable passer stay.

---

## Section 6: Endgame Knowledge

### 6.1 — Quadratic pawn-ramp scaling (universal pattern)

```rust
let strong_pawns = board.pieces[strong][PAWN].count_ones();
let scale = 128 - (8 - strong_pawns).pow(2);
// 8 pawns: 128, 5 pawns: 119, 3 pawns: 103, 1 pawn: 79, 0: handled below
```

Used by Weiss, Clockwork, and Drofa.  Stockfish uses a slightly different
formula but the quadratic shape is identical.

### 6.2 — OCB scaling (refined)

```rust
if is_ocb:
    if only_bishops:  scale = min(scale, 28 + 21 * passer_count)
    else:             scale = min(scale, 44 + 9 * piece_count)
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
- **Batch size:** 16,384 positions (standard across all engines)
- **Loss:** Sigmoid MSE with K = 2.0 (Boa's current K = 1/400 = 0.0025 is
  for Elo-to-probability, not eval-to-result.  For centipawn scores where
  ±100 = one pawn, K ≈ 2.0 gives sigmoid(200) ≈ 0.73 which matches the
  empirical win rate of a +2 pawn advantage.)
- **Dataset:** CCRL 40/40 or TCEC games, converted via
  `tools/convert_pgn_to_epd.py`.  **No quiet filtering** — Boa's weakness
  is in dynamic positions with king attacks and tactical threats.
- **Special handling:** The quadratic king safety formula requires analytic
  gradient computation (the derivative of `x²/D` is `2x/D`).

### 7.2 — Parameter count

| Component | Params |
|-----------|--------|
| Piece values (6 × 2) | 12 |
| PSQTs (6 × 32 × 2) | 384 |
| Mobility tables (9+14+15+28) × 2 | 132 |
| Quadratic imbalance (66 × 2) | 132 |
| Passed pawns + pawn structure | 60 |
| King safety (weights, shelter, storm) | 40 |
| Threats (5×5 ×2) | 50 |
| Activity (rook files, outposts, bishop pair, etc.) | 30 |
| Endgame scaling | 10 |
| Tempo + misc | 5 |
| **Total** | **~855** |

Reduced from 1,036 by file-symmetric PSQTs (-192), removing the old
KING_SAFETY_TABLE (-14), removing PAWN_SHIELD_BASE and KS_QUEENLESS (-3),
partially offset by adding quadratic coefficients (+114 over the old
named-imbalance approach).

### 7.3 — Phased tuning

1. **Phase 1:** Tune piece values only (12 params, 500 iterations)
2. **Phase 2:** Tune PSQTs (384 params, 1000 iterations)
3. **Phase 3:** Tune mobility tables (132 params, 500 iterations)
4. **Phase 4:** Tune quadratic imbalance (132 params, 500 iterations)
5. **Phase 5:** Tune pawn + passer terms (60 params, 500 iterations)
6. **Phase 6:** Tune king safety + threats + activity (120 params, 500 iterations)
7. **Phase 7:** Joint fine-tuning (all ~855 params, 1000 iterations, lr=0.0001)

---

## Section 8: Component-Level UCI Scales

Boa's existing per-component UCI scale options are retained as a safety net.
If the eval produces too-compressed scores after tuning, these provide a
knob without changing parameters:

| UCI Option | Default | Range |
|-----------|---------|-------|
| MaterialScale | 100 | 0-500 |
| PSTScale | 100 | 0-500 |
| MobilityScale | 100 | 0-500 |
| PawnStructureScale | 100 | 0-500 |
| KingSafetyScale | 100 | 0-500 |
| SpaceScale | 100 | 0-500 |
| ThreatsScale | 100 | 0-500 |
| EvalScale (global) | 100 | 10-500 |

Defaults of 100 (1×) mean the baked parameter values are used directly.

---

## Section 9: Files Modified

| File | Change |
|------|--------|
| `src/eval/material.rs` | New phase-aware piece values. Stockfish-style quadratic polynomial `material_imbalance()`. |
| `src/eval/pst.rs` | File-symmetric PSQTs (32 entries per piece, mirror for e-h). Rescaled values. |
| `src/eval/mobility.rs` | Non-linear lookup tables. |
| `src/eval/mobility_tables.rs` | Removed (tables now in params). |
| `src/eval/king.rs` | Quadratic formula. Safe/unsafe checks. Flank attack/defense. 3-file shelter+storm tables. King open file. Queenless reduction. Proper per-piece weights. |
| `src/eval/pawns.rs` | Rescale passer bonuses. Add safe advance. Fix warnings. |
| `src/eval/threats.rs` | 5×5 attacker-victim tables. Hanging piece params. |
| `src/eval/types.rs` | Wire updated components. Update EvalBreakdown fields. |
| `src/eval/params.rs` | Replaced: quadratic imbalance coefficients, mobility tables, expanded king safety, threat tables, PSQTs. |
| `src/eval/space.rs` | Unchanged (implicit via mobility + outposts). |
| `src/config/options.rs` | Unchanged. |
| `tools/tune_eval_gd.py` | **New** — Adam-based tuner with analytic gradients for quadratic terms. |
| `tools/gen_params.py` | Updated field list. |
| `tools/bake_params.py` | Updated field list. |

---

## Section 10: Verification

1. `cargo test -q` — all 53 tests pass
2. Position sanity checks:
   - Startpos: ~15-20 cp (tempo)
   - K vs K: 0 + tempo
   - Italian opening: ±10 cp
   - K+P(7th) vs K: 500-800 cp
   - Down a knight: ~-350 to -400 cp
   - Down a queen: ~-1000 to -1100 cp
3. King safety: non-zero for positions with Q+B+R near exposed king
   (the two positions from the user's original bug report must show
   significant king danger)
4. Material imbalance: knight pair penalty < 0, bishop pair bonus > 0,
   rook redundancy < 0, queen-vs-rooks interaction > 0
5. SPRT: 1+0.01s, 2000 games, vs previous Boa version
6. No sign errors: pawn shield bonus > 0, pawn storm penalty < 0,
   king attack penalties ≥ 0
7. Quadratic convergence: verify that `danger² / 1024` produces
   negligible values for 1-2 attackers and significant values for 4+
   attackers
