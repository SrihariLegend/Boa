#![allow(non_snake_case)]
use serde::{Serialize, Deserialize, Serializer, Deserializer};
use serde::de::{self, SeqAccess, Visitor};
use std::fmt;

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
        fn expecting(&self, f: &mut fmt::Formatter) -> fmt::Result { write!(f, "array of length {}", N) }
        fn visit_seq<A: SeqAccess<'de>>(self, mut seq: A) -> Result<Self::Value, A::Error> {
            let mut arr = [0i32; N];
            for (i, elem) in arr.iter_mut().enumerate() { *elem = seq.next_element()?.ok_or_else(|| de::Error::invalid_length(i, &self))?; }
            Ok(arr)
        }
    }
    pub fn deserialize<'de, const N: usize, D: Deserializer<'de>>(d: D) -> Result<[i32; N], D::Error> {
        d.deserialize_tuple(N, BigArrayVisitor::<N>)
    }
}

#[derive(Copy, Clone, Serialize, Deserialize)]
pub struct EvalParams {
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
    #[serde(with = "big_array")]
    pub KNIGHT_MOBILITY_MG: [i32; 9],
    #[serde(with = "big_array")]
    pub KNIGHT_MOBILITY_EG: [i32; 9],
    #[serde(with = "big_array")]
    pub BISHOP_MOBILITY_MG: [i32; 14],
    #[serde(with = "big_array")]
    pub BISHOP_MOBILITY_EG: [i32; 14],
    #[serde(with = "big_array")]
    pub ROOK_MOBILITY_MG: [i32; 15],
    #[serde(with = "big_array")]
    pub ROOK_MOBILITY_EG: [i32; 15],
    #[serde(with = "big_array")]
    pub QUEEN_MOBILITY_MG: [i32; 28],
    #[serde(with = "big_array")]
    pub QUEEN_MOBILITY_EG: [i32; 28],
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
    #[serde(with = "big_array")]
    pub KS_SHELTER_MG: [i32; 24],
    #[serde(with = "big_array")]
    pub KS_SHELTER_EG: [i32; 24],
    pub KS_OPEN_FILE_MG: i32,
    pub KS_OPEN_FILE_EG: i32,
    pub KS_QUEENLESS_REDUCTION_MG: i32,
    pub KS_QUEENLESS_REDUCTION_EG: i32,
    pub KS_CONSTANT_MG: i32,
    pub KS_CONSTANT_EG: i32,
    pub KING_CENTRALIZATION_EG: i32,
    #[serde(with = "big_array")]
    pub THREAT_BY_PAWN_MG: [i32; 5],
    #[serde(with = "big_array")]
    pub THREAT_BY_PAWN_EG: [i32; 5],
    #[serde(with = "big_array")]
    pub THREAT_BY_MINOR_MG: [i32; 5],
    #[serde(with = "big_array")]
    pub THREAT_BY_MINOR_EG: [i32; 5],
    #[serde(with = "big_array")]
    pub THREAT_BY_ROOK_MG: [i32; 5],
    #[serde(with = "big_array")]
    pub THREAT_BY_ROOK_EG: [i32; 5],
    #[serde(with = "big_array")]
    pub THREAT_BY_QUEEN_MG: [i32; 5],
    #[serde(with = "big_array")]
    pub THREAT_BY_QUEEN_EG: [i32; 5],
    pub HANGING_PAWN_MG: i32,
    pub HANGING_PAWN_EG: i32,
    pub HANGING_MINOR_MG: i32,
    pub HANGING_MINOR_EG: i32,
    pub HANGING_MAJOR_MG: i32,
    pub HANGING_MAJOR_EG: i32,
    pub THREAT_PAWN_PUSH_MG: i32,
    pub THREAT_PAWN_PUSH_EG: i32,
    #[serde(with = "big_array")]
    pub PASSED_PAWN_BONUS_MG: [i32; 8],
    #[serde(with = "big_array")]
    pub PASSED_PAWN_BONUS_EG: [i32; 8],
    #[serde(with = "big_array")]
    pub PASSER_SAFE_ADVANCE_MG: [i32; 8],
    #[serde(with = "big_array")]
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
    #[serde(with = "big_array")]
    pub CANDIDATE_PASSER_BONUS_MG: [i32; 8],
    #[serde(with = "big_array")]
    pub CANDIDATE_PASSER_BONUS_EG: [i32; 8],
    pub UNSTOPPABLE_PASSER_BONUS_MG: i32,
    pub UNSTOPPABLE_PASSER_BONUS_EG: i32,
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
            PST_PAWN_MG: [0, 0, 0, 0, 1, 1, -7, -1, -5, -8, -1, 2, -10, -12, -3, 4, -12, -3, -9, -5, -5, -9, 0, -1, -2, -4, -1, 6, 0, 0, 0, 0],
            PST_PAWN_EG: [0, 0, 0, 0, -5, -9, 1, 5, -3, 0, 4, 9, 1, -2, -3, -5, -8, -8, -18, -18, -6, -8, -3, -4, -5, -8, -7, -2, 0, 0, 0, 0],
            PST_KNIGHT_MG: [-47, -7, 3, 25, -22, 1, 24, 53, -14, 25, 41, 70, 16, 50, 64, 82, 31, 41, 66, 83, -5, 29, 48, 66, -28, 6, 18, 44, -47, -22, -1, 27],
            PST_KNIGHT_EG: [-27, 7, 13, 33, -7, 13, 29, 51, 6, 32, 45, 66, 27, 50, 62, 74, 34, 46, 66, 79, 9, 34, 47, 64, -9, 18, 25, 48, -26, -7, 13, 31],
            PST_BISHOP_MG: [-25, -7, 19, 35, 1, 25, 38, 51, 11, 29, 51, 57, 32, 48, 58, 84, 34, 42, 69, 87, 14, 31, 53, 65, -16, 8, 33, 44, -23, -4, 8, 31],
            PST_BISHOP_EG: [-3, 9, 30, 43, 18, 36, 46, 53, 29, 41, 53, 59, 40, 53, 61, 79, 42, 51, 67, 81, 27, 42, 55, 66, -1, 25, 40, 52, -3, 12, 22, 40],
            PST_ROOK_MG: [-4, -10, -1, -7, -4, 6, 4, 4, -6, -10, -4, -11, -7, -4, -8, -9, 0, -4, -3, -8, -3, -3, -1, -7, 22, 15, 14, 14, 3, 1, -3, -3],
            PST_ROOK_EG: [25, 24, 24, 14, 33, 36, 27, 25, 30, 25, 22, 13, 30, 25, 20, 14, 34, 27, 22, 12, 30, 27, 23, 15, 51, 42, 37, 34, 36, 28, 23, 17],
            PST_QUEEN_MG: [-21, -2, 11, 33, -7, 6, 26, 29, -1, 13, 21, 30, 4, 20, 33, 41, 14, 21, 32, 45, 7, 15, 24, 38, -5, 0, 21, 31, -14, -2, 10, 27],
            PST_QUEEN_EG: [-10, 23, 51, 87, 18, 47, 79, 97, 41, 68, 93, 114, 61, 92, 118, 141, 70, 94, 117, 146, 46, 68, 96, 127, 21, 47, 78, 103, -3, 24, 50, 82],
            PST_KING_MG: [-15, 5, 11, 21, -18, -9, 13, 22, -42, -34, -16, -5, -45, -35, -25, -14, -41, -30, -21, -11, -39, -26, -15, -11, -36, -29, -21, -15, -35, -36, -25, -23],
            PST_KING_EG: [9, 4, -27, -53, 34, 18, 3, -20, 59, 40, 32, 16, 83, 65, 51, 34, 63, 47, 30, 14, 42, 25, 13, -9, 21, 2, -17, -37, 0, -29, -43, -69],
            KNIGHT_MOBILITY_MG: [-60, -30, 0, 15, 30, 45, 55, 65, 70],
            KNIGHT_MOBILITY_EG: [-20, 0, 5, 15, 25, 35, 45, 55, 60],
            BISHOP_MOBILITY_MG: [-60, -30, -5, 10, 25, 35, 45, 55, 60, 65, 70, 75, 80, 80],
            BISHOP_MOBILITY_EG: [-20, -5, 5, 15, 30, 40, 55, 65, 70, 75, 80, 85, 85, 80],
            ROOK_MOBILITY_MG: [-80, -30, 5, 20, 30, 40, 50, 60, 70, 80, 85, 90, 95, 100, 105],
            ROOK_MOBILITY_EG: [-30, 5, 20, 35, 50, 65, 80, 90, 100, 110, 120, 130, 135, 140, 145],
            QUEEN_MOBILITY_MG: [-100, -50, -20, 0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80, 85, 90, 95, 100, 100, 95, 90, 85],
            QUEEN_MOBILITY_EG: [-50, -20, 0, 20, 40, 60, 80, 100, 120, 140, 160, 180, 200, 220, 240, 255, 270, 280, 290, 300, 305, 310, 310, 305, 300, 290, 280, 270],
            KS_ATTACK_KNIGHT: 50,
            KS_ATTACK_BISHOP: 30,
            KS_ATTACK_ROOK: 35,
            KS_ATTACK_QUEEN: 15,
            KS_CHECK_KNIGHT: 80,
            KS_CHECK_BISHOP: 45,
            KS_CHECK_ROOK: 100,
            KS_CHECK_QUEEN: 60,
            KS_DANGER_DIVISOR_MG: 1024,
            KS_DANGER_DIVISOR_EG: 16,
            KS_SHELTER_MG: [-2, 85, 95, 53, 39, 23, 25, 0, 0, 64, 32, 0, 0, 0, 0, 0, 0, 75, 19, 0, 0, 0, 0, 0],
            KS_SHELTER_EG: [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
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
            PASSED_PAWN_BONUS_MG: [0, 3, 10, 25, 60, 140, 280, 0],
            PASSED_PAWN_BONUS_EG: [0, 6, 20, 50, 120, 260, 500, 0],
            PASSER_SAFE_ADVANCE_MG: [0, 1, 3, 10, 25, 50, 80, 0],
            PASSER_SAFE_ADVANCE_EG: [0, 3, 8, 20, 50, 100, 180, 0],
            PASSER_PATH_CLEAR_BONUS_MG: 7,
            PASSER_PATH_CLEAR_BONUS_EG: 15,
            PASSER_SUPPORTED_BONUS_MG: 10,
            PASSER_SUPPORTED_BONUS_EG: 20,
            PASSER_BLOCKED_PENALTY_MG: -10,
            PASSER_BLOCKED_PENALTY_EG: -20,
            CONNECTED_PASSER_BONUS_MG: 10,
            CONNECTED_PASSER_BONUS_EG: 20,
            PASSER_KING_PROXIMITY_EG: -1,
            PASSER_ENEMY_KING_DIST_EG: 0,
            ROOK_BEHIND_PASSER_BONUS_MG: 10,
            ROOK_BEHIND_PASSER_BONUS_EG: 20,
            CANDIDATE_PASSER_BONUS_MG: [0, 2, 5, 10, 20, 40, 60, 0],
            CANDIDATE_PASSER_BONUS_EG: [0, 5, 10, 20, 40, 80, 120, 0],
            UNSTOPPABLE_PASSER_BONUS_MG: 200,
            UNSTOPPABLE_PASSER_BONUS_EG: 400,
            DOUBLED_PAWN_MG: -20,
            DOUBLED_PAWN_EG: -50,
            ISOLATED_PAWN_MG: -8,
            ISOLATED_PAWN_EG: -18,
            BACKWARD_PAWN_MG: -12,
            BACKWARD_PAWN_EG: -24,
            PAWN_CHAIN_MG: 5,
            PAWN_CHAIN_EG: 10,
            PAWN_PHALANX_MG: 10,
            PAWN_PHALANX_EG: 20,
            BISHOP_PAIR_BONUS_MG: 30,
            BISHOP_PAIR_BONUS_EG: 50,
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
            TRAPPED_ROOK_PENALTY_MG: -50,
            TRAPPED_ROOK_PENALTY_EG: -15,
            ROOK_XRAY_QUEEN_BONUS_MG: 20,
            ROOK_XRAY_QUEEN_BONUS_EG: 5,
            TEMPO_BONUS: 20,
        }
    }
}

use std::sync::OnceLock;
use std::cell::UnsafeCell;

struct ParamStorage(UnsafeCell<EvalParams>);
unsafe impl Sync for ParamStorage {}

static PARAMS: OnceLock<ParamStorage> = OnceLock::new();

fn cell() -> &'static ParamStorage {
    PARAMS.get_or_init(|| ParamStorage(UnsafeCell::new(EvalParams::default())))
}

pub fn get_params() -> &'static EvalParams {
    unsafe { &*cell().0.get() }
}

pub fn set_params(params: EvalParams) {
    unsafe { *cell().0.get() = params; }
}

pub fn dump_params() -> String {
    serde_json::to_string_pretty(get_params()).unwrap_or_default()
}

pub fn init_params() { get_params(); }
