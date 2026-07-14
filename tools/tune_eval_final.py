#!/usr/bin/env python3
"""
Adam-based Texel tuner with correct quadratic king safety gradients.
All eval features extracted, all params tuned together.
"""
import sys, math, time, json, os
import numpy as np
from pathlib import Path
import chess

ROOT = Path(__file__).resolve().parent.parent

# ============================================================
# Import the feature extractor from tune_eval_full
# ============================================================
sys.path.insert(0, str(ROOT / "tools"))
from tune_eval_full import (
    load_params, build_entries, extract_all_features,
    bb_pop, sigmoid
)

# ============================================================
# Correct forward pass with quadratic king safety
# ============================================================

def compute_true_eval(theta, entries, idx_map, mg_feats, eg_feats, ks_data, phase):
    """
    Compute the TRUE eval (including quadratic king safety) for a batch.

    Returns: eval_scores (np.array), ks_mg (np.array), ks_eg (np.array)

    The eval = linear_mg * phase/256 + linear_eg * (1-phase/256) + ks_contrib
    where ks_contrib includes the quadratic danger terms.

    We compute:
    - linear_mg: all MG features × theta (excluding king safety params that go through quadratic)
    - linear_eg: all EG features × theta
    - ks_mg: companion array with the TRUE quadratic contribution (replacing the linear approx)
    - ks_eg: companion array with the TRUE EG contribution
    """
    n_pos = len(phase)
    p = phase / 256.0  # [0, 1]

    # Linear eval from ALL features (this includes the WRONG linear king safety)
    linear_mg = mg_feats @ theta
    linear_eg = eg_feats @ theta

    # But king safety features in the feature matrix are WRONG for the quadratic terms.
    # The feature matrix encodes: attack_weight × unit_count (linear),
    # but the true contribution is -danger²/D_MG.

    # We need to SUBTRACT the linear approximation and ADD the true quadratic.
    # linear_ks_mg = Σ(attack_weight × unit_count) from feature matrix
    # true_ks_mg = shelter - danger²/D_MG

    # For efficiency, compute true_ks per position from ks_data and current theta.
    true_ks_mg = np.zeros(n_pos, dtype=np.float64)
    true_ks_eg = np.zeros(n_pos, dtype=np.float64)
    # Also compute the linear KS contribution so we can subtract it
    linear_ks_mg = np.zeros(n_pos, dtype=np.float64)
    linear_ks_eg = np.zeros(n_pos, dtype=np.float64)

    # Get current king safety params from theta
    def pval(name, idx=None):
        key = f"{name}[{idx}]" if idx is not None else name
        if key in idx_map:
            return theta[idx_map[key]]
        return 0.0

    D_MG = pval("KS_DANGER_DIVISOR_MG")
    D_EG = pval("KS_DANGER_DIVISOR_EG")

    attack_w = [pval(f"KS_ATTACK_{x}") for x in ["KNIGHT","BISHOP","ROOK","QUEEN"]]
    check_w = [pval(f"KS_CHECK_{x}") for x in ["KNIGHT","BISHOP","ROOK","QUEEN"]]
    open_file_w = pval("KS_OPEN_FILE_MG")
    queenless_w = pval("KS_QUEENLESS_REDUCTION_MG")
    const_mg = pval("KS_CONSTANT_MG")
    cent_w = pval("KING_CENTRALIZATION_EG")

    for i, ks in enumerate(ks_data):
        # White king safety
        w_danger, w_shelter, w_cent = compute_danger(
            ks, 'w', attack_w, check_w, open_file_w, queenless_w, const_mg, cent_w
        )
        w_mg = w_shelter - (w_danger ** 2) / max(D_MG, 1) if w_danger > 0 else w_shelter
        w_eg = -(w_danger / max(D_EG, 1)) + w_cent if w_danger > 0 else w_cent

        # Black king safety
        b_danger, b_shelter, b_cent = compute_danger(
            ks, 'b', attack_w, check_w, open_file_w, queenless_w, const_mg, cent_w
        )
        b_mg = b_shelter - (b_danger ** 2) / max(D_MG, 1) if b_danger > 0 else b_shelter
        b_eg = -(b_danger / max(D_EG, 1)) + b_cent if b_danger > 0 else b_cent

        # Total king safety contribution (White - Black)
        true_ks_mg[i] = w_mg - b_mg
        true_ks_eg[i] = w_eg - b_eg

    # The linear approximation is already in linear_mg/linear_eg.
    # Compute the correction: true - linear
    # But we don't have the linear KS separately... actually we do!
    # The feature matrix already includes the linear KS features.
    # linear_ks_mg[i] = Σ(feature_j × theta_j) for king safety params
    # We can compute this by taking the dot product of just the KS features.

    # Actually, the simplest approach: use linear_mg/linear_eg as-is.
    # The feature matrix has LINEAR king safety (unit_counts × weights).
    # The true king safety is QUADRATIC (danger²/D).
    # We need to correct: eval = linear_all + (true_ks - linear_ks)

    # But extracting linear_ks from the full dot product is expensive.
    # Alternative: compute linear_ks during feature extraction and store it.

    # SIMPLEST CORRECT APPROACH:
    # Don't use the linear KS features at all. Compute them separately.
    # The feature extractor stores ks_info which has all the counts.
    # We can compute linear_ks from ks_info directly.

    for i, ks in enumerate(ks_data):
        # Linear White KS (what the feature matrix encodes)
        lw_mg = 0.0
        lw_eg = 0.0
        for j in range(4):
            lw_mg += ks['w_attack_units_raw'][j] * attack_w[j] if 'w_attack_units_raw' in ks else 0
        lw_mg += ks.get('w_shelter_mg', 0)
        # Add open file, queenless, constant, checks
        for j in range(4):
            lw_mg += ks['w_safe_checks'][j] * 2 * check_w[j]
            lw_mg += ks['w_unsafe_checks'][j] * check_w[j]
        lw_mg += ks.get('w_open_files', 0) * open_file_w
        if ks.get('w_queenless', False):
            lw_mg -= queenless_w
        lw_mg += const_mg
        lw_eg += ks.get('w_centralization', 0) * cent_w

        # Linear Black KS
        lb_mg = 0.0
        lb_eg = 0.0
        for j in range(4):
            lb_mg += ks['b_attack_units_raw'][j] * attack_w[j] if 'b_attack_units_raw' in ks else 0
        lb_mg += ks.get('b_shelter_mg', 0)
        for j in range(4):
            lb_mg += ks['b_safe_checks'][j] * 2 * check_w[j]
            lb_mg += ks['b_unsafe_checks'][j] * check_w[j]
        lb_mg += ks.get('b_open_files', 0) * open_file_w
        if ks.get('b_queenless', False):
            lb_mg -= queenless_w
        lb_mg += const_mg
        lb_eg += ks.get('b_centralization', 0) * cent_w

        linear_ks_mg[i] = lw_mg - lb_mg
        linear_ks_eg[i] = lw_eg - lb_eg

    # Final eval: linear_all + (true_ks - linear_ks)
    total_mg = linear_mg + (true_ks_mg - linear_ks_mg)
    total_eg = linear_eg + (true_ks_eg - linear_ks_eg)

    eval_score = total_mg * p + total_eg * (1.0 - p)

    return eval_score, true_ks_mg, true_ks_eg, linear_ks_mg, linear_ks_eg


def compute_danger(ks, tag, attack_w, check_w, open_file_w, queenless_w, const_mg, cent_w):
    """Compute danger, shelter, and centralization for one side from ks_info."""
    # Attack units (raw, before multiplying by weights)
    attacks_raw = ks.get(f'{tag}_attack_units_raw', [0, 0, 0, 0])
    safe_ch = ks.get(f'{tag}_safe_checks', [0, 0, 0, 0])
    unsafe_ch = ks.get(f'{tag}_unsafe_checks', [0, 0, 0, 0])

    danger = 0.0
    for j in range(4):
        danger += attacks_raw[j] * attack_w[j]
        danger += safe_ch[j] * 2 * check_w[j]
        danger += unsafe_ch[j] * check_w[j]

    danger += ks.get(f'{tag}_open_files', 0) * open_file_w
    if ks.get(f'{tag}_queenless', False):
        danger -= queenless_w
    danger += const_mg

    shelter = ks.get(f'{tag}_shelter_mg', 0)
    cent = ks.get(f'{tag}_centralization', 0)

    return danger, shelter, cent


def compute_ks_gradient(theta, entries, idx_map, ks_data, phase, batch_idx,
                         error_scale, p_frac):
    """
    Compute gradient of loss w.r.t. king safety params.

    For an attack weight w with count c:
    ∂(eval)/∂w = p × ∂MG/∂w + (1-p) × ∂EG/∂w
    where ∂MG/∂w = -2×danger/D_MG × c  (for White's danger)
                   +2×danger/D_MG × c  (for Black's danger)
    and ∂EG/∂w = -1/D_EG × c          (for White)
                  +1/D_EG × c          (for Black)

    This is for one position. We multiply by error_scale = 2×error×σ' for the loss gradient.
    """
    N = len(theta)
    grad = np.zeros(N, dtype=np.float64)

    def pval(name, idx=None):
        key = f"{name}[{idx}]" if idx is not None else name
        if key in idx_map:
            return theta[idx_map[key]]
        return 0.0

    D_MG = max(pval("KS_DANGER_DIVISOR_MG"), 1)
    D_EG = max(pval("KS_DANGER_DIVISOR_EG"), 1)
    attack_w = [pval(f"KS_ATTACK_{x}") for x in ["KNIGHT","BISHOP","ROOK","QUEEN"]]
    check_w = [pval(f"KS_CHECK_{x}") for x in ["KNIGHT","BISHOP","ROOK","QUEEN"]]

    for idx_in_batch, pos_i in enumerate(batch_idx):
        ks = ks_data[pos_i]
        p = p_frac[idx_in_batch]
        es = error_scale[idx_in_batch]

        for tag, sign in [('w', -1), ('b', 1)]:
            # sign: -1 for White (penalty hurts White's score), +1 for Black (helps White)
            danger, _, _ = compute_danger(
                ks, tag, attack_w, check_w,
                pval("KS_OPEN_FILE_MG"), pval("KS_QUEENLESS_REDUCTION_MG"),
                pval("KS_CONSTANT_MG"), pval("KING_CENTRALIZATION_EG")
            )

            attacks_raw = ks.get(f'{tag}_attack_units_raw', [0, 0, 0, 0])
            safe_ch = ks.get(f'{tag}_safe_checks', [0, 0, 0, 0])
            unsafe_ch = ks.get(f'{tag}_unsafe_checks', [0, 0, 0, 0])

            # Gradient for attack weights
            piece_names = ["KNIGHT","BISHOP","ROOK","QUEEN"]
            for j in range(4):
                # MG: sign × (-2 × danger/D_MG × count)
                # EG: sign × (-1/D_EG × count)
                # ∂eval/∂w = p × mg_deriv + (1-p) × eg_deriv
                mg_deriv = sign * (-2 * danger / D_MG) * attacks_raw[j] if danger > 0 else 0
                eg_deriv = sign * (-1.0 / D_EG) * attacks_raw[j] if danger > 0 else 0
                total_deriv = p * mg_deriv + (1-p) * eg_deriv

                key = f"KS_ATTACK_{piece_names[j]}"
                if key in idx_map:
                    grad[idx_map[key]] += es * total_deriv

            # Gradient for check weights
            for j in range(4):
                count = safe_ch[j] * 2 + unsafe_ch[j]
                mg_deriv = sign * (-2 * danger / D_MG) * count if danger > 0 else 0
                eg_deriv = sign * (-1.0 / D_EG) * count if danger > 0 else 0
                total_deriv = p * mg_deriv + (1-p) * eg_deriv

                key = f"KS_CHECK_{piece_names[j]}"
                if key in idx_map:
                    grad[idx_map[key]] += es * total_deriv

            # Open file
            of_count = ks.get(f'{tag}_open_files', 0)
            mg_deriv = sign * (-2 * danger / D_MG) * of_count if danger > 0 else 0
            eg_deriv = sign * (-1.0 / D_EG) * of_count if danger > 0 else 0
            total_deriv = p * mg_deriv + (1-p) * eg_deriv
            key = "KS_OPEN_FILE_MG"
            if key in idx_map:
                grad[idx_map[key]] += es * total_deriv
            key = "KS_OPEN_FILE_EG"
            if key in idx_map:
                grad[idx_map[key]] += es * total_deriv

            # Queenless
            ql = 1 if ks.get(f'{tag}_queenless', False) else 0
            mg_deriv = sign * (2 * danger / D_MG) * ql if danger > 0 else 0  # negative sign: -(-reduction)
            eg_deriv = sign * (1.0 / D_EG) * ql if danger > 0 else 0
            total_deriv = p * mg_deriv + (1-p) * eg_deriv
            key = "KS_QUEENLESS_REDUCTION_MG"
            if key in idx_map:
                grad[idx_map[key]] += es * total_deriv
            key = "KS_QUEENLESS_REDUCTION_EG"
            if key in idx_map:
                grad[idx_map[key]] += es * total_deriv

            # Constant
            mg_deriv = sign * (-2 * danger / D_MG) if danger > 0 else 0
            eg_deriv = sign * (-1.0 / D_EG) if danger > 0 else 0
            total_deriv = p * mg_deriv + (1-p) * eg_deriv
            key = "KS_CONSTANT_MG"
            if key in idx_map:
                grad[idx_map[key]] += es * total_deriv
            key = "KS_CONSTANT_EG"
            if key in idx_map:
                grad[idx_map[key]] += es * total_deriv

            # Divisor gradient
            if danger > 0:
                mg_deriv = sign * (danger ** 2) / (D_MG ** 2)
                eg_deriv = sign * danger / (D_EG ** 2)
                total_deriv = p * mg_deriv + (1-p) * eg_deriv
                key = "KS_DANGER_DIVISOR_MG"
                if key in idx_map:
                    grad[idx_map[key]] += es * total_deriv
                key = "KS_DANGER_DIVISOR_EG"
                if key in idx_map:
                    grad[idx_map[key]] += es * total_deriv

            # Centralization (EG only)
            cent_val = ks.get(f'{tag}_centralization', 0)
            eg_deriv = sign * cent_val if cent_val > 0 else 0
            total_deriv = (1-p) * eg_deriv
            key = "KING_CENTRALIZATION_EG"
            if key in idx_map:
                grad[idx_map[key]] += es * total_deriv

    return grad


# ============================================================
# Main
# ============================================================

def main():
    if len(sys.argv) < 3:
        print("Usage: python3 tools/tune_eval_final.py <train.epd> <val.epd> [--epochs N] [--lr R]")
        sys.exit(1)

    train_path = sys.argv[1]
    val_path = sys.argv[2]
    epochs = 200
    lr = 0.001
    batch_size = 16384

    for i in range(3, len(sys.argv)):
        if sys.argv[i] == '--epochs': epochs = int(sys.argv[i+1])
        if sys.argv[i] == '--lr': lr = float(sys.argv[i+1])

    print("Loading params...")
    params = load_params()
    entries = build_entries(params)
    idx_map = {e[0]: i for i, e in enumerate(entries)}
    N = len(entries)
    print(f"Parameters: {N}")

    # Load data (use subset for speed)
    print(f"Loading {train_path}...")
    positions = []
    with open(train_path) as f:
        for line in f:
            line = line.strip()
            if not line: continue
            parts = line.split()
            if len(parts) < 7: continue
            fen = " ".join(parts[:6])
            rs = parts[-1].replace("[","").replace("]","").replace('"',"")
            try:
                r = float(rs)
                if r < 0 or r > 1: continue
            except ValueError: continue
            positions.append((fen, r))
            if len(positions) >= 200000:
                break
    n_pos = len(positions)
    print(f"Training positions: {n_pos}")

    # Extract features
    print("Extracting features...")
    t0 = time.time()
    X_mg = np.zeros((n_pos, N), dtype=np.float32)
    X_eg = np.zeros((n_pos, N), dtype=np.float32)
    Y = np.zeros(n_pos, dtype=np.float32)
    phase = np.zeros(n_pos, dtype=np.float32)
    ks_data = []

    for i, (fen, result) in enumerate(positions):
        board = chess.Board(fen)
        mgv, egv, ks_info = extract_all_features(board, entries, idx_map)
        X_mg[i] = mgv
        X_eg[i] = egv
        Y[i] = result
        ks_data.append(ks_info)

        # Phase
        w_mat = (bb_pop(board.pieces(chess.KNIGHT, chess.WHITE)) * 387 +
                 bb_pop(board.pieces(chess.BISHOP, chess.WHITE)) * 410 +
                 bb_pop(board.pieces(chess.ROOK, chess.WHITE)) * 563 +
                 bb_pop(board.pieces(chess.QUEEN, chess.WHITE)) * 1111)
        b_mat = (bb_pop(board.pieces(chess.KNIGHT, chess.BLACK)) * 387 +
                 bb_pop(board.pieces(chess.BISHOP, chess.BLACK)) * 410 +
                 bb_pop(board.pieces(chess.ROOK, chess.BLACK)) * 563 +
                 bb_pop(board.pieces(chess.QUEEN, chess.BLACK)) * 1111)
        phase[i] = min((w_mat + b_mat) * 256 / (2*(2*387+2*410+2*563+1111)), 256)

        if (i+1) % 50000 == 0:
            print(f"  {i+1}/{n_pos} ({time.time()-t0:.1f}s)")

    print(f"Features extracted in {time.time()-t0:.1f}s")

    # Adam state
    theta = np.array([e[1] for e in entries], dtype=np.float64)
    m = np.zeros(N, dtype=np.float64)
    v = np.zeros(N, dtype=np.float64)
    beta1, beta2, eps = 0.9, 0.999, 1e-8

    n_batches = (n_pos + batch_size - 1) // batch_size
    indices = np.arange(n_pos)

    best_val_loss = float('inf')
    best_theta = theta.copy()

    print(f"\nTuning {N} params for {epochs} epochs, lr={lr}")
    for epoch in range(epochs):
        np.random.shuffle(indices)
        total_loss = 0.0

        for batch_start in range(0, n_pos, batch_size):
            batch_idx = indices[batch_start:batch_start + batch_size]
            if len(batch_idx) == 0: continue

            Xm = X_mg[batch_idx]
            Xe = X_eg[batch_idx]
            y = Y[batch_idx]
            p = phase[batch_idx]
            p_frac = p / 256.0
            batch_ks = [ks_data[i] for i in batch_idx]

            # Forward pass with correct quadratic king safety
            eval_score, _, _, _, _ = compute_true_eval(
                theta, entries, idx_map, Xm, Xe, batch_ks, p
            )

            # Loss
            pred = np.array([sigmoid(e, K=1.0) for e in eval_score])
            error = pred - y
            loss = np.mean(error ** 2)

            # Gradient
            # σ'(x) = K/100 * σ(x) * (1 - σ(x))
            K = 1.0
            sig_deriv = K / 100.0 * pred * (1.0 - pred)
            # ∂L/∂eval = 2 * error * σ'
            error_scale = 2 * error * sig_deriv  # shape: (batch,)

            # Linear gradient: ∂eval/∂θ_j = mg_feat × p + eg_feat × (1-p)
            grad = np.zeros(N, dtype=np.float64)
            for i_in_batch, pos_i in enumerate(batch_idx):
                es = error_scale[i_in_batch]
                pi = p_frac[i_in_batch]
                grad += es * pi * X_mg[pos_i]
                grad += es * (1.0 - pi) * X_eg[pos_i]

            # Zero out linear gradient for quadratic KS params
            # These go through danger²/D and get their true gradient from chain rule
            ks_quadratic_patterns = [
                'KS_ATTACK_', 'KS_CHECK_', 'KS_DANGER_DIVISOR_',
                'KS_OPEN_FILE_', 'KS_QUEENLESS_REDUCTION_', 'KS_CONSTANT_'
            ]
            for key in idx_map:
                for pat in ks_quadratic_patterns:
                    if key.startswith(pat):
                        grad[idx_map[key]] = 0.0
                        break

            # Add correct quadratic king safety gradient
            ks_grad = compute_ks_gradient(
                theta, entries, idx_map, ks_data, phase,
                batch_idx, error_scale, p_frac
            )
            grad += ks_grad

            # Adam update
            m = beta1 * m + (1 - beta1) * grad
            v = beta2 * v + (1 - beta2) * (grad ** 2)
            m_hat = m / (1 - beta1 ** (epoch + 1))
            v_hat = v / (1 - beta2 ** (epoch + 1))
            theta -= lr * m_hat / (np.sqrt(v_hat) + eps)

            # Clamp piece values to positive
            for name in ["PAWN_MG","PAWN_EG","KNIGHT_MG","KNIGHT_EG",
                         "BISHOP_MG","BISHOP_EG","ROOK_MG","ROOK_EG",
                         "QUEEN_MG","QUEEN_EG"]:
                if name in idx_map:
                    i = idx_map[name]
                    theta[i] = max(theta[i], 10.0)

            # Clamp divisor to positive
            for name in ["KS_DANGER_DIVISOR_MG", "KS_DANGER_DIVISOR_EG"]:
                if name in idx_map:
                    i = idx_map[name]
                    theta[i] = max(theta[i], 1.0)

            # Clamp TEMPO to reasonable range
            if "TEMPO_BONUS" in idx_map:
                i = idx_map["TEMPO_BONUS"]
                theta[i] = max(theta[i], 0.0)

            total_loss += loss * len(batch_idx)

        avg_loss = total_loss / n_pos

        if (epoch + 1) % 10 == 0:
            # Validation on last 10K
            val_n = min(10000, n_pos)
            val_eval, _, _, _, _ = compute_true_eval(
                theta, entries, idx_map,
                X_mg[-val_n:], X_eg[-val_n:],
                [ks_data[i] for i in range(n_pos - val_n, n_pos)],
                phase[-val_n:]
            )
            val_pred = np.array([sigmoid(e, K=1.0) for e in val_eval])
            val_loss = np.mean((val_pred - Y[-val_n:]) ** 2)

            pmg = theta[idx_map['PAWN_MG']]
            kmg = theta[idx_map['KNIGHT_MG']]
            print(f"Epoch {epoch+1}: train_loss={avg_loss:.6f} val_loss={val_loss:.6f} "
                  f"PAWN={pmg:.0f} KNIGHT={kmg:.0f}")

            if val_loss < best_val_loss:
                best_val_loss = val_loss
                best_theta = theta.copy()

    # Save results
    theta = best_theta
    print(f"\nBest val loss: {best_val_loss:.6f}")

    result = {}
    with open(ROOT / "params_best.json") as f:
        template = json.load(f)
    i = 0
    for key in sorted(template.keys()):
        val = template[key]
        if isinstance(val, list):
            arr = []
            for j in range(len(val)):
                arr.append(int(round(theta[i + j])))
            result[key] = arr
            i += len(val)
        else:
            result[key] = int(round(theta[i]))
            i += 1

    out_path = ROOT / "params_tuned.json"
    with open(out_path, 'w') as f:
        json.dump(result, f)
    print(f"Saved to {out_path}")

    print(f"\nKey values:")
    for k in ['PAWN_MG','KNIGHT_MG','BISHOP_MG','ROOK_MG','QUEEN_MG','TEMPO_BONUS',
              'KS_ATTACK_KNIGHT','KS_DANGER_DIVISOR_MG','THREAT_BY_MINOR_MG']:
        print(f"  {k}: {result[k]}")

if __name__ == "__main__":
    main()
