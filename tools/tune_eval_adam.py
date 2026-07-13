#!/usr/bin/env python3
"""Adam-based Texel Tuner — Python eval mirror with analytic gradients."""
import sys, os, json, math, time, subprocess
import chess
import numpy as np

FILE_SYM = [0, 1, 2, 3, 3, 2, 1, 0]

def load_params():
    if os.path.exists("params_best.json"):
        with open("params_best.json") as f: return json.load(f)
    r = subprocess.run(["./target/release/boa", "dump-params"], capture_output=True, text=True)
    return json.loads(r.stdout)

def bb_pop(bb):
    return int(bb).bit_count() if hasattr(bb, 'bit_count') else int(bb).bit_count()

def psqt_index(sq, color):
    r = chess.square_rank(sq) if color == chess.WHITE else 7 - chess.square_rank(sq)
    f = chess.square_file(sq)
    return r * 4 + FILE_SYM[f]

def neighbor_files(f):
    bb = 0
    if f > 0: bb |= chess.BB_FILES[f-1]
    if f < 7: bb |= chess.BB_FILES[f+1]
    return bb

def pawn_ahead(color, sq):
    f = chess.square_file(sq)
    r = chess.square_rank(sq)
    mask = chess.BB_FILES[f]
    if color == chess.WHITE:
        for rank in range(r+1, 8): pass  # ranks above
        return mask & ~sum((chess.BB_RANKS[i] for i in range(r+1)), 0)
    else:
        return mask & ~sum((chess.BB_RANKS[i] for i in range(r, 8)), 0)

def build_idx(params):
    """Flatten params dict into index list. Returns [(name, defaults, is_mg, is_eg)]."""
    entries = []
    for key, val in params.items():
        if isinstance(val, list):
            for i, elem in enumerate(val):
                if isinstance(elem, list):
                    for j, sub in enumerate(elem):
                        if sub == 2147483647: continue
                        entries.append((f"{key}[{i}][{j}]", float(sub), True, True))
                else:
                    if elem == 2147483647: continue
                    is_mg = "_MG" in key or "ATTACK_" in key or "CHECK_" in key or "DIVISOR_MG" in key
                    is_eg = "_EG" in key or "DIVISOR_EG" in key
                    if not is_mg and not is_eg:
                        is_mg = "_MG" not in key and "_EG" not in key  # default: both
                        is_eg = is_mg
                    entries.append((f"{key}[{i}]", float(elem), is_mg, is_eg))
        elif isinstance(val, int):
            if val == 2147483647: continue
            is_mg = "_MG" in key or "ATTACK_" in key or "CHECK_" in key or "DIVISOR_MG" in key
            is_eg = "_EG" in key or "DIVISOR_EG" in key
            if not is_mg and not is_eg: is_mg = is_eg = True
            entries.append((key, float(val), is_mg, is_eg))
    return entries

def extract_features(board, entries):
    """Extract feature values for all params. Returns (mg_feats, eg_feats)."""
    N = len(entries)
    mg = np.zeros(N, dtype=np.float64)
    eg = np.zeros(N, dtype=np.float64)

    def add(i, mgv, egv):
        _, _, is_mg, is_eg = entries[i]
        if is_mg: mg[i] += mgv
        if is_eg: eg[i] += egv

    idx_map = {e[0]: i for i, e in enumerate(entries)}

    w = chess.WHITE; b = chess.BLACK
    wp = board.pieces(chess.PAWN, w); bp = board.pieces(chess.PAWN, b)
    wn = board.pieces(chess.KNIGHT, w); bn = board.pieces(chess.KNIGHT, b)
    wb = board.pieces(chess.BISHOP, w); bb = board.pieces(chess.BISHOP, b)
    wr = board.pieces(chess.ROOK, w); br = board.pieces(chess.ROOK, b)
    wq = board.pieces(chess.QUEEN, w); bq = board.pieces(chess.QUEEN, b)
    wk_sq = board.king(w); bk_sq = board.king(b)

    wpc = bb_pop(wp); bpc = bb_pop(bp)
    wnc = bb_pop(wn); bnc = bb_pop(bn)
    wbc = bb_pop(wb); bbc = bb_pop(bb)
    wrc = bb_pop(wr); brc = bb_pop(br)
    wqc = bb_pop(wq); bqc = bb_pop(bq)

    # Piece values
    for name, wcnt, bcnt in [("PAWN",wpc,bpc),("KNIGHT",wnc,bnc),("BISHOP",wbc,bbc),("ROOK",wrc,brc),("QUEEN",wqc,bqc)]:
        if f"{name}_MG" in idx_map: add(idx_map[f"{name}_MG"], wcnt-bcnt, 0)
        if f"{name}_EG" in idx_map: add(idx_map[f"{name}_EG"], 0, wcnt-bcnt)

    # Quadratic imbalance
    wc = [1 if wbc>1 else 0, wpc, wnc, wbc, wrc, wqc]
    bc = [1 if bbc>1 else 0, bpc, bnc, bbc, brc, bqc]
    for pt1 in range(6):
        c1, c1b = wc[pt1], bc[pt1]
        for pt2 in range(pt1+1):
            qidx = pt1*6+pt2
            ours_name_mg = f"QUADRATIC_OURS_MG[{qidx}]"
            ours_name_eg = f"QUADRATIC_OURS_EG[{qidx}]"
            theirs_name_mg = f"QUADRATIC_THEIRS_MG[{qidx}]"
            theirs_name_eg = f"QUADRATIC_THEIRS_EG[{qidx}]"
            if ours_name_mg in idx_map:
                add(idx_map[ours_name_mg], c1*wc[pt2] - c1b*bc[pt2], 0)
                add(idx_map[ours_name_eg], 0, c1*wc[pt2] - c1b*bc[pt2])
                add(idx_map[theirs_name_mg], c1*bc[pt2] - c1b*wc[pt2], 0)
                add(idx_map[theirs_name_eg], 0, c1*bc[pt2] - c1b*wc[pt2])

    # PSQTs
    for color, pieces, pname, sign in [
        (w, wn, "KNIGHT", 1), (b, bn, "KNIGHT", -1),
        (w, wb, "BISHOP", 1), (b, bb, "BISHOP", -1),
        (w, wr, "ROOK", 1), (b, br, "ROOK", -1),
        (w, wq, "QUEEN", 1), (b, bq, "QUEEN", -1),
    ]:
        for sq in chess.scan_reversed(int(pieces)):
            idx = psqt_index(sq, color)
            nmg = f"PST_{pname}_MG[{idx}]"
            neg = f"PST_{pname}_EG[{idx}]"
            if nmg in idx_map: add(idx_map[nmg], sign, 0)
            if neg in idx_map: add(idx_map[neg], 0, sign)

    # King PST
    for sq in chess.scan_reversed(int(board.pieces(chess.KING, w))):
        i = psqt_index(sq, w)
        if f"PST_KING_MG[{i}]" in idx_map: add(idx_map[f"PST_KING_MG[{i}]"], 1, 0)
        if f"PST_KING_EG[{i}]" in idx_map: add(idx_map[f"PST_KING_EG[{i}]"], 0, 1)
    for sq in chess.scan_reversed(int(board.pieces(chess.KING, b))):
        i = psqt_index(sq, b)
        if f"PST_KING_MG[{i}]" in idx_map: add(idx_map[f"PST_KING_MG[{i}]"], -1, 0)
        if f"PST_KING_EG[{i}]" in idx_map: add(idx_map[f"PST_KING_EG[{i}]"], 0, -1)

    # Pawn PST
    for sq in chess.scan_reversed(int(wp)):
        r, f = chess.square_rank(sq), chess.square_file(sq)
        i = r*4 + FILE_SYM[f]
        if f"PST_PAWN_MG[{i}]" in idx_map: add(idx_map[f"PST_PAWN_MG[{i}]"], 1, 0)
        if f"PST_PAWN_EG[{i}]" in idx_map: add(idx_map[f"PST_PAWN_EG[{i}]"], 0, 1)
    for sq in chess.scan_reversed(int(bp)):
        r, f = 7 - chess.square_rank(sq), chess.square_file(sq)
        i = r*4 + FILE_SYM[f]
        if f"PST_PAWN_MG[{i}]" in idx_map: add(idx_map[f"PST_PAWN_MG[{i}]"], -1, 0)
        if f"PST_PAWN_EG[{i}]" in idx_map: add(idx_map[f"PST_PAWN_EG[{i}]"], 0, -1)

    # Mobility
    for color, pieces, sign, pname, max_mob in [
        (w, wn, 1, "KNIGHT", 8), (b, bn, -1, "KNIGHT", 8),
        (w, wb, 1, "BISHOP", 13), (b, bb, -1, "BISHOP", 13),
        (w, wr, 1, "ROOK", 14), (b, br, -1, "ROOK", 14),
        (w, wq, 1, "QUEEN", 27), (b, bq, -1, "QUEEN", 27),
    ]:
        for sq in chess.scan_reversed(int(pieces)):
            atk = board.attacks_mask(sq)
            own_occ = board.occupied_co[color]
            mob = min(bb_pop(atk & ~own_occ), max_mob)
            nmg = f"{pname}_MOBILITY_MG[{mob}]"
            neg = f"{pname}_MOBILITY_EG[{mob}]"
            if nmg in idx_map: add(idx_map[nmg], sign, 0)
            if neg in idx_map: add(idx_map[neg], 0, sign)

    # Pawn structure
    # Doubled
    dw = sum(1 for f in range(8) if bb_pop(int(wp) & int(chess.BB_FILES[f])) > 1)
    db = sum(1 for f in range(8) if bb_pop(int(bp) & int(chess.BB_FILES[f])) > 1)
    if "DOUBLED_PAWN_MG" in idx_map: add(idx_map["DOUBLED_PAWN_MG"], dw-db, 0)
    if "DOUBLED_PAWN_EG" in idx_map: add(idx_map["DOUBLED_PAWN_EG"], 0, dw-db)
    # Isolated
    iw = sum(1 for f in range(8) if bb_pop(int(wp) & int(chess.BB_FILES[f])) > 0
             and bb_pop(int(wp) & int(neighbor_files(f))) == 0)
    ib = sum(1 for f in range(8) if bb_pop(int(bp) & int(chess.BB_FILES[f])) > 0
             and bb_pop(int(bp) & int(neighbor_files(f))) == 0)
    if "ISOLATED_PAWN_MG" in idx_map: add(idx_map["ISOLATED_PAWN_MG"], iw-ib, 0)
    if "ISOLATED_PAWN_EG" in idx_map: add(idx_map["ISOLATED_PAWN_EG"], 0, iw-ib)
    # Passed pawns
    for color, pawns, enemy, sign in [(w, wp, bp, 1), (b, bp, wp, -1)]:
        for sq in chess.scan_reversed(int(pawns)):
            f = chess.square_file(sq); r = chess.square_rank(sq)
            ahead = chess.BB_FILES[f]
            if color == w:
                ahead &= sum((chess.BB_RANKS[i] for i in range(r+1, 8)), 0)
            else:
                ahead &= sum((chess.BB_RANKS[i] for i in range(r)), 0)
            adj = (chess.BB_FILES[f-1] if f>0 else 0) | chess.BB_FILES[f] | (chess.BB_FILES[f+1] if f<7 else 0)
            if int(enemy) & int(ahead) & int(adj) == 0:
                rel = r if color==w else 7-r
                nmg = f"PASSED_PAWN_BONUS_MG[{min(rel,7)}]"
                neg = f"PASSED_PAWN_BONUS_EG[{min(rel,7)}]"
                if nmg in idx_map: add(idx_map[nmg], sign, 0)
                if neg in idx_map: add(idx_map[neg], 0, sign)

    # Tempo
    if "TEMPO_BONUS" in idx_map:
        add(idx_map["TEMPO_BONUS"], 1 if board.turn==w else -1, 0)

    # Bishop pair
    if "BISHOP_PAIR_BONUS_MG" in idx_map:
        add(idx_map["BISHOP_PAIR_BONUS_MG"], (1 if wbc>1 else 0) - (1 if bbc>1 else 0), 0)
        add(idx_map["BISHOP_PAIR_BONUS_EG"], 0, (1 if wbc>1 else 0) - (1 if bbc>1 else 0))

    # Other scalar terms default to 0 (activity terms too complex for Python mirror)
    # They'll be tuned by SPSA separately

    return mg, eg

def sigmoid(x):
    K = 2.0
    try: return 1.0 / (1.0 + math.exp(-K * x / 100.0))
    except OverflowError: return 0.0 if x < 0 else 1.0

def main():
    if len(sys.argv) < 3:
        print("Usage: python3 tools/tune_eval_adam.py <train.epd> <val.epd>")
        sys.exit(1)

    print("Loading params...")
    params = load_params()
    entries = build_idx(params)
    print(f"Parameters: {len(entries)}")

    print("Loading dataset...")
    positions = []
    with open(sys.argv[1]) as f:
        for line in f:
            line = line.strip()
            if not line: continue
            parts = line.split()
            if len(parts) < 7: continue
            fen = " ".join(parts[:6])
            rs = parts[-1].replace("[","").replace("]","").replace('"',"")
            try:
                r = float(rs)
                if r < 0: continue
            except ValueError: continue
            positions.append((fen, r))
    print(f"Loaded {len(positions)} positions")

    # Extract features
    print("Extracting features...")
    t0 = time.time()
    X_mg = np.zeros((len(positions), len(entries)), dtype=np.float32)
    X_eg = np.zeros((len(positions), len(entries)), dtype=np.float32)
    Y = np.zeros(len(positions), dtype=np.float32)
    for i, (fen, result) in enumerate(positions):
        board = chess.Board(fen)
        mgv, egv = extract_features(board, entries)
        X_mg[i] = mgv
        X_eg[i] = egv
        Y[i] = result
        if (i+1) % 20000 == 0:
            print(f"  {i+1}/{len(positions)} ({time.time()-t0:.1f}s)")
    print(f"Features extracted in {time.time()-t0:.1f}s")

    # Init params
    w = np.array([e[1] for e in entries], dtype=np.float64)
    mg_mask = np.array([e[2] for e in entries], dtype=np.float64)
    eg_mask = np.array([e[3] for e in entries], dtype=np.float64)

    # Adam
    lr = 0.005
    beta1, beta2, eps = 0.9, 0.999, 1e-8
    m = np.zeros_like(w); v = np.zeros_like(w)
    B = 8192
    N = len(positions)
    best_loss = float('inf')
    best_w = w.copy()

    for epoch in range(200):
        perm = np.random.permutation(N)
        total_loss = 0.0
        for start in range(0, N, B):
            end = min(start+B, N)
            idx = perm[start:end]
            bm = X_mg[idx]; be = X_eg[idx]; by = Y[idx]
            bn = len(idx)

            # Eval = mg_features · params_mg + eg_features · params_eg
            # Simplified: average MG/EG with 50% blend for midgame positions
            # Production would compute actual phase per position
            score = bm.dot(w * mg_mask) * 0.5 + be.dot(w * eg_mask) * 0.5

            s = np.array([sigmoid(float(x)) for x in score])
            err = s - by
            loss = float(np.mean(err**2))
            total_loss += loss * bn

            # Gradient: dMSE/dw = 2/N * (s-r) * s*(1-s) * K/100 * feature * 0.5
            ds = s * (1.0 - s) * (2.0 / 100.0)
            d_score = 2.0 * err * ds / bn
            grad_mg = bm.T.dot(d_score * 0.5) * mg_mask
            grad_eg = be.T.dot(d_score * 0.5) * eg_mask
            grad = grad_mg + grad_eg

            m = beta1*m + (1-beta1)*grad
            v = beta2*v + (1-beta2)*grad*grad
            t = epoch*(N//B) + start//B + 1
            mh = m/(1-beta1**t); vh = v/(1-beta2**t)
            w -= lr * mh / (np.sqrt(vh) + eps)

            # Clamp: penalties ≤ 0, bonuses ≥ 0, divisors > 0
            for j, e in enumerate(entries):
                name = e[0]
                if "PENALTY" in name: w[j] = min(0.0, w[j])
                elif "BONUS" in name or "WEIGHT" in name: w[j] = max(0.0, w[j])
                elif "DIVISOR" in name: w[j] = max(1.0, w[j])

        avg_loss = total_loss / N
        imp = "" if avg_loss >= best_loss else " *"
        print(f"Epoch {epoch+1:3d}: loss={avg_loss:.6f}{imp}")
        if avg_loss < best_loss:
            best_loss = avg_loss
            best_w = w.copy()
            # Save best
            out = json.loads(json.dumps(params))
            for j, e in enumerate(entries):
                name = e[0]
                base = name.split('[')[0]
                val = int(round(w[j]))
                if '[' in name:
                    parts = name.split('[')
                    idxs = [int(p.strip(']')) for p in parts[1:]]
                    if len(idxs) == 1:
                        out[base][idxs[0]] = val
                    else:
                        out[base][idxs[0]][idxs[1]] = val
                else:
                    out[base] = val
            with open("params_best.json", "w") as f:
                json.dump(out, f)

        if epoch > 20 and avg_loss >= best_loss * 1.005:
            lr *= 0.5
            if lr < 1e-6:
                print("LR too small, stopping")
                break

    print(f"\nBest loss: {best_loss:.6f}")
    print("Saved params_best.json — run: python3 tools/bake_params.py")

if __name__ == "__main__":
    main()
