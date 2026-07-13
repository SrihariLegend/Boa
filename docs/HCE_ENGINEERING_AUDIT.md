# Boa — HCE Engineering Audit

What Boa's eval *is* vs. what the top 5 pure-HCE engines actually do.
Stash, Weiss, Clockwork, Drofa, Polaris — June 2026 source.

---

## Section A: What the Top 5 Actually Do

### Universal (5/5 engines have it)

| System | How it works |
|--------|-------------|
| **Non-linear mobility tables** | Lookup table indexed by mobility count. Negative at 0, steep slope at 2-5, diminishing returns at 10+. Knight mobility at 8 moves: 24 cp (Boa) vs 54-127 cp (top 5). |
| **Per-victim threat tables** | Not "count threats × constant." Separate bonus for each (attacker, victim) pair. Minor threatening rook = 93 cp (Stash), 202 cp (Clockwork). |
| **Non-linear king safety** | Attack score transformed before application: quadratic (Stash), sigmoid (Clockwork), count-modifier lookup (Weiss). Never linear. |
| **Phase-aware piece values** | Separate MG/EG values for every piece. Queen: 1485/1963 (Weiss), 2449/3879 (Clockwork). Values 2-5× Boa's. |
| **Texel-tuned PSQTs** | All 5 engines tune PSQTs via logistic regression on millions of labeled positions. 5/5 engines use 32-entry tables with file symmetry. |
| **Pawn eval cache** | 128K-256K entry hash table keyed by pawn Zobrist. 5/5 engines. |
| **Endgame scaling** | OCB detection, pawn-ramp scaling (quadratic or linear drop as pawn count decreases), pawnless draw detection. 5/5 engines. |

### Near-Universal (3-4/5 have it)

| System | Have it | Don't have it |
|--------|---------|---------------|
| **Safe/unsafe check distinction** | Stash, Drofa | Weiss, Clockwork, Polaris |
| **Specialized endgame functions** | Stash (13), Drofa (15) | Weiss (trivial draws only), Clockwork, Polaris |
| **KPK bitbase** | Stash, Drofa | Weiss, Clockwork, Polaris |
| **Pawn storm + shelter arrays** | Stash, Weiss, Clockwork, Drofa (via masks) | Polaris |
| **Candidate passer** | Drofa, Polaris | Stash, Weiss, Clockwork |
| **Outpost evaluation** | Stash, Drofa, Polaris | Weiss, Clockwork (implicit via mobility) |
| **King open file penalty** | Drofa, Polaris | Stash, Weiss, Clockwork |
| **Weak square detection** | Stash | All others |

### What Nobody Has (0/5)

| System | Note |
|--------|------|
| **Material imbalance table** | Stockfish 16 has the quadratic polynomial system. The 5 pure-HCE engines (Stash, Weiss, Clockwork, Drofa, Polaris) do not. Bishop pair is universally present as a single term. |

---

## Section B: Boa Eval System-by-System Audit

### 1. Piece Values and Material

**What Boa has:** P=100, N=320, B=330, R=500, Q=900 (flat, no MG/EG split).
Plus a material imbalance function (knight pair, rook pair, bishop-vs-knight,
exchange, Q-vs-minors, Q-vs-2R).

**What the top 5 do:** 2-5× larger values with MG/EG split. No imbalance tables
in Stash/Weiss/Clockwork/Drofa/Polaris.  Stockfish 16 has the quadratic
polynomial imbalance system.

**Verdict: STRUCTURAL.** The piece values are too small — need 2-5× scaling
with MG/EG split.  The material imbalance code is directionally correct
(Stockfish proves the concept) but should be simplified to match the scale
of Boa's other parameters.

### 2. Piece-Square Tables

**What Boa has:** Hand-crafted 6×64 tables. Max pawn PST = 45 MG. Tunable
via SPSA but tuned on 7 iterations of noisy data.

**What the top 5 do:** Texel-tuned 6×32 tables (file symmetry). Max pawn PST
= 100-200+ cp. Clockwork's pawn PSQT reaches 618/743 in phalanx bonus.

**Verdict: PARTIAL.** File symmetry would cut 768 params to 384. Values need
2-4× scaling. Tuning quality is the bottleneck.

### 3. Mobility

**What Boa has:** Linear tables: `mg += KNIGHT_MOBILITY[mob].0`. Knight at 8
moves = 24 cp.

**What the top 5 do:** Non-linear lookup tables. Knight at 8 moves = 54-127 cp.
All show the same shape: negative at 0, steep start, diminishing, peak then
slight decline at max.

**Verdict: BROKEN.** Linear mobility under-rewards active pieces and fails to
penalize trapped pieces. The shape of the curve is qualitatively wrong.

### 4. King Safety

**What Boa has:** Attack units from piece weights (2, 8, 2, 6). Linear 7-entry
lookup. Pawn shield (was -44 per pawn — SIGN ERROR). Pawn storm (was -4 MG —
SIGN ERROR). King centralization EG.

**What the top 5 do:** Quadratic or sigmoid nonlinear scaling. Per-piece attack
weights 2-5× larger. Safe/unsafe check distinction (2/5). Weak square detection
(1/5). King open file penalty (2/5). Properly-signed pawn shield bonus.

**Verdict: BROKEN.** Two sign errors were found (PAWN_SHIELD_PER_PAWN = -44,
PAWN_STORM_MG = -4). The linear attack penalty fails to distinguish mild
pressure from crushing attacks. The attack weights are too small.

### 5. Threats

**What Boa has:** Single multiplier per attacker type (THREAT_PAWN_MG = 6,
THREAT_MINOR_ATTACK_MAJOR_MG = 16). Plus hanging piece detection (hardcoded 10).
Plus pawn push threats.

**What the top 5 do:** Full 6×5 attacker-victim tables. Minor→rook = 93-202 cp.
Pawn→knight = 71-193 cp. Each (attacker, victim) pair has a separately tuned
value.

**Verdict: PARTIAL.** The structure is there but the granularity isn't. A
knight threatening a rook should be worth 5-10× more than a knight threatening
a pawn. Boa's single multiplier can't capture this.

### 6. Passed Pawns

**What Boa has:** 8 rank bonuses, path clear, king proximity (both), supported,
blocked penalty, connected passer, rook behind, candidate passer, unstoppable
passer.

**What the top 5 do:** Similar coverage. Most have 10-12 factors. The key
difference is magnitude: Stash's passer at rank 6 = 350 EG. Boa's = 79 EG.
4.4× difference.

**Verdict: PARTIAL.** Coverage is good (better than some top engines).
Magnitudes are wrong. Candidate/unstoppable detection logic may be buggy.

### 7. Endgame Knowledge

**What Boa has:** OCB scaling (with pawn count thresholds), pawnless draw
scaling (piece-count thresholds).

**What the top 5 do:** OCB scaling + pawn-ramp scaling (quadratic or linear)
+ specialized endgame functions (KPK, KBNK, KRKP, KRPKR) in the stronger
engines.

**Verdict: PARTIAL.** The scaling logic is directionally correct but the
thresholds and formulas are coarse. No specialized endgame functions.

### 8. Parameters and Tuning

**What Boa has:** 1,036 SPSA-tunable parameters. Tuned on 725K Zurichess
quiet-labeled positions (Stockfish self-play). 7/200 improving iterations
before early stopping.

**What the top 5 do:** 400-650 Texel-tuned parameters (Adam optimizer, 2-7M
positions). Drofa: 7.1M Lichess positions, Adam, learning rate 10.0, 2500
iterations. Weiss: 7.1M positions, Adam, learning rate 0.1, 10K epochs.

**Verdict: BROKEN.** 1,036 params is too many for SPSA (gradient noise scales
with param count). The quiet-filtered dataset excludes the exact tactical
positions where Boa's eval is weakest. The Adam optimizer with mini-batches
is standard — SPSA is not.

### 9. Sign Errors (Correctness)

Three sign errors were found in Boa's eval params from SPSA tuning on weak data:

| Parameter | Bad Value | Correct Sign | Effect |
|-----------|-----------|-------------|--------|
| PAWN_SHIELD_PER_PAWN | -44 | Should be positive | More shield pawns = PENALTY |
| PAWN_STORM_MG | -4 | Should be positive | Enemy pawns near king = BONUS |
| KING_SAFETY_TABLE[0] | (3, -3) | Should be (0, 0) or small penalty | Light attacks = BONUS |

These were all caused by the SPSA tuner learning spurious correlations from
depth-5 self-play data.  The fix in the current code (setting defaults to
positive values) is correct, but the SPSA tuning was too noisy to converge
to correct values.

---

## Section C: Gap Summary

| # | System | Boa | Top 5 Standard | Severity |
|---|--------|-----|----------------|----------|
| 1 | Piece value magnitude | 100-900 | 103-2449 (2-5× larger) | **Critical** |
| 2 | Mobility table shape | Linear | Non-linear, steep start | **Critical** |
| 3 | King safety scaling | Linear 7-entry | Quadratic/sigmoid, 12+ entries | **Critical** |
| 4 | Material imbalance table | Present (simple version) | SF16 has it (quadratic), 5 others don't | **Keep, rescale** |
| 5 | Threat granularity | 1 multiplier/attacker | 6×5 attacker×victim tables | High |
| 6 | Tuning optimizer | SPSA (noisy) | Adam (mini-batch) | High |
| 7 | Training data | Quiet-only Zurichess | Dynamic CCRL/TCEC data | High |
| 8 | Passed pawn magnitude | 79 EG at rank 6 | 189-350 EG | High |
| 9 | King safety weights | 2, 8, 2, 6 | 10-78 per piece | Medium |
| 10 | Safe check detection | None | 2/5 engines | Medium |
| 11 | Endgame KPK | None | 2/5 engines | Medium |
| 12 | PSQT magnitude | 45 cp max | 100-200 cp max | Medium |
| 13 | Endgame scaling formula | Coarse thresholds | Quadratic pawn ramp | Low |
| 14 | King open file | None | 2/5 engines | Low |
