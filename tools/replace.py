import os
import re

params = [
    "BISHOP_PAIR_BONUS", "ROOK_OPEN_FILE_BONUS", "ROOK_SEMI_OPEN_FILE_BONUS", "ROOK_ON_SEVENTH_BONUS",
    "OUTPOST_SUPPORTED", "OUTPOST_UNSUPPORTED", "TEMPO_BONUS", "DOUBLED_PAWN_PENALTY",
    "ISOLATED_PAWN_PENALTY", "BACKWARD_PAWN_PENALTY", "PAWN_CHAIN_BONUS", "PASSED_PAWN_BONUS_MG",
    "PASSED_PAWN_BONUS_EG", "PAWN_SHIELD_PER_PAWN", "PAWN_SHIELD_BASE_PENALTY",
    "KING_ATTACK_WEIGHT_KNIGHT", "KING_ATTACK_WEIGHT_BISHOP", "KING_ATTACK_WEIGHT_ROOK",
    "KING_ATTACK_WEIGHT_QUEEN", "KING_SAFETY_TABLE", "ROOK_BEHIND_PASSER_BONUS",
    "KING_CENTRALIZATION_EG", "CONNECTED_PASSER_BONUS", "PASSER_PATH_CLEAR_BONUS",
    "PASSER_KING_PROXIMITY_EG", "SPACE_BONUS_PER_SQUARE_MG", "THREAT_PAWN_MG", "THREAT_PAWN_EG",
    "THREAT_MINOR_ATTACK_MAJOR_MG", "THREAT_MINOR_ATTACK_MAJOR_EG", "PASSER_ENEMY_KING_DIST_EG",
    "PAWN_STORM_MG", "PAWN_STORM_EG", "PASSER_BLOCKED_PENALTY", "PASSER_SUPPORTED_BONUS",
    "PAWN_PHALANX_BONUS", "BISHOP_PAWNS_SAME_COLOR_PENALTY", "TRAPPED_ROOK_PENALTY",
    "ROOK_XRAY_QUEEN_BONUS", "THREAT_PAWN_PUSH_MG", "THREAT_PAWN_PUSH_EG",
    "KS_QUEENLESS_REDUCTION_NUM", "KS_QUEENLESS_REDUCTION_DEN", "BISHOP_OUTPOST_SUPPORTED",
    "BISHOP_OUTPOST_UNSUPPORTED"
]

files = [
    "../src/eval/king.rs",
    "../src/eval/mobility.rs",
    "../src/eval/pawns.rs",
    "../src/eval/tests.rs",
    "../src/eval/types.rs",
    "../src/eval/space.rs",
    "../src/eval/threats.rs"
]

for fpath in files:
    if not os.path.exists(fpath): continue
    with open(fpath, "r") as f:
        content = f.read()
    
    for p in params:
        content = re.sub(r'\b' + p + r'\b', f'(unsafe {{ crate::eval::params::PARAMS.{p} }})', content)
        
    with open(fpath, "w") as f:
        f.write(content)
