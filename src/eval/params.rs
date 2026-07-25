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

#[repr(C)]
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
    pub KS_SAFE_CHECK_KNIGHT: i32,
    pub KS_SAFE_CHECK_BISHOP: i32,
    pub KS_SAFE_CHECK_ROOK: i32,
    pub KS_SAFE_CHECK_QUEEN: i32,
    pub KS_UNSAFE_CHECK_KNIGHT: i32,
    pub KS_UNSAFE_CHECK_BISHOP: i32,
    pub KS_UNSAFE_CHECK_ROOK: i32,
    pub KS_UNSAFE_CHECK_QUEEN: i32,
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
    pub KS_DANGER_DIVISOR_MG: i32,
    pub KS_DANGER_DIVISOR_EG: i32,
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
    pub SPACE_WEIGHT_MG: i32,
    pub SPACE_WEIGHT_EG: i32,
    pub TEMPO_BONUS: i32,
}

impl Default for EvalParams {
    fn default() -> Self {
        Self {
            PAWN_MG: 100,
            PAWN_EG: 128,
            KNIGHT_MG: 400,
            KNIGHT_EG: 418,
            BISHOP_MG: 422,
            BISHOP_EG: 450,
            ROOK_MG: 500,
            ROOK_EG: 600,
            QUEEN_MG: 1000,
            QUEEN_EG: 1200,
            PST_PAWN_MG: [2, 2, -2, 0, -2, 2, -2, -2, 3, 3, 10, 17, 5, 10, 20, 32, 10, 15, 25, 35, 15, 20, 32, 38, 22, 25, 37, 43, 0, 2, -2, 0],
            PST_PAWN_EG: [2, 0, 0, 2, 0, 0, 2, -2, 7, 5, 5, 3, 10, 10, 10, 10, 15, 13, 15, 15, 22, 20, 22, 22, 32, 28, 28, 30, 2, 0, -2, 0],
            PST_KNIGHT_MG: [-48, 8, 6, 31, -19, 11, 32, 63, -6, 22, 30, 65, 24, 55, 64, 78, 33, 43, 58, 73, -2, 23, 54, 67, -21, 7, 19, 52, -53, -18, 3, 34],
            PST_KNIGHT_EG: [-20, 20, 24, 44, 5, 27, 41, 57, 21, 39, 38, 62, 33, 53, 55, 60, 35, 43, 55, 68, 14, 39, 52, 59, 0, 22, 27, 51, -24, 0, 21, 36],
            PST_BISHOP_MG: [-12, 5, 31, 39, 2, 31, 31, 64, 17, 22, 54, 45, 21, 52, 47, 73, 41, 32, 69, 76, 17, 25, 50, 65, -15, 13, 34, 46, -16, 3, 13, 42],
            PST_BISHOP_EG: [9, 22, 39, 49, 29, 35, 49, 46, 35, 50, 46, 48, 44, 53, 49, 66, 45, 45, 60, 67, 33, 47, 52, 65, 8, 28, 45, 57, 7, 21, 31, 50],
            PST_ROOK_MG: [7, 0, 8, -19, -3, 7, -3, -7, -6, -1, -5, -4, -11, 2, 1, -8, -3, 4, 1, -10, -5, 0, -3, -5, 9, 4, 4, 6, -4, 10, 2, 0],
            PST_ROOK_EG: [28, 35, 18, 14, 29, 28, 18, 14, 31, 30, 25, 20, 36, 33, 29, 19, 40, 34, 28, 17, 36, 38, 27, 20, 38, 33, 29, 24, 43, 39, 31, 23],
            PST_QUEEN_MG: [-9, 7, 19, 43, 2, 14, 27, 20, 9, 14, 15, 17, 14, 20, 24, 28, 16, 14, 23, 32, 6, 12, 15, 27, 3, -1, 15, 26, -5, 5, 15, 26],
            PST_QUEEN_EG: [3, 33, 58, 89, 31, 54, 79, 91, 50, 77, 89, 103, 72, 91, 110, 125, 77, 86, 107, 131, 53, 66, 90, 116, 30, 50, 80, 96, 7, 32, 58, 80],
            PST_KING_MG: [-20, -5, 10, 33, -13, -9, 7, 35, -50, -47, -17, 5, -60, -48, -31, -5, -50, -32, -21, -4, -39, -26, -9, 1, -44, -22, -10, -7, -42, -34, -20, -13],
            PST_KING_EG: [-48, -28, -10, 0, -32, -8, 10, 20, -10, 10, 20, 30, 2, 18, 28, 40, 0, 22, 30, 40, -8, 12, 20, 28, -32, -10, 8, 22, -50, -30, -10, 0],
            KNIGHT_MOBILITY_MG: [-30, 2, 15, 25, 34, 41, 48, 54, 60],
            KNIGHT_MOBILITY_EG: [-25, 2, 12, 21, 28, 34, 40, 45, 50],
            BISHOP_MOBILITY_MG: [-38, -6, 7, 17, 25, 32, 39, 45, 51, 56, 61, 66, 71, 75],
            BISHOP_MOBILITY_EG: [-35, -6, 6, 15, 23, 30, 36, 42, 47, 52, 57, 62, 66, 70],
            ROOK_MOBILITY_MG: [-48, -9, 6, 18, 29, 38, 46, 53, 60, 67, 73, 79, 84, 90, 95],
            ROOK_MOBILITY_EG: [-65, -13, 9, 25, 39, 52, 63, 73, 82, 91, 100, 108, 116, 123, 130],
            QUEEN_MOBILITY_MG: [-75, -19, -8, 0, 7, 13, 19, 24, 28, 33, 37, 41, 45, 49, 52, 56, 59, 62, 65, 68, 71, 74, 77, 80, 82, 85, 87, 90],
            QUEEN_MOBILITY_EG: [-160, -55, -24, 0, 20, 38, 54, 69, 82, 95, 107, 119, 130, 141, 151, 161, 170, 179, 188, 197, 206, 214, 222, 230, 238, 245, 253, 260],
            KS_ATTACK_KNIGHT: 50,
            KS_ATTACK_BISHOP: 30,
            KS_ATTACK_ROOK: 37,
            KS_ATTACK_QUEEN: 13,
            KS_SAFE_CHECK_KNIGHT: 80,
            KS_SAFE_CHECK_BISHOP: 43,
            KS_SAFE_CHECK_ROOK: 100,
            KS_SAFE_CHECK_QUEEN: 60,
            KS_UNSAFE_CHECK_KNIGHT: 160,
            KS_UNSAFE_CHECK_BISHOP: 86,
            KS_UNSAFE_CHECK_ROOK: 200,
            KS_UNSAFE_CHECK_QUEEN: 120,
            KS_SHELTER_MG: [0, 85, 93, 55, 41, 23, 23, 0, 0, 66, 32, 0, 0, 2, 0, 1, 2, 75, 21, 1, 0, 1, 0, 0],
            KS_SHELTER_EG: [0, 2, 0, 0, 2, 2, 1, 0, 0, 2, 0, 2, 0, 1, 0, 1, 1, 2, 0, 0, 2, 2, 1, 1],
            KS_OPEN_FILE_MG: 27,
            KS_OPEN_FILE_EG: 10,
            KS_QUEENLESS_REDUCTION_MG: 198,
            KS_QUEENLESS_REDUCTION_EG: 58,
            KS_CONSTANT_MG: 2,
            KS_CONSTANT_EG: 37,
            KS_DANGER_DIVISOR_MG: 512,
            KS_DANGER_DIVISOR_EG: 64,
            KING_CENTRALIZATION_EG: 10,
            THREAT_BY_PAWN_MG: [52, 45, 112, 100, 17],
            THREAT_BY_PAWN_EG: [38, 33, 55, 48, 10],
            THREAT_BY_MINOR_MG: [9, 13, 102, 82, 7],
            THREAT_BY_MINOR_EG: [16, 23, 52, 38, 3],
            THREAT_BY_ROOK_MG: [7, 1, 18, 120, 0],
            THREAT_BY_ROOK_EG: [14, 10, 40, 60, 0],
            THREAT_BY_QUEEN_MG: [-6, 2, -3, 10, -2],
            THREAT_BY_QUEEN_EG: [-8, 7, 8, 20, 2],
            HANGING_PAWN_MG: 30,
            HANGING_PAWN_EG: 50,
            HANGING_MINOR_MG: 32,
            HANGING_MINOR_EG: 24,
            HANGING_MAJOR_MG: 46,
            HANGING_MAJOR_EG: 8,
            THREAT_PAWN_PUSH_MG: 27,
            THREAT_PAWN_PUSH_EG: 8,
            PASSED_PAWN_BONUS_MG: [0, 3, 3, 12, 46, 125, 268, 0],
            PASSED_PAWN_BONUS_EG: [0, 11, 20, 38, 106, 245, 488, 1],
            PASSER_SAFE_ADVANCE_MG: [0, -2, -6, 1, 13, 38, 66, 0],
            PASSER_SAFE_ADVANCE_EG: [0, 8, 3, 8, 38, 87, 164, 2],
            PASSER_PATH_CLEAR_BONUS_MG: 0,
            PASSER_PATH_CLEAR_BONUS_EG: 1,
            PASSER_SUPPORTED_BONUS_MG: 0,
            PASSER_SUPPORTED_BONUS_EG: 9,
            PASSER_BLOCKED_PENALTY_MG: -25,
            PASSER_BLOCKED_PENALTY_EG: -34,
            CONNECTED_PASSER_BONUS_MG: 0,
            CONNECTED_PASSER_BONUS_EG: 8,
            PASSER_KING_PROXIMITY_EG: -14,
            PASSER_ENEMY_KING_DIST_EG: -12,
            ROOK_BEHIND_PASSER_BONUS_MG: 1,
            ROOK_BEHIND_PASSER_BONUS_EG: 8,
            CANDIDATE_PASSER_BONUS_MG: [0, 0, 0, 20, 30, 40, 60, 0],
            CANDIDATE_PASSER_BONUS_EG: [0, 0, 0, 21, 50, 82, 122, 1],
            UNSTOPPABLE_PASSER_BONUS_MG: 200,
            UNSTOPPABLE_PASSER_BONUS_EG: 400,
            DOUBLED_PAWN_MG: -15,
            DOUBLED_PAWN_EG: -23,
            ISOLATED_PAWN_MG: -10,
            ISOLATED_PAWN_EG: -20,
            BACKWARD_PAWN_MG: -10,
            BACKWARD_PAWN_EG: -18,
            PAWN_CHAIN_MG: 13,
            PAWN_CHAIN_EG: -4,
            PAWN_PHALANX_MG: -3,
            PAWN_PHALANX_EG: 13,
            BISHOP_PAIR_BONUS_MG: 29,
            BISHOP_PAIR_BONUS_EG: 44,
            ROOK_OPEN_FILE_BONUS_MG: 15,
            ROOK_OPEN_FILE_BONUS_EG: 3,
            ROOK_SEMI_OPEN_FILE_BONUS_MG: 7,
            ROOK_SEMI_OPEN_FILE_BONUS_EG: 20,
            ROOK_ON_SEVENTH_BONUS_MG: 12,
            ROOK_ON_SEVENTH_BONUS_EG: 23,
            OUTPOST_SUPPORTED: 11,
            OUTPOST_UNSUPPORTED: -4,
            BISHOP_OUTPOST_SUPPORTED: 6,
            BISHOP_OUTPOST_UNSUPPORTED: -9,
            BISHOP_PAWNS_SAME_COLOR_MG: 1,
            BISHOP_PAWNS_SAME_COLOR_EG: -14,
            TRAPPED_ROOK_PENALTY_MG: -39,
            TRAPPED_ROOK_PENALTY_EG: -2,
            ROOK_XRAY_QUEEN_BONUS_MG: 7,
            ROOK_XRAY_QUEEN_BONUS_EG: 0,
            SPACE_WEIGHT_MG: 3,
            SPACE_WEIGHT_EG: 0,
            TEMPO_BONUS: 14,
        }
    }
}

impl EvalParams {
    pub const NUM_PARAMS: usize = std::mem::size_of::<Self>() / 4;
    pub fn as_slice(&self) -> &[i32] {
        unsafe { std::slice::from_raw_parts(self as *const _ as *const i32, Self::NUM_PARAMS) }
    }
    pub fn as_mut_slice(&mut self) -> &mut [i32] {
        unsafe { std::slice::from_raw_parts_mut(self as *mut _ as *mut i32, Self::NUM_PARAMS) }
    }
    pub fn enforce_constraints(&mut self) {
        self.KS_SAFE_CHECK_KNIGHT = self.KS_SAFE_CHECK_KNIGHT.max(0);
        self.KS_SAFE_CHECK_BISHOP = self.KS_SAFE_CHECK_BISHOP.max(0);
        self.KS_SAFE_CHECK_ROOK = self.KS_SAFE_CHECK_ROOK.max(0);
        self.KS_SAFE_CHECK_QUEEN = self.KS_SAFE_CHECK_QUEEN.max(0);
        self.KS_UNSAFE_CHECK_KNIGHT = self.KS_UNSAFE_CHECK_KNIGHT.max(0);
        self.KS_UNSAFE_CHECK_BISHOP = self.KS_UNSAFE_CHECK_BISHOP.max(0);
        self.KS_UNSAFE_CHECK_ROOK = self.KS_UNSAFE_CHECK_ROOK.max(0);
        self.KS_UNSAFE_CHECK_QUEEN = self.KS_UNSAFE_CHECK_QUEEN.max(0);
        for x in self.KS_SHELTER_MG.iter_mut() { *x = (*x).max(0); }
        for x in self.KS_SHELTER_EG.iter_mut() { *x = (*x).max(0); }
        self.KS_OPEN_FILE_MG = self.KS_OPEN_FILE_MG.max(0);
        self.KS_OPEN_FILE_EG = self.KS_OPEN_FILE_EG.max(0);
        self.KS_QUEENLESS_REDUCTION_MG = self.KS_QUEENLESS_REDUCTION_MG.max(0);
        self.KS_QUEENLESS_REDUCTION_EG = self.KS_QUEENLESS_REDUCTION_EG.max(0);
        self.KS_DANGER_DIVISOR_MG = self.KS_DANGER_DIVISOR_MG.max(1);
        self.KS_DANGER_DIVISOR_EG = self.KS_DANGER_DIVISOR_EG.max(1);
        for x in self.PASSED_PAWN_BONUS_MG.iter_mut() { *x = (*x).max(0); }
        for x in self.PASSED_PAWN_BONUS_EG.iter_mut() { *x = (*x).max(0); }
        self.PASSER_PATH_CLEAR_BONUS_MG = self.PASSER_PATH_CLEAR_BONUS_MG.max(0);
        self.PASSER_PATH_CLEAR_BONUS_EG = self.PASSER_PATH_CLEAR_BONUS_EG.max(0);
        self.PASSER_SUPPORTED_BONUS_MG = self.PASSER_SUPPORTED_BONUS_MG.max(0);
        self.PASSER_SUPPORTED_BONUS_EG = self.PASSER_SUPPORTED_BONUS_EG.max(0);
        self.PASSER_BLOCKED_PENALTY_MG = self.PASSER_BLOCKED_PENALTY_MG.min(0);
        self.PASSER_BLOCKED_PENALTY_EG = self.PASSER_BLOCKED_PENALTY_EG.min(0);
        self.CONNECTED_PASSER_BONUS_MG = self.CONNECTED_PASSER_BONUS_MG.max(0);
        self.CONNECTED_PASSER_BONUS_EG = self.CONNECTED_PASSER_BONUS_EG.max(0);
        self.ROOK_BEHIND_PASSER_BONUS_MG = self.ROOK_BEHIND_PASSER_BONUS_MG.max(0);
        self.ROOK_BEHIND_PASSER_BONUS_EG = self.ROOK_BEHIND_PASSER_BONUS_EG.max(0);
        for x in self.CANDIDATE_PASSER_BONUS_MG.iter_mut() { *x = (*x).max(0); }
        for x in self.CANDIDATE_PASSER_BONUS_EG.iter_mut() { *x = (*x).max(0); }
        self.UNSTOPPABLE_PASSER_BONUS_MG = self.UNSTOPPABLE_PASSER_BONUS_MG.max(0);
        self.UNSTOPPABLE_PASSER_BONUS_EG = self.UNSTOPPABLE_PASSER_BONUS_EG.max(0);
        self.DOUBLED_PAWN_MG = self.DOUBLED_PAWN_MG.min(0);
        self.DOUBLED_PAWN_EG = self.DOUBLED_PAWN_EG.min(0);
        self.ISOLATED_PAWN_MG = self.ISOLATED_PAWN_MG.min(0);
        self.ISOLATED_PAWN_EG = self.ISOLATED_PAWN_EG.min(0);
        self.BACKWARD_PAWN_MG = self.BACKWARD_PAWN_MG.min(0);
        self.BACKWARD_PAWN_EG = self.BACKWARD_PAWN_EG.min(0);
        self.BISHOP_PAIR_BONUS_MG = self.BISHOP_PAIR_BONUS_MG.max(0);
        self.BISHOP_PAIR_BONUS_EG = self.BISHOP_PAIR_BONUS_EG.max(0);
        self.ROOK_OPEN_FILE_BONUS_MG = self.ROOK_OPEN_FILE_BONUS_MG.max(0);
        self.ROOK_OPEN_FILE_BONUS_EG = self.ROOK_OPEN_FILE_BONUS_EG.max(0);
        self.ROOK_SEMI_OPEN_FILE_BONUS_MG = self.ROOK_SEMI_OPEN_FILE_BONUS_MG.max(0);
        self.ROOK_SEMI_OPEN_FILE_BONUS_EG = self.ROOK_SEMI_OPEN_FILE_BONUS_EG.max(0);
        self.ROOK_ON_SEVENTH_BONUS_MG = self.ROOK_ON_SEVENTH_BONUS_MG.max(0);
        self.ROOK_ON_SEVENTH_BONUS_EG = self.ROOK_ON_SEVENTH_BONUS_EG.max(0);
        self.TRAPPED_ROOK_PENALTY_MG = self.TRAPPED_ROOK_PENALTY_MG.min(0);
        self.TRAPPED_ROOK_PENALTY_EG = self.TRAPPED_ROOK_PENALTY_EG.min(0);
        self.ROOK_XRAY_QUEEN_BONUS_MG = self.ROOK_XRAY_QUEEN_BONUS_MG.max(0);
        self.ROOK_XRAY_QUEEN_BONUS_EG = self.ROOK_XRAY_QUEEN_BONUS_EG.max(0);
        self.SPACE_WEIGHT_MG = self.SPACE_WEIGHT_MG.max(0);
        self.SPACE_WEIGHT_EG = self.SPACE_WEIGHT_EG.max(0);
        self.TEMPO_BONUS = self.TEMPO_BONUS.max(0);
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

pub fn init_params() {
    cell();
}

pub fn dump_params() -> String {
    serde_json::to_string(get_params()).unwrap()
}
