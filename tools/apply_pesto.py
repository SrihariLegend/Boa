import json

with open("params_best.json", "r") as f:
    p = json.load(f)

# PeSTO-style Pawn PST (Middlegame)
# Forces extreme central occupation (d4/e4) and penalizes edge pawns.
# Format: rank * 4 + file (a-d)
p["PST_PAWN_MG"] = [
      0,   0,   0,   0, # Rank 1
     -5,  10,  10, -20, # Rank 2
     10,  10,  20,  30, # Rank 3
     15,  20,  35,  50, # Rank 4 (d4 = +50!)
     20,  30,  50,  70, # Rank 5 (d5 = +70!)
     30,  40,  60,  80, # Rank 6
     50,  60,  80, 100, # Rank 7
      0,   0,   0,   0  # Rank 8
]

# PeSTO-style Pawn PST (Endgame)
p["PST_PAWN_EG"] = [
      0,   0,   0,   0,
    -10,  -5,   0,   0,
      0,   5,  10,  15,
     10,  15,  25,  30,
     20,  30,  40,  50,
     40,  50,  70,  80,
     70,  80, 100, 120,
      0,   0,   0,   0
]

# PeSTO-style Knight PST (Middlegame)
# Knights HATE the rim. They must be centralized.
p["PST_KNIGHT_MG"] = [
    -50, -40, -30, -30, # Rank 1
    -40, -20,   0,   0, # Rank 2
    -30,   0,  15,  20, # Rank 3
    -30,   5,  25,  40, # Rank 4 (d4 = +40)
    -30,   0,  30,  50, # Rank 5 (d5 = +50)
    -30,   5,  20,  30, # Rank 6
    -40, -20,   0,   5, # Rank 7
    -50, -40, -30, -30  # Rank 8
]

with open("params_best.json", "w") as f:
    json.dump(p, f, separators=(',', ':'))
