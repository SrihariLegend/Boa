#!/usr/bin/env python3
"""
Train the Boa PK network on WDL-labeled positions from Ethereal datasets.

Architecture: 256 → 64 (ReLU) → 32 (ReLU) → 2 (mg, eg) in centipawns.
Loss: MSE(sigmoid(K * phase_blended_score), WDL_label)
Feature extraction is bit-for-bit identical to Rust's pk_features().

Usage:
    python3 tools/train_pk_network.py [--epochs 50] [--lr 0.001]
"""

import torch
import torch.nn as nn
import torch.nn.functional as F
import numpy as np
import chess
import random
import argparse
import sys
import os
import time
from multiprocessing import Pool

# ============================================================
# Constants — must match Rust src/types/phase.rs and tuner/eval.rs
# ============================================================
K = 0.00573          # sigmoid constant (matching tuner's K_CONSTANT)
MAX_PHASE = 256.0    # full midgame
TOTAL_NON_PAWN = 7662.0  # 2*(2*387 + 2*410 + 2*563 + 1111)

NON_PAWN_WEIGHTS = {
    chess.KNIGHT: 387,
    chess.BISHOP: 410,
    chess.ROOK:   563,
    chess.QUEEN:  1111,
    chess.KING:   0,
    chess.PAWN:   0,
}

# ============================================================
# Feature extraction — MUST be bit-for-bit identical to Rust
# ============================================================

def compute_phase(board: chess.Board) -> float:
    """Compute game phase (0-256), matching Rust's compute_phase()."""
    npm = 0
    for color in (chess.WHITE, chess.BLACK):
        for pt, weight in NON_PAWN_WEIGHTS.items():
            npm += bin(board.pieces(pt, color)).count('1') * weight
    return min(npm * 256.0 / TOTAL_NON_PAWN, 256.0)


def pk_features(board: chess.Board) -> np.ndarray:
    """
    Extract 256 f32 features. Always from STM perspective, vertically
    mirrored for Black so the network always evaluates as White.
    Bit-for-bit identical to Rust's pk_features() in src/eval/pk_network.rs.
    """
    features = np.zeros(256, dtype=np.float32)

    side = board.turn
    flip = 56 if side == chess.BLACK else 0

    our_pawns = int(board.pieces(chess.PAWN, side))
    their_pawns = int(board.pieces(chess.PAWN, not side))
    our_king = board.king(side)
    their_king = board.king(not side)

    # Our pawns → features[0..64]
    bb = our_pawns
    while bb:
        sq = (bb & -bb).bit_length() - 1
        features[sq ^ flip] = 1.0
        bb &= bb - 1

    # Their pawns → features[64..128]
    bb = their_pawns
    while bb:
        sq = (bb & -bb).bit_length() - 1
        features[64 + (sq ^ flip)] = 1.0
        bb &= bb - 1

    # Our king → features[128..192]
    if our_king is not None:
        features[128 + (our_king ^ flip)] = 1.0

    # Their king → features[192..256]
    if their_king is not None:
        features[192 + (their_king ^ flip)] = 1.0

    return features


# ============================================================
# Dataset loading
# ============================================================

def parse_line(line: str):
    """Parse a line: '<FEN> [<wdl>]' → (features, phase, wdl, sign) or None."""
    line = line.strip()
    if not line:
        return None

    bracket = line.rfind('[')
    if bracket < 0:
        return None

    fen = line[:bracket].strip()
    label_str = line[bracket:].strip().strip('[]')
    try:
        wdl = float(label_str)
    except ValueError:
        return None

    try:
        board = chess.Board(fen)
    except (ValueError, AssertionError):
        return None

    features = pk_features(board)
    phase = compute_phase(board)
    sign = 1.0 if board.turn == chess.WHITE else -1.0

    return features, phase, wdl, sign


def load_positions(path: str, max_positions: int = 5_000_000):
    """Load and parse positions from the combined dataset. Returns numpy arrays."""
    print(f"Loading positions from {path} (max {max_positions/1e6:.0f}M)...")
    features_list = []
    phases_list = []
    wdls_list = []
    signs_list = []
    total = 0
    start = time.time()

    with open(path) as f:
        for line in f:
            parsed = parse_line(line)
            if parsed is None:
                continue
            feat, phase, wdl, sign = parsed
            features_list.append(feat)
            phases_list.append(phase)
            wdls_list.append(wdl)
            signs_list.append(sign)
            total += 1

            if total % 500_000 == 0:
                elapsed = time.time() - start
                rate = total / elapsed
                print(f"  loaded {total/1e6:.1f}M ({rate:.0f} pos/s)")

            if max_positions > 0 and total >= max_positions:
                break

    elapsed = time.time() - start
    print(f"Loaded {total} positions in {elapsed:.1f}s ({total/elapsed:.0f} pos/s)")

    # Shuffle
    idx = list(range(total))
    random.shuffle(idx)

    X = np.array(features_list, dtype=np.float32)[idx]
    P = np.array(phases_list, dtype=np.float32)[idx].reshape(-1, 1)
    W = np.array(wdls_list, dtype=np.float32)[idx].reshape(-1, 1)
    S = np.array(signs_list, dtype=np.float32)[idx].reshape(-1, 1)

    return X, P, W, S


# ============================================================
# Model
# ============================================================

class PKNetwork(nn.Module):
    """256 → 64 (ReLU) → 32 (ReLU) → 2 (mg, eg in centipawns, STM perspective)"""
    def __init__(self):
        super().__init__()
        self.l1 = nn.Linear(256, 64)
        self.l2 = nn.Linear(64, 32)
        self.out = nn.Linear(32, 2)

    def forward(self, x):
        x = F.relu(self.l1(x))
        x = F.relu(self.l2(x))
        return self.out(x)  # [batch, 2] = (mg_stm, eg_stm) in centipawns


# ============================================================
# Loss: phase-weighted sigmoid-MSE on WDL labels
# ============================================================

def pk_loss(outputs, phases, wdls, signs):
    """
    outputs: [batch, 2] — (mg_stm, eg_stm) in centipawns
    phases:  [batch, 1] — game phase (0-256)
    wdls:    [batch, 1] — WDL label (0, 0.5, 1), White-relative
    signs:   [batch, 1] — +1 for White STM, -1 for Black STM

    Converts STM scores → White-relative → phase-blended → sigmoid → MSE.
    """
    mg_stm = outputs[:, 0:1]  # [batch, 1]
    eg_stm = outputs[:, 1:2]  # [batch, 1]

    # Convert to White's perspective
    white_mg = mg_stm * signs
    white_eg = eg_stm * signs

    # Phase blending: score = (phase * mg + (256-phase) * eg) / 256
    white_score = (phases * white_mg + (MAX_PHASE - phases) * white_eg) / MAX_PHASE

    # Convert to win probability
    prob = torch.sigmoid(K * white_score)

    return F.mse_loss(prob, wdls)


# ============================================================
# Training loop
# ============================================================

def train(model, X_train, P_train, W_train, S_train,
          X_val, P_val, W_val, S_val,
          epochs=50, batch_size=8192, lr=0.001):
    """Train the model with early stopping."""
    n_train = len(X_train)
    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    print(f"Training on {device}, {n_train} train, {len(X_val)} val, batch={batch_size}")

    model = model.to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=lr)
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
        optimizer, mode='min', factor=0.5, patience=5, min_lr=1e-6
    )

    # Move validation data to GPU once
    X_val_t = torch.from_numpy(X_val).to(device)
    P_val_t = torch.from_numpy(P_val).to(device)
    W_val_t = torch.from_numpy(W_val).to(device)
    S_val_t = torch.from_numpy(S_val).to(device)

    best_val_loss = float('inf')
    best_state = None
    patience_counter = 0
    max_patience = 12

    for epoch in range(epochs):
        model.train()
        # Shuffle each epoch
        perm = torch.randperm(n_train)
        total_loss = 0.0
        n_batches = 0

        for i in range(0, n_train, batch_size):
            idx = perm[i:i + batch_size]
            X_b = torch.from_numpy(X_train[idx]).to(device)
            P_b = torch.from_numpy(P_train[idx]).to(device)
            W_b = torch.from_numpy(W_train[idx]).to(device)
            S_b = torch.from_numpy(S_train[idx]).to(device)

            optimizer.zero_grad()
            outputs = model(X_b)
            loss = pk_loss(outputs, P_b, W_b, S_b)
            loss.backward()
            optimizer.step()

            total_loss += loss.item()
            n_batches += 1

        train_loss = total_loss / n_batches

        # Validation
        model.eval()
        with torch.no_grad():
            val_outputs = model(X_val_t)
            val_loss = pk_loss(val_outputs, P_val_t, W_val_t, S_val_t).item()

        scheduler.step(val_loss)

        print(f"Epoch {epoch+1:3d} | train loss: {train_loss:.6f} | val loss: {val_loss:.6f}"
              f" | lr: {optimizer.param_groups[0]['lr']:.2e}")

        if val_loss < best_val_loss:
            best_val_loss = val_loss
            best_state = {k: v.cpu().clone() for k, v in model.state_dict().items()}
            patience_counter = 0
            print(f"  → new best ({val_loss:.6f})")
        else:
            patience_counter += 1
            if patience_counter >= max_patience:
                print(f"Early stopping at epoch {epoch+1}")
                break

    model.load_state_dict(best_state)
    return best_val_loss


# ============================================================
# Weight export to Rust source
# ============================================================

def export_weights(model, output_path: str):
    """Export trained weights as a Rust source file."""
    state = model.state_dict()

    def fmt_array(name: str, arr: np.ndarray, row_len: int = 8) -> str:
        """Format a numpy array as a Rust static f32 array."""
        flat = arr.flatten().astype(np.float32)
        lines = []
        lines.append(f"static {name}: [f32; {len(flat)}] = [")
        for i in range(0, len(flat), row_len):
            chunk = flat[i:i + row_len]
            vals = ', '.join(f'{v:.8e}' for v in chunk)
            comma = ',' if i + row_len < len(flat) else ''
            lines.append(f"    {vals}{comma}")
        lines.append("];")
        return '\n'.join(lines)

    arrays = [
        ('L1_WEIGHTS', state['l1.weight'].cpu().numpy()),
        ('L1_BIASES',  state['l1.bias'].cpu().numpy()),
        ('L2_WEIGHTS', state['l2.weight'].cpu().numpy()),
        ('L2_BIASES',  state['l2.bias'].cpu().numpy()),
        ('OUT_WEIGHTS', state['out.weight'].cpu().numpy()),
        ('OUT_BIASES',  state['out.bias'].cpu().numpy()),
    ]

    with open(output_path, 'w') as f:
        f.write("// Generated by tools/train_pk_network.py — do not edit by hand.\n")
        f.write("// Trained PK network weights for Boa.\n\n")
        for name, arr in arrays:
            f.write(fmt_array(name, arr))
            f.write('\n\n')
        total = sum(arr.nbytes for _, arr in arrays)
        f.write(f"// Total: {total} bytes\n")

    print(f"Weights exported to {output_path} ({total} bytes)")


# ============================================================
# Main
# ============================================================

def main():
    parser = argparse.ArgumentParser(description="Train Boa PK network")
    parser.add_argument('--data', default='data/training/combined.book',
                        help='Path to combined training data')
    parser.add_argument('--positions', type=int, default=5_000_000,
                        help='Max positions to load (default 5M)')
    parser.add_argument('--epochs', type=int, default=50,
                        help='Max training epochs')
    parser.add_argument('--batch-size', type=int, default=8192,
                        help='Training batch size')
    parser.add_argument('--lr', type=float, default=0.001,
                        help='Initial learning rate')
    parser.add_argument('--val-split', type=float, default=0.2,
                        help='Validation split fraction')
    parser.add_argument('--seed', type=int, default=42,
                        help='Random seed')
    parser.add_argument('--output', default='src/eval/pk_weights.rs',
                        help='Output Rust source for weights')
    args = parser.parse_args()

    random.seed(args.seed)
    torch.manual_seed(args.seed)
    np.random.seed(args.seed)

    # Load data
    X, P, W, S = load_positions(args.data, args.positions)

    # Split train/val
    n_val = int(len(X) * args.val_split)
    X_train, X_val = X[:-n_val], X[-n_val:]
    P_train, P_val = P[:-n_val], P[-n_val:]
    W_train, W_val = W[:-n_val], W[-n_val:]
    S_train, S_val = S[:-n_val], S[-n_val:]

    print(f"WDL distribution — train: W={((W_train==1.0).sum()/len(W_train)):.2%} "
          f"D={((W_train==0.5).sum()/len(W_train)):.2%} "
          f"B={((W_train==0.0).sum()/len(W_train)):.2%}")
    print(f"  val: W={((W_val==1.0).sum()/len(W_val)):.2%} "
          f"D={((W_val==0.5).sum()/len(W_val)):.2%} "
          f"B={((W_val==0.0).sum()/len(W_val)):.2%}")

    # Train
    model = PKNetwork()
    total_params = sum(p.numel() for p in model.parameters())
    print(f"Model parameters: {total_params}")

    best_val_loss = train(
        model, X_train, P_train, W_train, S_train,
        X_val, P_val, W_val, S_val,
        epochs=args.epochs, batch_size=args.batch_size, lr=args.lr,
    )
    print(f"Training complete. Best val loss: {best_val_loss:.6f}")

    # Save checkpoint
    ckpt_path = 'pk_model.pt'
    torch.save(model.state_dict(), ckpt_path)
    print(f"Checkpoint saved to {ckpt_path}")

    # Export
    export_weights(model, args.output)

    # Print calibration check
    print("\nCalibration samples:")
    model.eval()
    with torch.no_grad():
        for i in range(10):
            x = torch.from_numpy(X_val[i:i+1])
            p = torch.from_numpy(P_val[i:i+1])
            s = torch.from_numpy(S_val[i:i+1])
            out = model(x)
            white_score = (p * out[:, 0:1] * s + (MAX_PHASE - p) * out[:, 1:2] * s) / MAX_PHASE
            prob = torch.sigmoid(K * white_score).item()
            print(f"  wdl={W_val[i][0]:.1f} prob={prob:.4f} cp={white_score.item():.0f}")


if __name__ == '__main__':
    main()
