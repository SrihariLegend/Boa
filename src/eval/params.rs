#![allow(non_snake_case)]
use serde::{Serialize, Deserialize, Serializer, Deserializer};
use serde::de::{self, SeqAccess, Visitor};
use std::fmt;

// ---- Serde helpers for large arrays (serde only auto-impls up to [T; 32]) ----

mod big_array {
    use super::*;

    pub fn serialize<const N: usize, S: Serializer>(arr: &[i32; N], s: S) -> Result<S::Ok, S::Error> {
        use serde::ser::SerializeTuple;
        let mut tup = s.serialize_tuple(N)?;
        for v in arr { tup.serialize_element(v)?; }
        tup.end()
    }

    struct BigArrayVisitor<const N: usize>;

    impl<'de, const N: usize> Visitor<'de> for BigArrayVisitor<N> {
        type Value = [i32; N];
        fn expecting(&self, f: &mut fmt::Formatter) -> fmt::Result {
            write!(f, "an array of length {}", N)
        }
        fn visit_seq<A: SeqAccess<'de>>(self, mut seq: A) -> Result<Self::Value, A::Error> {
            let mut arr = [0i32; N];
            for (i, elem) in arr.iter_mut().enumerate() {
                *elem = seq.next_element()?.ok_or_else(|| de::Error::invalid_length(i, &self))?;
            }
            Ok(arr)
        }
    }

    pub fn deserialize<'de, const N: usize, D: Deserializer<'de>>(d: D) -> Result<[i32; N], D::Error> {
        d.deserialize_tuple(N, BigArrayVisitor::<N>)
    }
}

#[derive(Copy, Clone, Serialize, Deserialize)]
pub struct EvalParams {
    // ---- Piece values (MG/EG) ----
    pub PAWN_MG: i32,
    pub PAWN_EG: i32,
    pub KNIGHT_MG: i32,
    pub KNIGHT_EG: i32,
    pub BISHOP_MG: i32,
    pub BISHOP_EG: i32,
    pub ROOK_MG: i32,
    pub ROOK_EG: i32,
    pub QUEEN_MG: i32,
    pub QUEEN_EG: i32,

    // ---- Quadratic material imbalance (Stockfish-style) ----
    // QuadraticOurs[pt1][pt2]: our pt1 interacts with our pt2
    #[serde(with = "big_array")]
    pub QUADRATIC_OURS_MG: [i32; 36],  // 6x6 flattened, row-major
    #[serde(with = "big_array")]
    pub QUADRATIC_OURS_EG: [i32; 36],
    #[serde(with = "big_array")]
    pub QUADRATIC_THEIRS_MG: [i32; 36],  // 6x6 flattened, row-major
    #[serde(with = "big_array")]
    pub QUADRATIC_THEIRS_EG: [i32; 36],

    // ---- Piece-square tables (file-symmetric, 32 entries per piece) ----
    // Index: rank*4 + min(file, 7-file).  Files e-h mirrored from a-d.
    #[serde(with = "big_array")]
    pub PST_PAWN_MG: [i32; 32],
    #[serde(with = "big_array")]
    pub PST_PAWN_EG: [i32; 32],
    #[serde(with = "big_array")]
    pub PST_KNIGHT_MG: [i32; 32],
    #[serde(with = "big_array")]
    pub PST_KNIGHT_EG: [i32; 32],
    #[serde(with = "big_array")]
    pub PST_BISHOP_MG: [i32; 32],
    #[serde(with = "big_array")]
    pub PST_BISHOP_EG: [i32; 32],
    #[serde(with = "big_array")]
    pub PST_ROOK_MG: [i32; 32],
    #[serde(with = "big_array")]
    pub PST_ROOK_EG: [i32; 32],
    #[serde(with = "big_array")]
    pub PST_QUEEN_MG: [i32; 32],
    #[serde(with = "big_array")]
    pub PST_QUEEN_EG: [i32; 32],
    #[serde(with = "big_array")]
    pub PST_KING_MG: [i32; 32],
    #[serde(with = "big_array")]
    pub PST_KING_EG: [i32; 32],

    // ---- Mobility tables (non-linear lookup) ----
    pub KNIGHT_MOBILITY_MG: [i32; 9],
    pub KNIGHT_MOBILITY_EG: [i32; 9],
    pub BISHOP_MOBILITY_MG: [i32; 14],
    pub BISHOP_MOBILITY_EG: [i32; 14],
    pub ROOK_MOBILITY_MG: [i32; 15],
    pub ROOK_MOBILITY_EG: [i32; 15],
    pub QUEEN_MOBILITY_MG: [i32; 28],
    pub QUEEN_MOBILITY_EG: [i32; 28],

    // ---- King safety ----
    pub KS_ATTACK_KNIGHT: i32,
    pub KS_ATTACK_BISHOP: i32,
    pub KS_ATTACK_ROOK: i32,
    pub KS_ATTACK_QUEEN: i32,
    pub KS_CHECK_KNIGHT: i32,
    pub KS_CHECK_BISHOP: i32,
    pub KS_CHECK_ROOK: i32,
    pub KS_CHECK_QUEEN: i32,
    pub KS_DANGER_DIVISOR_MG: i32,
    pub KS_DANGER_DIVISOR_EG: i32,
    // Shelter: [edge_distance=3][rank=8] — bonus when friendly pawn is close to king
    pub KS_SHELTER_MG: [i32; 24],
    pub KS_SHELTER_EG: [i32; 24],
    // Storm: [edge_distance=3][rank=8] — penalty when enemy pawn is close to king
    pub KS_STORM_MG: [i32; 24],
    pub KS_STORM_EG: [i32; 24],
    pub KS_FLANK_ATTACK_MG: i32,
    pub KS_FLANK_ATTACK_EG: i32,
    pub KS_FLANK_DEFENSE_MG: i32,
    pub KS_FLANK_DEFENSE_EG: i32,
    pub KS_OPEN_FILE_MG: i32,
    pub KS_OPEN_FILE_EG: i32,
    pub KS_QUEENLESS_REDUCTION_MG: i32,
    pub KS_QUEENLESS_REDUCTION_EG: i32,
    pub KS_CONSTANT_MG: i32,
    pub KS_CONSTANT_EG: i32,
    pub KING_CENTRALIZATION_EG: i32,

    // ---- Threats (per-victim tables) ----
    // ThreatByPawn[5]: pawn threatening KNIGHT,BISHOP,ROOK,QUEEN,PAWN
    pub THREAT_BY_PAWN_MG: [i32; 5],
    pub THREAT_BY_PAWN_EG: [i32; 5],
    pub THREAT_BY_MINOR_MG: [i32; 5],
    pub THREAT_BY_MINOR_EG: [i32; 5],
    pub THREAT_BY_ROOK_MG: [i32; 5],
    pub THREAT_BY_ROOK_EG: [i32; 5],
    pub THREAT_BY_QUEEN_MG: [i32; 5],
    pub THREAT_BY_QUEEN_EG: [i32; 5],
    pub HANGING_PAWN_MG: i32,
    pub HANGING_PAWN_EG: i32,
    pub HANGING_MINOR_MG: i32,
    pub HANGING_MINOR_EG: i32,
    pub HANGING_MAJOR_MG: i32,
    pub HANGING_MAJOR_EG: i32,
    pub THREAT_PAWN_PUSH_MG: i32,
    pub THREAT_PAWN_PUSH_EG: i32,

    // ---- Passed pawns ----
    pub PASSED_PAWN_BONUS_MG: [i32; 8],
    pub PASSED_PAWN_BONUS_EG: [i32; 8],
    pub PASSER_SAFE_ADVANCE_MG: [i32; 8],
    pub PASSER_SAFE_ADVANCE_EG: [i32; 8],
    pub PASSER_PATH_CLEAR_BONUS_MG: i32,
    pub PASSER_PATH_CLEAR_BONUS_EG: i32,
    pub PASSER_SUPPORTED_BONUS_MG: i32,
    pub PASSER_SUPPORTED_BONUS_EG: i32,
    pub PASSER_BLOCKED_PENALTY_MG: i32,
    pub PASSER_BLOCKED_PENALTY_EG: i32,
    pub CONNECTED_PASSER_BONUS_MG: i32,
    pub CONNECTED_PASSER_BONUS_EG: i32,
    pub PASSER_KING_PROXIMITY_EG: i32,
    pub PASSER_ENEMY_KING_DIST_EG: i32,
    pub ROOK_BEHIND_PASSER_BONUS_MG: i32,
    pub ROOK_BEHIND_PASSER_BONUS_EG: i32,
    pub CANDIDATE_PASSER_BONUS_MG: [i32; 8],
    pub CANDIDATE_PASSER_BONUS_EG: [i32; 8],
    pub UNSTOPPABLE_PASSER_BONUS_MG: i32,
    pub UNSTOPPABLE_PASSER_BONUS_EG: i32,

    // ---- Pawn structure ----
    pub DOUBLED_PAWN_MG: i32,
    pub DOUBLED_PAWN_EG: i32,
    pub ISOLATED_PAWN_MG: i32,
    pub ISOLATED_PAWN_EG: i32,
    pub BACKWARD_PAWN_MG: i32,
    pub BACKWARD_PAWN_EG: i32,
    pub PAWN_CHAIN_MG: i32,
    pub PAWN_CHAIN_EG: i32,
    pub PAWN_PHALANX_MG: i32,
    pub PAWN_PHALANX_EG: i32,

    // ---- Piece activity ----
    pub BISHOP_PAIR_BONUS_MG: i32,
    pub BISHOP_PAIR_BONUS_EG: i32,
    pub ROOK_OPEN_FILE_BONUS_MG: i32,
    pub ROOK_OPEN_FILE_BONUS_EG: i32,
    pub ROOK_SEMI_OPEN_FILE_BONUS_MG: i32,
    pub ROOK_SEMI_OPEN_FILE_BONUS_EG: i32,
    pub ROOK_ON_SEVENTH_BONUS_MG: i32,
    pub ROOK_ON_SEVENTH_BONUS_EG: i32,
    pub OUTPOST_SUPPORTED: i32,
    pub OUTPOST_UNSUPPORTED: i32,
    pub BISHOP_OUTPOST_SUPPORTED: i32,
    pub BISHOP_OUTPOST_UNSUPPORTED: i32,
    pub BISHOP_PAWNS_SAME_COLOR_MG: i32,
    pub BISHOP_PAWNS_SAME_COLOR_EG: i32,
    pub TRAPPED_ROOK_PENALTY_MG: i32,
    pub TRAPPED_ROOK_PENALTY_EG: i32,
    pub ROOK_XRAY_QUEEN_BONUS_MG: i32,
    pub ROOK_XRAY_QUEEN_BONUS_EG: i32,

    // ---- Space ----
    pub SPACE_BONUS_PER_SQUARE_MG: i32,

    // ---- Misc ----
    pub TEMPO_BONUS: i32,
}

impl Default for EvalParams {
    fn default() -> Self {
        Self {
            PAWN_MG: 100,
            PAWN_EG: 130,
            KNIGHT_MG: 400,
            KNIGHT_EG: 420,
            BISHOP_MG: 420,
            BISHOP_EG: 450,
            ROOK_MG: 550,
            ROOK_EG: 700,
            QUEEN_MG: 1100,
            QUEEN_EG: 1400,
            QUADRATIC_OURS_MG: [1419, 0, 0, 0, 0, 0, 101, 37, 0, 0, 0, 0, 57, 249, -49, 0, 0, 0, 0, 118, 10, 0, 0, 0, -63, -5, 100, 132, -246, 0, -210, 37, 147, 161, -158, -9],
            QUADRATIC_OURS_EG: [1455, 0, 0, 0, 0, 0, 28, 39, 0, 0, 0, 0, 64, 187, -62, 0, 0, 0, 0, 137, 27, 0, 0, 0, -68, 3, 81, 118, -244, 0, -211, 14, 141, 105, -174, -31],
            QUADRATIC_THEIRS_MG: [0, 33, 0, 0, 0, 0, 33, 0, 0, 0, 0, 0, 46, 106, 0, 0, 0, 0, 75, 59, 60, 0, 0, 0, 26, 6, 38, -12, 0, 0, 97, 100, -58, 112, 276, 0],
            QUADRATIC_THEIRS_EG: [0, 30, 0, 0, 0, 0, 30, 0, 0, 0, 0, 0, 18, 84, 0, 0, 0, 0, 35, 44, 15, 0, 0, 0, 35, 22, 39, -2, 0, 0, 93, 163, -91, 192, 225, 0],
            PST_PAWN_MG: [0, 0, 0, 0, 0, 0, 0, 0, -3, -5, -4, 1, 4, -1, -4, 0, -1, -7, -3, -2, -3, -5, 4, 10, 1, 1, 4, 6, 0, 0, 0, 0],
            PST_PAWN_EG: [0, 0, 0, 0, 0, 0, 0, 0, 9, 6, 6, 10, 4, 0, -2, -1, -1, -4, -5, -5, -3, -4, 1, 7, -2, -3, -2, -2, 0, 0, 0, 0],
            PST_KNIGHT_MG: [-50, -25, 0, 25, -25, 0, 25, 50, 0, 25, 50, 75, 25, 50, 75, 100, 25, 50, 75, 100, 0, 25, 50, 75, -25, 0, 25, 50, -50, -25, 0, 25],
            PST_KNIGHT_EG: [-30, -10, 10, 30, -10, 10, 30, 50, 10, 30, 50, 70, 30, 50, 70, 90, 30, 50, 70, 90, 10, 30, 50, 70, -10, 10, 30, 50, -30, -10, 10, 30],
            PST_BISHOP_MG: [-35, -13, 9, 31, -13, 9, 31, 53, 9, 31, 53, 75, 31, 53, 75, 97, 31, 53, 75, 97, 9, 31, 53, 75, -13, 9, 31, 53, -35, -13, 9, 31],
            PST_BISHOP_EG: [-15, 3, 21, 39, 3, 21, 39, 57, 21, 39, 57, 75, 39, 57, 75, 93, 39, 57, 75, 93, 21, 39, 57, 75, 3, 21, 39, 57, -15, 3, 21, 39],
            PST_ROOK_MG: [-5, -10, -15, -20, 10, 5, 0, -5, -5, -10, -15, -20, -5, -10, -15, -20, -5, -10, -15, -20, -5, -10, -15, -20, 25, 20, 15, 10, -5, -10, -15, -20],
            PST_ROOK_EG: [24, 16, 8, 0, 39, 31, 23, 15, 24, 16, 8, 0, 24, 16, 8, 0, 24, 16, 8, 0, 24, 16, 8, 0, 54, 46, 38, 30, 24, 16, 8, 0],
            PST_QUEEN_MG: [-30, -15, 0, 15, -15, 0, 15, 30, 0, 15, 30, 45, 15, 30, 45, 60, 15, 30, 45, 60, 0, 15, 30, 45, -15, 0, 15, 30, -30, -15, 0, 15],
            PST_QUEEN_EG: [-20, 10, 40, 70, 10, 40, 70, 100, 40, 70, 100, 130, 70, 100, 130, 160, 70, 100, 130, 160, 40, 70, 100, 130, 10, 40, 70, 100, -20, 10, 40, 70],
            PST_KING_MG: [-2, 0, 22, 24, -4, -2, 20, 22, -26, -24, -22, -20, -28, -26, -24, -22, -30, -28, -26, -24, -32, -30, -28, -26, -34, -32, -30, -28, -36, -34, -32, -30],
            PST_KING_EG: [25, 0, -25, -50, 50, 25, 0, -25, 75, 50, 25, 0, 100, 75, 50, 25, 75, 50, 25, 0, 50, 25, 0, -25, 25, 0, -25, -50, 0, -25, -50, -75],
            KNIGHT_MOBILITY_MG: [-60, -30, 0, 15, 30, 45, 55, 65, 70],
            KNIGHT_MOBILITY_EG: [-20, 0, 5, 15, 25, 35, 45, 55, 60],
            BISHOP_MOBILITY_MG: [-60, -30, -5, 10, 25, 35, 45, 55, 60, 65, 70, 75, 80, 80],
            BISHOP_MOBILITY_EG: [-20, -5, 5, 15, 30, 40, 55, 65, 70, 75, 80, 85, 85, 80],
            ROOK_MOBILITY_MG: [-80, -30, 5, 20, 30, 40, 50, 60, 70, 80, 85, 90, 95, 100, 105],
            ROOK_MOBILITY_EG: [-30, 5, 20, 35, 50, 65, 80, 90, 100, 110, 120, 130, 135, 140, 140],
            QUEEN_MOBILITY_MG: [-100, -50, -20, 0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80, 85, 90, 95, 100, 100, 95, 90, 85],
            QUEEN_MOBILITY_EG: [-50, -20, 0, 20, 40, 60, 80, 100, 120, 140, 160, 180, 200, 220, 240, 255, 270, 280, 290, 300, 305, 310, 310, 305, 300, 290, 280, 270],
            KS_ATTACK_KNIGHT: 80,
            KS_ATTACK_BISHOP: 60,
            KS_ATTACK_ROOK: 70,
            KS_ATTACK_QUEEN: 35,
            KS_CHECK_KNIGHT: 150,
            KS_CHECK_BISHOP: 100,
            KS_CHECK_ROOK: 200,
            KS_CHECK_QUEEN: 120,
            KS_DANGER_DIVISOR_MG: 256,
            KS_DANGER_DIVISOR_EG: 16,
            KS_SHELTER_MG: [0, 85, 95, 53, 39, 23, 25, 0, 0, 64, 32, 0, 0, 0, 0, 0, 0, 75, 19, 0, 0, 0, 0, 0],
            KS_SHELTER_EG: [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
            KS_STORM_MG: [0, -90, -60, 0, 0, 0, 0, 0, 0, -20, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
            KS_STORM_EG: [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
            KS_FLANK_ATTACK_MG: 8,
            KS_FLANK_ATTACK_EG: 0,
            KS_FLANK_DEFENSE_MG: 4,
            KS_FLANK_DEFENSE_EG: 0,
            KS_OPEN_FILE_MG: -25,
            KS_OPEN_FILE_EG: -10,
            KS_QUEENLESS_REDUCTION_MG: 200,
            KS_QUEENLESS_REDUCTION_EG: 60,
            KS_CONSTANT_MG: 0,
            KS_CONSTANT_EG: 37,
            KING_CENTRALIZATION_EG: 12,
            THREAT_BY_PAWN_MG: [50, 45, 110, 100, 15],
            THREAT_BY_PAWN_EG: [40, 35, 55, 50, 10],
            THREAT_BY_MINOR_MG: [10, 15, 100, 80, 5],
            THREAT_BY_MINOR_EG: [20, 25, 50, 40, 3],
            THREAT_BY_ROOK_MG: [5, 10, 20, 120, 0],
            THREAT_BY_ROOK_EG: [15, 20, 40, 60, 0],
            THREAT_BY_QUEEN_MG: [2, 5, 10, 10, 0],
            THREAT_BY_QUEEN_EG: [5, 10, 20, 20, 0],
            HANGING_PAWN_MG: 30,
            HANGING_PAWN_EG: 50,
            HANGING_MINOR_MG: 45,
            HANGING_MINOR_EG: 35,
            HANGING_MAJOR_MG: 60,
            HANGING_MAJOR_EG: 20,
            THREAT_PAWN_PUSH_MG: 30,
            THREAT_PAWN_PUSH_EG: 20,
            PASSED_PAWN_BONUS_MG: [0, 2, 5, 20, 60, 120, 200, 0],
            PASSED_PAWN_BONUS_EG: [0, 5, 15, 50, 120, 260, 450, 0],
            PASSER_SAFE_ADVANCE_MG: [0, 1, 3, 10, 30, 60, 100, 0],
            PASSER_SAFE_ADVANCE_EG: [0, 3, 8, 25, 60, 130, 220, 0],
            PASSER_PATH_CLEAR_BONUS_MG: 7,
            PASSER_PATH_CLEAR_BONUS_EG: 19,
            PASSER_SUPPORTED_BONUS_MG: 12,
            PASSER_SUPPORTED_BONUS_EG: 23,
            PASSER_BLOCKED_PENALTY_MG: -14,
            PASSER_BLOCKED_PENALTY_EG: -28,
            CONNECTED_PASSER_BONUS_MG: 10,
            CONNECTED_PASSER_BONUS_EG: 20,
            PASSER_KING_PROXIMITY_EG: 5,
            PASSER_ENEMY_KING_DIST_EG: 5,
            ROOK_BEHIND_PASSER_BONUS_MG: 10,
            ROOK_BEHIND_PASSER_BONUS_EG: 20,
            CANDIDATE_PASSER_BONUS_MG: [0, 2, 5, 12, 25, 50, 80, 0],
            CANDIDATE_PASSER_BONUS_EG: [0, 5, 12, 30, 60, 120, 200, 0],
            UNSTOPPABLE_PASSER_BONUS_MG: 200,
            UNSTOPPABLE_PASSER_BONUS_EG: 400,
            DOUBLED_PAWN_MG: -20,
            DOUBLED_PAWN_EG: -50,
            ISOLATED_PAWN_MG: -8,
            ISOLATED_PAWN_EG: -20,
            BACKWARD_PAWN_MG: -12,
            BACKWARD_PAWN_EG: -24,
            PAWN_CHAIN_MG: 5,
            PAWN_CHAIN_EG: 10,
            PAWN_PHALANX_MG: 10,
            PAWN_PHALANX_EG: 20,
            BISHOP_PAIR_BONUS_MG: 30,
            BISHOP_PAIR_BONUS_EG: 60,
            ROOK_OPEN_FILE_BONUS_MG: 30,
            ROOK_OPEN_FILE_BONUS_EG: 15,
            ROOK_SEMI_OPEN_FILE_BONUS_MG: 15,
            ROOK_SEMI_OPEN_FILE_BONUS_EG: 8,
            ROOK_ON_SEVENTH_BONUS_MG: 25,
            ROOK_ON_SEVENTH_BONUS_EG: 35,
            OUTPOST_SUPPORTED: 25,
            OUTPOST_UNSUPPORTED: 12,
            BISHOP_OUTPOST_SUPPORTED: 20,
            BISHOP_OUTPOST_UNSUPPORTED: 6,
            BISHOP_PAWNS_SAME_COLOR_MG: -3,
            BISHOP_PAWNS_SAME_COLOR_EG: -15,
            TRAPPED_ROOK_PENALTY_MG: -55,
            TRAPPED_ROOK_PENALTY_EG: -15,
            ROOK_XRAY_QUEEN_BONUS_MG: 20,
            ROOK_XRAY_QUEEN_BONUS_EG: 5,
            SPACE_BONUS_PER_SQUARE_MG: 10,
            TEMPO_BONUS: 20,
        }
    }
}

use std::sync::OnceLock;
use std::cell::UnsafeCell;

struct ParamsCell(UnsafeCell<EvalParams>);
unsafe impl Sync for ParamsCell {}

static PARAMS: OnceLock<ParamsCell> = OnceLock::new();

fn cell() -> &'static ParamsCell {
    PARAMS.get_or_init(|| ParamsCell(UnsafeCell::new(EvalParams::default())))
}

pub fn get_params() -> &'static EvalParams {
    unsafe { &*cell().0.get() }
}

pub fn set_params(params: EvalParams) {
    unsafe { *cell().0.get() = params; }
}

pub fn init_params() {
    cell();
}

pub fn dump_params() -> String {
    serde_json::to_string(get_params()).unwrap()
}
