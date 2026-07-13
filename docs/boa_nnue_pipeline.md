# Boa Engine — Dual-Teacher NNUE Training Pipeline
## Complete Reference: Reckless Tactical + Leela Strategic Distillation
### v2 — World-Class Architecture: HalfKAv2 + 512 L1 + Output Buckets

---

## A Critical Clarification: Where Play Style Lives

Before touching any code, understand this — it directly affects every decision below.

Play style is NOT primarily from NNUE. It comes from the interaction between search pattern and eval:

```
Reckless "brutal tactical":    70% search depth/breadth,   30% eval
Leela "artistic positional":    70% MCTS exploration bias,  30% eval
Reckless "volatile sharp":      50% training data choice,   50% search aggression
Dragon "harmonious flexible":   40% eval, 40% search, 20% MCTS mode
```

Leela looks strategic because MCTS explores slow maneuvers and long plans that
alpha-beta never visits — not just because its eval knows those plans are good.
Extracting Leela's value head into an AB engine loses most of that "artistic" character
because the search never explores the paths the network is pointing toward.

What you CAN control through NNUE training data: ~30–40% of final style.
The rest comes from search heuristics, time management, and LMR aggressiveness.

---

## Architecture Overview

```
┌──────────────────────────────────────────────────────────────────┐
│                       TWO DATA STREAMS                           │
│                                                                  │
│  Stream A: Lichess Games                  Stream B: Leela        │
│  → Filter quiet positions                 Self-Play Data (T82)   │
│  → Annotate with Reckless depth 8        → Already has rootQ    │
│  → cp score + game result                 → WDL + game result    │
│              │                                     │             │
│              └──────────────┬──────────────────────┘             │
│                             ▼                                    │
│               Mixed Training Batch (16384 positions)             │
│                   60% Stream A / 40% Stream B                    │
│                             │                                    │
│               Dual-Teacher Loss Function                         │
│           α·Rk_tactical + β·Leela_strategic + γ·result           │
│                             │                                    │
│                             ▼                                    │
│         HalfKAv2 NNUE — World-Class Architecture                 │
│   512 L1 neurons │ 8 Output Buckets │ Score + WDL heads          │
└──────────────────────────────────────────────────────────────────┘
```

---

## Phase 0: Tools and Prerequisites

### Required Tools

```bash
# 1. bullet — NNUE trainer (GPU-accelerated, current community standard)
git clone https://github.com/jnlt3/bullet
cd bullet && cargo build --release

# 2. fastchess — for SPRT validation testing
git clone https://github.com/Disservin/fastchess
cd fastchess && make

# 3. Reckless — for Stream A position annotation
# Download latest binary from github

# 4. Boa datagen binary — you will add a --datagen flag to Boa (Phase 2)
```

### bullet Compatibility — Critical Spike Before Anything Else

bullet natively supports HalfKAv2, 512 L1, output buckets, WDL blend loss, and
multiple dataset paths with sampling weights. The dual-teacher setup maps cleanly
to bullet's existing data format **without modifying bullet's training loop:**

```
For Leela-stream positions in the binpack:
  → Store rootQ-derived WDL as the "result" field
  → Set sf_score field to null/0 → score head loss contribution = 0
  → The WDL head trains on rootQ via the result field

For Lichess-stream positions in the binpack:
  → Store Reckless cp score normally in sf_score
  → Store actual game result as the result field
  → WDL head trains on game outcome, score head trains on cp
```

The ratio between streams (60/40) controls how much Leela WDL signal vs
game-result signal the WDL head sees. The dual-teacher idea is preserved
without modifying bullet's training loop.

**Spike task (one afternoon, before downloading any data):**
1. Clone bullet, build it
2. Configure HalfKAv2 + 512 L1 + 8 buckets + WDL head in its config
3. Create a tiny synthetic binpack (1000 positions) with the dual-source format
4. Verify training starts and both loss components appear in logs
5. Identify any bullet patches needed before full-scale training

### Directory Structure

```
boa-nnue/
├── data/
│   ├── raw/
│   │   ├── lichess/              # Downloaded Lichess PGNs
│   │   └── leela/                # Downloaded Leela T82 training chunks
│   ├── processed/
│   │   ├── lichess_Rk.binpack    # Lichess positions + Rk cp scores
│   │   └── leela_wdl.binpack     # Leela positions + MCTS WDL labels
│   └── mixed/
│       └── gen0_train.binpack    # Final mixed training set
├── nets/
│   ├── gen0/                     # Checkpoints at 100M, 200M, 400M, 600M, 800M
│   ├── gen1/
│   ├── gen2/
│   ├── gen3/
│   └── gen4/                     # Minimum target — this is where quality peaks
└── training/
    └── config.toml
```

---

## Phase 1: Data Acquisition

### Stream A — Lichess Database

Download from https://database.lichess.org/ — monthly PGN dumps.

Selection criteria:
- Games rated 2200+ on both sides (quality over quantity for position diversity)
- All time controls (you want positional variety, not just bullet patterns)
- Avoid puzzle games and computer games

Target volume: **50–100 million games** to extract ~200M filtered quiet positions.

```bash
# Download a month (example: January 2024)
wget https://database.lichess.org/standard/lichess_db_standard_rated_2024-01.pgn.zst
zstd -d lichess_db_standard_rated_2024-01.pgn.zst
```

### Stream B — Leela Self-Play Data

Leela publishes all training data at: `https://storage.lczero.org/files/training_data/`

Download from recent T80/T82 runs — these are the strongest networks.

```bash
# Download chunks from T82 run
wget https://storage.lczero.org/files/training_data/run3/training.XXX.tar

# Each .tar contains .gz files (one game per file)
# Each position record (V6 format) contains:
#   - Board planes (104 planes × 8×8)
#   - Policy vector (1858 possible moves)
#   - rootQ: Leela's MCTS Q-value = win probability ∈ [-1, 1]
#   - rootD: draw probability ∈ [0, 1]
#   - game result (1 / 0 / -1 from current side's perspective)
```

Target volume: **200–500M Leela positions**. Each .tar chunk is ~1GB compressed.

The rootQ value IS Leela's genuine strategic assessment after thousands of MCTS
simulations. This is the strategic signal — not the network in isolation.

---

## Phase 2: Position Processing

### 2A — Processing Lichess Games (Stream A)

Filter and extract quiet positions. Add a `--datagen` mode to Boa:

```rust
// src/datagen.rs
pub fn run_datagen(options: DatagenOptions) {
    let mut rng = SmallRng::from_entropy();
    loop {
        let game = play_datagen_game(&options, &mut rng);
        for (position, score, result) in &game.records {
            // Filter 1: skip opening and extreme endgame
            if position.fullmove < 8 || position.fullmove > 60 { continue; }
            // Filter 2: must be quiet (QS returned same score as static eval)
            if !is_quiet_position(position) { continue; }
            // Filter 3: skip clearly decided positions
            if score.abs() > 900 { continue; }
            // Filter 4: random sampling to avoid opening repetition
            if rng.gen::<f32>() > 0.85 { continue; }
            output_binpack_record(position, *score, *result);
        }
    }
}
```

The binpack record structure (one per position):

```
┌──────────────────┬──────────────┬────────────┬────────────┐
│  Position        │  Rk score    │  Leela WDL │  Result    │
│  (packed bits)   │  (i16 cp)    │  (f32×3)   │  (u8)      │
│  variable bytes  │  2 bytes     │  12 bytes  │  1 byte    │
└──────────────────┴──────────────┴────────────┴────────────┘
Use 0/null for fields not available from this source.
```

### 2B — Processing Leela Data (Stream B)

Extract board state, rootQ WDL, and game result from the V6 binary format:

```python
# leela_extract.py
import struct, numpy as np

V6_RECORD_SIZE = 8356  # bytes per position in V6 format

def parse_v6_record(data: bytes) -> dict:
    planes = data[:8192]          # board representation
    offset = 8192
    root_q = struct.unpack_from('<f', data, offset)[0]   # win - loss ∈ [-1,1]
    offset += 4
    root_d = struct.unpack_from('<f', data, offset)[0]   # draw prob ∈ [0,1]
    offset += 4
    result = struct.unpack_from('<f', data, offset)[0]   # game outcome

    # Convert rootQ from [-1,1] to WDL [W, D, L]
    win_prob  = (root_q + 1.0 - root_d) / 2.0
    draw_prob = root_d
    loss_prob = 1.0 - win_prob - draw_prob
    leela_wdl = np.array([win_prob, draw_prob, loss_prob], dtype=np.float32)

    return {'planes': planes, 'leela_wdl': leela_wdl, 'result': result}
```

Apply same filters as Stream A: skip opening, skip decisive (rootQ > 0.95), skip very short games.

### 2C — Data Augmentation: Board Mirroring

Board mirroring is correct for chess (color flip + horizontal mirror = valid
symmetric position) and effectively doubles your dataset for free:

```rust
fn augment_record(pos: &Position, score: i32, result: f32) -> (Position, i32, f32) {
    // Flip colors, mirror board horizontally, negate score from side-to-move perspective
    let mirrored = pos.mirror_horizontal_flip_colors();
    let neg_score = -score;
    let flipped_result = 1.0 - result;  // win ↔ loss
    (mirrored, neg_score, flipped_result)
}
```

Apply augmentation at binpack write time: write both the original and the
mirrored record for each position. This doubles binpack size but costs nothing
in training throughput (positions are randomly sampled from the binpack anyway).

### 2D — Validation Set

Reserve a fixed held-out set **before** any training starts. Do not sample it
from the training months/runs:

```bash
# Hold out 2M positions (~1% of Gen 0 dataset):
# - 1.2M from a DIFFERENT Lichess month than training data
# - 0.8M from a DIFFERENT Leela run than training data (e.g., T80 if training on T82)
```

Monitor validation loss every 50M training positions alongside training loss:
- **Training loss decreases, validation loss decreases:** healthy learning
- **Training loss decreases, validation loss plateaus:** approaching capacity
- **Training loss decreases, validation loss rises:** overfitting — stop, reduce
  model capacity or increase dataset diversity

For NNUE at this scale, overfitting is unlikely before Gen 2–3, but the
validation set costs nothing to set up and catches problems early.

---

## Phase 3: Reckless Annotation

Annotate Stream A positions only. Leela's rootQ is already the correct label for Stream B.

```python
# annotate_with_Reckless.py
import chess, chess.engine

def annotate_positions(fens: list[str], depth: int = 8) -> list[int]:
    scores = []
    with chess.engine.SimpleEngine.popen_uci("Reckless") as engine:
        for fen in fens:
            board = chess.Board(fen)
            info = engine.analyse(board, chess.engine.Limit(depth=depth))
            score = info["score"].white().score(mate_score=10000)
            scores.append(score if score is not None else 0)
    return scores
```

Depth selection on a laptop:
- Depth 8: ~50–200 pos/sec → 100M positions in ~14–56 hours. **Use this for Gen 0.**
- Depth 10: ~20–100 pos/sec → too slow at scale
- Depth 12: impractical for 100M+ positions

Parallelize across all 4 cores:

```bash
split -n 4 positions.fen chunk_
for i in {0..3}; do
    python annotate_with_Reckless.py chunk_$i > scores_$i.txt &
done
wait
cat scores_*.txt > all_scores.txt
```

---

## Phase 4: Data Curation for Phase Balance

This is where you directly control training quality AND nudge play style.

The natural distribution of game positions is heavily skewed toward open middlegames.
Training naively on this produces a network that is mediocre in closed positions and
endgames because it barely sees them. World-class NNUEs deliberately oversample
underrepresented position types.

### Target Distribution (per 1M training positions)

```python
DISTRIBUTION = {
    # Middlegame (naturally overrepresented — sample at natural frequency)
    'open_middlegame':           300_000,

    # Closed/flank games (naturally ~30% but critical for positional understanding)
    'closed_middlegame':         200_000,   # oversample 2×

    # Endgames (naturally ~35% of game length but underrepresented in training)
    'rook_endgame':              100_000,   # oversample 3×
    'pawn_endgame':               80_000,   # oversample 4×
    'queen_endgame':              60_000,   # oversample 3×
    'minor_piece_endgame':        80_000,   # oversample 4×

    # Imbalanced positions (engines often misevaluate these)
    'unbalanced_material':       100_000,   # oversample 5×
    # Positions where king safety is the deciding factor
    'king_safety_critical':       80_000,   # oversample — fixes king eval weakness
}
```

### For Strategic Style Engineering

You can nudge Boa toward more strategic/positional play by:
- Oversampling Leela data from games with clear strategic themes (pawn majorities,
  space advantages, long maneuvers, prophylaxis)
- Oversampling your own self-play games at longer time controls (slower games contain
  more strategic content)
- Undersampling tactical blunder positions (these teach blunder recognition, not strategy)

**Realistic expectation:** Data curation can nudge style ~20–30%. The other 70–80% is
your search: LMR aggressiveness, extension logic, time management.

### Data Mixing per Batch

```
Batch composition (16384 positions total):
├── 60% Stream A — Lichess positions with Reckless cp scores
│   Has: Rk centipawn score + game result. Missing: Leela WDL.
└── 40% Stream B — Leela positions with MCTS WDL
    Has: Leela WDL + game result. Missing: Rk cp score.
```

Too much Leela (>60%): network is strategically aware but tactically imprecise.
Too little Leela (<30%): network gains tactics, loses strategic depth.

**⚠️ 60/40 is a starting hypothesis, not established truth.** The optimal ratio
may be 50/50 or 70/30, and it likely shifts per generation as the network
saturates on each signal. SPRT-test 50/50 and 70/30 variations after Gen 0.
This is a key tuning dimension for the Gen 0 → Gen 1 transition.

---

## Phase 5: Network Architecture (World-Class Spec)

### Why Not HalfKP — Use HalfKAv2

HalfKP was the baseline. HalfKAv2 is the current competitive standard.

```
HalfKP:   (king_sq, piece_type, piece_color, piece_sq)
           64 × 640 = 40,960 features per perspective

HalfKAv2: (king_sq, piece_type, piece_color, piece_sq)
         + king_sq × king_attack_squares (8 virtual features per king position)
           64 × 704 = 45,056 features per perspective
```

The "A" stands for king Attacks. The 8 squares the king can move to are encoded
as explicit input features. This gives the network direct visibility into king mobility —
the hardest thing for a position-unaware feature set to learn. King safety accuracy
improves dramatically because the network can directly see that the king has no escape
squares, rather than inferring this from piece positions alone.

This is the right feature set to start with. Do not use HalfKP.

### Why 512 L1 Neurons, Not 256

512 neurons doubles the representational capacity of the feature extraction layer.
The additional capacity is where your NNUE learns genuine subtleties — not just
"this pawn is passed" but the full positional context of a passed pawn in
conjunction with piece activity, king position, and pawn structure as a unified concept.

NPS cost: approximately 30–40% reduction vs 256 neurons on CPU.
At 512 L1: expect ~6–10M NPS on your laptop. This is acceptable.
At 1024 L1 (Reckless's scale): ~3–5M NPS — too slow for your hardware.

512 is the minimum for a genuinely world-class network. Do not use 256.

### Output Buckets: The Biggest Single Quality Upgrade

A single output weight vector cannot simultaneously be optimal for a K+P endgame
and a full heavy-piece middlegame. The evaluation logic is fundamentally different
between game phases. Output buckets give each phase its own output weights.

```rust
// 8 buckets selected by material count (excluding kings)
fn output_bucket(board: &Board) -> usize {
    let pieces = (board.occ_all.count_ones() as usize).saturating_sub(2);
    // pieces: 0 (K vs K) to 30 (all pieces on board)
    // Map to 8 equal-width buckets
    (pieces * 8 / 31).min(7)
}
```

Bucket mapping:
```
Bucket 0: 0–3 non-king pieces   (pure endgame, K+P vs K etc.)
Bucket 1: 4–7 non-king pieces   (late endgame)
Bucket 2: 8–11 non-king pieces  (endgame with minor pieces)
Bucket 3: 12–15 non-king pieces (transition to endgame)
Bucket 4: 16–19 non-king pieces (early endgame / late middlegame)
Bucket 5: 20–23 non-king pieces (middlegame with some trades)
Bucket 6: 24–27 non-king pieces (early middlegame)
Bucket 7: 28–30 non-king pieces (full opening / early middlegame)
```

Only the 32→1 final projection is bucketed. The L1–L3 feature extraction is
completely shared. Memory cost: 8 × 32 = 256 additional weights — negligible.
Accuracy gain in endgames: very significant.

### Complete Network Diagram

```
Input: HalfKAv2 sparse features (45,056 per perspective, ~30 active)
Two perspectives: [side_to_move] [opponent]
         │
    ┌────┴──────────────────────────────────┐
    │         L1 ACCUMULATOR                │
    │  512 neurons per side = 1024 total    │
    │  Updated INCREMENTALLY on make/unmake │
    │  CReLU activation: clamp(x, 0, 127)  │
    │  Stored as int16 on the stack         │
    └────────────────┬──────────────────────┘
                     │  (1024 values concatenated)
              [L2: 1024 → 32 neurons]
              [SCReLU: clamp(x,0,1)²]
                     │
              [L3: 32 → 32 neurons]
              [SCReLU: clamp(x,0,1)²]
                     │
         ┌───────────┴───────────────────────────┐
         │                                       │
   [Score Head]                            [WDL Head]
   [32 → 1, per bucket]                   [32 → 3, softmax]
   [8 separate weight sets]               [SHARED across buckets]
   [Trained on Rk cp annotations]         [Trained on Leela WDL + result]
         │                                       │
   bucket = output_bucket(board)          [W / D / L probabilities]
   score  = bucket_weights[bucket] · L3   [used for strategic flag]
         │
   [centipawn output]
```

### Why SCReLU in L2/L3

SCReLU (squared clipped ReLU): `f(x) = clamp(x, 0, 1)²`

It is continuously differentiable at the kink, handles NNUE int8 quantization better
than standard ReLU, and empirically gains ~5–10 Elo over ReLU in L2/L3 in practice.
Every competitive engine released after 2023 uses it. Use it.

### The Complete World-Class Spec

```
Feature Set:      HalfKAv2  (45,056 features per perspective)
L1 Size:          512 neurons per side (1024 total accumulator)
L2 Size:          32 neurons
L3 Size:          32 neurons
L1 Activation:    CReLU (clamp to [0, 127])
L2/L3 Activation: SCReLU (clamp(x,0,1)²)
Output Buckets:   8 (material-count-based selection, 32→1 per bucket)
Score Head:       1 output per bucket (8 weight vectors of size 32)
WDL Head:         3 outputs, shared across all buckets
Training:         Dual-teacher (Rk tactical + Leela strategic)
Minimum Gens:     4 (do not stop before this — quality emerges gradually)
Target Gens:      6
Positions/Gen:    800M (Gen 0), 1B+ (subsequent)
```

---

## Phase 6: Training Configuration (bullet)

### Loss Function

```python
def dual_teacher_loss(
    pred_cp:     Tensor,      # Score head output per bucket (raw, pre-sigmoid)
    pred_wdl:    Tensor,      # WDL head output (post-softmax, [W, D, L])
    Rk_score:    Tensor,      # Reckless cp — 0 for Leela-stream positions
    leela_wdl:   Tensor,      # Leela MCTS WDL — 0 for Lichess-stream positions
    game_result: Tensor,      # Actual outcome as WDL [1,0,0]/[0,1,0]/[0,0,1]
    has_Rk:      BoolTensor,  # Mask: positions with Rk annotation
    has_leela:   BoolTensor,  # Mask: positions with Leela WDL
    alpha=0.4, beta=0.3, gamma=0.3,
    wdl_scale=400.0           # Sigmoid temperature: cp → win probability
) -> Tensor:

    # TACTICAL SIGNAL: MSE between score head sigmoid and Rk annotation
    # Applied only where Reckless annotation is available
    Rk_win_prob   = torch.sigmoid(Rk_score / wdl_scale)
    pred_win_prob = torch.sigmoid(pred_cp / wdl_scale)
    tactical_loss = F.mse_loss(pred_win_prob[has_Rk], Rk_win_prob[has_Rk])

    # STRATEGIC SIGNAL: CrossEntropy between WDL head and Leela's MCTS WDL
    # Applied only where Leela WDL is available.
    # Leela WDL is a probability DISTRIBUTION (soft targets), not class labels.
    # F.cross_entropy expects hard integer labels by default — use manual
    # cross-entropy with log_softmax for soft targets:
    #   loss = -sum(target_distribution * log(softmax(predictions)))
    strategic_loss = -torch.sum(
        leela_wdl[has_leela] * F.log_softmax(pred_wdl[has_leela], dim=-1),
        dim=-1
    ).mean()

    # OUTCOME SIGNAL: CrossEntropy between WDL head and actual game result
    # Applied to ALL positions — universal ground truth
    outcome_loss = F.cross_entropy(pred_wdl, game_result)

    return alpha * tactical_loss + beta * strategic_loss + gamma * outcome_loss
```

### bullet config.toml

```toml
[data]
paths   = ["data/processed/lichess_Rk.binpack",
           "data/processed/leela_wdl.binpack"]
weights = [0.6, 0.4]          # 60% Lichess/Rk, 40% Leela
batch_size = 16384

[network]
architecture   = "HalfKAv2"   # NOT HalfKP
l1_size        = 512           # NOT 256
l2_size        = 32
l3_size        = 32
output_buckets = 8             # 8 material-phase buckets
wdl_output     = true          # keep WDL head alive at inference

[training]
learning_rate = 0.001
lr_decay_steps = [
    { at_positions = 400_000_000, factor = 0.1 },
    { at_positions = 700_000_000, factor = 0.1 },
]
max_positions = 800_000_000    # Gen 0 target
save_rate     = 50_000_000     # Checkpoint every 50M positions

[loss]
alpha     = 0.4    # Reckless tactical weight
beta      = 0.3    # Leela strategic weight
gamma     = 0.3    # Game result weight
wdl_scale = 400.0  # CRITICAL: tune this per generation
```

### wdl_scale Calibration Note

`wdl_scale` controls how centipawns map to win probability via the sigmoid.
Too low → network sees everything as near-certain.
Too high → network sees everything as nearly drawn.

After Gen 0: check whether +100cp feels like a clear edge in play. If not, adjust.
Typical range: 300–500cp depending on your eval scale. Start at 400, tune by generation.

### Training Schedule

**Two separate time budgets — do not conflate them:**

| Pipeline step | Throughput | For 100M positions |
|---|---|---|
| **Annotation** (Rk depth 8, single core) | 50–200 pos/sec | 140–560 hours |
| **Annotation** (Rk depth 8, 4-core parallel) | 200–800 pos/sec | 35–140 hours |
| **Training** (bullet, laptop GPU) | 50k–100k pos/sec | 0.3–0.6 hours |

Annotation is the bottleneck, not training. Training 800M positions on a modern
laptop GPU (RTX 4060 or equivalent) takes ~2–4 hours of GPU time. The document's
"2–4 days" budget includes annotation, data processing, and SPRT testing between
checkpoints — not training alone.

```
Gen 0 (800M positions, ~3–7 days wall-clock on laptop):
  Positions: 800M
  Training GPU time: ~2–4 hours
  Annotation wall time: ~1–3 days (parallelized across 4 cores at depth 8)
  SPRT testing: ~1–2 days between checkpoints (backgroundable)
├── 0–200M:    LR = 0.001   (warm-up, rapid early learning)
├── 200–400M:  LR = 0.001   (main learning phase)
├── 400–700M:  LR = 0.0001  (10× decay — refinement)
└── 700–800M:  LR = 0.00001 (10× decay — fine-tuning)

Save checkpoints at: 100M, 200M, 400M, 600M, 800M positions.
SPRT-test each checkpoint against the previous one before continuing.
```

---

## Phase 7: Inference Integration in Rust

### Key Constants

```rust
const L1_SIZE: usize           = 512;     // neurons per side
const HALFKA_FEATURES: usize   = 45_056;  // 64 × 704 (HalfKAv2)
const OUTPUT_BUCKETS: usize    = 8;
const QUANTIZATION_SCALE: i32  = 64 * 64; // int8 × int8 → need /64² to recover cp
```

### Weight Structures

```rust
pub struct NNUEWeights {
    // L1: Feature TranRkormer — large, sparse, incremental
    // [HALFKA_FEATURES × L1_SIZE], int16
    ft_weights: Box<[[i16; L1_SIZE]; HALFKA_FEATURES]>,
    ft_biases:  Box<[i16; L1_SIZE]>,

    // L2: 1024 → 32 (L1_SIZE*2 because two perspectives concatenated)
    l2_weights: Box<[[i8; 32]; L1_SIZE * 2]>,
    l2_biases:  Box<[i32; 32]>,

    // L3: 32 → 32
    l3_weights: Box<[[i8; 32]; 32]>,
    l3_biases:  Box<[i32; 32]>,

    // Score head: 32 → 1, PER BUCKET (8 separate weight vectors)
    out_weights: Box<[[i8; 32]; OUTPUT_BUCKETS]>,
    out_biases:  Box<[i32; OUTPUT_BUCKETS]>,

    // WDL head: 32 → 3, shared across all buckets
    // Kept LIVE at inference for strategic flag computation
    wdl_weights: Box<[[i8; 32]; 3]>,
    wdl_biases:  Box<[i32; 3]>,
}

pub struct Accumulator {
    values:   [[i16; L1_SIZE]; 2],  // [perspective][neuron]
    computed: [bool; 2],             // lazy recompute flag for king moves
}

pub struct NNUEState {
    stack:   Vec<Accumulator>,        // one accumulator per ply
    weights: &'static NNUEWeights,
}
```

### HalfKAv2 Index Function

```rust
fn halfka_index(king_sq: Square, piece_sq: Square, piece: Piece, perspective: usize) -> usize {
    // Mirror board for black's perspective
    let (ksq, psq) = if perspective == 0 {
        (king_sq as usize, piece_sq as usize)
    } else {
        (king_sq as usize ^ 56, piece_sq as usize ^ 56)
    };

    // piece_index: 5 piece types × 2 colors = 10 variants (excluding kings)
    let piece_index = piece.piece_type() as usize * 2
                    + (piece.color() as usize ^ perspective);

    // Base HalfKAv2 index (same as HalfKP layout, different feature count)
    // ksq ∈ [0,63], piece_index ∈ [0,9], psq ∈ [0,63]
    // Total per ksq: 10 × 64 = 640 piece features
    //              + 1 × 64 = 64 king-attack virtual features (offset 640)
    // Total features per king position: 704
    ksq * 704 + piece_index * 64 + psq
    // King attack virtual features at: ksq * 704 + 640 + attack_sq_index
    // These are set during full recompute when king moves
}
```

### Incremental Update on make_move

```rust
impl NNUEState {
    pub fn make_move(&mut self, board: &Board, mv: Move) {
        // Clone current accumulator onto stack
        let prev = self.stack.last().unwrap().clone();
        self.stack.push(prev);
        let acc = self.stack.last_mut().unwrap();

        let moved_piece = board.piece_on(mv.from());
        let captured    = board.piece_on(mv.to());

        // King move: all HalfKAv2 features change — mark for lazy full recompute
        if moved_piece.piece_type() == PieceType::King {
            acc.computed = [false, false];
            return;
        }

        // Non-king move: subtract old features, add new features
        for perspective in 0..2 {
            let king_sq = board.king_sq[perspective];

            // Piece leaving from-square
            let remove_idx = halfka_index(king_sq, mv.from(), moved_piece, perspective);
            for i in 0..L1_SIZE {
                acc.values[perspective][i] -= self.weights.ft_weights[remove_idx][i];
            }

            // Piece arriving at to-square
            let add_idx = halfka_index(king_sq, mv.to(), moved_piece, perspective);
            for i in 0..L1_SIZE {
                acc.values[perspective][i] += self.weights.ft_weights[add_idx][i];
            }

            // Remove captured piece (if any)
            if let Some(cap) = captured {
                let cap_idx = halfka_index(king_sq, mv.to(), cap, perspective);
                for i in 0..L1_SIZE {
                    acc.values[perspective][i] -= self.weights.ft_weights[cap_idx][i];
                }
            }
        }
    }

    pub fn unmake_move(&mut self) {
        self.stack.pop();
    }

    // Full recompute — called lazily when king has moved
    fn refresh_accumulator(&mut self, board: &Board, perspective: usize) {
        let acc = self.stack.last_mut().unwrap();
        let king_sq = board.king_sq[perspective];

        // Start from biases
        acc.values[perspective].copy_from_slice(&self.weights.ft_biases);

        // Add feature for every non-king piece on the board
        for pt in 0..5u8 {  // Pawn through Queen
            for color in 0..2usize {
                let piece = Piece::new(PieceType::from_u8(pt), Color::from_usize(color));
                let mut pieces = board.pieces[color][pt as usize];
                while pieces != 0 {
                    let sq = bb_pop_lsb(&mut pieces);
                    let idx = halfka_index(king_sq, sq, piece, perspective);
                    for i in 0..L1_SIZE {
                        acc.values[perspective][i] += self.weights.ft_weights[idx][i];
                    }
                }
            }
        }

        // Add king-attack virtual features (the "A" in HalfKAv2)
        let king_attacks = KING_ATTACK_TABLE[king_sq as usize];
        let mut attack_bb = king_attacks;
        while attack_bb != 0 {
            let attack_sq = bb_pop_lsb(&mut attack_bb);
            let attack_idx = king_sq as usize * 704 + 640 + attack_sq as usize;
            for i in 0..L1_SIZE {
                acc.values[perspective][i] += self.weights.ft_weights[attack_idx][i];
            }
        }

        acc.computed[perspective] = true;
    }
}
```

### Forward Pass with Output Buckets

```rust
pub struct EvalFull {
    pub cp:  i32,             // centipawn score (from bucketed score head)
    pub wdl: Option<[i32; 3]>, // Raw WDL logits — computed ONLY at PV nodes
                                // None for >99% of search nodes
}

/// Fast path: integer score head only. Called at every search node.
pub fn evaluate_cp(&mut self, board: &Board) -> i32 {
    let us   = board.side as usize;
    let them = 1 - us;

    // Lazy refresh if king moved
    let acc = self.stack.last_mut().unwrap();
    if !acc.computed[us]   { self.refresh_accumulator(board, us); }
    if !acc.computed[them] { self.refresh_accumulator(board, them); }
    let acc = self.stack.last().unwrap();

    // Step 1: Concatenate both perspectives, apply CReLU [0, 127]
    let mut input = [0i16; L1_SIZE * 2];
    for i in 0..L1_SIZE {
        input[i]           = acc.values[us][i].max(0).min(127);
        input[i + L1_SIZE] = acc.values[them][i].max(0).min(127);
    }

    // Step 2: L2 (1024 → 32), int8 × int16, apply SCReLU
    let mut l2_out = [0i32; 32];
    for j in 0..32 {
        let mut sum = self.weights.l2_biases[j];
        for i in 0..(L1_SIZE * 2) {
            sum += input[i] as i32 * self.weights.l2_weights[i][j] as i32;
        }
        l2_out[j] = screlu(sum);
    }

    // Step 3: L3 (32 → 32), int8, apply SCReLU
    let mut l3_out = [0i32; 32];
    for j in 0..32 {
        let mut sum = self.weights.l3_biases[j];
        for i in 0..32 {
            sum += l2_out[i] * self.weights.l3_weights[i][j] as i32;
        }
        l3_out[j] = screlu(sum);
    }

    // Step 4: Score head — SELECT bucket by material count
    let bucket = output_bucket(board);
    let mut raw_score = self.weights.out_biases[bucket];
    for i in 0..32 {
        raw_score += l3_out[i] * self.weights.out_weights[bucket][i] as i32;
    }
    raw_score / QUANTIZATION_SCALE
}

/// Slow path: WDL head — called ONLY at PV nodes with depth ≥ 4 and |cp| < 600.
/// Uses pure integer arithmetic. No float exp, no softmax.
/// Returns raw logits; the strategic flag only needs the comparison between
/// W-logit and the centipawn-implied advantage, not calibrated probabilities.
pub fn evaluate_wdl_logits(&mut self, board: &Board) -> [i32; 3] {
    // Recompute L3 output (or cache from evaluate_cp — implementation choice)
    // ... same L1→L2→L3 pipeline as evaluate_cp, producing l3_out ...

    let mut wdl_logits = [0i32; 3];
    let mut l3_out = [0i32; 32];  // recomputed or cached
    for k in 0..3 {
        wdl_logits[k] = self.weights.wdl_biases[k];
        for i in 0..32 {
            wdl_logits[k] += l3_out[i] * self.weights.wdl_weights[k][i] as i32;
        }
    }
    wdl_logits
}

/// Main entry point — called from search evaluate()
pub fn evaluate_full(&mut self, board: &Board, depth: i32, is_pv: bool) -> EvalFull {
    let cp = self.evaluate_cp(board);

    // WDL head is expensive (extra matmul + downstream comparison logic).
    // Only compute when the signal actually matters:
    //   - PV nodes: these drive the search, divergence matters for LMR decisions
    //   - depth ≥ 4: shallow nodes don't benefit from strategic correction
    //   - |cp| < 600:  clearly decisive positions don't need "strategic uncertainty"
    let wdl = if is_pv && depth >= 4 && cp.abs() < 600 {
        Some(self.evaluate_wdl_logits(board))
    } else {
        None
    };

    EvalFull { cp, wdl }
}

fn screlu(x: i32) -> i32 {
    // SCReLU: clamp(x, 0, QA)² / QA  where QA = 127 (quantization amplitude)
    // The division is ESSENTIAL — without it, values reach 127² = 16129,
    // saturating every downstream int8 matmul. With it, output stays in [0, 127].
    let clamped = x.max(0).min(127);
    (clamped * clamped) / 127
}

fn output_bucket(board: &Board) -> usize {
    let pieces = (board.occ_all.count_ones() as usize).saturating_sub(2);
    (pieces * 8 / 31).min(7)
}
```

### Strategic Flag Integration in Search

The WDL head runs at ~0.5–2% of search nodes (PV-only, depth-gated, decisive-position
filtered), so its NPS impact is negligible. The strategic flag uses **raw integer logits**
— no softmax needed for the comparison:

```rust
// In evaluate() — NNUE replaces tapered eval entirely
pub fn evaluate(board: &Board, ctx: &mut EvalContext, depth: i32, is_pv: bool) -> Score {
    if let Some(nnue) = ctx.nnue_state.as_mut() {
        let result = nnue.evaluate_full(board, depth, is_pv);

        // Strategic flag: detect disagreement between score head and WDL head
        // WITHOUT expensive float exp/softmax. Compare raw W-logit against
        // the centipawn score's implied advantage direction.
        if let Some(wdl_logits) = result.wdl {
            let w_logit = wdl_logits[0] as f32;
            let d_logit = wdl_logits[1] as f32;
            let l_logit = wdl_logits[2] as f32;

            // Approximate softmax dominance: is W the highest logit?
            let wdl_max = w_logit.max(d_logit).max(l_logit);
            let wdl_confidence = w_logit - wdl_max;  // 0 = W is dominant, <0 = W is not

            // cp direction: does the centipawn score say side-to-move is better?
            let cp_says_winning = result.cp > 30;
            let wdl_says_winning = wdl_confidence > -0.5;

            // Flag when heads disagree on who is better
            let divergence = cp_says_winning != wdl_says_winning;
            ctx.convergence_history.update(board.hash, divergence);
        }

        return result.cp;
    }

    // Classical fallback — keep behind feature flag, do NOT delete (see below)
    #[cfg(not(feature = "nnue"))]
    {
        evaluate_breakdown(board, ctx).side_to_move_score
    }
}

// In search LMR decision:
if convergence_history.is_uncertain(board.hash) {
    lmr_reduction -= 1;  // search deeper when score and WDL heads disagree
}
```

### Integration With Existing Eval

Do not blend NNUE with tapered eval. Replace completely at runtime — blending
creates two tuning surfaces that interfere with each other.

**Do NOT delete classical eval.** Keep it behind a compile-time feature flag
(`#[cfg(not(feature = "nnue"))]`) for at least two full generations. It is
invaluable for:

- **Debugging:** When NNUE gives a bizarre eval on a position, comparing against
  classical eval tells you if it's a search bug or an NNUE blind spot.
- **Fallback:** If the NNUE network file is corrupted or missing, the engine
  still works as a UCI engine.
- **Sanity checks:** Classical eval is interpretable (you can inspect piece-square
  tables and mobility weights); NNUE is a black box.

Remove classical eval only after NNUE has been stable for 3+ months of tournament
play and you are confident there are no exotic positions where it fails.

---

## Phase 8: Quantization

Training uses float32. Inference uses int8/int16 for speed.

### Quantization Scales

```
ft_weights (L1):  int16, scale = 64
ft_biases  (L1):  int16, scale = 64
l2_weights:       int8,  scale = 64
l2_biases:        int32, scale = 64²
l3_weights:       int8,  scale = 64
l3_biases:        int32, scale = 64²
out_weights:      int8,  scale = 64  (per bucket)
out_biases:       int32, scale = 64² (per bucket)
wdl_weights:      int8,  scale = 64
Final output:     divide by 64² to recover centipawns
```

### Export Script

```python
# export_nnue.py — float32 training checkpoint → quantized binary

import torch, numpy as np, struct

def quantize_and_export(model_path: str, output_path: str):
    model = load_model(model_path)

    with open(output_path, 'wb') as f:
        f.write(b'BOA2')   # magic header — increment version when arch changes

        # L1 Feature TranRkormer (int16, scale=64)
        for tensor, dtype, scale in [
            (model.ft_weights, np.int16, 64),
            (model.ft_biases,  np.int16, 64),
        ]:
            arr = tensor.detach().numpy()
            q   = np.clip(np.round(arr * scale),
                          np.iinfo(dtype).min, np.iinfo(dtype).max).astype(dtype)
            f.write(q.tobytes())

        # L2, L3 (int8 weights, int32 biases)
        for layer in [model.l2, model.l3]:
            w = np.clip(np.round(layer.weight.detach().numpy() * 64),
                        -127, 127).astype(np.int8)
            b = np.clip(np.round(layer.bias.detach().numpy() * 64 * 64),
                        np.iinfo(np.int32).min,
                        np.iinfo(np.int32).max).astype(np.int32)
            f.write(w.tobytes())
            f.write(b.tobytes())

        # Score head — 8 separate weight vectors (one per output bucket)
        for bucket in range(8):
            w = np.clip(np.round(model.out_weights[bucket].detach().numpy() * 64),
                        -127, 127).astype(np.int8)
            b = np.clip(np.round(model.out_biases[bucket].detach().numpy() * 64 * 64),
                        np.iinfo(np.int32).min,
                        np.iinfo(np.int32).max).astype(np.int32)
            f.write(w.tobytes())
            f.write(b.tobytes())

        # WDL head (kept live at inference for strategic flag)
        w = np.clip(np.round(model.wdl_head.weight.detach().numpy() * 64),
                    -127, 127).astype(np.int8)
        b = np.clip(np.round(model.wdl_head.bias.detach().numpy() * 64 * 64),
                    np.iinfo(np.int32).min,
                    np.iinfo(np.int32).max).astype(np.int32)
        f.write(w.tobytes())
        f.write(b.tobytes())

    print(f"Exported: {output_path}")
```

---

## Phase 9: Validation

### Every Checkpoint Must Pass SPRT Before Continuing

```bash
# Test 400M checkpoint against 200M checkpoint
fastchess \
  -engine cmd=./boa-nnue-400M name=New \
  -engine cmd=./boa-nnue-200M name=Old \
  -each tc=1+0.01 \
  -sprt elo0=0 elo1=5 alpha=0.05 beta=0.05 \
  -games 10000 -concurrency 4
```

### Expected Elo Progression With World-Class Architecture

The HalfKAv2 + 512 L1 + 8 output buckets architecture produces meaningfully
higher Elo per generation than a baseline HalfKP + 256 L1 approach:

```
Tapered eval (current):             ~2700 Elo
Gen 0 NNUE (HalfKAv2, 512, 8 bkt): ~3000–3150 Elo   (+300–450 vs eval)
Gen 1 NNUE:                         ~3150–3300 Elo   (+100–200 vs Gen 0)
Gen 2 NNUE:                         ~3250–3400 Elo   (+70–150 vs Gen 1)
Gen 3 NNUE:                         ~3350–3500 Elo   (+50–100 vs Gen 2)
Gen 4 NNUE:                         ~3450–3550 Elo   (+30–70 vs Gen 3)
Gen 5–6:                            Refinement, tune search params
Top 10 target:                      3630–3660 Elo
```

Historical precedent: first-generation NNUE gains over decent tapered evals
typically fall in the +250–350 range. +400–450 is possible if the tapered eval
has known weak spots (king safety, pawn structure). The ranges above reflect
both scenarios.

The gap from Gen 4 to top 10 (~50–100 Elo) is search tuning, not NNUE architecture.
Tune LMR tables, aspiration windows, time management, and SMP after Gen 4.

### When to Move to Next Generation

Move to Gen N+1 when ALL of the following are true:
- SPRT vs Gen N-1 passes at the 5-Elo threshold
- Training loss has plateaued for the last 100M positions
- Self-play games look qualitatively different from the previous generation

---

## Phase 10: Generational Iteration

Minimum 4 generations. Strategic play emerges gradually — do not stop early.

```
Gen 0:
  Positions: Lichess (Rk depth 8) + Leela T82 self-play
  Annotator: Reckless depth 8 for Stream A
  Volume:    800M positions
  Expected:  ~3000–3150 Elo  (wide range; depends on current eval weakness)

Gen 1:
  Positions: Boa-Gen0 self-play + Leela T82 self-play
  (Gen 0 engine plays better games → richer training positions)
  Annotator: Boa-Gen0 at depth 12 + Reckless depth 8 blended
  Volume:    1B positions
  Expected:  ~3150–3300 Elo

Gen 2:
  Positions: Boa-Gen1 self-play + Leela T82 self-play
  Annotator: Boa-Gen1 at depth 14 (now strong enough to annotate well)
  Volume:    1.5B positions
  Expected:  ~3250–3400 Elo

Gen 3:
  Positions: Boa-Gen2 self-play + Leela T82 self-play
  Annotator: Boa-Gen2 at depth 14–16
  Volume:    2B positions
  Expected:  ~3350–3500 Elo

Gen 4:
  Positions: Boa-Gen3 self-play + Leela T82 self-play
  Annotator: Boa-Gen3 engine (now often better than depth-8 Rk in many positions)
  Volume:    2B positions
  Expected:  ~3450–3550 Elo

Gen 5–6 (if not yet at target):
  Leela WDL stream continues as strategic anchor throughout
  SPRT-test alpha/beta/gamma ratio variations — optimal ratio shifts as the
  network becomes stronger and the Leela strategic signal becomes relatively
  less novel. Typical shift: reduce beta slightly (0.3→0.2), increase alpha.
```

---

## What Makes This Architecture Genuinely Novel

Most engines either train on stockfish annotations (tactical precision, no strategic depth)
or on Leela self-play data (strategic understanding, less tactical sharpness).

This pipeline combines both in a single network via simultaneous dual-teacher supervision.
The shared L1–L3 weights are pulled by both loss signals every batch. The network is
forced to find a representation that satiRkies both: encode tactical truth for the score
head, encode long-term strategic truth for the WDL head.

The additional novelty is keeping the WDL head LIVE at inference rather than discarding
it after training. The disagreement signal between the score head (tactical) and WDL head
(strategic) feeds into the Convergence History search system — the engine searches deeper
in positions where these two assessments diverge. No public top-10 engine does this fully.

---

## Quick Reference Checklist

### Before Any Training

- [ ] **bullet compatibility spike** — one afternoon, before downloading any data
- [ ] Fix king safety queen-presence bug in king.rs (critical correctness issue)
- [ ] Fix doubled pawn double-counting in pawns.rs (critical correctness issue)
- [ ] Fix SCReLU implementation — add missing `/ 127` division (critical: saturates training)
- [ ] Add pawn hash table (performance — more NPS during datagen)
- [ ] Reserve validation set: 2M positions from different months/runs than training data
- [ ] Download Lichess PGNs: 2200+ rated, 3+ months of games
- [ ] Download Leela T82 training chunks: 200M+ positions
- [ ] Build bullet trainer from source
- [ ] Build fastchess for SPRT testing

### During Gen 0 Training

- [ ] Verify position filter is correct: quiet, moves 8–60, |score| < 900cp
- [ ] Verify board mirroring augmentation is active in datagen
- [ ] Verify batch mix is 60/40 in training logs (starting hypothesis — SPRT-test alternatives)
- [ ] SPRT-test every 100M position checkpoint against previous
- [ ] Save WDL head weights in every checkpoint (needed for strategic flag)
- [ ] Monitor validation loss every 50M positions — stop if divergence from training loss
- [ ] Monitor wdl_scale calibration — adjust if +100cp doesn't feel decisive in play

### After Gen 0 NNUE Passes SPRT vs Classical Eval

- [ ] **Do NOT delete classical eval.** Gate it behind `#[cfg(not(feature = "nnue"))]`.
- [ ] Retune ALL search constants from scratch (LMR divisor, RFP margins, NMP formula,
      correction history thresholds — all calibrated against old eval, all now wrong)
- [ ] Enable strategic flag in LMR decisions (depth-gated PV-only, integer logit comparison)
- [ ] SPRT-test 50/50 and 70/30 stream ratios — 60/40 is just the starting hypothesis
- [ ] Add pawn hash table if not done yet
- [ ] Begin Gen 1 self-play data generation immediately while training continues

### At Gen 4+

- [ ] Run SPRT with tighter bounds (elo1=3 instead of 5) — gains are smaller now
- [ ] Begin tuning search parameters with OpenBench or local SPSA
- [ ] Consider wider L1 (768 or 1024) if NPS budget allows
- [ ] Audit time management — this is the remaining search gap to top 10
