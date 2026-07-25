import json

with open("params_best.json", "r") as f:
    p = json.load(f)
    
print("QUEEN_EG Piece Value:", p["QUEEN_EG"])
print("PST_PAWN_MG max:", max(p["PST_PAWN_MG"]))
print("KS_ATTACK_ROOK:", p["KS_ATTACK_ROOK"])
print("THREAT_BY_MINOR_EG (Rook victim):", p["THREAT_BY_MINOR_EG"][3])
