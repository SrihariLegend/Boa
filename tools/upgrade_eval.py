import json, math

with open("params_best.json", "r") as f:
    p = json.load(f)

# 1. ADD SPACE EVALUATION
p["SPACE_WEIGHT_MG"] = 2
p["SPACE_WEIGHT_EG"] = 0

# 2. FIX KING SAFETY (Separate Safe vs Unsafe Checks + Tunable Divisors)
# Fetch old check weights
ck_n = p.get("KS_CHECK_KNIGHT", 80)
ck_b = p.get("KS_CHECK_BISHOP", 45)
ck_r = p.get("KS_CHECK_ROOK", 100)
ck_q = p.get("KS_CHECK_QUEEN", 60)

# Delete old
for k in ["KS_CHECK_KNIGHT", "KS_CHECK_BISHOP", "KS_CHECK_ROOK", "KS_CHECK_QUEEN"]:
    if k in p: del p[k]

# Add new
p["KS_SAFE_CHECK_KNIGHT"] = ck_n
p["KS_SAFE_CHECK_BISHOP"] = ck_b
p["KS_SAFE_CHECK_ROOK"] = ck_r
p["KS_SAFE_CHECK_QUEEN"] = ck_q

p["KS_UNSAFE_CHECK_KNIGHT"] = ck_n * 2
p["KS_UNSAFE_CHECK_BISHOP"] = ck_b * 2
p["KS_UNSAFE_CHECK_ROOK"] = ck_r * 2
p["KS_UNSAFE_CHECK_QUEEN"] = ck_q * 2

p["KS_DANGER_DIVISOR_MG"] = 512
p["KS_DANGER_DIVISOR_EG"] = 64

# 3. FIX MOBILITY ARRAYS (Square Root Curve)
# The Audit Doc specifically complained about linear mobility.
# Top engines use a steep start, diminishing returns curve.
def generate_curve(length, max_val, is_queen=False):
    curve = []
    for i in range(length):
        # Starts at -max_val/2 for 0 mobility, climbs to max_val
        val = -max_val * 0.5 + (max_val * 1.5) * math.sqrt(i / max(1, length - 1))
        # Queens are heavily penalized for 0 mobility
        if is_queen and i == 0: val -= 30
        curve.append(int(round(val)))
    return curve

p["KNIGHT_MOBILITY_MG"] = generate_curve(9, 60)
p["KNIGHT_MOBILITY_EG"] = generate_curve(9, 50)
p["BISHOP_MOBILITY_MG"] = generate_curve(14, 75)
p["BISHOP_MOBILITY_EG"] = generate_curve(14, 70)
p["ROOK_MOBILITY_MG"] = generate_curve(15, 95)
p["ROOK_MOBILITY_EG"] = generate_curve(15, 130)
p["QUEEN_MOBILITY_MG"] = generate_curve(28, 90, True)
p["QUEEN_MOBILITY_EG"] = generate_curve(28, 260, True)

# Force bad pawns to be penalties just in case they drifted
p["ISOLATED_PAWN_MG"] = min(0, p.get("ISOLATED_PAWN_MG", -10))
p["ISOLATED_PAWN_EG"] = min(0, p.get("ISOLATED_PAWN_EG", -20))
p["BACKWARD_PAWN_MG"] = min(0, p.get("BACKWARD_PAWN_MG", -10))
p["BACKWARD_PAWN_EG"] = min(0, p.get("BACKWARD_PAWN_EG", -18))
p["DOUBLED_PAWN_MG"] = min(0, p.get("DOUBLED_PAWN_MG", -15))
p["DOUBLED_PAWN_EG"] = min(0, p.get("DOUBLED_PAWN_EG", -23))

with open("params_best.json", "w") as f:
    json.dump(p, f, separators=(',', ':'))
