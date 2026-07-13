#!/usr/bin/env python3
"""
SPSA-based Eval Tuner for Boa.
Runs dynamically without recompiling.
"""

import sys
import os
import json
import random
import subprocess
import shutil

BINARY = "./target/release/boa"
PARAMS_FILE = "params.json"

def get_base_params():
    if os.path.exists("params_best.json"):
        print("Resuming from params_best.json...")
        with open("params_best.json", "r") as f:
            return json.load(f)
            
    print("Starting from engine defaults...")
    res = subprocess.run([BINARY, "dump-params"], capture_output=True, text=True)
    if res.returncode != 0:
        print("Failed to dump params.")
        sys.exit(1)
    return json.loads(res.stdout)

def write_params(params_dict):
    with open(PARAMS_FILE, "w") as f:
        json.dump(params_dict, f)

def run_eval(dataset_path):
    res = subprocess.run([BINARY, "eval-dataset", dataset_path, PARAMS_FILE], capture_output=True, text=True)
    for line in res.stdout.splitlines():
        if line.startswith("MSE:"):
            return float(line.split()[1])
    return float('inf')

def clamp_value(key, val):
    # Enforce basic constraints
    if "PENALTY" in key:
        return min(0, int(round(val)))
    elif "BONUS" in key or "WEIGHT" in key:
        return max(0, int(round(val)))
    return int(round(val))

def build_param_dict(base_params, targets, float_vals):
    d = json.loads(json.dumps(base_params)) # deep copy
    
    for t, val in zip(targets, float_vals):
        key, idx = t["key"], t["idx"]
        cval = clamp_value(key, val)
        if idx is None:
            d[key] = cval
        elif isinstance(idx, tuple):
            d[key][idx[0]][idx[1]] = cval
        else:
            d[key][idx] = cval
            
    return d

def main():
    if len(sys.argv) < 3:
        print("Usage: python3 tools/tune_eval.py <train.epd> <val.epd> [group_filter]")
        sys.exit(1)
        
    train_dataset = sys.argv[1]
    val_dataset = sys.argv[2]
    group_filter = sys.argv[3] if len(sys.argv) > 3 else None
    
    base_params = get_base_params()
    
    targets = []
    for k, v in base_params.items():
        if group_filter and group_filter not in k:
            continue
            
        if isinstance(v, list):
            for i, val in enumerate(v):
                if isinstance(val, list):
                    for j, subval in enumerate(val):
                        if subval == 2147483647:
                            continue
                        targets.append({"key": k, "idx": (i, j), "orig": subval})
                else:
                    if val == 2147483647:
                        continue
                    targets.append({"key": k, "idx": i, "orig": val})
        elif isinstance(v, int):
            if v == 2147483647:
                continue
            targets.append({"key": k, "idx": None, "orig": v})
            
    if not targets:
        print("No parameters found matching the filter.", flush=True)
        sys.exit(1)
        
    print(f"Found {len(targets)} scalar targets for tuning.", flush=True)
    
    # Baseline
    write_params(base_params)
    best_val_mse = run_eval(val_dataset)
    train_mse = run_eval(train_dataset)
    print(f"Baseline -> Train MSE: {train_mse:.6f} | Val MSE: {best_val_mse:.6f}", flush=True)
    
    c_base = 2.0
    a_base = 2500.0
    A = 10.0
    alpha = 0.602
    gamma = 0.101
    
    current_vals = [t["orig"] for t in targets]
    best_vals = list(current_vals)
    
    iterations = 200
    stalls = 0
    
    try:
        for k_iter in range(1, iterations + 1):
            ak = a_base / ((k_iter + A) ** alpha)
            ck = c_base / (k_iter ** gamma)
            
            deltas = [random.choice([-1, 1]) for _ in targets]
            
            # +ck
            plus_vals = [current_vals[i] + ck * deltas[i] for i in range(len(targets))]
            write_params(build_param_dict(base_params, targets, plus_vals))
            mse_plus = run_eval(train_dataset)
            
            # -ck
            minus_vals = [current_vals[i] - ck * deltas[i] for i in range(len(targets))]
            write_params(build_param_dict(base_params, targets, minus_vals))
            mse_minus = run_eval(train_dataset)
            
            # Gradient
            grad_mult = (mse_plus - mse_minus) / (2.0 * ck)
            for i in range(len(targets)):
                grad = grad_mult * deltas[i]
                new_val = current_vals[i] - ak * grad

                # Hard bounds to prevent explosion
                import math
                if not math.isfinite(new_val):
                    continue  # skip this param, keep current value
                new_val = max(-2000.0, min(2000.0, new_val))

                # Semantic clamp
                key = targets[i]["key"]
                if "PENALTY" in key:
                    new_val = min(0.0, new_val)
                elif "BONUS" in key or "WEIGHT" in key:
                    new_val = max(0.0, new_val)

                current_vals[i] = new_val
                    
            # Eval center
            write_params(build_param_dict(base_params, targets, current_vals))
            train_mse = run_eval(train_dataset)
            val_mse = run_eval(val_dataset)
            
            print(f"Iter {k_iter:03d} | Train: {train_mse:.6f} | Val: {val_mse:.6f} | step={ak:.2f}", flush=True)
            
            if val_mse < best_val_mse:
                best_val_mse = val_mse
                best_vals = list(current_vals)
                stalls = 0
                shutil.copy(PARAMS_FILE, "params_best.json")
            else:
                stalls += 1
                
            if stalls >= 15:
                print("Validation MSE stalled for 15 iterations. Early stopping!", flush=True)
                break
                
    except KeyboardInterrupt:
        print("\nTuning interrupted by user.", flush=True)
        
    print("\nBest parameters saved to params_best.json.", flush=True)
    if os.path.exists("params_best.json"):
        shutil.copy("params_best.json", PARAMS_FILE)
        final_val = run_eval(val_dataset)
        print(f"Final Validation MSE: {final_val:.6f}", flush=True)
    
if __name__ == "__main__":
    main()
