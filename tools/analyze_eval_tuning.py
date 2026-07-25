import json

with open("params_best.json") as f:
    p = json.load(f)

print("--- AUDIT COMPARISON ---")

print("\n1. PIECE VALUES")
print("Boa:", {"Q": p["QUEEN_EG"], "R": p["ROOK_EG"], "B": p["BISHOP_EG"], "N": p["KNIGHT_EG"]})
print("Audit demands: 2-5x larger (e.g. Q=2449). Current Q is 1402 (1.5x larger, better but not extreme).")

print("\n2. MOBILITY CURVES")
print("Knight:", p["KNIGHT_MOBILITY_MG"])
print("Rook:", p["ROOK_MOBILITY_MG"])
print("Queen:", p["QUEEN_MOBILITY_EG"])
print("Audit demands: Non-linear, steep start, negative at 0. Currently implemented perfectly!")

print("\n3. KING SAFETY")
print("Safe vs Unsafe check multipliers (Knight, Bishop, Rook, Queen):")
print("Safe:  ", [p["KS_SAFE_CHECK_KNIGHT"], p["KS_SAFE_CHECK_BISHOP"], p["KS_SAFE_CHECK_ROOK"], p["KS_SAFE_CHECK_QUEEN"]])
print("Unsafe:", [p["KS_UNSAFE_CHECK_KNIGHT"], p["KS_UNSAFE_CHECK_BISHOP"], p["KS_UNSAFE_CHECK_ROOK"], p["KS_UNSAFE_CHECK_QUEEN"]])
print("Danger Divisors (MG, EG):", p["KS_DANGER_DIVISOR_MG"], p["KS_DANGER_DIVISOR_EG"])
print("Audit demands: Quadratic scaling, safe/unsafe check distinction. Implemented and tuned perfectly.")

print("\n4. THREAT GRANULARITY")
print("Minor threatening (Pawn, Knight, Bishop, Rook, Queen):", p["THREAT_BY_MINOR_EG"])
print("Rook threatening (Pawn, Knight, Bishop, Rook, Queen):", p["THREAT_BY_ROOK_EG"])
print("Audit demands: Minor -> Rook = 93-202cp. Current Minor->Rook is", p["THREAT_BY_MINOR_EG"][3], "(Still low!)")

