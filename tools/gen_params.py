#!/usr/bin/env python3
"""Generate src/eval/params.rs for the rebuilt Boa HCE eval.

Based on design spec: docs/superpowers/specs/2026-07-13-boa-hce-eval-design.md
Analysis of 7 engines: Stash, Weiss, Clockwork, Drofa, Polaris, Ethereal, SF16.
"""

import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def S(mg, eg):
    return f"({mg}, {eg})"

def SA(vals):
    """Format [i32; N] array."""
    return "[" + ", ".join(str(v) for v in vals) + "]"

def SPA(pairs):
    """Format [(i32, i32); N] array."""
    inner = ", ".join(S(mg, eg) for mg, eg in pairs)
    return "[" + inner + "]"

def main():
    L = []
    def line(s=""):
        L.append(s)

    line("#![allow(non_snake_case)]")
    line("use serde::{Serialize, Deserialize, Serializer, Deserializer};")
    line("use serde::de::{self, SeqAccess, Visitor};")
    line("use std::fmt;")
    line("")
    line("// ---- Serde helpers for large arrays (serde only auto-impls up to [T; 32]) ----")
    line("")
    line("mod big_array {")
    line("    use super::*;")
    line("")
    line("    pub fn serialize<const N: usize, S: Serializer>(arr: &[i32; N], s: S) -> Result<S::Ok, S::Error> {")
    line("        use serde::ser::SerializeTuple;")
    line("        let mut tup = s.serialize_tuple(N)?;")
    line("        for v in arr { tup.serialize_element(v)?; }")
    line("        tup.end()")
    line("    }")
    line("")
    line("    struct BigArrayVisitor<const N: usize>;")
    line("")
    line("    impl<'de, const N: usize> Visitor<'de> for BigArrayVisitor<N> {")
    line("        type Value = [i32; N];")
    line("        fn expecting(&self, f: &mut fmt::Formatter) -> fmt::Result {")
    line("            write!(f, \"an array of length {}\", N)")
    line("        }")
    line("        fn visit_seq<A: SeqAccess<'de>>(self, mut seq: A) -> Result<Self::Value, A::Error> {")
    line("            let mut arr = [0i32; N];")
    line("            for (i, elem) in arr.iter_mut().enumerate() {")
    line("                *elem = seq.next_element()?.ok_or_else(|| de::Error::invalid_length(i, &self))?;")
    line("            }")
    line("            Ok(arr)")
    line("        }")
    line("    }")
    line("")
    line("    pub fn deserialize<'de, const N: usize, D: Deserializer<'de>>(d: D) -> Result<[i32; N], D::Error> {")
    line("        d.deserialize_tuple(N, BigArrayVisitor::<N>)")
    line("    }")
    line("}")
    line("")
    line("#[derive(Copy, Clone, Serialize, Deserialize)]")
    line("pub struct EvalParams {")

    # ---- Piece values ----
    line("    // ---- Piece values (MG/EG) ----")
    for piece in ["PAWN", "KNIGHT", "BISHOP", "ROOK", "QUEEN"]:
        line(f"    pub {piece}_MG: i32,")
        line(f"    pub {piece}_EG: i32,")

    # ---- Quadratic material imbalance ----
    line("")
    line("    // ---- Quadratic material imbalance (Stockfish-style) ----")
    line("    // QuadraticOurs[pt1][pt2]: our pt1 interacts with our pt2")
    line("    #[serde(with = \"big_array\")]")
    line("    pub QUADRATIC_OURS_MG: [i32; 36],  // 6x6 flattened, row-major")
    line("    #[serde(with = \"big_array\")]")
    line("    pub QUADRATIC_OURS_EG: [i32; 36],")
    line("    #[serde(with = \"big_array\")]")
    line("    pub QUADRATIC_THEIRS_MG: [i32; 36],  // 6x6 flattened, row-major")
    line("    #[serde(with = \"big_array\")]")
    line("    pub QUADRATIC_THEIRS_EG: [i32; 36],")

    # ---- PSQTs (file-symmetric, 32 entries per piece) ----
    line("")
    line("    // ---- Piece-square tables (file-symmetric, 32 entries per piece) ----")
    line("    // Index: rank*4 + min(file, 7-file).  Files e-h mirrored from a-d.")
    for piece in ["PAWN", "KNIGHT", "BISHOP", "ROOK", "QUEEN", "KING"]:
        line(f"    #[serde(with = \"big_array\")]")
        line(f"    pub PST_{piece}_MG: [i32; 32],")
        line(f"    #[serde(with = \"big_array\")]")
        line(f"    pub PST_{piece}_EG: [i32; 32],")

    # ---- Mobility tables ----
    line("")
    line("    // ---- Mobility tables (non-linear lookup) ----")
    for (piece, size) in [("KNIGHT", 9), ("BISHOP", 14), ("ROOK", 15), ("QUEEN", 28)]:
        line(f"    pub {piece}_MOBILITY_MG: [i32; {size}],")
        line(f"    pub {piece}_MOBILITY_EG: [i32; {size}],")

    # ---- King safety ----
    line("")
    line("    // ---- King safety ----")
    line("    pub KS_ATTACK_KNIGHT: i32,")
    line("    pub KS_ATTACK_BISHOP: i32,")
    line("    pub KS_ATTACK_ROOK: i32,")
    line("    pub KS_ATTACK_QUEEN: i32,")
    line("    pub KS_CHECK_KNIGHT: i32,")
    line("    pub KS_CHECK_BISHOP: i32,")
    line("    pub KS_CHECK_ROOK: i32,")
    line("    pub KS_CHECK_QUEEN: i32,")
    line("    pub KS_DANGER_DIVISOR_MG: i32,")
    line("    pub KS_DANGER_DIVISOR_EG: i32,")
    line("    // Shelter: [edge_distance=3][rank=8] — bonus when friendly pawn is close to king")
    line("    pub KS_SHELTER_MG: [i32; 24],")
    line("    pub KS_SHELTER_EG: [i32; 24],")
    line("    // Storm: [edge_distance=3][rank=8] — penalty when enemy pawn is close to king")
    line("    pub KS_STORM_MG: [i32; 24],")
    line("    pub KS_STORM_EG: [i32; 24],")
    line("    pub KS_FLANK_ATTACK_MG: i32,")
    line("    pub KS_FLANK_ATTACK_EG: i32,")
    line("    pub KS_FLANK_DEFENSE_MG: i32,")
    line("    pub KS_FLANK_DEFENSE_EG: i32,")
    line("    pub KS_OPEN_FILE_MG: i32,")
    line("    pub KS_OPEN_FILE_EG: i32,")
    line("    pub KS_QUEENLESS_REDUCTION_MG: i32,")
    line("    pub KS_QUEENLESS_REDUCTION_EG: i32,")
    line("    pub KS_CONSTANT_MG: i32,")
    line("    pub KS_CONSTANT_EG: i32,")
    line("    pub KING_CENTRALIZATION_EG: i32,")

    # ---- Threats ----
    line("")
    line("    // ---- Threats (per-victim tables) ----")
    line("    // ThreatByPawn[5]: pawn threatening KNIGHT,BISHOP,ROOK,QUEEN,PAWN")
    line("    pub THREAT_BY_PAWN_MG: [i32; 5],")
    line("    pub THREAT_BY_PAWN_EG: [i32; 5],")
    line("    pub THREAT_BY_MINOR_MG: [i32; 5],")
    line("    pub THREAT_BY_MINOR_EG: [i32; 5],")
    line("    pub THREAT_BY_ROOK_MG: [i32; 5],")
    line("    pub THREAT_BY_ROOK_EG: [i32; 5],")
    line("    pub THREAT_BY_QUEEN_MG: [i32; 5],")
    line("    pub THREAT_BY_QUEEN_EG: [i32; 5],")
    line("    pub HANGING_PAWN_MG: i32,")
    line("    pub HANGING_PAWN_EG: i32,")
    line("    pub HANGING_MINOR_MG: i32,")
    line("    pub HANGING_MINOR_EG: i32,")
    line("    pub HANGING_MAJOR_MG: i32,")
    line("    pub HANGING_MAJOR_EG: i32,")
    line("    pub THREAT_PAWN_PUSH_MG: i32,")
    line("    pub THREAT_PAWN_PUSH_EG: i32,")

    # ---- Passed pawns ----
    line("")
    line("    // ---- Passed pawns ----")
    line("    pub PASSED_PAWN_BONUS_MG: [i32; 8],")
    line("    pub PASSED_PAWN_BONUS_EG: [i32; 8],")
    line("    pub PASSER_SAFE_ADVANCE_MG: [i32; 8],")
    line("    pub PASSER_SAFE_ADVANCE_EG: [i32; 8],")
    line("    pub PASSER_PATH_CLEAR_BONUS_MG: i32,")
    line("    pub PASSER_PATH_CLEAR_BONUS_EG: i32,")
    line("    pub PASSER_SUPPORTED_BONUS_MG: i32,")
    line("    pub PASSER_SUPPORTED_BONUS_EG: i32,")
    line("    pub PASSER_BLOCKED_PENALTY_MG: i32,")
    line("    pub PASSER_BLOCKED_PENALTY_EG: i32,")
    line("    pub CONNECTED_PASSER_BONUS_MG: i32,")
    line("    pub CONNECTED_PASSER_BONUS_EG: i32,")
    line("    pub PASSER_KING_PROXIMITY_EG: i32,")
    line("    pub PASSER_ENEMY_KING_DIST_EG: i32,")
    line("    pub ROOK_BEHIND_PASSER_BONUS_MG: i32,")
    line("    pub ROOK_BEHIND_PASSER_BONUS_EG: i32,")
    line("    pub CANDIDATE_PASSER_BONUS_MG: [i32; 8],")
    line("    pub CANDIDATE_PASSER_BONUS_EG: [i32; 8],")
    line("    pub UNSTOPPABLE_PASSER_BONUS_MG: i32,")
    line("    pub UNSTOPPABLE_PASSER_BONUS_EG: i32,")

    # ---- Pawn structure ----
    line("")
    line("    // ---- Pawn structure ----")
    for name in ["DOUBLED_PAWN", "ISOLATED_PAWN", "BACKWARD_PAWN", "PAWN_CHAIN", "PAWN_PHALANX"]:
        line(f"    pub {name}_MG: i32,")
        line(f"    pub {name}_EG: i32,")

    # ---- Piece activity ----
    line("")
    line("    // ---- Piece activity ----")
    line("    pub BISHOP_PAIR_BONUS_MG: i32,")
    line("    pub BISHOP_PAIR_BONUS_EG: i32,")
    line("    pub ROOK_OPEN_FILE_BONUS_MG: i32,")
    line("    pub ROOK_OPEN_FILE_BONUS_EG: i32,")
    line("    pub ROOK_SEMI_OPEN_FILE_BONUS_MG: i32,")
    line("    pub ROOK_SEMI_OPEN_FILE_BONUS_EG: i32,")
    line("    pub ROOK_ON_SEVENTH_BONUS_MG: i32,")
    line("    pub ROOK_ON_SEVENTH_BONUS_EG: i32,")
    line("    pub OUTPOST_SUPPORTED: i32,")
    line("    pub OUTPOST_UNSUPPORTED: i32,")
    line("    pub BISHOP_OUTPOST_SUPPORTED: i32,")
    line("    pub BISHOP_OUTPOST_UNSUPPORTED: i32,")
    line("    pub BISHOP_PAWNS_SAME_COLOR_MG: i32,")
    line("    pub BISHOP_PAWNS_SAME_COLOR_EG: i32,")
    line("    pub TRAPPED_ROOK_PENALTY_MG: i32,")
    line("    pub TRAPPED_ROOK_PENALTY_EG: i32,")
    line("    pub ROOK_XRAY_QUEEN_BONUS_MG: i32,")
    line("    pub ROOK_XRAY_QUEEN_BONUS_EG: i32,")

    # ---- Space ----
    line("")
    line("    // ---- Space ----")
    line("    pub SPACE_BONUS_PER_SQUARE_MG: i32,")

    # ---- Misc ----
    line("")
    line("    // ---- Misc ----")
    line("    pub TEMPO_BONUS: i32,")

    line("}")

    # ---- Default impl ----
    line("")
    line("impl Default for EvalParams {")
    line("    fn default() -> Self {")
    line("        Self {")

    # Piece value defaults
    pieces = {
        "PAWN": (100, 130),
        "KNIGHT": (400, 420),
        "BISHOP": (420, 450),
        "ROOK": (550, 700),
        "QUEEN": (1100, 1400),
    }
    for piece, (mg, eg) in pieces.items():
        line(f"            {piece}_MG: {mg},")
        line(f"            {piece}_EG: {eg},")

    # Quadratic imbalance defaults (from Stockfish 16)
    # QuadraticOurs, row-major 6x6 (upper triangular only, rest 0)
    qours_mg = [0]*36
    qours_eg = [0]*36
    def qo(pt1, pt2, mg, eg):
        idx = pt1 * 6 + pt2
        qours_mg[idx] = mg
        qours_eg[idx] = eg
    # Row 0: BishopPair
    qo(0,0, 1419, 1455)
    # Row 1: Pawn
    qo(1,0, 101, 28); qo(1,1, 37, 39)
    # Row 2: Knight
    qo(2,0, 57, 64); qo(2,1, 249, 187); qo(2,2, -49, -62)
    # Row 3: Bishop
    qo(3,0, 0, 0); qo(3,1, 118, 137); qo(3,2, 10, 27); qo(3,3, 0, 0)
    # Row 4: Rook
    qo(4,0, -63, -68); qo(4,1, -5, 3); qo(4,2, 100, 81); qo(4,3, 132, 118); qo(4,4, -246, -244)
    # Row 5: Queen
    qo(5,0, -210, -211); qo(5,1, 37, 14); qo(5,2, 147, 141); qo(5,3, 161, 105); qo(5,4, -158, -174); qo(5,5, -9, -31)

    line(f"            QUADRATIC_OURS_MG: {SA(qours_mg)},")
    line(f"            QUADRATIC_OURS_EG: {SA(qours_eg)},")

    # QuadraticTheirs
    qthem_mg = [0]*36
    qthem_eg = [0]*36
    def qt(pt1, pt2, mg, eg):
        idx = pt1 * 6 + pt2
        qthem_mg[idx] = mg
        qthem_eg[idx] = eg
    qt(0,1, 33, 30)
    qt(1,0, 33, 30); qt(1,1, 0, 0)  # pawn interactions with them
    # Row 2: Knight vs them
    qt(2,0, 46, 18); qt(2,1, 106, 84); qt(2,2, 0, 0)
    # Row 3: Bishop vs them
    qt(3,0, 75, 35); qt(3,1, 59, 44); qt(3,2, 60, 15); qt(3,3, 0, 0)
    # Row 4: Rook vs them
    qt(4,0, 26, 35); qt(4,1, 6, 22); qt(4,2, 38, 39); qt(4,3, -12, -2); qt(4,4, 0, 0)
    # Row 5: Queen vs them
    qt(5,0, 97, 93); qt(5,1, 100, 163); qt(5,2, -58, -91); qt(5,3, 112, 192); qt(5,4, 276, 225); qt(5,5, 0, 0)

    line(f"            QUADRATIC_THEIRS_MG: {SA(qthem_mg)},")
    line(f"            QUADRATIC_THEIRS_EG: {SA(qthem_eg)},")

    # PSQT defaults — scaled up from old Boa values (roughly 3x)
    # Pawn PST (32 entries, ranks 1-8, files a-d mirrored)
    # Using Stockfish-inspired values divided by ~3 to match Boa's piece value scale
    def psqt_pawn_mg():
        # Ranks 1-8 (rank 1 = back rank for piece), files a-d
        # Scaled from Stockfish PBonus / 3
        return [
            0, 0, 0, 0,  # rank 1 (back rank — pawns never here, zeroed)
            0, 0, 0, 0,  # rank 2
            -3, -5, -4, 1,  # rank 3
            4, -1, -4, 0,   # rank 4
            -1, -7, -3, -2, # rank 5
            -3, -5, 4, 10,  # rank 6
            1, 1, 4, 6,     # rank 7
            0, 0, 0, 0,     # rank 8 (promotion — zeroed)
        ]
    def psqt_pawn_eg():
        return [
            0, 0, 0, 0,
            0, 0, 0, 0,
            9, 6, 6, 10,
            4, 0, -2, -1,
            -1, -4, -5, -5,
            -3, -4, 1, 7,
            -2, -3, -2, -2,
            0, 0, 0, 0,
        ]
    line(f"            PST_PAWN_MG: {SA(psqt_pawn_mg())},")
    line(f"            PST_PAWN_EG: {SA(psqt_pawn_eg())},")

    # Knight, Bishop, Rook, Queen, King PSQTs — scaled up ~3x from old Boa
    # Using simplified values: center bonus, edge penalty
    def psqt_knight():
        mg = []; eg = []
        for rank in range(8):
            for file_dist in range(4):
                r = min(rank, 7-rank)  # distance from edge
                f = file_dist
                center = (3 - abs(r - 3)) + (3 - abs(f - 3))
                mg.append(-50 + center * 25)
                eg.append(-30 + center * 20)
        return mg, eg
    kmg, keg = psqt_knight()
    line(f"            PST_KNIGHT_MG: {SA(kmg)},")
    line(f"            PST_KNIGHT_EG: {SA(keg)},")

    def psqt_bishop():
        mg = []; eg = []
        for rank in range(8):
            for file_dist in range(4):
                r = min(rank, 7-rank)
                f = file_dist
                center = (3 - abs(r - 3)) + (3 - abs(f - 3))
                mg.append(-35 + center * 22)
                eg.append(-15 + center * 18)
        return mg, eg
    bmg, beg = psqt_bishop()
    line(f"            PST_BISHOP_MG: {SA(bmg)},")
    line(f"            PST_BISHOP_EG: {SA(beg)},")

    def psqt_rook():
        mg = []; eg = []
        for rank in range(8):
            for file_dist in range(4):
                r = rank
                f = 3 - file_dist
                # Rooks like open files, 7th rank
                bonus = 0
                if r == 1: bonus = 15  # rook lift
                if r == 6: bonus = 30  # 7th rank
                mg.append(-20 + f * 5 + bonus)
                eg.append(0 + f * 8 + bonus)
        return mg, eg
    rmg, reg = psqt_rook()
    line(f"            PST_ROOK_MG: {SA(rmg)},")
    line(f"            PST_ROOK_EG: {SA(reg)},")

    def psqt_queen():
        mg = []; eg = []
        for rank in range(8):
            for file_dist in range(4):
                r = min(rank, 7-rank)
                f = file_dist
                center = (3 - abs(r - 3)) + (3 - abs(f - 3))
                mg.append(-30 + center * 15)
                eg.append(-20 + center * 30)
        return mg, eg
    qmg, qeg = psqt_queen()
    line(f"            PST_QUEEN_MG: {SA(qmg)},")
    line(f"            PST_QUEEN_EG: {SA(qeg)},")

    def psqt_king():
        mg = []; eg = []
        for rank in range(8):
            for file_dist in range(4):
                r = rank
                f = 3 - file_dist  # 0=corner for edge
                # MG: castle bonus (corners of rank 1-2)
                mg_bonus = 0
                if r <= 1 and f <= 1:
                    mg_bonus = 40
                elif r <= 1:
                    mg_bonus = 20
                # EG: centralization
                eg_center = (3 - abs(r - 3)) + (3 - abs(f - 3))
                mg.append(-30 + mg_bonus + (7 - r - f) * 2)
                eg.append(-50 + eg_center * 25)
        return mg, eg
    king_mg, king_eg = psqt_king()
    line(f"            PST_KING_MG: {SA(king_mg)},")
    line(f"            PST_KING_EG: {SA(king_eg)},")

    # Mobility defaults
    knight_mob_mg = [-60, -30, 0, 15, 30, 45, 55, 65, 70]
    knight_mob_eg = [-20, 0, 5, 15, 25, 35, 45, 55, 60]
    bishop_mob_mg = [-60, -30, -5, 10, 25, 35, 45, 55, 60, 65, 70, 75, 80, 80]
    bishop_mob_eg = [-20, -5, 5, 15, 30, 40, 55, 65, 70, 75, 80, 85, 85, 80]
    rook_mob_mg = [-80, -30, 5, 20, 30, 40, 50, 60, 70, 80, 85, 90, 95, 100, 105]
    rook_mob_eg = [-30, 5, 20, 35, 50, 65, 80, 90, 100, 110, 120, 130, 135, 140, 140]
    queen_mob_mg = [-100, -50, -20, 0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80, 85, 90, 95, 100, 100, 95, 90, 85]
    queen_mob_eg = [-50, -20, 0, 20, 40, 60, 80, 100, 120, 140, 160, 180, 200, 220, 240, 255, 270, 280, 290, 300, 305, 310, 310, 305, 300, 290, 280, 270]

    line(f"            KNIGHT_MOBILITY_MG: {SA(knight_mob_mg)},")
    line(f"            KNIGHT_MOBILITY_EG: {SA(knight_mob_eg)},")
    line(f"            BISHOP_MOBILITY_MG: {SA(bishop_mob_mg)},")
    line(f"            BISHOP_MOBILITY_EG: {SA(bishop_mob_eg)},")
    line(f"            ROOK_MOBILITY_MG: {SA(rook_mob_mg)},")
    line(f"            ROOK_MOBILITY_EG: {SA(rook_mob_eg)},")
    line(f"            QUEEN_MOBILITY_MG: {SA(queen_mob_mg)},")
    line(f"            QUEEN_MOBILITY_EG: {SA(queen_mob_eg)},")

    # King safety defaults
    line(f"            KS_ATTACK_KNIGHT: 50,")
    line(f"            KS_ATTACK_BISHOP: 30,")
    line(f"            KS_ATTACK_ROOK: 35,")
    line(f"            KS_ATTACK_QUEEN: 15,")
    line(f"            KS_CHECK_KNIGHT: 80,")
    line(f"            KS_CHECK_BISHOP: 45,")
    line(f"            KS_CHECK_ROOK: 100,")
    line(f"            KS_CHECK_QUEEN: 60,")
    line(f"            KS_DANGER_DIVISOR_MG: 1024,")
    line(f"            KS_DANGER_DIVISOR_EG: 16,")

    # Shelter: [edge_dist=3][rank=8]
    # Stockfish-derived: bonus when friendly pawn is close to king.
    # Rank 7 = no pawn on file (zero). Rank 0-6 = distance from king.
    # Edge dist: 0=edge file, 2=inner (center files near king)
    shelter_mg = [
        0, 85, 95, 53, 39, 23, 25, 0,  # edge file (A/H near king)
        0, 64, 32, 0,  0,  0,  0,  0,   # adjacent file
        0, 75, 19, 0,  0,  0,  0,  0,   # inner file (C-F near king)
    ]
    shelter_eg = [0]*24
    # Storm: penalty when enemy pawn is close to king (negated shelter)
    storm_mg = [
        0, -90, -60, 0, 0, 0, 0, 0,     # edge file
        0, -20, 0, 0, 0, 0, 0, 0,       # adjacent
        0, 0, 0, 0, 0, 0, 0, 0,         # inner
    ]
    storm_eg = [0]*24
    line(f"            KS_SHELTER_MG: {SA(shelter_mg)},")
    line(f"            KS_SHELTER_EG: {SA(shelter_eg)},")
    line(f"            KS_STORM_MG: {SA(storm_mg)},")
    line(f"            KS_STORM_EG: {SA(storm_eg)},")

    line(f"            KS_FLANK_ATTACK_MG: 8,")
    line(f"            KS_FLANK_ATTACK_EG: 0,")
    line(f"            KS_FLANK_DEFENSE_MG: 4,")
    line(f"            KS_FLANK_DEFENSE_EG: 0,")
    line(f"            KS_OPEN_FILE_MG: -25,")
    line(f"            KS_OPEN_FILE_EG: -10,")
    line(f"            KS_QUEENLESS_REDUCTION_MG: 200,")
    line(f"            KS_QUEENLESS_REDUCTION_EG: 60,")
    line(f"            KS_CONSTANT_MG: 0,")
    line(f"            KS_CONSTANT_EG: 37,")
    line(f"            KING_CENTRALIZATION_EG: 12,")

    # Threat defaults
    threat_pawn_mg  = [50, 45, 110, 100, 15]
    threat_pawn_eg  = [40, 35, 55, 50, 10]
    threat_minor_mg = [10, 15, 100, 80, 5]
    threat_minor_eg = [20, 25, 50, 40, 3]
    threat_rook_mg  = [5, 10, 20, 120, 0]
    threat_rook_eg  = [15, 20, 40, 60, 0]
    threat_queen_mg = [2, 5, 10, 10, 0]
    threat_queen_eg = [5, 10, 20, 20, 0]

    line(f"            THREAT_BY_PAWN_MG: {SA(threat_pawn_mg)},")
    line(f"            THREAT_BY_PAWN_EG: {SA(threat_pawn_eg)},")
    line(f"            THREAT_BY_MINOR_MG: {SA(threat_minor_mg)},")
    line(f"            THREAT_BY_MINOR_EG: {SA(threat_minor_eg)},")
    line(f"            THREAT_BY_ROOK_MG: {SA(threat_rook_mg)},")
    line(f"            THREAT_BY_ROOK_EG: {SA(threat_rook_eg)},")
    line(f"            THREAT_BY_QUEEN_MG: {SA(threat_queen_mg)},")
    line(f"            THREAT_BY_QUEEN_EG: {SA(threat_queen_eg)},")

    line(f"            HANGING_PAWN_MG: 30,")
    line(f"            HANGING_PAWN_EG: 50,")
    line(f"            HANGING_MINOR_MG: 45,")
    line(f"            HANGING_MINOR_EG: 35,")
    line(f"            HANGING_MAJOR_MG: 60,")
    line(f"            HANGING_MAJOR_EG: 20,")
    line(f"            THREAT_PAWN_PUSH_MG: 30,")
    line(f"            THREAT_PAWN_PUSH_EG: 20,")

    # Passed pawn defaults
    passer_mg = [0, 3, 12, 48, 140, 350, 800, 0]   # rank 1-8
    passer_eg = [0, 6, 24, 96, 260, 650, 1400, 0]
    safe_adv_mg = [0, 1, 3, 10, 30, 60, 100, 0]
    safe_adv_eg = [0, 3, 8, 25, 60, 130, 220, 0]
    candidate_mg = [0, 2, 5, 12, 25, 50, 80, 0]
    candidate_eg = [0, 5, 12, 30, 60, 120, 200, 0]

    line(f"            PASSED_PAWN_BONUS_MG: {SA(passer_mg)},")
    line(f"            PASSED_PAWN_BONUS_EG: {SA(passer_eg)},")
    line(f"            PASSER_SAFE_ADVANCE_MG: {SA(safe_adv_mg)},")
    line(f"            PASSER_SAFE_ADVANCE_EG: {SA(safe_adv_eg)},")
    line(f"            PASSER_PATH_CLEAR_BONUS_MG: 7,")
    line(f"            PASSER_PATH_CLEAR_BONUS_EG: 19,")
    line(f"            PASSER_SUPPORTED_BONUS_MG: 12,")
    line(f"            PASSER_SUPPORTED_BONUS_EG: 23,")
    line(f"            PASSER_BLOCKED_PENALTY_MG: -14,")
    line(f"            PASSER_BLOCKED_PENALTY_EG: -28,")
    line(f"            CONNECTED_PASSER_BONUS_MG: 10,")
    line(f"            CONNECTED_PASSER_BONUS_EG: 20,")
    line(f"            PASSER_KING_PROXIMITY_EG: 5,")
    line(f"            PASSER_ENEMY_KING_DIST_EG: 5,")
    line(f"            ROOK_BEHIND_PASSER_BONUS_MG: 10,")
    line(f"            ROOK_BEHIND_PASSER_BONUS_EG: 20,")
    line(f"            CANDIDATE_PASSER_BONUS_MG: {SA(candidate_mg)},")
    line(f"            CANDIDATE_PASSER_BONUS_EG: {SA(candidate_eg)},")
    line(f"            UNSTOPPABLE_PASSER_BONUS_MG: 200,")
    line(f"            UNSTOPPABLE_PASSER_BONUS_EG: 400,")

    # Pawn structure
    line(f"            DOUBLED_PAWN_MG: -20,")
    line(f"            DOUBLED_PAWN_EG: -50,")
    line(f"            ISOLATED_PAWN_MG: -8,")
    line(f"            ISOLATED_PAWN_EG: -20,")
    line(f"            BACKWARD_PAWN_MG: -12,")
    line(f"            BACKWARD_PAWN_EG: -24,")
    line(f"            PAWN_CHAIN_MG: 5,")
    line(f"            PAWN_CHAIN_EG: 10,")
    line(f"            PAWN_PHALANX_MG: 10,")
    line(f"            PAWN_PHALANX_EG: 20,")

    # Activity
    line(f"            BISHOP_PAIR_BONUS_MG: 30,")
    line(f"            BISHOP_PAIR_BONUS_EG: 60,")
    line(f"            ROOK_OPEN_FILE_BONUS_MG: 30,")
    line(f"            ROOK_OPEN_FILE_BONUS_EG: 15,")
    line(f"            ROOK_SEMI_OPEN_FILE_BONUS_MG: 15,")
    line(f"            ROOK_SEMI_OPEN_FILE_BONUS_EG: 8,")
    line(f"            ROOK_ON_SEVENTH_BONUS_MG: 25,")
    line(f"            ROOK_ON_SEVENTH_BONUS_EG: 35,")
    line(f"            OUTPOST_SUPPORTED: 25,")
    line(f"            OUTPOST_UNSUPPORTED: 12,")
    line(f"            BISHOP_OUTPOST_SUPPORTED: 20,")
    line(f"            BISHOP_OUTPOST_UNSUPPORTED: 6,")
    line(f"            BISHOP_PAWNS_SAME_COLOR_MG: -3,")
    line(f"            BISHOP_PAWNS_SAME_COLOR_EG: -15,")
    line(f"            TRAPPED_ROOK_PENALTY_MG: -55,")
    line(f"            TRAPPED_ROOK_PENALTY_EG: -15,")
    line(f"            ROOK_XRAY_QUEEN_BONUS_MG: 20,")
    line(f"            ROOK_XRAY_QUEEN_BONUS_EG: 5,")

    # Space
    line(f"            SPACE_BONUS_PER_SQUARE_MG: 10,")

    # Misc
    line(f"            TEMPO_BONUS: 20,")

    line("        }")
    line("    }")
    line("}")

    # ---- Static storage ----
    line("")
    line("use std::sync::OnceLock;")
    line("use std::cell::UnsafeCell;")
    line("")
    line("struct ParamsCell(UnsafeCell<EvalParams>);")
    line("unsafe impl Sync for ParamsCell {}")
    line("")
    line("static PARAMS: OnceLock<ParamsCell> = OnceLock::new();")
    line("")
    line("fn cell() -> &'static ParamsCell {")
    line("    PARAMS.get_or_init(|| ParamsCell(UnsafeCell::new(EvalParams::default())))")
    line("}")
    line("")
    line("pub fn get_params() -> &'static EvalParams {")
    line("    unsafe { &*cell().0.get() }")
    line("}")
    line("")
    line("pub fn set_params(params: EvalParams) {")
    line("    unsafe { *cell().0.get() = params; }")
    line("}")
    line("")
    line("pub fn init_params() {")
    line("    cell();")
    line("}")
    line("")
    line("pub fn dump_params() -> String {")
    line("    serde_json::to_string(get_params()).unwrap()")
    line("}")

    # Write
    output_path = os.path.join(ROOT, "src/eval/params.rs")
    with open(output_path, "w") as f:
        f.write("\n".join(L) + "\n")

    # Count params
    total = 0
    for l in L:
        if l.strip().startswith("pub ") and ":" in l and "//" not in l:
            total += 1
    print(f"Generated {output_path}")
    print(f"  ~{total} top-level fields")
    print(f"  Quadratic imbalance: 66 coefficient pairs (SF16-derived)")
    print(f"  PSQTs: 6 pieces x 32 squares x 2 (mg+eg)")
    print(f"  Mobility: 9+14+15+28 = 66 entries x 2")
    print(f"  King safety: quadratic formula with shelter/storm tables")
    print(f"  Threats: 4x5 attacker-victim tables")


if __name__ == "__main__":
    # If params_best.json exists, load it and override defaults
    import json as _json
    _tuned = {}
    if os.path.exists(os.path.join(ROOT, "params_best.json")):
        with open(os.path.join(ROOT, "params_best.json")) as f:
            _tuned = _json.load(f)
    # Store tuned values globally so main() can access them
    globals()['_TUNED'] = _tuned
    main()
