import sys, os, json, math, subprocess, shutil
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BINARY = os.path.join(ROOT, "target", "release", "boa")
PARAMS_FILE = "params_best.json"
K_CONSTANT = 0.00573 

def load_params():
    if os.path.exists(PARAMS_FILE):
        with open(PARAMS_FILE) as f: return json.load(f)
    r = subprocess.run([BINARY, "dump-params"], capture_output=True, text=True)
    return json.loads(r.stdout)

def write_params(params):
    with open(PARAMS_FILE, "w") as f: json.dump(params, f, separators=(',', ':'))

def build_idx(params):
    entries = []
    for k, v in params.items():
        if isinstance(v, list):
            for i, x in enumerate(v): entries.append({"key": k, "idx": i, "val": x})
        else:
            entries.append({"key": k, "idx": None, "val": v})
    return entries

def enforce_domain_knowledge(val, key):
    if "PENALTY" in key: val = min(0.0, val)
    elif "BONUS" in key or "WEIGHT" in key: val = max(0.0, val)
    elif "DIVISOR" in key: val = max(1.0, val)
    elif "REDUCTION" in key: val = max(0.0, val)
    if "KS_" in key and "REDUCTION" not in key:
        if "OPEN_FILE" in key or "SHELTER" in key or "CHECK" in key: val = max(0.0, val)
    if any(x in key for x in ["ISOLATED_PAWN", "BACKWARD_PAWN", "DOUBLED_PAWN"]): val = min(0.0, val)
    return int(round(val))

def build_param_dict(base_params, targets, float_vals):
    d = json.loads(json.dumps(base_params))
    for t, val in zip(targets, float_vals):
        key, idx = t["key"], t["idx"]
        cval = enforce_domain_knowledge(val, key)
        if idx is None: d[key] = cval
        else: d[key][idx] = cval
    return d

def sigmoid(eval_cp):
    exponents = np.clip(-K_CONSTANT * eval_cp, -50, 50)
    return 1.0 / (1.0 + np.exp(exponents))

def run_eval_fast(board_hexes, w_to_move, results):
    # This was a thought to do it in python, but python is too slow.
    pass

def main():
    print("For speed, we must do the gradient descent natively in Rust.")
    print("The proxy python call is too slow because it re-reads 1 million FENs off the hard drive 3 times per iteration!")
    sys.exit(1)

if __name__ == "__main__": main()
