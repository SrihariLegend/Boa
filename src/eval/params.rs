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
    pub QUADRATIC_OURS_MG: [i32; 36],
    #[serde(with = "big_array")]
    pub QUADRATIC_OURS_EG: [i32; 36],
    #[serde(with = "big_array")]
    pub QUADRATIC_THEIRS_MG: [i32; 36],
    #[serde(with = "big_array")]
    pub QUADRATIC_THEIRS_EG: [i32; 36],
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
    pub KNIGHT_MOBILITY_MG: [i32;9],
    pub KNIGHT_MOBILITY_EG: [i32;9],
    pub BISHOP_MOBILITY_MG: [i32;14],
    pub BISHOP_MOBILITY_EG: [i32;14],
    pub ROOK_MOBILITY_MG: [i32;15],
    pub ROOK_MOBILITY_EG: [i32;15],
    pub QUEEN_MOBILITY_MG: [i32;28],
    pub QUEEN_MOBILITY_EG: [i32;28],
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
    pub KS_SHELTER_MG: [i32;24],
    pub KS_SHELTER_EG: [i32;24],
    pub KS_STORM_MG: [i32;24],
    pub KS_STORM_EG: [i32;24],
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
    pub THREAT_BY_PAWN_MG: [i32;5],
    pub THREAT_BY_PAWN_EG: [i32;5],
    pub THREAT_BY_MINOR_MG: [i32;5],
    pub THREAT_BY_MINOR_EG: [i32;5],
    pub THREAT_BY_ROOK_MG: [i32;5],
    pub THREAT_BY_ROOK_EG: [i32;5],
    pub THREAT_BY_QUEEN_MG: [i32;5],
    pub THREAT_BY_QUEEN_EG: [i32;5],
    pub HANGING_PAWN_MG: i32,
    pub HANGING_PAWN_EG: i32,
    pub HANGING_MINOR_MG: i32,
    pub HANGING_MINOR_EG: i32,
    pub HANGING_MAJOR_MG: i32,
    pub HANGING_MAJOR_EG: i32,
    pub THREAT_PAWN_PUSH_MG: i32,
    pub THREAT_PAWN_PUSH_EG: i32,
    pub PASSED_PAWN_BONUS_MG: [i32;8],
    pub PASSED_PAWN_BONUS_EG: [i32;8],
    pub PASSER_SAFE_ADVANCE_MG: [i32;8],
    pub PASSER_SAFE_ADVANCE_EG: [i32;8],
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
    pub CANDIDATE_PASSER_BONUS_MG: [i32;8],
    pub CANDIDATE_PASSER_BONUS_EG: [i32;8],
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
    pub SPACE_BONUS_PER_SQUARE_MG: i32,
    pub TEMPO_BONUS: i32,
}

impl Default for EvalParams {
    fn default() -> Self {
        Self {
            PAWN_MG: 88,
            PAWN_EG: 118,
            KNIGHT_MG: 387,
            KNIGHT_EG: 407,
            BISHOP_MG: 410,
            BISHOP_EG: 440,
            ROOK_MG: 563,
            ROOK_EG: 713,
            QUEEN_MG: 1111,
            QUEEN_EG: 1411,
            QUADRATIC_OURS_MG: [1407, 0, 0, 0, 0, 0, 89, 25, 0, 0, 0, 0, 45, 237, -59, 0, 0, 0, -12, 109, -1, -11, 0, 0, -74, 8, 109, 143, -233, 0, -220, 47, 155, 168, -146, 2],
            QUADRATIC_OURS_EG: [1443, 0, 0, 0, 0, 0, 16, 27, 0, 0, 0, 0, 52, 175, -72, 0, 0, 0, -12, 128, 16, -11, 0, 0, -79, 16, 90, 129, -231, 0, -221, 24, 149, 112, -162, -20],
            QUADRATIC_THEIRS_MG: [0, 33, 0, 0, 0, 0, 45, 0, 0, 0, 0, 0, 58, 95, 0, 0, 0, 0, 87, 51, 55, 0, 0, 0, 38, 19, 51, 0, 0, 0, 108, 111, -48, 122, 270, 0],
            QUADRATIC_THEIRS_EG: [0, 30, 0, 0, 0, 0, 42, 0, 0, 0, 0, 0, 30, 73, 0, 0, 0, 0, 47, 36, 10, 0, 0, 0, 47, 35, 52, 10, 0, 0, 104, 174, -81, 202, 219, 0],
            PST_PAWN_MG: [0, 0, 0, 0, 0, -3, -2, 1, -9, -6, -3, -4, -4, -6, -9, -1, -6, -6, -10, -8, 1, -2, 7, 6, 5, 3, 6, 13, 0, 0, 0, 0],
            PST_PAWN_EG: [0, 0, 0, 0, 0, -3, -2, 1, 3, 5, 7, 5, -4, -5, -7, -2, -6, -3, -12, -11, 1, -1, 4, 3, 2, -1, 0, 5, 0, 0, 0, 0],
            PST_KNIGHT_MG: [-49, -14, -1, 24, -26, -1, 26, 52, -9, 22, 44, 69, 19, 45, 67, 88, 30, 42, 67, 90, -1, 27, 46, 67, -25, 4, 19, 46, -43, -25, -1, 28],
            PST_KNIGHT_EG: [-29, 1, 9, 29, -11, 9, 31, 52, 1, 27, 44, 64, 24, 45, 62, 78, 35, 42, 62, 80, 9, 32, 46, 62, -10, 14, 24, 46, -23, -10, 9, 33],
            PST_BISHOP_MG: [-29, -11, 12, 31, -4, 19, 34, 53, 13, 29, 50, 64, 32, 49, 65, 89, 31, 45, 69, 90, 9, 30, 53, 68, -16, 11, 32, 47, -28, -9, 9, 31],
            PST_BISHOP_EG: [-9, 5, 24, 39, 12, 31, 42, 57, 25, 37, 54, 64, 40, 53, 65, 85, 39, 49, 69, 86, 21, 38, 57, 68, 0, 23, 40, 51, -8, 7, 21, 39],
            PST_ROOK_MG: [-11, -8, -3, -10, 3, 9, 6, 4, -1, -6, -6, -10, -2, -5, -7, -11, 0, -3, -8, -14, 0, -3, -5, -10, 29, 22, 19, 17, 4, -2, -5, -9],
            PST_ROOK_EG: [18, 18, 20, 10, 32, 35, 29, 24, 28, 20, 17, 10, 27, 21, 16, 9, 29, 23, 15, 6, 29, 23, 18, 10, 58, 48, 42, 37, 33, 24, 18, 11],
            PST_QUEEN_MG: [-26, -6, 5, 27, -12, 5, 21, 29, -2, 10, 26, 36, 6, 24, 37, 48, 9, 26, 37, 51, 1, 13, 28, 42, -9, 5, 20, 33, -20, -7, 6, 23],
            PST_QUEEN_EG: [-16, 19, 45, 82, 13, 45, 76, 99, 38, 65, 96, 121, 61, 94, 122, 148, 64, 96, 122, 151, 41, 68, 98, 127, 16, 45, 75, 103, -10, 18, 46, 78],
            PST_KING_MG: [-11, 11, 15, 14, -13, -4, 17, 20, -35, -28, -19, -11, -38, -29, -23, -19, -35, -26, -26, -16, -34, -28, -20, -17, -37, -29, -24, -21, -34, -37, -29, -27],
            PST_KING_EG: [16, 11, -32, -60, 41, 23, -3, -27, 66, 46, 28, 9, 90, 72, 51, 28, 70, 52, 25, 8, 48, 27, 8, -16, 22, 3, -19, -43, 2, -28, -47, -72],
            KNIGHT_MOBILITY_MG: [-57, -22, 10, 17, 32, 41, 44, 54, 58],
            KNIGHT_MOBILITY_EG: [-17, 8, 15, 17, 27, 31, 34, 44, 48],
            BISHOP_MOBILITY_MG: [-57, -30, 2, 14, 30, 34, 43, 51, 50, 57, 62, 65, 75, 74],
            BISHOP_MOBILITY_EG: [-17, -5, 12, 19, 35, 39, 53, 61, 60, 67, 72, 75, 80, 74],
            ROOK_MOBILITY_MG: [-68, -25, 1, 19, 26, 43, 54, 70, 78, 90, 96, 100, 105, 111, 116],
            ROOK_MOBILITY_EG: [-18, 10, 16, 34, 46, 68, 84, 100, 108, 120, 131, 140, 145, 151, 151],
            QUEEN_MOBILITY_MG: [-92, -40, -15, 6, 12, 16, 20, 22, 28, 25, 39, 38, 43, 41, 52, 56, 63, 71, 73, 79, 81, 89, 97, 98, 100, 91, 88, 79],
            QUEEN_MOBILITY_EG: [-42, -10, 5, 26, 47, 66, 85, 102, 123, 135, 164, 178, 198, 211, 237, 251, 268, 281, 288, 299, 301, 309, 312, 303, 300, 286, 278, 264],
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
            PASSED_PAWN_BONUS_MG: [0, 3, 0, 10, 48, 121, 208, 0],
            PASSED_PAWN_BONUS_EG: [0, 6, 9, 40, 108, 261, 458, 0],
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
            DOUBLED_PAWN_MG: -22,
            DOUBLED_PAWN_EG: -52,
            ISOLATED_PAWN_MG: -7,
            ISOLATED_PAWN_EG: -19,
            BACKWARD_PAWN_MG: -12,
            BACKWARD_PAWN_EG: -24,
            PAWN_CHAIN_MG: 5,
            PAWN_CHAIN_EG: 10,
            PAWN_PHALANX_MG: 10,
            PAWN_PHALANX_EG: 20,
            BISHOP_PAIR_BONUS_MG: 18,
            BISHOP_PAIR_BONUS_EG: 48,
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
fn cell() -> &'static ParamsCell { PARAMS.get_or_init(|| ParamsCell(UnsafeCell::new(EvalParams::default()))) }
pub fn get_params() -> &'static EvalParams { unsafe { &*cell().0.get() } }
pub fn set_params(params: EvalParams) { unsafe { *cell().0.get() = params; } }
pub fn init_params() { cell(); }
pub fn dump_params() -> String { serde_json::to_string(get_params()).unwrap() }
