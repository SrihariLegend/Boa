import sys, os, re, glob, optuna, subprocess, argparse, concurrent.futures, multiprocessing, tempfile, shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STS_DIR = os.path.expanduser("~/dev/experiments/match-manager/STS/")
BINARY_NAME = "boa"

parser = argparse.ArgumentParser(description="Tune Boa's Search parameters using STS (Multi-Core).")
parser.add_argument("--trials", type=int, default=10000, help="Number of trials to run")
parser.add_argument("--cores", type=int, default=max(1, multiprocessing.cpu_count() - 2), help="Number of cores")
args = parser.parse_args()

optuna.logging.set_verbosity(optuna.logging.WARNING)

STS_FILES = sorted(glob.glob(os.path.join(STS_DIR, "*.epd")))
DEPTH = 10 

def parse_sts_file(filepath):
    positions = []
    with open(filepath, 'r') as f:
        for line in f:
            line = line.strip()
            if not line: continue
            parts = line.split(" bm ")
            if len(parts) < 2: continue
            fen = parts[0].strip()
            c0_match = re.search(r'c0\s+"([^"]+)"', line)
            scores = {}
            if c0_match:
                for move_score in c0_match.group(1).split(','):
                    if '=' in move_score:
                        m, pts = move_score.split('=')
                        scores[m.strip().replace('+','').replace('#','')] = int(pts.strip())
            positions.append((fen, scores))
    return positions

ALL_POSITIONS = []
for f in STS_FILES: ALL_POSITIONS.extend(parse_sts_file(f))
TRIAL_POSITIONS = ALL_POSITIONS
MAX_SCORE = 10 * len(TRIAL_POSITIONS)

def patch_constant(content, name, type_str, new_val):
    pattern = r"(pub\(in crate::search\) const " + name + r":\s*" + type_str + r"\s*=\s*)[0-9._]+;"
    rep = rf"\g<1>{new_val:.2f};" if type_str == "f64" else rf"\g<1>{int(new_val)};"
    return re.sub(pattern, rep, content)

def evaluate_chunk(positions_chunk, binary_path):
    p = subprocess.Popen([binary_path], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    chunk_score, chunk_nodes = 0, 0
    for fen, scores in positions_chunk:
        p.stdin.write(f"position fen {fen}\ngo depth {DEPTH}\n")
        p.stdin.flush()
        nodes, best_uci = 0, None
        while True:
            line = p.stdout.readline()
            if not line: break
            line = line.strip()
            if line.startswith("info depth"):
                match = re.search(r'nodes\s+(\d+)', line)
                if match: nodes = int(match.group(1))
            if line.startswith("bestmove"):
                parts = line.split()
                if len(parts) >= 2: best_uci = parts[1]
                break
        chunk_nodes += nodes
        if best_uci:
            target_sq = best_uci[2:4] if len(best_uci) >= 4 else best_uci
            move_points = max([pts for sm, pts in scores.items() if target_sq in sm], default=0)
            chunk_score += move_points
    p.terminate()
    return chunk_score, chunk_nodes

def objective(trial):
    temp_dir = tempfile.mkdtemp(prefix=f"boa_trial_{trial.number}_")
    try:
        shutil.copytree(os.path.join(ROOT, "src"), os.path.join(temp_dir, "src"))
        shutil.copy2(os.path.join(ROOT, "Cargo.toml"), temp_dir)
        if os.path.exists(os.path.join(ROOT, "Cargo.lock")): shutil.copy2(os.path.join(ROOT, "Cargo.lock"), temp_dir)
        const_file = os.path.join(temp_dir, "src", "search", "constants.rs")
        bin_path = os.path.join(temp_dir, "target", "release", BINARY_NAME)
        
        with open(const_file, "r") as f: content = f.read()
        
        # Reduced subset for stability
        c = patch_constant(content, "LMR_LOG_DIVISOR", "f64", trial.suggest_float("LMR_LOG_DIVISOR", 1.5, 3.0))
        c = patch_constant(c, "LMR_MIN_DEPTH", "i32", trial.suggest_int("LMR_MIN_DEPTH", 2, 5))
        c = patch_constant(c, "LMR_FULL_DEPTH_MOVES", "usize", trial.suggest_int("LMR_FULL_DEPTH_MOVES", 2, 6))
        c = patch_constant(c, "RFP_MARGIN_PER_DEPTH", "i32", trial.suggest_int("RFP_MARGIN_PER_DEPTH", 40, 120))
        c = patch_constant(c, "FFP_MARGIN_PER_DEPTH", "i32", trial.suggest_int("FFP_MARGIN_PER_DEPTH", 40, 120))
        
        with open(const_file, "w") as f: f.write(c)
        subprocess.run(["cargo", "build", "--release"], cwd=temp_dir, capture_output=True)
        
        workers = args.cores
        chunk_size = len(TRIAL_POSITIONS) // workers + 1
        chunks = [TRIAL_POSITIONS[i:i + chunk_size] for i in range(0, len(TRIAL_POSITIONS), chunk_size)]
        total_score, total_nodes = 0, 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
            futures = [executor.submit(evaluate_chunk, chunk, bin_path) for chunk in chunks]
            for f in concurrent.futures.as_completed(futures):
                s, n = f.result()
                total_score += s; total_nodes += n
                
        loss = ((MAX_SCORE - total_score) * 1000000) + total_nodes
        trial.set_user_attr("score", total_score); trial.set_user_attr("nodes", total_nodes)
        return loss
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)

def callback(study, trial):
    score = trial.user_attrs.get("score", 0)
    print(f"Trial {trial.number} | Score {score} | Nodes {trial.user_attrs.get('nodes', 0)}")

if __name__ == "__main__":
    study = optuna.create_study(storage="sqlite:///sts_tune.db", study_name="sts_tune", load_if_exists=True)
    study.optimize(objective, n_trials=args.trials, callbacks=[callback])
