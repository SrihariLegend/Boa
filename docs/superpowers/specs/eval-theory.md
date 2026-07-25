# Boa HCE Evaluation: Complete Engineering Reference

## Overview

Boa uses a classical **hand-crafted evaluation (HCE)** with **tapered midgame/endgame scoring**.
All scores are from the perspective of the side to move (negamax convention). The evaluation
is the sum of independent sub-components, each with its own phase-specific mg/eg pair:

```
final_score = (
    sum(component_mg) * phase + sum(component_eg) * (256 - phase)
) / 256
```

Score is in **centipawns**. The eval entry point is `evaluate()` in `src/eval/types.rs`.

---

## 1. Tapered Evaluation Architecture

### Phase Calculation

Game phase is computed from combined non-pawn material of both sides.

```rust
// src/types/phase.rs
pub const TOTAL_NON_PAWN_MATERIAL: i32 = 7662;
// = 2 * (2*387 + 2*410 + 2*563 + 1111)
// = 2 * (774 + 820 + 1126 + 1111)

pub fn game_phase(non_pawn_material: i32) -> i32 {
    (non_pawn_material * 256 / TOTAL_NON_PAWN_MATERIAL).min(256)
}
```

- **phase = 256** = full midgame (all pieces present)
- **phase = 0** = pure endgame (only kings and pawns)
- Clamped to `[0, 256]`

`compute_phase(board)` sums `non_pawn_material(White) + non_pawn_material(Black)` and calls `game_phase()`.

### Non-pawn Material Weights (from `Board::non_pawn_material`)

| Piece   | Weight |
|---------|--------|
| Knight  | 387    |
| Bishop  | 410    |
| Rook    | 563    |
| Queen   | 1111   |

These are distinct from the evaluation piece values -- they are used **only** for phase computation and endgame scaling.

### Phase Blending

```rust
pub fn blend_phase(mg: i32, eg: i32, phase: i32) -> i32 {
    (mg * phase + eg * (256 - phase)) / 256
}
```

### Score Scaling Pipeline

After phase blending, the score goes through:

1. **Global scale**: `score = score * ctx.options.eval.global_scale / 100` (default 100)
2. **Tempo bonus**: `final = score * side_sign + TEMPO_BONUS` where `side_sign = +1` for white, `-1` for black

Each sub-component is independently scaled before being summed:

```rust
let (mat_mg, mat_eg) = scale_score_pair((mat_mg, mat_eg), ctx.options.eval.material_scale);
let (pst_mg, pst_eg)   = scale_score_pair((pst_mg, pst_eg),   ctx.options.eval.pst_scale);
// ... etc.
```

`scale_score_pair((mg, eg), scale)` returns `(mg * scale / 100, eg * scale / 100)`.
All per-component scales default to **100** (no scaling).

### Endgame Scaling

After phase blending, an endgame drawishness scaling is applied. This reduces the score
in endgames known to be drawish (opposite-colored bishops, pawnless endgames).

```
fn endgame_scale(board, score):
    if |score| < 10: return score        // dead drawn, skip
    
    scale = 128  (base: 1.0 in 128ths)
    
    // Opposite-colored bishops
    if both sides have exactly 1 bishop and they're on opposite colors:
        if strong_side has 0 pawns:   scale = 32
        if strong_side has 1-2 pawns: scale = 64
        else:                         scale = 96
    
    // Pawnless endgame
    if strong_side has 0 pawns:
        if equal non-pawn material:    scale = 16   (e.g., R vs R, N vs N)
        if diff == 1 piece:            scale = min(scale, 64)
    
    // Taper the scale toward endgame
    phase_f = phase / 256.0
    final_scale = (128 * phase_f + scale * (1 - phase_f)) as i32
    
    return score * final_scale / 128
```

---

## 2. Material Evaluation

Material scoring is pure piece-value accumulation with no imbalance polynomial.

### Piece Values (EvalParams)

| Piece  | MG    | EG    |
|--------|-------|-------|
| Pawn   | 100   | 130   |
| Knight | 400   | 420   |
| Bishop | 420   | 450   |
| Rook   | 550   | 700   |
| Queen  | 1100  | 1400  |
| King   | 0     | 0     |

### Scoring Formula

```rust
fn material_and_pst(board) -> ((i32,i32), (i32,i32)):
    for each color:
        for each piece:
            sign = +1 for white, -1 for black
            (mg, eg) += sign * piece_value(piece_type)
            (pst_mg, pst_eg) += sign * pst_value(piece_type, square, color)
    
    return ((material_mg, material_eg), (pst_mg, pst_eg))
```

Material uses no hash table -- it iterates all pieces every time.

---

## 3. Pawn Evaluation

### Pawn Cache

A hash table indexed by `pawn_hash` (Zobrist hash of only pawn positions, 16-bit
masked to 1024 entries). Clear on each new search.

```
cache_size = 1024 entries
key = board.pawn_hash
index = key & 0x3FF   (low 10 bits)
```

### Pawn Structure Bonuses

All values from `EvalParams`, applied per-pawn from the owning side's perspective.

#### Doubled Pawns
```
if (our_pawns & file_bb).count_ones() > 1:
    mg += DOUBLED_PAWN_MG        // -20
    eg += DOUBLED_PAWN_EG        // -50
```

#### Isolated Pawns
```
if our_pawns & adj_files == 0:
    mg += ISOLATED_PAWN_MG       // -8
    eg += ISOLATED_PAWN_EG       // -18
```

#### Backward Pawns
A pawn is backward if:
1. It has adjacent friendly pawns
2. Its advance square is attacked by enemy pawns
3. No friendly pawn behind it on adjacent files can defend it

```
mg += BACKWARD_PAWN_MG           // -12
eg += BACKWARD_PAWN_EG           // -24
```

#### Pawn Chains (Protected Pawns)
Bonus for each pawn protected by another pawn:
```
protected = pawn_attacks(our_pawns) & our_pawns
mg += protected.count() * PAWN_CHAIN_MG     // +5 each
eg += protected.count() * PAWN_CHAIN_EG     // +10 each
```

#### Pawn Phalanx (Side-by-Side Same-Rank Pawns)
```
phalanx = (our_pawns & !BB_FILE_H) & (our_pawns >> 1)
mg += phalanx.count() * PAWN_PHALANX_MG    // +10 each
eg += phalanx.count() * PAWN_PHALANX_EG    // +20 each
```

### Passed Pawns

#### Base Passed Pawn Bonus (per rank)
| Rank | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|------|---|---|---|---|---|---|---|
| MG   | 0 | 3 | 10 | 25 | 60 | 140 | 280 |
| EG   | 0 | 6 | 20 | 50 | 120 | 260 | 500 |

(Rank index in the array: `adv = (7 - promo_dist).min(7)`)

#### Passed Pawn Modifiers

| Feature | MG | EG | Condition |
|---------|----|----|-----------|
| Clear path | +7 | +15 | No pieces (any color) on the pawn's promotion file |
| Safe advance | 0/1/3/10/25/50/80 | 0/3/8/20/50/100/180 | Square immediately in front is empty (same array-index formula as base bonus) |
| Supported by pawn | +10 | +20 | Also attacked by a friendly pawn |
| Blocked | -10 | -20 | Square in front occupied |
| Connected passer | +10 | +20 | Adjacent-file pawn with no enemy pawns blocking the path |
| Rook behind | +10 | +20 | Friendly rook on the same file, behind the passer |
| King proximity (EG) | - | -1/4-distance | `(4 - our_king_dist).max(0) * PASSER_KING_PROXIMITY_EG` |
| Enemy king distance (EG) | - | 0 (currently 0) | `(enemy_king_dist - 3).max(0) * PASSER_ENEMY_KING_DIST_EG` |

#### Candidate Passer Bonus (per rank)
| Rank | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|------|---|---|---|---|---|---|---|
| MG   | 0 | 2 | 5 | 10 | 20 | 40 | 60 |
| EG   | 0 | 5 | 10 | 20 | 40 | 80 | 120 |

A candidate passer meets all passed pawn conditions except it has enemy pawns blocking
on adjacent files. It must also have friendly pawn majority on those adjacent files
ahead of it.

#### Unstoppable Passer
```
if promo_dist <= 5 AND opponent has no non-pawn material:
    if advance_dist < enemy_king_distance_to_promotion_square:
        mg += 200
        eg += 400
```

### Pawn Shield/Storm (covered in King Safety)

---

## 4. Mobility Evaluation

Mobility counts **safe squares** each non-pawn piece can move to.
Safe = not occupied by own pieces and not attacked by enemy pawns.

```rust
fn mobility_and_activity(board, ctx):
    for each color:
        sign = +1 white, -1 black
        safe_mask = !our_occ & !their_pawn_attacks
        // ... iterate pieces
```

### Mobility Tables (EvalParams)

Each table is indexed by mobility count (clamped to max index shown).

#### Knight Mobility (clamped to 8, index 0..8)
| Mob |  0 |  1 |  2 |  3 |  4 |  5 |  6 |  7 |  8 |
|-----|---|---|---|---|---|---|---|---|---|
| MG  |-60 |-30 |  0 | 15 | 30 | 45 | 55 | 65 | 70 |
| EG  |-20 |  0 |  5 | 15 | 25 | 35 | 45 | 55 | 60 |

#### Bishop Mobility (clamped to 13, index 0..13)
| Mob |  0 |  1 |  2 |  3 |  4 |  5 |  6 |  7 |  8 |  9 | 10 | 11 | 12 | 13 |
|-----|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MG  |-60 |-30 | -5 | 10 | 25 | 35 | 45 | 55 | 60 | 65 | 70 | 75 | 80 | 80 |
| EG  |-20 | -5 |  5 | 15 | 30 | 40 | 55 | 65 | 70 | 75 | 80 | 85 | 85 | 80 |

#### Rook Mobility (clamped to 14, index 0..14)
| Mob |  0 |  1 |  2 |  3 |  4 |  5 |  6 |  7 |  8 |  9 | 10 | 11 | 12 | 13 | 14 |
|-----|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MG  |-80 |-30 |  5 | 20 | 30 | 40 | 50 | 60 | 70 | 80 | 85 | 90 | 95 |100 |105 |
| EG  |-30 |  5 | 20 | 35 | 50 | 65 | 80 | 90 |100 |110 |120 |130 |135 |140 |145 |

#### Queen Mobility (clamped to 27, index 0..27)
| Mob |  0 |  1 |  2 |  3 |  4 |  5 |  6 |  7 |  8 |  9 | 10 | 11 | 12 | 13 |
|-----|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MG  |-100|-50 |-20 |  0 |  5 | 10 | 15 | 20 | 25 | 30 | 35 | 40 | 45 | 50 |
| EG  |-50 |-20 |  0 | 20 | 40 | 60 | 80 |100 |120 |140 |160 |180 |200 |220 |

| Mob | 14 | 15 | 16 | 17 | 18 | 19 | 20 | 21 | 22 | 23 | 24 | 25 | 26 | 27 |
|-----|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MG  | 55 | 60 | 65 | 70 | 75 | 80 | 85 | 90 | 95 |100 |100 | 95 | 90 | 85 |
| EG  |240 |255 |270 |280 |290 |300 |305 |310 |310 |305 |300 |290 |280 |270 |

### Outpost Bonus

A knight or bishop on an outpost square receives a bonus:

```
if NOT attacked by enemy pawns AND in outpost zone:
    if no enemy pawns can challenge (adjacent files behind):
        if supported by our pawn:  OUTPOST_SUPPORTED (25) / BISHOP_OUTPOST_SUPPORTED (20)
        if not supported:          OUTPOST_UNSUPPORTED (12) / BISHOP_OUTPOST_UNSUPPORTED (6)
```

Outpost zones:
- White: ranks 3-5 (files a-h)
- Black: ranks 2-4 (files a-h)

### Bishop Same-Color Pawn Penalty

```
per pawn on same square color as bishop:
    mg += BISHOP_PAWNS_SAME_COLOR_MG * pawns     // -3 each
    eg += BISHOP_PAWNS_SAME_COLOR_EG * pawns     // -15 each
```

### Bishop Pair Bonus

```
if bishop count >= 2:
    mg += BISHOP_PAIR_BONUS_MG        // +30
    eg += BISHOP_PAIR_BONUS_EG        // +50
```

### Rook File Bonuses

| Feature | MG | EG | Condition |
|---------|----|----|-----------|
| Open file | +30 | +15 | No pawns of either color on file |
| Semi-open file | +15 | +8 | No friendly pawns, enemy pawns present |
| On seventh rank | +25 | +35 | Rook on rank 7 (white) or rank 2 (black) |

### Trapped Rook Penalty

```
if mobility <= 4 AND on own back rank (ranks 0-1 for white, 7-6 for black):
    if king is on the same side as the rook (file & king_file same side of board):
        mg += TRAPPED_ROOK_PENALTY_MG         // -50
        eg += TRAPPED_ROOK_PENALTY_EG         // -15
```

### Rook X-ray Queen

```
if a rook's pseudo-legal attacks (ignoring blockers) intersect enemy queens:
    mg += ROOK_XRAY_QUEEN_BONUS_MG       // +20
    eg += ROOK_XRAY_QUEEN_BONUS_EG       // +5
```

---

## 5. King Safety

King safety uses a **quadratic danger formula** with shelter, attack units, and checks.

### Shelter

For each of the three files (king file, one left, one right):

```
edge_dist = 0 if file <= 1 or >= 6
            1 if file 2 or 5
            2 otherwise (files 3, 4)

if our pawn on this file:
    shelter_rank = |king_rank - pawn_rank| (absolute distance)
else:
    shelter_rank = 7

shelter_index = edge_dist * 8 + min(shelter_rank, 7)
mg += KS_SHELTER_MG[shelter_index]
```

**KS_SHELTER_MG** (24 entries, edge_dist * 8 + rank):

```
Shelter[edge_dist=0]:  [-2, 85, 95, 53, 39, 23, 25,  0]
Shelter[edge_dist=1]:  [ 0, 64, 32,  0,  0,  0,  0,  0]
Shelter[edge_dist=2]:  [ 0, 75, 19,  0,  0,  0,  0,  0]
```

Shelter EG is all zeros (no shelter bonus in endgame).

### Attack Units

Each enemy piece adjacent to or within one king-move of the king zone contributes:

```
king_zone = king_attacks(king_sq) | bb(king_sq)

function count_atks(piece_attacks, weight):
    units = 0
    if piece_attacks & king_zone:    units += weight      // direct hit
    if piece_attacks & outer_zone:   units += weight / 2  // one square further
    
    return units
```

Where `outer_zone` is the union of all king attacks from squares in the king zone,
minus the king zone itself.

### Attack Weights

| Piece  | Attack Weight (safe) | Attack Weight (unsafe) |
|--------|---------------------|----------------------|
| Knight | 50                  | 25                   |
| Bishop | 30                  | 15                   |
| Rook   | 35                  | 17                   |
| Queen  | 15                  | 7                    |

A piece is "safe" if its square is not attacked by our pawns and can be defended
by enemy pawns.

### Check Bonus

| Check Type | Weight (safe) | Weight (unsafe) |
|------------|---------------|-----------------|
| Knight     | 80            | 40              |
| Bishop     | 45            | 22              |
| Rook       | 100           | 50              |
| Queen      | 60            | 30              |

In the danger formula: each safe check counts `2 * weight`, each unsafe check counts `1 * weight`.

### Danger Formula

```rust
danger_mg = attack_units
for each piece_type:
    danger_mg += safe_checks[i] * 2 * check_weights[i]
    danger_mg += unsafe_checks[i] * check_weights[i]

// Open file near king penalty
if enemy has rooks or queens:
    for each of the three files near the king:
        if our pawn missing from that file:
            danger_mg += KS_OPEN_FILE_MG              // -25

// Queenless reduction
if enemy has no queens:
    danger_mg -= KS_QUEENLESS_REDUCTION_MG            // -200

danger_mg += KS_CONSTANT_MG                           // 0

// Quadratic MG, linear EG
mg_penalty = danger_mg * danger_mg / KS_DANGER_DIVISOR_MG   // divisor: 1024
eg_penalty = danger_mg / KS_DANGER_DIVISOR_EG               // divisor: 16
```

The penalty is subtracted from the friendly side's score (sign flipped).

### King Centralization (Endgame)

Applied to every endgame evaluation, both with and without active king attacks:

```
central_dist = |3 - king_file|.min(|4 - king_file|) + |3 - king_rank|.min(|4 - king_rank|)
eg += (3 - central_dist).max(0) * KING_CENTRALIZATION_EG    // +12 per step toward center
```

Maximum bonus: central_dist=0 -> +36, central_dist=3 -> 0.

### KS Constants Summary

| Constant | MG | EG |
|----------|----|----|
| KS_DANGER_DIVISOR | 1024 | 16 |
| KS_OPEN_FILE | -25 | -10 |
| KS_QUEENLESS_REDUCTION | 200 | 60 |
| KS_CONSTANT | 0 | 37 |
| KING_CENTRALIZATION | - | 12 |
| KS_SHELTER | (table above) | (all 0) |

---

## 6. Threats

Threats use **attacker x victim** tables. Each threat (one of our pieces attacking
an enemy piece) adds a bonus based on the attacker type and victim type.

### Victim Index Mapping
```
Pawn -> 0, Knight -> 1, Bishop -> 2, Rook -> 3, Queen -> 4
```

### Threat Tables

**THREAT_BY_PAWN** (pawn attacks enemy piece)
| Victim | Pawn | Knight | Bishop | Rook | Queen |
|--------|------|--------|--------|------|-------|
| MG     | 50   | 45     | 110    | 100  | 15    |
| EG     | 40   | 35     | 55     | 50   | 10    |

**THREAT_BY_MINOR** (knight or bishop attacks enemy piece, excluding pieces attacked by enemy pawns)
| Victim | Pawn | Knight | Bishop | Rook | Queen |
|--------|------|--------|--------|------|-------|
| MG     | 10   | 15     | 100    | 80   | 5     |
| EG     | 20   | 25     | 50     | 40   | 3     |

**THREAT_BY_ROOK**
| Victim | Pawn | Knight | Bishop | Rook | Queen |
|--------|------|--------|--------|------|-------|
| MG     | 5    | 10     | 20     | 120  | 0     |
| EG     | 15   | 20     | 40     | 60   | 0     |

**THREAT_BY_QUEEN**
| Victim | Pawn | Knight | Bishop | Rook | Queen |
|--------|------|--------|--------|------|-------|
| MG     | 2    | 5      | 10     | 10   | 0     |
| EG     | 5    | 10     | 20     | 20   | 0     |

### Pawn Push Threats

Count enemy pieces that would be attacked if a friendly pawn advanced:

```
pushable = pawns shifted one rank forward (from their rank 2/3 for white, etc.)
           filtering out occupied squares
push_attacks = pawn_attacks(pushable)
push_count = (push_attacks & their_pieces).count_ones()
mg += push_count * THREAT_PAWN_PUSH_MG     // +30 each
eg += push_count * THREAT_PAWN_PUSH_EG     // +20 each
```

### Hanging Pieces

**Our hanging pieces** (penalty for undefended pieces attacked by enemy):
| Type | MG | EG |
|------|----|----|
| Pawn | 30 | 50 |
| Minor (N/B) | 45 | 35 |
| Major (R/Q) | 60 | 20 |

**Their hanging pieces** (bonus for enemy undefended pieces attacked by our pawns):
Same values as above (but positive from our perspective).

Hanging detection: a piece is hanging if it is undefended by pawns AND attacked
by either enemy pawns or enemy non-pawn pieces.

---

## 7. Piece Placement (PSQT)

### Representation

Piece-square tables are stored as **file-symmetric** arrays of 32 entries per piece type
(8 ranks x 4 symmetric files). Files e-h are mirrored to files d-a.

```rust
fn psqt_index(sq) -> usize {
    sym_file = min(file, 7 - file)    // files a,b,c,d,e,f,g,h -> 0,1,2,3,3,2,1,0
    rank * 4 + sym_file
}
```

For black pieces, the rank is flipped (7 - rank) before indexing.

### PSQ Tables

All values from `EvalParams`. Tables below are stored in the order [rank0..rank7],
each rank having [file0(a), file1(b), file2(c), file3(d)] entries.

#### Pawn MG
```
Rank 1: [  0,   0,   0,   0]
Rank 2: [  1,   1,  -7,  -1]
Rank 3: [ -5,  -8,  -1,   2]
Rank 4: [-10, -12,  -3,   4]
Rank 5: [-12,  -3,  -9,  -5]
Rank 6: [ -5,  -9,   0,  -1]
Rank 7: [ -2,  -4,  -1,   6]
Rank 8: [  0,   0,   0,   0]
```

#### Pawn EG
```
Rank 1: [  0,   0,   0,   0]
Rank 2: [ -5,  -9,   1,   5]
Rank 3: [ -3,   0,   4,   9]
Rank 4: [  1,  -2,  -3,  -5]
Rank 5: [ -8,  -8, -18, -18]
Rank 6: [ -6,  -8,  -3,  -4]
Rank 7: [ -5,  -8,  -7,  -2]
Rank 8: [  0,   0,   0,   0]
```

#### Knight MG
```
Rank 1: [-47,  -7,   3,  25]
Rank 2: [-22,   1,  24,  53]
Rank 3: [-14,  25,  41,  70]
Rank 4: [ 16,  50,  64,  82]
Rank 5: [ 31,  41,  66,  83]
Rank 6: [ -5,  29,  48,  66]
Rank 7: [-28,   6,  18,  44]
Rank 8: [-47, -22,  -1,  27]
```

#### Knight EG
```
Rank 1: [-27,   7,  13,  33]
Rank 2: [ -7,  13,  29,  51]
Rank 3: [  6,  32,  45,  66]
Rank 4: [ 27,  50,  62,  74]
Rank 5: [ 34,  46,  66,  79]
Rank 6: [  9,  34,  47,  64]
Rank 7: [ -9,  18,  25,  48]
Rank 8: [-26,  -7,  13,  31]
```

#### Bishop MG
```
Rank 1: [-25,  -7,  19,  35]
Rank 2: [  1,  25,  38,  51]
Rank 3: [ 11,  29,  51,  57]
Rank 4: [ 32,  48,  58,  84]
Rank 5: [ 34,  42,  69,  87]
Rank 6: [ 14,  31,  53,  65]
Rank 7: [-16,   8,  33,  44]
Rank 8: [-23,  -4,   8,  31]
```

#### Bishop EG
```
Rank 1: [ -3,   9,  30,  43]
Rank 2: [ 18,  36,  46,  53]
Rank 3: [ 29,  41,  53,  59]
Rank 4: [ 40,  53,  61,  79]
Rank 5: [ 42,  51,  67,  81]
Rank 6: [ 27,  42,  55,  66]
Rank 7: [ -1,  25,  40,  52]
Rank 8: [ -3,  12,  22,  40]
```

#### Rook MG
```
Rank 1: [ -4, -10,  -1,  -7]
Rank 2: [ -4,   6,   4,   4]
Rank 3: [ -6, -10,  -4, -11]
Rank 4: [ -7,  -4,  -8,  -9]
Rank 5: [  0,  -4,  -3,  -8]
Rank 6: [ -3,  -3,  -1,  -7]
Rank 7: [ 22,  15,  14,  14]
Rank 8: [  3,   1,  -3,  -3]
```

#### Rook EG
```
Rank 1: [ 25,  24,  24,  14]
Rank 2: [ 33,  36,  27,  25]
Rank 3: [ 30,  25,  22,  13]
Rank 4: [ 30,  25,  20,  14]
Rank 5: [ 34,  27,  22,  12]
Rank 6: [ 30,  27,  23,  15]
Rank 7: [ 51,  42,  37,  34]
Rank 8: [ 36,  28,  23,  17]
```

#### Queen MG
```
Rank 1: [-21,  -2,  11,  33]
Rank 2: [ -7,   6,  26,  29]
Rank 3: [ -1,  13,  21,  30]
Rank 4: [  4,  20,  33,  41]
Rank 5: [ 14,  21,  32,  45]
Rank 6: [  7,  15,  24,  38]
Rank 7: [ -5,   0,  21,  31]
Rank 8: [-14,  -2,  10,  27]
```

#### Queen EG
```
Rank 1: [-10,  23,  51,  87]
Rank 2: [ 18,  47,  79,  97]
Rank 3: [ 41,  68,  93, 114]
Rank 4: [ 61,  92, 118, 141]
Rank 5: [ 70,  94, 117, 146]
Rank 6: [ 46,  68,  96, 127]
Rank 7: [ 21,  47,  78, 103]
Rank 8: [ -3,  24,  50,  82]
```

#### King MG
```
Rank 1: [-15,   5,  11,  21]
Rank 2: [-18,  -9,  13,  22]
Rank 3: [-42, -34, -16,  -5]
Rank 4: [-45, -35, -25, -14]
Rank 5: [-41, -30, -21, -11]
Rank 6: [-39, -26, -15, -11]
Rank 7: [-36, -29, -21, -15]
Rank 8: [-35, -36, -25, -23]
```

#### King EG
```
Rank 1: [  9,   4, -27, -53]
Rank 2: [ 34,  18,   3, -20]
Rank 3: [ 59,  40,  32,  16]
Rank 4: [ 83,  65,  51,  34]
Rank 5: [ 63,  47,  30,  14]
Rank 6: [ 42,  25,  13,  -9]
Rank 7: [ 21,   2, -17, -37]
Rank 8: [  0, -29, -43, -69]
```

---

## 8. Complete Constant Table

All tunable weights from `EvalParams` with their current values:

### Piece Values

| Constant       | Value | Meaning                      |
|----------------|-------|------------------------------|
| PAWN_MG        | 100   | Pawn value, midgame          |
| PAWN_EG        | 130   | Pawn value, endgame          |
| KNIGHT_MG      | 400   | Knight value, midgame        |
| KNIGHT_EG      | 420   | Knight value, endgame        |
| BISHOP_MG      | 420   | Bishop value, midgame        |
| BISHOP_EG      | 450   | Bishop value, endgame        |
| ROOK_MG        | 550   | Rook value, midgame          |
| ROOK_EG        | 700   | Rook value, endgame          |
| QUEEN_MG       | 1100  | Queen value, midgame         |
| QUEEN_EG       | 1400  | Queen value, endgame         |

### Pawn Structure

| Constant                    | Value | Meaning                                   |
|-----------------------------|-------|-------------------------------------------|
| DOUBLED_PAWN_MG             | -20   | Doubled pawn penalty, mg                  |
| DOUBLED_PAWN_EG             | -50   | Doubled pawn penalty, eg                  |
| ISOLATED_PAWN_MG            | -8    | Isolated pawn penalty, mg                 |
| ISOLATED_PAWN_EG            | -18   | Isolated pawn penalty, eg                 |
| BACKWARD_PAWN_MG            | -12   | Backward pawn penalty, mg                 |
| BACKWARD_PAWN_EG            | -24   | Backward pawn penalty, eg                 |
| PAWN_CHAIN_MG               | 5     | Per protected pawn bonus, mg              |
| PAWN_CHAIN_EG               | 10    | Per protected pawn bonus, eg              |
| PAWN_PHALANX_MG             | 10    | Per side-by-side pawn bonus, mg           |
| PAWN_PHALANX_EG             | 20    | Per side-by-side pawn bonus, eg           |
| PASSED_PAWN_BONUS_MG[*]     | table | Per-rank passed pawn bonus, mg            |
| PASSED_PAWN_BONUS_EG[*]     | table | Per-rank passed pawn bonus, eg            |
| PASSER_SAFE_ADVANCE_MG[*]   | table | Bonus if square in front is empty, mg     |
| PASSER_SAFE_ADVANCE_EG[*]   | table | Bonus if square in front is empty, eg     |
| PASSER_PATH_CLEAR_BONUS_MG  | 7     | No pieces on promotion file, mg           |
| PASSER_PATH_CLEAR_BONUS_EG  | 15    | No pieces on promotion file, eg           |
| PASSER_SUPPORTED_BONUS_MG   | 10    | Passer defended by pawn, mg               |
| PASSER_SUPPORTED_BONUS_EG   | 20    | Passer defended by pawn, eg               |
| PASSER_BLOCKED_PENALTY_MG   | -10   | Square in front occupied, mg              |
| PASSER_BLOCKED_PENALTY_EG   | -20   | Square in front occupied, eg              |
| CONNECTED_PASSER_BONUS_MG   | 10    | Adjacent-file passer bonus, mg            |
| CONNECTED_PASSER_BONUS_EG   | 20    | Adjacent-file passer bonus, eg            |
| PASSER_KING_PROXIMITY_EG    | -1    | Per-step own king proximity (negative!)   |
| PASSER_ENEMY_KING_DIST_EG   | 0     | Per-step enemy king distance bonus        |
| ROOK_BEHIND_PASSER_BONUS_MG | 10    | Rook behind passer, mg                    |
| ROOK_BEHIND_PASSER_BONUS_EG | 20    | Rook behind passer, eg                    |
| CANDIDATE_PASSER_BONUS_MG[*]| table | Per-rank candidate passer, mg             |
| CANDIDATE_PASSER_BONUS_EG[*]| table | Per-rank candidate passer, eg             |
| UNSTOPPABLE_PASSER_BONUS_MG | 200   | Unstoppable passer bonus, mg              |
| UNSTOPPABLE_PASSER_BONUS_EG | 400   | Unstoppable passer bonus, eg              |

### Piece Activity

| Constant                       | Value | Meaning                                   |
|--------------------------------|-------|-------------------------------------------|
| BISHOP_PAIR_BONUS_MG           | 30    | Having both bishops, mg                   |
| BISHOP_PAIR_BONUS_EG           | 50    | Having both bishops, eg                   |
| OUTPOST_SUPPORTED              | 25    | Knight outpost with pawn defense (mg only) |
| OUTPOST_UNSUPPORTED            | 12    | Knight outpost without pawn defense       |
| BISHOP_OUTPOST_SUPPORTED       | 20    | Bishop outpost with pawn defense (mg only) |
| BISHOP_OUTPOST_UNSUPPORTED     | 6     | Bishop outpost without pawn defense       |
| ROOK_OPEN_FILE_BONUS_MG        | 30    | Rook on open file, mg                     |
| ROOK_OPEN_FILE_BONUS_EG        | 15    | Rook on open file, eg                     |
| ROOK_SEMI_OPEN_FILE_BONUS_MG   | 15    | Rook on semi-open file, mg                |
| ROOK_SEMI_OPEN_FILE_BONUS_EG   | 8     | Rook on semi-open file, eg                |
| ROOK_ON_SEVENTH_BONUS_MG       | 25    | Rook on 7th (or 2nd), mg                  |
| ROOK_ON_SEVENTH_BONUS_EG       | 35    | Rook on 7th (or 2nd), eg                  |
| BISHOP_PAWNS_SAME_COLOR_MG     | -3    | Per same-color pawn penalty, mg           |
| BISHOP_PAWNS_SAME_COLOR_EG     | -15   | Per same-color pawn penalty, eg           |
| TRAPPED_ROOK_PENALTY_MG        | -50   | Trapped rook penalty, mg                  |
| TRAPPED_ROOK_PENALTY_EG        | -15   | Trapped rook penalty, eg                  |
| ROOK_XRAY_QUEEN_BONUS_MG       | 20    | Rook pseudo-attacks enemy queen, mg       |
| ROOK_XRAY_QUEEN_BONUS_EG       | 5     | Rook pseudo-attacks enemy queen, eg       |

### King Safety

| Constant                    | Value | Meaning                                     |
|-----------------------------|-------|---------------------------------------------|
| KS_ATTACK_KNIGHT            | 50    | Knight attack unit weight                   |
| KS_ATTACK_BISHOP            | 30    | Bishop attack unit weight                   |
| KS_ATTACK_ROOK              | 35    | Rook attack unit weight                     |
| KS_ATTACK_QUEEN             | 15    | Queen attack unit weight                    |
| KS_CHECK_KNIGHT             | 80    | Knight check weight                         |
| KS_CHECK_BISHOP             | 45    | Bishop check weight                         |
| KS_CHECK_ROOK               | 100   | Rook check weight                           |
| KS_CHECK_QUEEN              | 60    | Queen check weight                          |
| KS_DANGER_DIVISOR_MG        | 1024  | Quadratic divisor for mg penalty            |
| KS_DANGER_DIVISOR_EG        | 16    | Linear divisor for eg penalty               |
| KS_SHELTER_MG[*]            | table | Pawn shelter array (24 entries)             |
| KS_SHELTER_EG[*]            | 0     | No EG shelter bonus                         |
| KS_OPEN_FILE_MG             | -25   | Open file near king penalty (adds to danger)|
| KS_OPEN_FILE_EG             | -10   | Open file near king penalty EG              |
| KS_QUEENLESS_REDUCTION_MG   | 200   | Reduces danger when enemy has no queen      |
| KS_QUEENLESS_REDUCTION_EG   | 60    | Reduces danger EG                           |
| KS_CONSTANT_MG              | 0     | Constant added to danger                    |
| KS_CONSTANT_EG              | 37    | Constant added to eg penalty                |
| KING_CENTRALIZATION_EG      | 12    | Per-step toward center, endgame             |

### Threats

| Constant                       | Value | Meaning                                    |
|--------------------------------|-------|--------------------------------------------|
| THREAT_BY_PAWN_MG[*]           | table | Pawn-threatens bonuses (5 victims), mg     |
| THREAT_BY_PAWN_EG[*]           | table | Pawn-threatens bonuses (5 victims), eg     |
| THREAT_BY_MINOR_MG[*]          | table | Minor-threatens bonuses, mg                |
| THREAT_BY_MINOR_EG[*]          | table | Minor-threatens bonuses, eg                |
| THREAT_BY_ROOK_MG[*]           | table | Rook-threatens bonuses, mg                 |
| THREAT_BY_ROOK_EG[*]           | table | Rook-threatens bonuses, eg                 |
| THREAT_BY_QUEEN_MG[*]          | table | Queen-threatens bonuses, mg                |
| THREAT_BY_QUEEN_EG[*]          | table | Queen-threatens bonuses, eg                |
| HANGING_PAWN_MG                | 30    | Undefended pawn attacked, mg               |
| HANGING_PAWN_EG                | 50    | Undefended pawn attacked, eg               |
| HANGING_MINOR_MG               | 45    | Undefended minor piece attacked, mg        |
| HANGING_MINOR_EG               | 35    | Undefended minor piece attacked, eg        |
| HANGING_MAJOR_MG               | 60    | Undefended major piece attacked, mg        |
| HANGING_MAJOR_EG               | 20    | Undefended major piece attacked, eg        |
| THREAT_PAWN_PUSH_MG            | 30    | Per pawn push threat, mg                   |
| THREAT_PAWN_PUSH_EG            | 20    | Per pawn push threat, eg                   |

### Other

| Constant       | Value | Meaning                      |
|----------------|-------|------------------------------|
| TEMPO_BONUS    | 20    | Added to side-to-move score  |
| KING_CENTRALIZATION_EG | 12 | Per-step to center (endgame) |

---

## 9. The EvalStruct and Evaluation Pipeline

### EvalContext

```rust
pub struct EvalContext<'a> {
    pub atk: &'a AttackTables,       // Precomputed magic bitboard attacks
    pub options: &'a EngineOptions,  // Engine configuration (including EvalOptions scales)
    pub pawn_cache: &'a RefCell<PawnEvalCache>,  // Per-thread pawn eval cache
}
```

### EvalBreakdown

```rust
pub struct EvalBreakdown {
    pub phase: i32,                 // Game phase (0-256)
    pub material_mg: i32,          // Material component mg
    pub material_eg: i32,          // Material component eg
    pub material_cp: i32,          // Material blended centipawns
    pub pst_mg: i32,               // Piece-square mg
    pub pst_eg: i32,               // Piece-square eg
    pub pst_cp: i32,               // Piece-square blended
    pub mobility_mg: i32,          // Mobility mg
    pub mobility_eg: i32,          // Mobility eg
    pub mobility_cp: i32,          // Mobility blended
    pub mobility_white: u32,       // Raw mobility count (white)
    pub mobility_black: u32,       // Raw mobility count (black)
    pub pawn_structure_mg: i32,    // Pawn structure mg
    pub pawn_structure_eg: i32,    // Pawn structure eg
    pub pawn_structure_cp: i32,    // Pawn structure blended
    pub king_safety_mg: i32,       // King safety mg
    pub king_safety_eg: i32,       // King safety eg
    pub king_safety_cp: i32,       // King safety blended
    pub space_mg: i32,             // Space mg (currently always 0)
    pub space_eg: i32,             // Space eg (currently always 0)
    pub space_cp: i32,             // Space blended (0)
    pub threats_mg: i32,           // Threats mg
    pub threats_eg: i32,           // Threats eg
    pub threats_cp: i32,           // Threats blended
    pub white_score: i32,          // Score from White's perspective
    pub side_to_move_score: i32,   // Final score from STM's perspective (including tempo)
}
```

### Evaluation Pipeline (evaluate_breakdown)

```
1. phase = compute_phase(board)

2. For each component:
   a. Compute raw (mg, eg) via dedicated function
   b. scale = each component has its own EvalOptions scale (default 100)
   c. (mg, eg) = scale_score_pair((mg, eg), scale)
   d. Accumulate into total_mg, total_eg

3. Components (in order):
   - material_and_pst (material + piece-square tables)
   - mobility_and_activity (mobility + outposts + bishop pair + rook bonuses)
   - pawn_structure (via pawn_cache probe or compute)
   - king_safety
   - space (always returns 0)
   - threats

4. Blended score = blend_phase(total_mg, total_eg, phase)

5. Endgame scale: score = endgame_scale(board, score)

6. Global scale: score = score * global_scale / 100

7. Tempo bonus: result = score * side_sign + TEMPO_BONUS
   (side_sign = +1 for white, -1 for black)
```

### Space Evaluation

Space is always `(0, 0)`. Handled implicitly via mobility and outposts.

---

## 10. Correction History Integration

Correction History is a runtime learning system that adjusts the raw static evaluation
based on observed search result -- eval value differences. It lives in `src/search/correction.rs`.

### How it works

The raw evaluation (`static_eval`) is adjusted BEFORE any pruning decisions:

```rust
// In alpha_beta.rs:
let static_eval = evaluate(board, &ctx);  // raw eval
let corr_val = compute_correction(ctx, board, ply);
static_eval += corr_val / CORRHIST_DIVISOR;  // corrected
```

The corrected eval is used for:
- Razoring / Futility pruning decisions (via `static_eval` in pruning contexts)
- Null move pruning margins
- Improving detection
- RFP (Reverse Futility Pruning)

### Correction Tables

Four tables work together:

| Table | Size | Key | Description |
|-------|------|-----|-------------|
| Pawn corr | 2 x 16384 | `pawn_hash % 16384` | Per-side pawn structure buckets |
| NonPawn corr (white) | 2 x 16384 | `non_pawn_hash(white) % 16384` | Per-side non-pawn piece configuration |
| NonPawn corr (black) | 2 x 16384 | `non_pawn_hash(black) % 16384` | Same for opponent |

Plus a continuation correction table: `2 x 384 x 384` indexed by `(prev_move_piece*64 + prev_move_to)`.

### Correction Formula

```
correction = CORR_W1 * pawn_corr[stm][pawn_idx]
           + CORR_W2 * nonpawn_corr_w[stm][np_idx_w]
           + CORR_W2 * nonpawn_corr_b[stm][np_idx_b]
           + CORR_W3 * cont_corr[stm][prev1_idx][prev2_idx]   (if ply >= 2)
```

Where:
- `CORR_W1 = 3` (pawn weight)
- `CORR_W2 = 3` (non-pawn weight, applied to both colors independently)
- `CORR_W3 = 3` (continuation weight)
- `CORRHIST_DIVISOR = 128` (divides the sum to get centipawn adjustment)
- Maximum per-entry value: `CORRHIST_LIMIT = 1024`

### Update Formula

After search returns from a node, correction tables are updated:

```
diff = best_score - raw_eval
if bound == Lower: diff = max(diff, 0)
if bound == Upper: diff = min(diff, 0)
if |diff| < 5: skip  (negligible)
bonus = clamp(diff * depth / 4, -256, 256)

// For each table:
new_value = old + bonus - (old * |bonus|) / 1024  // gravity decay
new_value = clamp(new_value, -1024, 1024)
```

Depth cutoff: only updates at depth >= 4 (shallow searches are too tactical).
Mate scores are excluded to avoid injecting massive spikes.

### Integration Points

1. **Static eval computation**: `alpha_beta.rs` calls `compute_correction()` once per node
   and adds `corr_val / 128` to the static evaluation.

2. **Pruning margins**: RFP and null move use the corrected static eval in their
   margin calculations. When correction is large (eval suspected unreliable),
   margins widen to prune less aggressively.

3. **Correction update**: After search returns `best_score` for a node,
   `update_correction()` is called once with the raw (uncorrected) eval to
   learn the systematic bias.
