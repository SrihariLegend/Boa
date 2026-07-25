#!/usr/bin/env python3
import json
import os
import subprocess

def apply_sane_eval(input_file, output_file):
    with open(input_file, 'r') as f:
        params = json.load(f)

    # Sanity checks for pawns: isolated, backward, doubled should be penalties (negative)
    # The scale is around 100cp = 1 pawn.
    params['ISOLATED_PAWN_MG'] = -10
    params['ISOLATED_PAWN_EG'] = -20
    params['BACKWARD_PAWN_MG'] = -10
    params['BACKWARD_PAWN_EG'] = -20
    params['DOUBLED_PAWN_MG'] = -15
    params['DOUBLED_PAWN_EG'] = -25

    # PST_PAWN_MG: Encourage central control and advancement.
    # Indexing: rank * 4 + min(file, 7 - file)
    # Files 0-3 correspond to a-d (or h-e mirrored).
    # Rank 0 is 1st rank, Rank 7 is 8th rank.
    pst_pawn_mg = [
         0,   0,   0,   0,  # Rank 1 (a1-d1) - pawns can't be here
         0,   0,   0,   0,  # Rank 2 (a2-d2)
         5,   5,  10,  15,  # Rank 3 (a3-d3)
         5,  10,  20,  30,  # Rank 4 (a4-d4)
        10,  15,  25,  35,  # Rank 5 (a5-d5)
        15,  20,  30,  40,  # Rank 6 (a6-d6)
        20,  25,  35,  45,  # Rank 7 (a7-d7)
         0,   0,   0,   0,  # Rank 8 (a8-d8) - pawns can't be here
    ]
    params['PST_PAWN_MG'] = pst_pawn_mg

    # PST_PAWN_EG: Encourage advancement towards promotion
    pst_pawn_eg = [
         0,   0,   0,   0,  # Rank 1
         0,   0,   0,   0,  # Rank 2
         5,   5,   5,   5,  # Rank 3
        10,  10,  10,  10,  # Rank 4
        15,  15,  15,  15,  # Rank 5
        20,  20,  20,  20,  # Rank 6
        30,  30,  30,  30,  # Rank 7
         0,   0,   0,   0,  # Rank 8
    ]
    params['PST_PAWN_EG'] = pst_pawn_eg

    # PST_KING_EG: Encourage centralization (center = high bonus)
    # Rank 3/4, File d/e (file 3) are the center.
    pst_king_eg = [
       -50, -30, -10,   0,  # Rank 1
       -30, -10,  10,  20,  # Rank 2
       -10,  10,  20,  30,  # Rank 3
         0,  20,  30,  40,  # Rank 4
         0,  20,  30,  40,  # Rank 5
       -10,  10,  20,  30,  # Rank 6
       -30, -10,  10,  20,  # Rank 7
       -50, -30, -10,   0,  # Rank 8
    ]
    params['PST_KING_EG'] = pst_king_eg

    with open(output_file, 'w') as f:
        json.dump(params, f, separators=(',', ':'))
        f.write('\n')

if __name__ == '__main__':
    apply_sane_eval('params_best.json', 'params_best.json')
    print("Sane eval applied to params_best.json")
    
    # Bake params
    print("Baking params into src/eval/params.rs...")
    subprocess.run(["python3", "tools/bake_params_fixed.py"], check=True)
    print("Done.")
