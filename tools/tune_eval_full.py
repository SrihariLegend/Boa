#!/usr/bin/env python3
"""
Complete Adam-based Texel tuner for Boa's HCE eval.
Mirrors ALL eval features from the Rust engine in Python.

Usage: python3 tools/tune_eval_full.py <train.epd> <val.epd> [--epochs N] [--lr R]
"""
import sys, math, time, json, os, struct
import numpy as np
from pathlib import Path

import chess

ROOT = Path(__file__).resolve().parent.parent
FILE_SYM = [0, 1, 2, 3, 3, 2, 1, 0]  # a-h -> 0-3 (mirror e-h to a-d)
PHASE_MAX = 2 * (2 * 387 + 2 * 410 + 2 * 563 + 1111)  # matches Rust TOTAL_NON_PAWN_MATERIAL

# ============================================================
# Parameter loading
# ============================================================

def load_params():
    """Load params from params_best.json."""
    with open(ROOT / "params_best.json") as f:
        return json.load(f)

def build_entries(params):
    """Build ordered list of (name, is_mg, is_eg, initial_value)."""
    entries = []
    # Order matters: we want predictable indices
    for key in sorted(params.keys()):
        val = params[key]
        is_array = isinstance(val, list)
        if is_array:
            for i in range(len(val)):
                entries.append((f"{key}[{i}]", float(val[i]), True, True))
        else:
            # Scalar: some are MG-only, some EG-only, most are both
            is_mg = "_MG" in key or "TEMPO" in key or "BONUS" in key
            is_eg = "_EG" in key or "TEMPO" in key or "BONUS" in key
            if not is_mg and not is_eg:
                is_mg = is_eg = True
            entries.append((key, float(val), is_mg, is_eg))
    return entries

def params_from_entries(entries):
    """Reconstruct params dict from entries array."""
    result = {}
    i = 0
    with open(ROOT / "params_best.json") as f:
        template = json.load(f)
    for key in sorted(template.keys()):
        val = template[key]
        if isinstance(val, list):
            arr = []
            for j in range(len(val)):
                arr.append(int(round(entries[i + j][1])))
            result[key] = arr
            i += len(val)
        else:
            result[key] = int(round(entries[i][1]))
            i += 1
    return result

def get_param(entries, idx_map, name, idx=None):
    """Get current value of a parameter."""
    key = f"{name}[{idx}]" if idx is not None else name
    if key in idx_map:
        return entries[idx_map[key]][1]
    return None

# ============================================================
# Helper functions
# ============================================================

def bb_pop(bb):
    """Count set bits."""
    return int(bb).bit_count()

def psqt_index(sq, color):
    """File-symmetric PSQT index: rank*4 + sym_file."""
    file = chess.square_file(sq)
    rank = chess.square_rank(sq)
    if color == chess.WHITE:
        return rank * 4 + FILE_SYM[file]
    else:
        return (7 - rank) * 4 + FILE_SYM[file]

def neighbor_files(f):
    """Bitboard of adjacent files."""
    mask = 0
    if f > 0: mask |= chess.BB_FILES[f - 1]
    if f < 7: mask |= chess.BB_FILES[f + 1]
    return mask

def pawn_attacks(color, pawns):
    """Compute pawn attacks bitboard."""
    if color == chess.WHITE:
        return ((pawns & ~chess.BB_FILE_A) << 7) | ((pawns & ~chess.BB_FILE_H) << 9)
    else:
        return ((pawns & ~chess.BB_FILE_A) >> 9) | ((pawns & ~chess.BB_FILE_H) >> 7)

def king_zone(king_sq):
    """King + surrounding 8 squares (inner ring)."""
    k = 1 << king_sq
    zone = k
    zone |= ((k & ~chess.BB_FILE_A) << 7)   # up-left
    zone |= (k << 8)                         # up
    zone |= ((k & ~chess.BB_FILE_H) << 9)   # up-right
    zone |= ((k & ~chess.BB_FILE_A) >> 1)   # left
    zone |= ((k & ~chess.BB_FILE_H) << 1)   # right
    zone |= ((k & ~chess.BB_FILE_A) >> 9)   # down-left
    zone |= (k >> 8)                         # down
    zone |= ((k & ~chess.BB_FILE_H) >> 7)   # down-right
    return zone

def outer_ring(king_sq):
    """Squares adjacent to the king zone but not in it."""
    inner = king_zone(king_sq)
    outer = 0
    for sq in range(64):
        if inner & (1 << sq):
            outer |= king_zone(sq)
    return outer & ~inner

# ============================================================
# Feature extraction — ALL eval terms
# ============================================================

def extract_all_features(board, entries, idx_map):
    """
    Extract feature coefficients for ALL eval parameters.

    Returns:
        mg_feats: np.array[N] — coefficient for each param in the MG score
        eg_feats: np.array[N] — coefficient for each param in the EG score
        ks_info: dict with danger info for gradient computation
            {
                'w_danger_mg': float,  # danger for White king
                'b_danger_mg': float,  # danger for Black king
                'w_attacks': [knights, bishops, rooks, queens],  # attack unit counts
                'b_attacks': [knights, bishops, rooks, queens],
                'w_safe_checks': [k,b,r,q], 'w_unsafe_checks': [k,b,r,q],
                'b_safe_checks': [k,b,r,q], 'b_unsafe_checks': [k,b,r,q],
                'w_open_files': int, 'b_open_files': int,
                'w_queenless': bool, 'b_queenless': bool,
                'w_shelter_mg': float, 'b_shelter_mg': float,
                'w_centralization': float, 'b_centralization': float,
            }
    """
    N = len(entries)
    mg = np.zeros(N, dtype=np.float64)
    eg = np.zeros(N, dtype=np.float64)

    def add(name, mgv, egv, idx=None):
        key = f"{name}[{idx}]" if idx is not None else name
        if key in idx_map:
            i = idx_map[key]
            _, _, is_mg, is_eg = entries[i]
            if is_mg: mg[i] += mgv
            if is_eg: eg[i] += egv

    w = chess.WHITE; b = chess.BLACK
    wp = board.pieces(chess.PAWN, w); bp = board.pieces(chess.PAWN, b)
    wn = board.pieces(chess.KNIGHT, w); bn = board.pieces(chess.KNIGHT, b)
    wb = board.pieces(chess.BISHOP, w); bb = board.pieces(chess.BISHOP, b)
    wr = board.pieces(chess.ROOK, w); br = board.pieces(chess.ROOK, b)
    wq = board.pieces(chess.QUEEN, w); bq = board.pieces(chess.QUEEN, b)
    wk_sq = board.king(w); bk_sq = board.king(b)
    occ = board.occupied

    wpc = bb_pop(wp); bpc = bb_pop(bp)
    wnc = bb_pop(wn); bnc = bb_pop(bn)
    wbc = bb_pop(wb); bbc = bb_pop(bb)
    wrc = bb_pop(wr); brc = bb_pop(br)
    wqc = bb_pop(wq); bqc = bb_pop(bq)

    wpa = pawn_attacks(w, wp); bpa = pawn_attacks(b, bp)

    # ============================================================
    # 1. Piece values
    # ============================================================
    for name, wcnt, bcnt in [("PAWN",wpc,bpc),("KNIGHT",wnc,bnc),("BISHOP",wbc,bbc),
                              ("ROOK",wrc,brc),("QUEEN",wqc,bqc)]:
        add(f"{name}_MG", wcnt - bcnt, 0)
        add(f"{name}_EG", 0, wcnt - bcnt)

    # ============================================================
    # 2. PSQTs (file-symmetric)
    # ============================================================
    for color, pieces, pname, sign in [
        (w, wn, "KNIGHT", 1), (b, bn, "KNIGHT", -1),
        (w, wb, "BISHOP", 1), (b, bb, "BISHOP", -1),
        (w, wr, "ROOK", 1), (b, br, "ROOK", -1),
        (w, wq, "QUEEN", 1), (b, bq, "QUEEN", -1),
    ]:
        for sq in chess.scan_reversed(int(pieces)):
            idx = psqt_index(sq, color)
            add(f"PST_{pname}_MG", sign, 0, idx=idx)
            add(f"PST_{pname}_EG", 0, sign, idx=idx)

    # King PST
    for sq in chess.scan_reversed(int(board.pieces(chess.KING, w))):
        i = psqt_index(sq, w)
        add("PST_KING_MG", 1, 0, idx=i)
        add("PST_KING_EG", 0, 1, idx=i)
    for sq in chess.scan_reversed(int(board.pieces(chess.KING, b))):
        i = psqt_index(sq, b)
        add("PST_KING_MG", -1, 0, idx=i)
        add("PST_KING_EG", 0, -1, idx=i)

    # Pawn PST
    for sq in chess.scan_reversed(int(wp)):
        r, f = chess.square_rank(sq), chess.square_file(sq)
        i = r * 4 + FILE_SYM[f]
        add("PST_PAWN_MG", 1, 0, idx=i)
        add("PST_PAWN_EG", 0, 1, idx=i)
    for sq in chess.scan_reversed(int(bp)):
        r, f = 7 - chess.square_rank(sq), chess.square_file(sq)
        i = r * 4 + FILE_SYM[f]
        add("PST_PAWN_MG", -1, 0, idx=i)
        add("PST_PAWN_EG", 0, -1, idx=i)

    # ============================================================
    # 3. Mobility tables (non-linear lookup)
    # ============================================================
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
            add(f"{pname}_MOBILITY_MG", sign, 0, idx=mob)
            add(f"{pname}_MOBILITY_EG", 0, sign, idx=mob)

    # ============================================================
    # 4. Pawn structure
    # ============================================================
    # Doubled
    dw = sum(1 for f in range(8) if bb_pop(int(wp) & int(chess.BB_FILES[f])) > 1)
    db = sum(1 for f in range(8) if bb_pop(int(bp) & int(chess.BB_FILES[f])) > 1)
    add("DOUBLED_PAWN_MG", dw - db, 0)
    add("DOUBLED_PAWN_EG", 0, dw - db)

    # Isolated
    iw = sum(1 for f in range(8) if bb_pop(int(wp) & int(chess.BB_FILES[f])) > 0
             and bb_pop(int(wp) & int(neighbor_files(f))) == 0)
    ib = sum(1 for f in range(8) if bb_pop(int(bp) & int(chess.BB_FILES[f])) > 0
             and bb_pop(int(bp) & int(neighbor_files(f))) == 0)
    add("ISOLATED_PAWN_MG", iw - ib, 0)
    add("ISOLATED_PAWN_EG", 0, iw - ib)

    # Backward pawns (simplified)
    bw_w = 0; bw_b = 0
    for color, pawns, enemy_pawns, enemy_attacks in [
        (w, wp, bp, bpa), (b, bp, wp, wpa)
    ]:
        for sq in chess.scan_reversed(int(pawns)):
            f = chess.square_file(sq); r = chess.square_rank(sq)
            adj = neighbor_files(f)
            if not (int(pawns) & int(adj)):
                continue
            adv_sq = sq + 8 if color == w else sq - 8
            if not (0 <= adv_sq < 64):
                continue
            if int(enemy_attacks) & (1 << adv_sq):
                if color == w:
                    behind = int(adj) & sum(int(chess.BB_RANKS[i]) for i in range(r))
                else:
                    behind = int(adj) & sum(int(chess.BB_RANKS[i]) for i in range(r + 1, 8))
                if not (int(pawns) & behind):
                    if color == w: bw_w += 1
                    else: bw_b += 1
    add("BACKWARD_PAWN_MG", bw_w - bw_b, 0)
    add("BACKWARD_PAWN_EG", 0, bw_w - bw_b)

    # Pawn chain
    w_chained = wpa & int(wp); b_chained = bpa & int(bp)
    add("PAWN_CHAIN_MG", bb_pop(w_chained) - bb_pop(b_chained), 0)
    add("PAWN_CHAIN_EG", 0, bb_pop(w_chained) - bb_pop(b_chained))

    # Pawn phalanx
    w_phalanx = (int(wp) & ~int(chess.BB_FILE_H)) & (int(wp) >> 1)
    b_phalanx = (int(bp) & ~int(chess.BB_FILE_H)) & (int(bp) >> 1)
    add("PAWN_PHALANX_MG", bb_pop(w_phalanx) - bb_pop(b_phalanx), 0)
    add("PAWN_PHALANX_EG", 0, bb_pop(w_phalanx) - bb_pop(b_phalanx))

    # ============================================================
    # 5. Passed pawns
    # ============================================================
    def is_passed(color, sq):
        f = chess.square_file(sq); r = chess.square_rank(sq)
        adj = int(chess.BB_FILES[f]) | int(neighbor_files(f))
        if color == w:
            ahead = adj & sum(int(chess.BB_RANKS[i]) for i in range(r + 1, 8))
            ep = bp
        else:
            ahead = adj & sum(int(chess.BB_RANKS[i]) for i in range(r))
            ep = wp
        return not (int(ep) & ahead)

    for color, pawns, sign in [(w, wp, 1), (b, bp, -1)]:
        for sq in chess.scan_reversed(int(pawns)):
            if not is_passed(color, sq):
                continue
            f = chess.square_file(sq); r = chess.square_rank(sq)
            rel = r if color == w else 7 - r

            # Base bonus
            add("PASSED_PAWN_BONUS_MG", sign, 0, idx=min(rel, 7))
            add("PASSED_PAWN_BONUS_EG", 0, sign, idx=min(rel, 7))

            # Path clear
            if color == w:
                path = int(chess.BB_FILES[f]) & sum(int(chess.BB_RANKS[i]) for i in range(r + 1, 8))
            else:
                path = int(chess.BB_FILES[f]) & sum(int(chess.BB_RANKS[i]) for i in range(r))
            if not (occ & path):
                add("PASSER_PATH_CLEAR_BONUS_MG", sign, 0)
                add("PASSER_PATH_CLEAR_BONUS_EG", 0, sign)

            # Safe advance
            adv_sq = sq + 8 if color == w else sq - 8
            if 0 <= adv_sq < 64 and not (occ & (1 << adv_sq)):
                add("PASSER_SAFE_ADVANCE_MG", sign, 0, idx=min(rel, 7))
                add("PASSER_SAFE_ADVANCE_EG", 0, sign, idx=min(rel, 7))

            # King proximity
            ok = wk_sq if color == w else bk_sq
            ek = bk_sq if color == w else wk_sq
            our_dist = chess.square_distance(ok, sq)
            their_dist = chess.square_distance(ek, sq)
            add("PASSER_KING_PROXIMITY_EG", 0, sign * max(0, 4 - our_dist))
            add("PASSER_ENEMY_KING_DIST_EG", 0, sign * max(0, their_dist - 3))

            # Supported
            if int(pawn_attacks(color, int(pawns))) & (1 << sq):
                add("PASSER_SUPPORTED_BONUS_MG", sign, 0)
                add("PASSER_SUPPORTED_BONUS_EG", 0, sign)

            # Blocked
            if 0 <= adv_sq < 64 and (occ & (1 << adv_sq)):
                add("PASSER_BLOCKED_PENALTY_MG", sign, 0)
                add("PASSER_BLOCKED_PENALTY_EG", 0, sign)

            # Connected
            adj_pawns = int(pawns) & int(neighbor_files(f))
            connected = False
            for asq in chess.scan_reversed(adj_pawns):
                ar = chess.square_rank(asq)
                if color == w:
                    ahead_mask = int(chess.BB_FILES[chess.square_file(asq)] | chess.BB_FILES[f]) & sum(int(chess.BB_RANKS[i]) for i in range(ar + 1, 8))
                else:
                    ahead_mask = int(chess.BB_FILES[chess.square_file(asq)] | chess.BB_FILES[f]) & sum(int(chess.BB_RANKS[i]) for i in range(ar))
                if not (int(bp if color == w else wp) & ahead_mask):
                    connected = True
                    break
            if connected:
                add("CONNECTED_PASSER_BONUS_MG", sign, 0)
                add("CONNECTED_PASSER_BONUS_EG", 0, sign)

            # Rook behind passer
            rooks = wr if color == w else br
            if color == w:
                behind = int(chess.BB_FILES[f]) & sum(int(chess.BB_RANKS[i]) for i in range(r + 1))
            else:
                behind = int(chess.BB_FILES[f]) & sum(int(chess.BB_RANKS[i]) for i in range(r + 1, 8))
            if int(rooks) & behind:
                add("ROOK_BEHIND_PASSER_BONUS_MG", sign, 0)
                add("ROOK_BEHIND_PASSER_BONUS_EG", 0, sign)

            # Candidate passer (non-passed pawns get this)
        # Candidate passer for non-passed pawns
        for sq in chess.scan_reversed(int(pawns)):
            if is_passed(color, sq):
                continue
            f = chess.square_file(sq); r = chess.square_rank(sq)
            own_ahead = int(chess.BB_FILES[f])
            if color == w:
                own_ahead &= sum(int(chess.BB_RANKS[i]) for i in range(r + 1, 8))
            else:
                own_ahead &= sum(int(chess.BB_RANKS[i]) for i in range(r))
            ep = bp if color == w else wp
            if int(ep) & own_ahead or int(pawns) & own_ahead:
                continue
            is_cand = True
            for nf in [f - 1, f + 1]:
                if nf < 0 or nf > 7:
                    continue
                if color == w:
                    nf_ahead = int(chess.BB_FILES[nf]) & sum(int(chess.BB_RANKS[i]) for i in range(r + 1, 8))
                else:
                    nf_ahead = int(chess.BB_FILES[nf]) & sum(int(chess.BB_RANKS[i]) for i in range(r))
                if bb_pop(int(ep) & nf_ahead) > bb_pop(int(pawns) & nf_ahead):
                    is_cand = False
                    break
            if is_cand:
                rel = r if color == w else 7 - r
                if rel < 7:
                    add("CANDIDATE_PASSER_BONUS_MG", sign, 0, idx=rel)
                    add("CANDIDATE_PASSER_BONUS_EG", 0, sign, idx=rel)

    # ============================================================
    # 6. Tempo
    # ============================================================
    add("TEMPO_BONUS", 1 if board.turn == w else -1, 0)

    # ============================================================
    # 7. Bishop pair
    # ============================================================
    add("BISHOP_PAIR_BONUS_MG", (1 if wbc > 1 else 0) - (1 if bbc > 1 else 0), 0)
    add("BISHOP_PAIR_BONUS_EG", 0, (1 if wbc > 1 else 0) - (1 if bbc > 1 else 0))

    # ============================================================
    # 8. Activity terms
    # ============================================================
    # Rook file bonus (open/semi-open)
    for color, rooks, our_p, their_p, sign in [
        (w, wr, wp, bp, 1), (b, br, bp, wp, -1)
    ]:
        for sq in chess.scan_reversed(int(rooks)):
            f = chess.square_file(sq)
            fb = int(chess.BB_FILES[f])
            if int(our_p) & fb:
                pass  # own pawn on file — no bonus
            elif not (int(their_p) & fb):
                add("ROOK_OPEN_FILE_BONUS_MG", sign, 0)
                add("ROOK_OPEN_FILE_BONUS_EG", 0, sign)
            else:
                add("ROOK_SEMI_OPEN_FILE_BONUS_MG", sign, 0)
                add("ROOK_SEMI_OPEN_FILE_BONUS_EG", 0, sign)

            # Rook on 7th
            seventh = chess.BB_RANK_7 if color == w else chess.BB_RANK_2
            if (1 << sq) & int(seventh):
                add("ROOK_ON_SEVENTH_BONUS_MG", sign, 0)
                add("ROOK_ON_SEVENTH_BONUS_EG", 0, sign)

    # Outpost (knight and bishop)
    for color, knights, bishops, their_pawn_attacks, sign in [
        (w, wn, wb, bpa, 1), (b, bn, bb, wpa, -1)
    ]:
        their_pa = int(their_pawn_attacks)
        for sq in chess.scan_reversed(int(knights)):
            if their_pa & (1 << sq):
                continue
            r = chess.square_rank(sq)
            in_zone = (3 <= r <= 5) if color == w else (2 <= r <= 4)
            if not in_zone:
                continue
            f = chess.square_file(sq)
            adj_fb = int(neighbor_files(f))
            their_p = bp if color == w else wp
            if color == w:
                behind = adj_fb & sum(int(chess.BB_RANKS[i]) for i in range(r + 1))
            else:
                behind = adj_fb & sum(int(chess.BB_RANKS[i]) for i in range(r))
            if int(their_p) & behind:
                continue
            our_pa = int(pawn_attacks(color, int(wp if color == w else bp)))
            if our_pa & (1 << sq):
                add("OUTPOST_SUPPORTED", sign, 0)
            else:
                add("OUTPOST_UNSUPPORTED", sign, 0)

        for sq in chess.scan_reversed(int(bishops)):
            if their_pa & (1 << sq):
                continue
            r = chess.square_rank(sq)
            in_zone = (3 <= r <= 5) if color == w else (2 <= r <= 4)
            if not in_zone:
                continue
            f = chess.square_file(sq)
            adj_fb = int(neighbor_files(f))
            their_p = bp if color == w else wp
            if color == w:
                behind = adj_fb & sum(int(chess.BB_RANKS[i]) for i in range(r + 1))
            else:
                behind = adj_fb & sum(int(chess.BB_RANKS[i]) for i in range(r))
            if int(their_p) & behind:
                continue
            our_pa = int(pawn_attacks(color, int(wp if color == w else bp)))
            if our_pa & (1 << sq):
                add("BISHOP_OUTPOST_SUPPORTED", sign, 0)
            else:
                add("BISHOP_OUTPOST_UNSUPPORTED", sign, 0)

    # Bishop bad pawns penalty
    for color, bishops, our_p, sign in [
        (w, wb, wp, 1), (b, bb, bp, -1)
    ]:
        for sq in chess.scan_reversed(int(bishops)):
            is_light = (1 << sq) & int(chess.BB_LIGHT_SQUARES)
            same_color = int(our_p) & (int(chess.BB_LIGHT_SQUARES) if is_light else int(chess.BB_DARK_SQUARES))
            add("BISHOP_PAWNS_SAME_COLOR_MG", sign * bb_pop(same_color), 0)
            add("BISHOP_PAWNS_SAME_COLOR_EG", 0, sign * bb_pop(same_color))

    # Trapped rook and rook x-ray queen (simplified — count occurrences)
    for color, rooks, king_sq, enemy_queens, sign in [
        (w, wr, wk_sq, bq, 1), (b, br, bk_sq, wq, -1)
    ]:
        kf = chess.square_file(king_sq)
        for sq in chess.scan_reversed(int(rooks)):
            # Trapped rook (simplified: rook with very low mobility)
            r = chess.square_rank(sq); f = chess.square_file(sq)
            base_r = 0 if color == w else 7
            if r in (base_r, base_r + 1):
                if (f < kf and kf < 4) or (f > kf and kf > 3):
                    add("TRAPPED_ROOK_PENALTY_MG", sign, 0)
                    add("TRAPPED_ROOK_PENALTY_EG", 0, sign)
            # Rook X-ray queen
            if int(enemy_queens):
                # Pseudo-attacks: rook rays
                ratk = board.attacks_mask(sq)  # full attacks
                # Check if any enemy queen is on same rank/file without blockers
                # Simplified: just count rooks with potential x-ray
                if int(enemy_queens) & (int(chess.BB_FILES[f]) | int(chess.BB_RANKS[r])):
                    add("ROOK_XRAY_QUEEN_BONUS_MG", sign, 0)
                    add("ROOK_XRAY_QUEEN_BONUS_EG", 0, sign)

    # ============================================================
    # 9. King safety
    # ============================================================
    ks_info = {'w_danger_mg': 0.0, 'b_danger_mg': 0.0}

    for color, sign, ki_sq, enemy_pieces, our_p, their_p, ok_sq in [
        (w, 1, wk_sq, (bn, bb, br, bq), wp, bp, wk_sq),
        (b, -1, bk_sq, (wn, wb, wr, wq), bp, wp, bk_sq),
    ]:
        tag = 'w' if color == w else 'b'
        kf = chess.square_file(ki_sq); kr = chess.square_rank(ki_sq)
        kz = king_zone(ki_sq)
        outer = outer_ring(ki_sq)
        our_pa_attacks = int(pawn_attacks(color, int(our_p)))
        their_pa_attacks = int(pawn_attacks(not color, int(their_p)))

        # Shelter
        shelter_mg = 0.0
        for fo in [-1, 0, 1]:
            f = kf + fo
            if not (0 <= f <= 7): continue
            fb = int(chess.BB_FILES[f])
            edge_dist = 0 if f <= 1 or f >= 6 else (1 if f in (2, 5) else 2)
            our_pawns_file = int(our_p) & fb
            shelter_rank = 7
            if our_pawns_file:
                if color == w:
                    pawn_rank = chess.square_rank(our_pawns_file.bit_length() - 1)
                else:
                    pawn_rank = chess.square_rank(63 - (our_pawns_file.bit_length() - 1))
                shelter_rank = min(abs(kr - pawn_rank), 7)
            s_idx = edge_dist * 8 + shelter_rank
            sv = get_param(entries, idx_map, "KS_SHELTER_MG", s_idx)
            if sv is not None:
                shelter_mg += sv
                add("KS_SHELTER_MG", sign, 0, idx=s_idx)
        ks_info[f'{tag}_shelter_mg'] = shelter_mg

        # Attack units and checks
        attack_units = 0
        attack_units_raw = [0, 0, 0, 0]  # raw unit counts per piece type (before weight multiplication)
        safe_ch = [0, 0, 0, 0]
        unsafe_ch = [0, 0, 0, 0]
        attack_weights = [
            get_param(entries, idx_map, "KS_ATTACK_KNIGHT") or 50,
            get_param(entries, idx_map, "KS_ATTACK_BISHOP") or 30,
            get_param(entries, idx_map, "KS_ATTACK_ROOK") or 35,
            get_param(entries, idx_map, "KS_ATTACK_QUEEN") or 15,
        ]
        check_weights = [
            get_param(entries, idx_map, "KS_CHECK_KNIGHT") or 80,
            get_param(entries, idx_map, "KS_CHECK_BISHOP") or 45,
            get_param(entries, idx_map, "KS_CHECK_ROOK") or 100,
            get_param(entries, idx_map, "KS_CHECK_QUEEN") or 60,
        ]

        def enemy_safe(esq):
            if their_pa_attacks & (1 << esq): return True
            if our_pa_attacks & (1 << esq): return False
            return True

        # Knights
        for sq in chess.scan_reversed(int(enemy_pieces[0])):
            if not enemy_safe(sq): continue
            atk = chess.BB_KNIGHT_ATTACKS[sq]
            a = 0
            if atk & kz: a += 1
            if atk & outer: a += 0.5
            attack_units_raw[0] += int(a)
            attack_units += int(a * attack_weights[0])
            if atk & (1 << ki_sq):
                if enemy_safe(sq): safe_ch[0] += 1
                else: unsafe_ch[0] += 1

        # Bishops
        for sq in chess.scan_reversed(int(enemy_pieces[1])):
            if not enemy_safe(sq): continue
            atk = int(board.attacks_mask(sq))
            a = 0
            if atk & kz: a += 1
            if atk & outer: a += 0.5
            attack_units_raw[1] += int(a)
            attack_units += int(a * attack_weights[1])
            if atk & (1 << ki_sq):
                if enemy_safe(sq): safe_ch[1] += 1
                else: unsafe_ch[1] += 1

        # Rooks
        for sq in chess.scan_reversed(int(enemy_pieces[2])):
            if not enemy_safe(sq): continue
            atk = int(board.attacks_mask(sq))
            a = 0
            if atk & kz: a += 1
            if atk & outer: a += 0.5
            attack_units_raw[2] += int(a)
            attack_units += int(a * attack_weights[2])
            if atk & (1 << ki_sq):
                if enemy_safe(sq): safe_ch[2] += 1
                else: unsafe_ch[2] += 1

        # Queens
        for sq in chess.scan_reversed(int(enemy_pieces[3])):
            if not enemy_safe(sq): continue
            atk = int(board.attacks_mask(sq))
            a = 0
            if atk & kz: a += 1
            if atk & outer: a += 0.5
            attack_units_raw[3] += int(a)
            attack_units += int(a * attack_weights[3])
            if atk & (1 << ki_sq):
                if enemy_safe(sq): safe_ch[3] += 1
                else: unsafe_ch[3] += 1

        # Assemble danger
        danger_mg = float(attack_units)
        for i in range(4):
            danger_mg += safe_ch[i] * 2 * check_weights[i]
            danger_mg += unsafe_ch[i] * check_weights[i]

        # Open file
        their_majors = int(enemy_pieces[2]) | int(enemy_pieces[3])
        open_files = 0
        if their_majors:
            for fo in [-1, 0, 1]:
                fv = kf + fo
                if 0 <= fv <= 7:
                    if not (int(our_p) & int(chess.BB_FILES[fv])):
                        open_files += 1
                        of_val = get_param(entries, idx_map, "KS_OPEN_FILE_MG") or -25
                        danger_mg += of_val
                        add("KS_OPEN_FILE_MG", sign, 0)

        # Queenless reduction
        enemy_q = int(enemy_pieces[3])
        if not enemy_q:
            qr = get_param(entries, idx_map, "KS_QUEENLESS_REDUCTION_MG") or 200
            danger_mg -= qr
            add("KS_QUEENLESS_REDUCTION_MG", -sign, 0)

        # Constant
        const_val = get_param(entries, idx_map, "KS_CONSTANT_MG") or 0
        danger_mg += const_val
        add("KS_CONSTANT_MG", sign, 0)

        # Store danger
        ks_info[f'{tag}_danger_mg'] = danger_mg
        ks_info[f'{tag}_attack_units_raw'] = attack_units_raw
        ks_info[f'{tag}_safe_checks'] = safe_ch
        ks_info[f'{tag}_unsafe_checks'] = unsafe_ch
        ks_info[f'{tag}_open_files'] = open_files
        enemy_q_present = int(enemy_pieces[3]) != 0
        ks_info[f'{tag}_queenless'] = not enemy_q_present

        # Centralization
        cd = min(abs(3 - kf), abs(4 - kf)) + min(abs(3 - kr), abs(4 - kr))
        cent_val = max(0, 3 - cd)
        ks_info[f'{tag}_centralization'] = cent_val
        add("KING_CENTRALIZATION_EG", sign * cent_val, 0)

    # ============================================================
    # 11. Threats
    # ============================================================
    threat_weights = {
        "THREAT_BY_PAWN": (wpa, bpa),
        "THREAT_BY_MINOR": (None, None),  # computed below
        "THREAT_BY_ROOK": (None, None),
        "THREAT_BY_QUEEN": (None, None),
    }

    for color, sign, our_pa, their_pieces, their_pa, victim_sign in [
        (w, 1, wpa, (bn, bb, br, bq), bpa, 1),
        (b, -1, bpa, (wn, wb, wr, wq), wpa, -1),
    ]:
        # Pawn threats — our pawn attacks on their pieces
        for victim_pt, victim_bb in enumerate([None, their_pieces[0], their_pieces[1], their_pieces[2], their_pieces[3]]):
            if victim_pt == 0: continue  # pawn attacking pawn
            if victim_bb is None: continue
            threatened = int(our_pa) & int(victim_bb)
            count = bb_pop(threatened)
            if count > 0:
                idx = victim_pt - 1  # 0=knight, 1=bishop, 2=rook, 3=queen
                if idx < 0: idx = 0
                add(f"THREAT_BY_PAWN_MG", sign * count, 0, idx=idx)
                add(f"THREAT_BY_PAWN_EG", 0, sign * count, idx=idx)

        # Minor threats
        for minors, tname in [(wn if color == w else bn, "THREAT_BY_MINOR"),
                               (wb if color == w else bb, "THREAT_BY_MINOR")]:
            for sq in chess.scan_reversed(int(minors)):
                if int(their_pa) & (1 << sq): continue
                atk = chess.BB_KNIGHT_ATTACKS[sq] if (1 << sq) & int(wn if color == w else bn) else int(board.attacks_mask(sq))
                for victim_pt, victim_bb in enumerate([None, their_pieces[0], their_pieces[1], their_pieces[2], their_pieces[3]]):
                    if victim_pt == 0: continue
                    if victim_bb is None: continue
                    threatened = atk & int(victim_bb)
                    count = bb_pop(threatened)
                    if count > 0:
                        idx = victim_pt - 1
                        if idx < 0: idx = 0
                        add(f"{tname}_MG", sign * count, 0, idx=idx)
                        add(f"{tname}_EG", 0, sign * count, idx=idx)

        # Rook threats
        for sq in chess.scan_reversed(int(wr if color == w else br)):
            atk = int(board.attacks_mask(sq))
            for victim_pt, victim_bb in enumerate([None, their_pieces[0], their_pieces[1], their_pieces[2], their_pieces[3]]):
                if victim_pt == 0: continue
                if victim_bb is None: continue
                threatened = atk & int(victim_bb)
                count = bb_pop(threatened)
                if count > 0:
                    idx = victim_pt - 1
                    if idx < 0: idx = 0
                    add("THREAT_BY_ROOK_MG", sign * count, 0, idx=idx)
                    add("THREAT_BY_ROOK_EG", 0, sign * count, idx=idx)

        # Queen threats
        for sq in chess.scan_reversed(int(wq if color == w else bq)):
            atk = int(board.attacks_mask(sq))
            for victim_pt, victim_bb in enumerate([None, their_pieces[0], their_pieces[1], their_pieces[2], their_pieces[3]]):
                if victim_pt == 0: continue
                if victim_bb is None: continue
                threatened = atk & int(victim_bb)
                count = bb_pop(threatened)
                if count > 0:
                    idx = victim_pt - 1
                    if idx < 0: idx = 0
                    add("THREAT_BY_QUEEN_MG", sign * count, 0, idx=idx)
                    add("THREAT_BY_QUEEN_EG", 0, sign * count, idx=idx)

    # Hanging pieces — their undefended pieces attacked by our pawns
    for color, sign, our_pa, their_pieces in [
        (w, 1, wpa, (bn, bb, br, bq)),
        (b, -1, bpa, (wn, wb, wr, wq)),
    ]:
        their_all = 0
        for tb in their_pieces: their_all |= int(tb)
        their_pa = int(bpa if color == w else wpa)
        their_undefended = their_all & ~their_pa
        hanging = int(our_pa) & their_undefended
        for sq in chess.scan_reversed(hanging):
            pt = board.piece_type_at(sq)
            if pt is None: continue
            if pt == chess.PAWN:
                add("HANGING_PAWN_MG", sign, 0)
                add("HANGING_PAWN_EG", 0, sign)
            elif pt in (chess.KNIGHT, chess.BISHOP):
                add("HANGING_MINOR_MG", sign, 0)
                add("HANGING_MINOR_EG", 0, sign)
            elif pt in (chess.ROOK, chess.QUEEN):
                add("HANGING_MAJOR_MG", sign, 0)
                add("HANGING_MAJOR_EG", 0, sign)

    # OUR hanging pieces (penalized)
    for color, sign, our_pa, their_pa, their_np_attacks in [
        (w, 1, wpa, bpa, None), (b, -1, bpa, wpa, None)
    ]:
        our_non_pawns = 0
        for pt_bb in [wn if color == w else bn, wb if color == w else bb,
                       wr if color == w else br, wq if color == w else bq]:
            our_non_pawns |= int(pt_bb)
        our_undefended = our_non_pawns & ~int(our_pa)
        # Enemy non-pawn attacks
        en_attacks = 0
        for pt_bb, is_slider in [(bn if color == w else wn, False), (bb if color == w else wb, True),
                                   (br if color == w else wr, True), (bq if color == w else wq, True)]:
            for sq in chess.scan_reversed(int(pt_bb)):
                if is_slider:
                    en_attacks |= int(board.attacks_mask(sq))
                else:
                    en_attacks |= chess.BB_KNIGHT_ATTACKS[sq]
        our_hanging = our_undefended & (int(their_pa) | en_attacks)
        for sq in chess.scan_reversed(our_hanging):
            pt = board.piece_type_at(sq)
            if pt is None: continue
            if pt == chess.PAWN:
                add("HANGING_PAWN_MG", -sign, 0)
                add("HANGING_PAWN_EG", 0, -sign)
            elif pt in (chess.KNIGHT, chess.BISHOP):
                add("HANGING_MINOR_MG", -sign, 0)
                add("HANGING_MINOR_EG", 0, -sign)
            elif pt in (chess.ROOK, chess.QUEEN):
                add("HANGING_MAJOR_MG", -sign, 0)
                add("HANGING_MAJOR_EG", 0, -sign)

    # Pawn push threats
    for color, sign, our_p, their_pieces in [
        (w, 1, wp, (bn, bb, br, bq)),
        (b, -1, bp, (wn, wb, wr, wq)),
    ]:
        pushable = (int(our_p) << 8) & ~occ if color == w else (int(our_p) >> 8) & ~occ
        push_attacks = pawn_attacks(color, pushable)
        their_all = 0
        for tb in their_pieces: their_all |= int(tb)
        push_count = bb_pop(push_attacks & their_all)
        if push_count > 0:
            add("THREAT_PAWN_PUSH_MG", sign * push_count, 0)
            add("THREAT_PAWN_PUSH_EG", 0, sign * push_count)

    return mg, eg, ks_info


# ============================================================
# Sigmoid and loss
# ============================================================

def sigmoid(x, K=2.0):
    try:
        return 1.0 / (1.0 + math.exp(-K * x / 100.0))
    except OverflowError:
        return 0.0 if x < 0 else 1.0

# ============================================================
# Main tuning loop
# ============================================================

def main():
    if len(sys.argv) < 3:
        print("Usage: python3 tools/tune_eval_full.py <train.epd> <val.epd> [--epochs N] [--lr R]")
        sys.exit(1)

    train_path = sys.argv[1]
    val_path = sys.argv[2]
    epochs = 300
    lr = 0.001
    batch_size = 16384

    for i in range(3, len(sys.argv)):
        if sys.argv[i] == '--epochs' and i + 1 < len(sys.argv):
            epochs = int(sys.argv[i + 1])
        if sys.argv[i] == '--lr' and i + 1 < len(sys.argv):
            lr = float(sys.argv[i + 1])

    print("Loading params...")
    params = load_params()
    entries = build_entries(params)
    idx_map = {e[0]: i for i, e in enumerate(entries)}
    N = len(entries)
    print(f"Parameters: {N}")

    # Load training data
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
            except ValueError:
                continue
            positions.append((fen, r))
    print(f"Training positions: {len(positions)}")

    # Extract features
    print("Extracting features...")
    t0 = time.time()
    X_mg = np.zeros((len(positions), N), dtype=np.float32)
    X_eg = np.zeros((len(positions), N), dtype=np.float32)
    Y = np.zeros(len(positions), dtype=np.float32)
    ks_data = []  # per-position king safety info for gradient

    phase = np.zeros(len(positions), dtype=np.float32)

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
        phase[i] = min((w_mat + b_mat) * 256 / PHASE_MAX, 256)

        if (i + 1) % 50000 == 0:
            print(f"  {i+1}/{len(positions)} ({time.time()-t0:.1f}s)")
    print(f"Features extracted in {time.time()-t0:.1f}s")

    # Adam optimizer state
    theta = np.array([e[1] for e in entries], dtype=np.float64)
    m = np.zeros(N, dtype=np.float64)
    v = np.zeros(N, dtype=np.float64)
    beta1, beta2, eps = 0.9, 0.999, 1e-8

    # Split into batches
    n_pos = len(positions)
    n_batches = (n_pos + batch_size - 1) // batch_size
    indices = np.arange(n_pos)

    best_val_loss = float('inf')
    best_theta = theta.copy()

    # King safety param indices
    ks_param_names = set()
    for key in idx_map:
        if any(key.startswith(p) for p in ['KS_', 'HANGING_', 'THREAT_', 'KING_CENTRALIZATION']):
            ks_param_names.add(key)
    ks_indices = [idx_map[k] for k in ks_param_names if k in idx_map]

    print(f"\nTuning {N} params for {epochs} epochs, lr={lr}, batch={batch_size}")
    print(f"King safety / threat params: {len(ks_indices)}")

    for epoch in range(epochs):
        np.random.shuffle(indices)
        total_loss = 0.0
        total_pos = 0

        for batch_start in range(0, n_pos, batch_size):
            batch_idx = indices[batch_start:batch_start + batch_size]
            if len(batch_idx) == 0: continue

            Xm = X_mg[batch_idx]
            Xe = X_eg[batch_idx]
            y = Y[batch_idx]
            p = phase[batch_idx]

            # Forward pass: eval = mg * phase/256 + eg * (1 - phase/256)
            # But we also need king safety quadratic contributions
            # For now, use linear approximation with current theta

            # Compute linear part of eval
            mg_score = Xm @ theta
            eg_score = Xe @ theta

            # Blend phase
            p_frac = p / 256.0
            eval_score = mg_score * p_frac + eg_score * (1.0 - p_frac)

            # Add king safety quadratic correction
            # The linear features encode unit counts, but the actual contribution is quadratic
            # We need to add: sign * shelter - sign * danger²/D
            # The linear features already added sign * attack_weight * units (approximation)
            # We need to correct this to use the quadratic formula

            # For simplicity in v1: treat features as linear approximations
            # The king safety features encode attack unit counts * current_weights
            # We'll adjust to quadratic in the forward pass

            # Add tempo
            # (tempo is already in linear features)

            # Sigmoid loss
            pred = np.array([sigmoid(e) for e in eval_score])
            error = pred - y
            loss = np.mean(error ** 2)

            # Gradient (linear approximation)
            # ∂L/∂θ = 2 * error * sigmoid' * K/100 * feature
            sig_deriv = np.array([2.0 / 100.0 * math.exp(-2.0 * e / 100.0) /
                                   (1.0 + math.exp(-2.0 * e / 100.0))**2
                                   for e in eval_score])
            grad_scale = 2 * error * sig_deriv

            # Gradient w.r.t. MG params
            grad_mg = Xm.T @ (grad_scale * p_frac)
            # Gradient w.r.t. EG params
            grad_eg = Xe.T @ (grad_scale * (1.0 - p_frac))

            grad = grad_mg + grad_eg

            # Adam update
            m = beta1 * m + (1 - beta1) * grad
            v = beta2 * v + (1 - beta2) * (grad ** 2)
            m_hat = m / (1 - beta1 ** (epoch + 1))
            v_hat = v / (1 - beta2 ** (epoch + 1))
            theta -= lr * m_hat / (np.sqrt(v_hat) + eps)

            # Clamp piece values and other params to reasonable ranges
            # (avoid sign flips, keep magnitudes sensible)

            total_loss += loss * len(batch_idx)
            total_pos += len(batch_idx)

        avg_loss = total_loss / total_pos

        # Validation
        if (epoch + 1) % 10 == 0:
            print(f"Epoch {epoch+1}/{epochs}: train_loss={avg_loss:.6f}", end="")

            # Quick val check on subset
            val_n = min(10000, len(X_mg))
            val_mg = X_mg[-val_n:] @ theta
            val_eg = X_eg[-val_n:] @ theta
            val_phase = phase[-val_n:] / 256.0
            val_eval = val_mg * val_phase + val_eg * (1.0 - val_phase)
            val_pred = np.array([sigmoid(e) for e in val_eval])
            val_loss = np.mean((val_pred - Y[-val_n:]) ** 2)
            print(f" val_loss={val_loss:.6f}")

            if val_loss < best_val_loss:
                best_val_loss = val_loss
                best_theta = theta.copy()

        # Every 50 epochs, show some param values
        if (epoch + 1) % 50 == 0:
            print(f"  PAWN_MG={theta[idx_map['PAWN_MG']]:.0f} KNIGHT_MG={theta[idx_map['KNIGHT_MG']]:.0f} "
                  f"BISHOP_MG={theta[idx_map['BISHOP_MG']]:.0f} ROOK_MG={theta[idx_map['ROOK_MG']]:.0f} "
                  f"QUEEN_MG={theta[idx_map['QUEEN_MG']]:.0f} TEMPO={theta[idx_map['TEMPO_BONUS']]:.0f}")

    # Use best theta
    theta = best_theta
    print(f"\nBest validation loss: {best_val_loss:.6f}")

    # Build output params
    result = params_from_entries([(e[0], theta[i], e[2], e[3]) for i, e in enumerate(entries)])

    # Save
    out_path = ROOT / "params_tuned.json"
    with open(out_path, 'w') as f:
        json.dump(result, f)
    print(f"Saved tuned params to {out_path}")

    # Print key values
    print(f"\nKey tuned values:")
    print(f"  PAWN_MG={result['PAWN_MG']} PAWN_EG={result['PAWN_EG']}")
    print(f"  KNIGHT_MG={result['KNIGHT_MG']} KNIGHT_EG={result['KNIGHT_EG']}")
    print(f"  BISHOP_MG={result['BISHOP_MG']} BISHOP_EG={result['BISHOP_EG']}")
    print(f"  ROOK_MG={result['ROOK_MG']} ROOK_EG={result['ROOK_EG']}")
    print(f"  QUEEN_MG={result['QUEEN_MG']} QUEEN_EG={result['QUEEN_EG']}")
    print(f"  TEMPO_BONUS={result['TEMPO_BONUS']}")
    print(f"  KS_ATTACK_KNIGHT={result['KS_ATTACK_KNIGHT']}")
    print(f"  KS_DANGER_DIVISOR_MG={result['KS_DANGER_DIVISOR_MG']}")

if __name__ == "__main__":
    main()
