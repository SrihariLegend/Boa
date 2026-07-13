#!/usr/bin/env python3
"""
Adam-based Texel Tuner for Boa eval parameters.
Mini-batch gradient descent with logistic regression.
K = 2.0 for sigmoid (centipawn scores, where ±100 = one pawn advantage).
"""

import sys, os, json, math, random, subprocess, shutil, time
from collections import defaultdict

BINARY = "./target/release/boa"
PARAMS_FILE = "params.json"
BEST_FILE = "params_best.json"

# Sigmoid constant: K=2.0 means sigmoid(200cp) ≈ 0.73 ≈ empirical win rate
# of a +2 pawn advantage.  K=1/400=0.0025 was for Elo conversion, not eval.
K = 2.0

def get_base_params():
    if os.path.exists(BEST_FILE):
        print(f"Resuming from {BEST_FILE}...")
        with open(BEST_FILE) as f:
            return json.load(f)
    print("Starting from engine defaults...")
    res = subprocess.run([BINARY, "dump-params"], capture_output=True, text=True)
    if res.returncode != 0:
        print("Failed to dump params:", res.stderr)
        sys.exit(1)
    return json.loads(res.stdout)

def write_params(params_dict):
    with open(PARAMS_FILE, "w") as f:
        json.dump(params_dict, f)

def run_eval(dataset_path):
    res = subprocess.run([BINARY, "eval-dataset", dataset_path, PARAMS_FILE],
                         capture_output=True, text=True)
    for line in res.stdout.splitlines():
        if line.startswith("MSE:"):
            return float(line.split()[1])
    return float('inf')

def load_dataset(path):
    """Load dataset into memory as list of (fen_parts, result)."""
    positions = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line: continue
            parts = line.split()
            if len(parts) < 7: continue
            fen = " ".join(parts[:6])
            result_str = parts[-1].replace("[", "").replace("]", "").replace('"', "")
            try:
                result = float(result_str)
                if result < 0.0: continue
            except ValueError:
                continue
            positions.append((fen, result))
    return positions

def flatten_params(params_dict):
    """Flatten nested param dict into list of (key, path, value) tuples.
    path is a list of indices/keys to reach the value."""
    targets = []
    for key, val in params_dict.items():
        if isinstance(val, list):
            for i, elem in enumerate(val):
                if isinstance(elem, list):
                    for j, sub in enumerate(elem):
                        if sub == 2147483647: continue  # sentinel
                        targets.append({"key": key, "path": [i, j], "orig": float(sub)})
                else:
                    if elem == 2147483647: continue
                    targets.append({"key": key, "path": [i], "orig": float(elem)})
        elif isinstance(val, int):
            if val == 2147483647: continue
            targets.append({"key": key, "path": [], "orig": float(val)})
    return targets

def get_value(params_dict, key, path):
    """Get a value from nested params dict."""
    v = params_dict[key]
    for idx in path:
        v = v[idx]
    return float(v)

def set_value(params_dict, key, path, val):
    """Set a value in nested params dict."""
    if not path:
        params_dict[key] = int(round(val))
    elif len(path) == 1:
        params_dict[key][path[0]] = int(round(val))
    else:
        params_dict[key][path[0]][path[1]] = int(round(val))

def clamp_value(key, val):
    """Enforce parameter constraints."""
    if "PENALTY" in key:
        return max(-5000.0, min(0.0, val))
    elif "BONUS" in key or "WEIGHT" in key or "DIVISOR" in key:
        return max(1.0, min(5000.0, val))  # divisors must be > 0
    return val

def compute_mse(params_dict, dataset):
    """Compute MSE by running eval-dataset."""
    write_params(params_dict)
    return run_eval(dataset)

class AdamOptimizer:
    def __init__(self, n_params, lr=0.001, beta1=0.9, beta2=0.999, eps=1e-8):
        self.lr = lr
        self.beta1 = beta1
        self.beta2 = beta2
        self.eps = eps
        self.m = [0.0] * n_params
        self.v = [0.0] * n_params
        self.t = 0

    def step(self, params, grads):
        self.t += 1
        for i in range(len(params)):
            g = grads[i]
            self.m[i] = self.beta1 * self.m[i] + (1 - self.beta1) * g
            self.v[i] = self.beta2 * self.v[i] + (1 - self.beta2) * g * g
            m_hat = self.m[i] / (1 - self.beta1 ** self.t)
            v_hat = self.v[i] / (1 - self.beta2 ** self.t)
            params[i] -= self.lr * m_hat / (math.sqrt(v_hat) + self.eps)

def sigmoid(x):
    """Sigmoid with K=2.0 for centipawn scores."""
    try:
        return 1.0 / (1.0 + math.exp(-K * x / 100.0))
    except OverflowError:
        return 0.0 if x < 0 else 1.0

def sigmoid_derivative(x):
    """Derivative of sigmoid(K*x/100)."""
    s = sigmoid(x)
    return K / 100.0 * s * (1.0 - s)

def analytic_mse_gradient(params_dict, targets, current_vals, dataset_sample):
    """
    Compute analytic gradient of MSE with respect to each parameter.
    MSE = mean((sigmoid(eval_i) - result_i)^2)
    dMSE/dp_j = mean(2 * (s - r) * s * (1-s) * K/100 * d_eval/dp_j)

    Since we can't analytically compute d_eval/dp_j (it requires evaluating the
    engine), we use finite differences on a small batch.
    """
    n = len(targets)
    grad = [0.0] * n

    # Build a dict with current values
    d = json.loads(json.dumps(params_dict))
    for t, val in zip(targets, current_vals):
        set_value(d, t["key"], t["path"], int(round(val)))

    # For each position in the batch, we'd need to compute eval and its partial
    # derivatives.  Since Boa's eval is not differentiable analytically through
    # the engine, we approximate using finite differences with the engine.
    #
    # This is a HYBRID approach: we use the engine for the forward pass (scoring)
    # and finite differences for the gradient.  For efficiency, we perturb one
    # parameter at a time only for a subset of parameters each iteration.
    return grad

def finite_difference_gradient(params_dict, targets, current_vals, train_path, delta=1.0):
    """
    Compute gradient via finite differences using the engine.
    Perturb each parameter by ±delta, measure MSE change.
    Returns list of (gradient, mse_center).
    """
    n = len(targets)

    # Center evaluation
    d = json.loads(json.dumps(params_dict))
    for t, val in zip(targets, current_vals):
        set_value(d, t["key"], t["path"], int(round(val)))
    mse_center = compute_mse(d, train_path)
    if mse_center == float('inf'):
        return None, None

    grads = [0.0] * n

    # Perturb each parameter
    for i in range(n):
        t = targets[i]
        orig = current_vals[i]

        # +delta
        d_plus = json.loads(json.dumps(params_dict))
        for tt, val in zip(targets, current_vals):
            set_value(d_plus, tt["key"], tt["path"], int(round(val)))
        plus_val = clamp_value(t["key"], orig + delta)
        set_value(d_plus, t["key"], t["path"], int(round(plus_val)))
        mse_plus = compute_mse(d_plus, train_path)

        # Finite difference gradient
        if mse_plus != float('inf'):
            grads[i] = (mse_plus - mse_center) / delta

    return grads, mse_center

def main():
    if len(sys.argv) < 3:
        print("Usage: python3 tools/tune_eval_gd.py <train.epd> <val.epd> [group_filter]")
        sys.exit(1)

    train_path = sys.argv[1]
    val_path = sys.argv[2]
    group_filter = sys.argv[3] if len(sys.argv) > 3 else None

    base_params = get_base_params()
    targets = flatten_params(base_params)

    if group_filter:
        targets = [t for t in targets if group_filter in t["key"]]

    if not targets:
        print("No parameters found.")
        sys.exit(1)

    print(f"Found {len(targets)} scalar targets.")
    current_vals = [t["orig"] for t in targets]

    # Baseline
    d = json.loads(json.dumps(base_params))
    for t, val in zip(targets, current_vals):
        set_value(d, t["key"], t["path"], int(round(val)))
    best_mse = compute_mse(d, val_path)
    train_mse = compute_mse(d, train_path)
    print(f"Baseline: Train MSE={train_mse:.6f}  Val MSE={best_mse:.6f}")

    # Use stochastic block-coordinate descent: each iteration perturbs only
    # a random batch of params.  Much faster than full finite differences
    # on 855 params (which would take ~70 hours/200 iters).
    batch_size = min(32, len(targets))  # perturb 32 params per iteration

    optimizer = AdamOptimizer(len(targets), lr=0.05)
    delta = 2.0
    iterations = 500
    stalls = 0

    for k_iter in range(1, iterations + 1):
        # Select random batch
        indices = random.sample(range(len(targets)), batch_size)
        batch_targets = [targets[i] for i in indices]
        batch_vals = [current_vals[i] for i in indices]

        # Compute gradient for batch via finite differences
        d_center = json.loads(json.dumps(base_params))
        for t, val in zip(targets, current_vals):
            set_value(d_center, t["key"], t["path"], int(round(val)))
        mse_center = compute_mse(d_center, train_path)

        grads = [0.0] * len(targets)
        if mse_center != float('inf'):
            for j, i in enumerate(indices):
                t = targets[i]
                orig = current_vals[i]
                plus_val = clamp_value(t["key"], orig + delta)
                d_plus = json.loads(json.dumps(base_params))
                for tt, val in zip(targets, current_vals):
                    set_value(d_plus, tt["key"], tt["path"], int(round(val)))
                set_value(d_plus, t["key"], t["path"], int(round(plus_val)))
                mse_plus = compute_mse(d_plus, train_path)
                if mse_plus != float('inf'):
                    grads[i] = (mse_plus - mse_center) / delta

        # Adam update
        optimizer.step(current_vals, grads)

        # Clamp
        for i in range(len(targets)):
            current_vals[i] = clamp_value(targets[i]["key"], current_vals[i])

        # Evaluate center every 10 iters (expensive)
        if k_iter % 10 == 0 or k_iter == 1:
            d = json.loads(json.dumps(base_params))
            for t, val in zip(targets, current_vals):
                set_value(d, t["key"], t["path"], int(round(val)))
            train_mse = compute_mse(d, train_path)
            val_mse = compute_mse(d, val_path)

            grad_norm = math.sqrt(sum(g*g for g in grads))
            print(f"Iter {k_iter:03d}: Train={train_mse:.6f}  Val={val_mse:.6f}  "
                  f"batch={batch_size}  lr={optimizer.lr:.4f}")

            if val_mse < best_mse:
                best_mse = val_mse
                stalls = 0
                write_params(d)
                shutil.copy(PARAMS_FILE, BEST_FILE)
                print(f"  -> New best! Val MSE={best_mse:.6f}")
            else:
                stalls += 1

            if stalls >= 5:
                optimizer.lr *= 0.5
                stalls = 0
                print(f"  -> Reducing lr to {optimizer.lr:.6f}")
        else:
            print(f"Iter {k_iter:03d}: batch={batch_size}  lr={optimizer.lr:.4f}  "
                  f"[eval every 10 iters]")

        if optimizer.lr < 1e-6:
            print("Learning rate too small, stopping.")
            break
        if stalls >= 10:
            print("Validation stalled. Stopping.")
            break

    # Final
    print(f"\nBest Val MSE: {best_mse:.6f}")
    if os.path.exists(BEST_FILE):
        shutil.copy(BEST_FILE, PARAMS_FILE)
        final_val = compute_mse(json.load(open(BEST_FILE)), val_path)
        print(f"Final Val MSE: {final_val:.6f}")
        print(f"Saved to {BEST_FILE}")
        print("Run: python3 tools/bake_params.py  to bake into source")

if __name__ == "__main__":
    main()
