import json

# Load the backup from before I injected PeSTO
with open("params_best.json", "r") as f:
    p = json.load(f)

# The values you showed me earlier that came out of the tuner:
p["PST_PAWN_MG"] = [2,2,-2,0,-2,2,-2,-2,3,3,10,17,5,10,20,32,10,15,25,35,15,20,32,38,22,25,37,43,0,2,-2,0]
p["PST_PAWN_EG"] = [2,0,0,2,0,0,2,-2,7,5,5,3,10,10,10,10,15,13,15,15,22,20,22,22,32,28,28,30,2,0,-2,0]
p["PST_KNIGHT_MG"] = [-48,8,6,31,-19,11,32,63,-6,22,30,65,24,55,64,78,33,43,58,73,-2,23,54,67,-21,7,19,52,-53,-18,3,34]

with open("params_best.json", "w") as f:
    json.dump(p, f, separators=(',', ':'))
