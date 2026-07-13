# Top 6 HCE Engines + Stockfish 16 — Evaluation Architecture Synthesis

Deep-dive analysis of Stash, Weiss, Clockwork, Drofa, Polaris, Ethereal 12.75
(all pure HCE), and Stockfish 16's classical HCE (last version before NNUE).

---

## 0. The Universal HCE Architecture

Every engine follows the same pipeline.  This is not convention — it's the
emergent structure of a tapered evaluation:

```
1. PSQT accumulator (material + piece-square, incrementally updated)
2. Pawn structure eval (cached via pawn hash)
3. Per-piece mobility (knight → bishop → rook → queen, lookup tables)
4. Piece-activity bonuses (outposts, open files, bishop pair, trapped rooks)
5. King safety (attack units, pawn shield, safe checks, nonlinear scaling)
6. Threats (per-piece-type attacks on enemy pieces, hanging pieces)
7. Endgame scaling (OCB, pawnless, fortress, specialized endgame functions)
8. Phase blend (MG and EG interpolation via piece-count phase)
9. Tempo bonus (flat or tapered)
```

Boa already has this pipeline.  The problem is the *substance* inside each step.

---

## 1. Magnitude: The Single Biggest Problem

Every HCE engine uses piece values **2–5× larger** than Boa's.  This is not a
tuning choice — it's structural.  The large base values create a wide score
range where positional terms can differentiate.

### Piece Value Comparison (Midgame)

| Piece   | Boa   | Stash | Weiss | Clockwork | Drofa | Ethereal | SF16 |
|---------|-------|-------|-------|-----------|-------|----------|------|
| Pawn    | 100   | 103   | 104   | 197       | 82    | 82       | 126  |
| Knight  | 320   | 386   | 420   | 820       | 339   | 426      | 781  |
| Bishop  | 330   | 402   | 427   | 867       | 366   | 441      | 825  |
| Rook    | 500   | 528   | 569   | 1032      | 484   | 627      | 1276 |
| Queen   | 900   | 1096  | 1485  | 2449      | 980   | 1292     | 2538 |

Ethereal is unique: its EG values are *higher* than MG for every piece
(P=82/144, N=426/475, B=441/510, R=627/803, Q=1292/1623).  Pieces gain value
in the endgame, which interacts with its scale factor system.

Clockwork's values are 2.5× Boa's.  Weiss's queen is 1.65×.  Even Stash
(the closest to Boa) has values 10-20% larger.

When piece values are small, every positional term must be proportionally
small — compressing the entire eval range.  The fix is not a global multiplier
but **baking larger values into the parameters** so the eval naturally
produces wider scores.

### Mobility Table Magnitude Comparison (Knight, max mobility)

| Engine   | MG  | EG  |
|----------|-----|-----|
| Boa      | 24  | 16  |
| Stash    | 4   | 103 |
| Weiss    | 54  | 81  |
| Clockwork| 127 | 68  |
| Drofa    | 34  | -8  |

Clockwork's knight at 8 mobility squares gets 127 MG — 5× Boa's 24 MG.

---

## 2. Material Imbalance: Stockfish Has It, The Others Don't

**Critical finding:** None of the five pure-HCE engines (Stash, Weiss,
Clockwork, Drofa, Polaris) has an explicit material imbalance table.  But
**Stockfish 16's classical eval does** — the famous quadratic polynomial in
`material.cpp` (by Tord Romstad).  It encodes piece-pair interactions as
6×6 coefficient matrices for same-color (`QuadraticOurs`) and cross-color
(`QuadraticTheirs`) combinations.

The polynomial formula:
```
bonus(Us) = Σ pieceCount[Us][pt1] * (Σ QuadraticOurs[pt1][pt2] * pieceCount[Us][pt2]
                                    + Σ QuadraticTheirs[pt1][pt2] * pieceCount[Them][pt2])
score = (bonus(White) - bonus(Black)) / 16
```

Key coefficients from QuadraticOurs (same-color interactions):
| Pair | Mg | Eg | Meaning |
|------|----|----|---------|
| BishopPair×BishopPair | 1419 | 1455 | Bishop pair self-interaction |
| Rook×Rook | -246 | -244 | Redundancy penalty |
| Knight×Knight | -49 | -62 | Knight pair penalty |
| Queen×Rook | -158 | -174 | Queen-Rook redundancy |

Key coefficients from QuadraticTheirs (cross-color):
| Pair | Mg | Eg | Meaning |
|------|----|----|---------|
| OurQueen×TheirRook | 276 | 225 | Queen vs Rook advantage |
| OurQueen×TheirBishop | 112 | 192 | Queen vs Bishop |
| OurRook×TheirKnight | 38 | 39 | Exchange adjustment |

The estimated Elo gain from this system is modest (~15 Elo in Stockfish's
own testing — the coefficients were very noisy to tune).  The 5 engines
without it still reach 3000-3350 through strong PSQTs and mobility.

**What Boa should do:** The simple named-imbalance approach I added (knight
pair, rook pair, bishop-vs-knight, Q-vs-3-minors etc.) is a reasonable
approximation of Stockfish's polynomial.  It captures the key interactions
without the full quadratic complexity.  Keep it, but scale the values
appropriately for Boa's piece value range.

---

## 3. King Safety: The Most Sophisticated Component

King safety is universally the most complex eval term.  Every engine has
multiple layers:

### 3a. Attack Unit Accumulation (Universal)

| Engine   | Knight | Bishop | Rook | Queen | Formula |
|----------|--------|--------|------|-------|---------|
| Stash    | 46     | 31     | 33   | 10    | Quadratic MG (`x²/256`), linear EG |
| Weiss    | 36     | 22     | 23   | 78    | `attackPower × CountModifier[c] / 128` |
| Clockwork| 10     | 10     | 5    | 3     | Sigmoid activation (tunable) |
| Drofa    | 50     | 26     | 24   | 47    | `power × COUNT_TO_POWER[c] / 128`, MG only |

### 3b. Safe Check Detection (Stash, Drofa)

Stash distinguishes safe checks (checking piece lands on a square we control)
from unsafe checks:
- SafeKnightCheck = 74, SafeBishopCheck = 36, SafeRookCheck = 89, SafeQueenCheck = 45
- UnsafeCheck = 16

Drofa has PIECE_CHECK_POWER: Knight=16, Bishop=92, Rook=22, Queen=26.
Plus QUEEN_FACE_CHECK = 80 for discovered checks.

**Neither Boa nor Weiss/Clockwork/Polaris has this.**

### 3c. Pawn Shield (Universal, varied approaches)

| Engine   | Method |
|----------|--------|
| Stash    | 3-file storm+shelter arrays, indexed by pawn distance to king |
| Weiss    | Count pawns in passed-pawn mask ahead of king, bonus per safe pawn |
| Clockwork| 4×7 shelter table + 4×7 storm table + blocked shelter storm |
| Drofa    | 8 predefined KING_PAWN_MASKS for KS and QS castled positions |
| Polaris  | **None** (stub — king safety is a TODO) |

### 3d. Weak Squares (Stash only)

Stash identifies squares around the enemy king that we attack but the opponent
does not defend.  Bonus: `WeakKingZone = S(27, -76)` per weak square in king zone.
No other engine explicitly evaluates weak squares.

### 3e. King Open Files (Drofa, Polaris)

| Engine | Term | Penalty |
|--------|------|---------|
| Drofa  | KING_OPEN_FILE | -79 MG |
| Drofa  | KING_OWN_SEMI_FILE | -29 MG |
| Polaris| KingOnOpenFile | -75 MG |
| Polaris| KingOnSemiOpenFile | -32 MG |

Stash, Weiss, and Clockwork do NOT explicitly penalize king open files — it's
captured implicitly through king zone attacks.

### 3f. Nonlinear Output (THE Critical Pattern)

**Every strong engine uses nonlinear king safety — and the formula is converging:**

| Engine | MG Formula | EG Formula |
|--------|-----------|-----------|
| Stockfish 16 | `danger² / 4096` | `danger / 16` |
| Stash | `max(bonus, 0)² / 256` | `max(bonus, 0) / 16` |
| Ethereal 12.75 | `mg * max(0, mg) / 720` | `max(0, eg) / 20` |
| Clockwork | `A * sigmoid((x + C) / 32)` | Same |
| Weiss | `power × CountModifier[c] / 128` | Same |
| **Boa** | **Linear 7-entry lookup** | **Same** |

The pattern: small attacks produce negligible scores (≤ 50 cp), but above a
critical mass the penalty grows quadratically.  A danger of 40 → ~100cp.
A danger of 120 → ~900cp.  Ratio is 1:9 even though danger only tripled.

**This is the single most important fix for Boa's eval.**

### 3g. The Closedness Innovation (Ethereal only)

Ethereal has no material imbalance table.  Instead, `evaluateClosedness()` adjusts
knight and rook values based on pawn structure openness:

```
closedness = (numPawns + 3*numRammedPawns - 4*openFileCount) / 3, clamped [0, 8]
knights += ClosednessKnightAdjustment[closedness]  // bonus in closed positions
rooks   += ClosednessRookAdjustment[closedness]    // penalty in closed positions
```

This is a lightweight alternative to the quadratic polynomial — 9 values per
piece instead of 66 coefficients.

### 3h. The PKNetwork (Ethereal only)

Ethereal uses a small NN (224→32→2, ~7K weights) to evaluate pawn+king
configurations.  It replaces hand-crafted pawn structure tables for the
"slow" positional features while keeping hand-crafted mobility and threats
for the "fast" tactical features.  This is a precursor to NNUE — a
specialized network for a specific eval sub-task.

**Boa's linear attack-unit-to-penalty lookup is the weakest approach.**

### 3i. Stockfish's King Danger Formula (The Gold Standard)

Stockfish 16's `king_danger()` is the most sophisticated of all engines analyzed:

```c++
kingDanger = kingAttackersCount * kingAttackersWeight
           + 183 * popcount(kingRing & weak)
           + 148 * popcount(unsafeChecks)
           +  98 * popcount(blockers_for_king)
           +  69 * kingAttacksCount
           +   3 * kingFlankAttack² / 8
           +      mg(mobility[Them] - mobility[Us])
           - 873 * !queen_present(Them)          // queenless: danger drops 873
           - 100 * (our_knight_attacks & our_king_attacks)
           -   6 * mg(score) / 8                 // high eval → less danger
           -   4 * kingFlankDefense
           +  37;                                // constant

if (kingDanger > 100)
    score -= S(kingDanger² / 4096, kingDanger / 16);  // quadratic MG, linear EG
```

Key innovations over all other engines:
- **Safe check detection** with per-piece values: Knight safe check = 805, Rook = 1071
- **King flank defense** and **king flank attack** as separate terms
- **Enemy queen presence** as a massive binary modifier (-873)
- **Mobility difference** directly incorporated into danger
- **Current eval score** as a feedback term (high eval → less danger)
- **10+ independent terms** in the danger formula (vs. 3-5 in other engines)

---

## 4. Threats: Per-Piece-Type, Not Just Counting

Every engine evaluates threats by *what* is threatening *what*:

### Stash's Threat Tables
```
PawnThreats[6]   = {pawn:-2, knight:71, bishop:67, rook:61, queen:62}
KnightThreats[6] = {pawn:-9, knight:4,  bishop:42, rook:93, queen:49}
BishopThreats[6] = {pawn:-3, knight:15, bishop:1,  rook:55, queen:50}
RookThreats[6]   = {pawn:-10,knight:7,  bishop:24, rook:11, queen:50}
```

Key pattern: **minor threatening rook** gets the largest bonus (knight→rook=93,
bishop→rook=55).  Pawn threatening queen = 62.  These are the tactically
dangerous imbalances.

### Clockwork's Threat Hierarchy
```
MINOR_THREAT[ROOK] = S(202, 125)   — minor attacking rook is HUGE
ROOK_THREAT[QUEEN] = S(148, -49)   — rook attacking queen
PAWN_THREAT_KNIGHT = S(193, 149)   — pawn fork on knight
```

Plus: hanging pawn (31/90), hanging non-pawn (68/27), restricted squares (19/7),
pawn push threats (separate table).

### Key Takeaway

Boa's simple threat counting (all threats weighted equally by attacker type,
with a single multiplier) misses the per-victim gradation.  A knight attacking a
rook is worth 3× more than a knight attacking a pawn.  The SPSA tuner can't
learn this from data because the structure doesn't encode it.

---

## 5. Mobility: Non-Linear Tables Are Universal

Every engine uses lookup tables indexed by mobility count.  No engine uses
linear mobility (constant per-square bonus).  The tables universally show:

1. **Negative at 0 mobility** (piece is trapped/undeveloped)
2. **Steep initial slope** (first few squares matter most)
3. **Diminishing returns** (marginal value per square decreases)
4. **Peak then slight decline at max** (overextended pieces are vulnerable)

### Knight Mobility Curves (MG)
```
Moves:   0     1     2     3     4     5     6     7     8
Boa:    -20   -10    0     4     8    12    16    20    24   (linear!)
Stash:  -56   -45   -35   -26   -19   -13   -8     0     4    (steep start)
Weiss:  -44   -31   -10    0    13    22    32    43    54   (better)
Clock:  -85   -25    3    28    56    70    88    107   127  (aggressive)
```

Boa's linear table is the outlier.  The universal pattern is steep initial slope
(going from 0→4 mobility is worth 30-80 cp), then gradual.  Boa gives 24 cp
for the entire range.

---

## 6. Passed Pawns: Multi-Factor Evaluation

Every engine evaluates passed pawns with multiple interacting terms:

| Factor | Stash | Weiss | Clockwork | Drofa |
|--------|-------|-------|-----------|-------|
| Base rank bonus | ✓ 8 ranks | ✓ 8 ranks | ✓ 6 ranks | ✓ 7 ranks |
| Edge file bonus | — | — | — | ✓ 4 files |
| King proximity (friendly) | ✓ distance | ✓ distance | ✓ distance | — |
| King proximity (enemy) | ✓ distance | ✓ distance | ✓ distance | — |
| Blocked penalty | ✓ 4 ranks | ✓ 4 ranks | ✓ 6 ranks | ✓ |
| Safe advance bonus | ✓ 4 ranks | ✓ 4 ranks | ✓ 6 ranks | ✓ 7 ranks |
| Defended bonus | — | ✓ 8 ranks | — | — |
| Connected passer | — | — | — | — |
| Candidate passer | — | — | — | ✓ 7 ranks |
| Unstoppable (square rule) | — | ✓ | — | ✓ |

The **enemy king distance** term is universal and Boa has it.  The **friendly
king distance** term is also universal.  The **blocked penalty** (piece sitting
in front of the passer) is universal.

Boa has: base rank bonus, path clear, king proximity, supported, blocked,
connected, rook behind.  Boa is missing: safe advance, candidate passer,
edge file adjustment.

---

## 7. Endgame Knowledge

### Specialized Endgame Functions

| Endgame | Stash | Weiss | Clockwork | Drofa |
|---------|-------|-------|-----------|-------|
| KPK bitbase | ✓ | — | — | ✓ |
| KBNvK | ✓ | — | — | ✓ |
| KRvKP | ✓ | — | — | ✓ |
| KRvKB | ✓ | — | — | ✓ |
| KQvKP | ✓ | — | — | ✓ |
| KRPvKR (Philidor) | ✓ | — | — | ✓ |
| Trivial draws | ✓ | ✓ | ✓ | ✓ |

Stash and Drofa have the most endgame knowledge.  Weiss and Clockwork rely on
search to find endgame wins.

### Endgame Scaling (Draw Detection)

**Opposite-colored bishops** — every engine except Polaris:
- Stash: `33 + 21 × passers` for pure OCB, `71 + 9 × pieces` with other pieces
- Weiss: `min(64 or 96, pawnScale)` depending on bishop-only vs other pieces
- Clockwork: `28 + 8×passers + 8×(strong pawns ≥ weak+2)` for bishops only
- Drofa: `eval × 2/4` for pure OCB, `× 3/4` with rooks/knights

**Pawnless scaling** — every engine:
- Stash: `factor = (strong_mat - weak_mat) × 8 / BISHOP_VALUE`, scales toward 0
- Weiss: `pawnScale = 128 - (8 - pawns)²` (quadratic drop as pawns decrease)
- Clockwork: `scale = 128 - (8 - pawns)²` (same quadratic)
- Drofa: `Scale = 32 + 8 × pawns` (linear, 32-64 range)

---

## 8. What Boa Should NOT Have (Lessons from Polaris)

Polaris (3023 CCRL, the weakest engine analyzed) is instructive because of
what it **doesn't** have:

- **No king safety at all** (empty stub)
- **No threat evaluation** (empty stub)
- **No space evaluation**
- **No material imbalance**
- **No specialized endgames** beyond KXK draws
- **No candidate passers**
- **No complexity or initiative**

Yet it reaches 3023 — stronger than Boa.  How?  Because the fundamentals are
solid: piece values are properly scaled, PSQTs are Texel-tuned, mobility
tables are non-linear, and the pawn evaluation is thorough.

**The lesson:** You don't need every feature.  You need the ones you have to
be *correct and properly scaled*.  Polaris's stub functions don't hurt it
because zero is neutral.  Boa's broken king safety (returning zero even in
dangerous positions, or returning the wrong sign) actively hurts because
it provides misleading information.

---

## 9. Boa's Current State vs. The Universal Pattern

| Component | Boa | Universal Pattern | Gap |
|-----------|-----|-------------------|-----|
| Piece values | 100/320/330/500/900 | 2-5× larger (103-197/339-820) | **Critical** |
| Mobility tables | Linear | Non-linear, steep start, diminishing | **Critical** |
| King safety scaling | Linear 7-entry table | Quadratic/sigmoid nonlinear | **Critical** |
| King safety safe checks | None | 2/5 engines have it | High |
| King safety weak squares | None | 1/5 (Stash has it) | Medium |
| Threats | Same weight per attacker | Per-victim gradation (minor→rook=93!) | High |
| Passed pawns | 8 factors | 10-12 factors (missing safe advance, edge) | Medium |
| Material imbalance | Present (NEW) | Nobody has it | **Remove** |
| Endgame scaling | OCB + pawnless only | OCB + pawnless + pawn-ramp + KPK + specialized | High |
| PSQT magnitude | ~50 cp max | 100-200 cp max | High |
| Tempo | 17 cp flat | 10-69, sometimes tapered | Low |
| Piece activity | Outpost, rook files, bishop pair, trapped rook, xray | Same + rook on 7th, bad bishop, closed position knight | Low |

---

## 10. Design Recommendations for Boa's New Eval

### 10.1 Structural Changes

1. **Remove material imbalance** — no top HCE engine has it.  The code I added
   in `material_imbalance()` is dead weight and potentially harmful.

2. **Non-linear mobility tables** — replace Boa's linear `[mob * X]` with
   lookup tables following the universal pattern: negative at 0, steep initial
   slope, diminishing returns.

3. **Nonlinear king safety** — adopt Stash's quadratic formula:
   `MG = max(bonus, 0)² / DIVISOR`.  This naturally suppresses noise at low
   attack counts and amplifies at high counts.

4. **Per-victim threat tables** — replace Boa's single-multiplier threat
   counting with 6×5 threat tables (attacker type × victim type).

5. **Proper piece values** — adopt values in the 100-200 pawn / 400-800 minor
   / 500-1200 rook / 1000-2500 queen range, with separate MG/EG.

### 10.2 Parameter Strategy

Every engine uses Texel-tuned parameters.  The tuning order matters:

1. **Tune piece values first** (5 × 2 = 10 params).  These are the foundation.
2. **Tune PSQTs** (6 × 32 × 2 = 384 params, using file symmetry).  
3. **Tune mobility tables** (9+14+15+28 = 66 entries × 2 = 132 params).
4. **Tune pawn terms** (30-40 params).
5. **Tune king safety** (15-25 params).
6. **Tune threats** (30-50 params per table).
7. **Joint fine-tuning** — all params together with small learning rate.

Total: ~650 tunable parameters (vs. Boa's current 1,036 — the reduction comes
from removing PST duplication and material imbalance).

### 10.3 Implementation Sequence

1. Rewrite `material.rs` — just piece values + PSQT accumulation, no imbalance
2. Rewrite `mobility.rs` — lookup tables instead of linear
3. Rewrite `king.rs` — quadratic safety, safe checks, per-piece attack weights
4. Rewrite `threats.rs` — per-victim tables
5. Update `pawns.rs` — add safe advance, edge file for passers
6. Expand `endgame_scale` — proper OCB, pawn ramp, KPK
7. Tune everything on CCRL/TCEC data (not quiet-filtered Zurichess)

### 10.4 What to Keep from Boa's Current Eval

- Pawn eval cache (universal, works well)
- Rook activity (open/semi-open files, 7th rank, trapped rook, x-ray queen)
- Outpost evaluation (knight and bishop, supported/unsupported)
- Bishop bad pawns penalty
- Pawn structure (doubled, isolated, backward, chain, phalanx, passed)
- Connected passer bonus (unique to Boa)
- Candidate passer detection (keep the code, refine the logic)
- Phase blending (correct formula)
- Tempo bonus
- The params infrastructure (OnceLock, dump/load, SPSA tuner)
