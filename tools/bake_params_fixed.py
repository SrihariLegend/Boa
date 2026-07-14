#!/usr/bin/env python3
"""Regenerate src/eval/params.rs from params_best.json — clean, correct output."""
import json, sys

with open("params_best.json") as f:
    p = json.load(f)

# Define struct fields in order (matching the current Rust struct definition)
# Format: (field_name, rust_type)
struct_fields = [
    # Piece values
    ("PAWN_MG", "i32"), ("PAWN_EG", "i32"),
    ("KNIGHT_MG", "i32"), ("KNIGHT_EG", "i32"),
    ("BISHOP_MG", "i32"), ("BISHOP_EG", "i32"),
    ("ROOK_MG", "i32"), ("ROOK_EG", "i32"),
    ("QUEEN_MG", "i32"), ("QUEEN_EG", "i32"),
    # PSQTs (file-symmetric, 6 pieces × 32 squares × 2 phases)
    ("PST_PAWN_MG", "[i32; 32]"), ("PST_PAWN_EG", "[i32; 32]"),
    ("PST_KNIGHT_MG", "[i32; 32]"), ("PST_KNIGHT_EG", "[i32; 32]"),
    ("PST_BISHOP_MG", "[i32; 32]"), ("PST_BISHOP_EG", "[i32; 32]"),
    ("PST_ROOK_MG", "[i32; 32]"), ("PST_ROOK_EG", "[i32; 32]"),
    ("PST_QUEEN_MG", "[i32; 32]"), ("PST_QUEEN_EG", "[i32; 32]"),
    ("PST_KING_MG", "[i32; 32]"), ("PST_KING_EG", "[i32; 32]"),
    # Mobility tables
    ("KNIGHT_MOBILITY_MG", "[i32; 9]"), ("KNIGHT_MOBILITY_EG", "[i32; 9]"),
    ("BISHOP_MOBILITY_MG", "[i32; 14]"), ("BISHOP_MOBILITY_EG", "[i32; 14]"),
    ("ROOK_MOBILITY_MG", "[i32; 15]"), ("ROOK_MOBILITY_EG", "[i32; 15]"),
    ("QUEEN_MOBILITY_MG", "[i32; 28]"), ("QUEEN_MOBILITY_EG", "[i32; 28]"),
    # King safety
    ("KS_ATTACK_KNIGHT", "i32"), ("KS_ATTACK_BISHOP", "i32"),
    ("KS_ATTACK_ROOK", "i32"), ("KS_ATTACK_QUEEN", "i32"),
    ("KS_CHECK_KNIGHT", "i32"), ("KS_CHECK_BISHOP", "i32"),
    ("KS_CHECK_ROOK", "i32"), ("KS_CHECK_QUEEN", "i32"),
    ("KS_DANGER_DIVISOR_MG", "i32"), ("KS_DANGER_DIVISOR_EG", "i32"),
    ("KS_SHELTER_MG", "[i32; 24]"), ("KS_SHELTER_EG", "[i32; 24]"),
    ("KS_OPEN_FILE_MG", "i32"), ("KS_OPEN_FILE_EG", "i32"),
    ("KS_QUEENLESS_REDUCTION_MG", "i32"), ("KS_QUEENLESS_REDUCTION_EG", "i32"),
    ("KS_CONSTANT_MG", "i32"), ("KS_CONSTANT_EG", "i32"),
    ("KING_CENTRALIZATION_EG", "i32"),
    # Threats (per-victim tables)
    ("THREAT_BY_PAWN_MG", "[i32; 5]"), ("THREAT_BY_PAWN_EG", "[i32; 5]"),
    ("THREAT_BY_MINOR_MG", "[i32; 5]"), ("THREAT_BY_MINOR_EG", "[i32; 5]"),
    ("THREAT_BY_ROOK_MG", "[i32; 5]"), ("THREAT_BY_ROOK_EG", "[i32; 5]"),
    ("THREAT_BY_QUEEN_MG", "[i32; 5]"), ("THREAT_BY_QUEEN_EG", "[i32; 5]"),
    # Hanging pieces
    ("HANGING_PAWN_MG", "i32"), ("HANGING_PAWN_EG", "i32"),
    ("HANGING_MINOR_MG", "i32"), ("HANGING_MINOR_EG", "i32"),
    ("HANGING_MAJOR_MG", "i32"), ("HANGING_MAJOR_EG", "i32"),
    ("THREAT_PAWN_PUSH_MG", "i32"), ("THREAT_PAWN_PUSH_EG", "i32"),
    # Passed pawns
    ("PASSED_PAWN_BONUS_MG", "[i32; 8]"), ("PASSED_PAWN_BONUS_EG", "[i32; 8]"),
    ("PASSER_SAFE_ADVANCE_MG", "[i32; 8]"), ("PASSER_SAFE_ADVANCE_EG", "[i32; 8]"),
    ("PASSER_PATH_CLEAR_BONUS_MG", "i32"), ("PASSER_PATH_CLEAR_BONUS_EG", "i32"),
    ("PASSER_SUPPORTED_BONUS_MG", "i32"), ("PASSER_SUPPORTED_BONUS_EG", "i32"),
    ("PASSER_BLOCKED_PENALTY_MG", "i32"), ("PASSER_BLOCKED_PENALTY_EG", "i32"),
    ("CONNECTED_PASSER_BONUS_MG", "i32"), ("CONNECTED_PASSER_BONUS_EG", "i32"),
    ("PASSER_KING_PROXIMITY_EG", "i32"), ("PASSER_ENEMY_KING_DIST_EG", "i32"),
    ("ROOK_BEHIND_PASSER_BONUS_MG", "i32"), ("ROOK_BEHIND_PASSER_BONUS_EG", "i32"),
    ("CANDIDATE_PASSER_BONUS_MG", "[i32; 8]"), ("CANDIDATE_PASSER_BONUS_EG", "[i32; 8]"),
    ("UNSTOPPABLE_PASSER_BONUS_MG", "i32"), ("UNSTOPPABLE_PASSER_BONUS_EG", "i32"),
    # Pawn structure
    ("DOUBLED_PAWN_MG", "i32"), ("DOUBLED_PAWN_EG", "i32"),
    ("ISOLATED_PAWN_MG", "i32"), ("ISOLATED_PAWN_EG", "i32"),
    ("BACKWARD_PAWN_MG", "i32"), ("BACKWARD_PAWN_EG", "i32"),
    ("PAWN_CHAIN_MG", "i32"), ("PAWN_CHAIN_EG", "i32"),
    ("PAWN_PHALANX_MG", "i32"), ("PAWN_PHALANX_EG", "i32"),
    # Activity
    ("BISHOP_PAIR_BONUS_MG", "i32"), ("BISHOP_PAIR_BONUS_EG", "i32"),
    ("ROOK_OPEN_FILE_BONUS_MG", "i32"), ("ROOK_OPEN_FILE_BONUS_EG", "i32"),
    ("ROOK_SEMI_OPEN_FILE_BONUS_MG", "i32"), ("ROOK_SEMI_OPEN_FILE_BONUS_EG", "i32"),
    ("ROOK_ON_SEVENTH_BONUS_MG", "i32"), ("ROOK_ON_SEVENTH_BONUS_EG", "i32"),
    ("OUTPOST_SUPPORTED", "i32"), ("OUTPOST_UNSUPPORTED", "i32"),
    ("BISHOP_OUTPOST_SUPPORTED", "i32"), ("BISHOP_OUTPOST_UNSUPPORTED", "i32"),
    ("BISHOP_PAWNS_SAME_COLOR_MG", "i32"), ("BISHOP_PAWNS_SAME_COLOR_EG", "i32"),
    ("TRAPPED_ROOK_PENALTY_MG", "i32"), ("TRAPPED_ROOK_PENALTY_EG", "i32"),
    ("ROOK_XRAY_QUEEN_BONUS_MG", "i32"), ("ROOK_XRAY_QUEEN_BONUS_EG", "i32"),
    ("TEMPO_BONUS", "i32"),
]

def default_val(key, val):
    """Format a default value."""
    if isinstance(val, list):
        return "[" + ", ".join(str(v) for v in val) + "]"
    return str(val)

# Generate
lines = []
L = lines.append
L('#![allow(non_snake_case)]')
L('use serde::{Serialize, Deserialize, Serializer, Deserializer};')
L('use serde::de::{self, SeqAccess, Visitor};')
L('use std::fmt;')
L('')
L('mod big_array {')
L('    use super::*;')
L('    pub fn serialize<const N: usize, S: Serializer>(arr: &[i32; N], s: S) -> Result<S::Ok, S::Error> {')
L('        use serde::ser::SerializeTuple;')
L('        let mut tup = s.serialize_tuple(N)?;')
L('        for v in arr { tup.serialize_element(v)?; }')
L('        tup.end()')
L('    }')
L('    struct BigArrayVisitor<const N: usize>;')
L("    impl<'de, const N: usize> Visitor<'de> for BigArrayVisitor<N> {")
L('        type Value = [i32; N];')
L("        fn expecting(&self, f: &mut fmt::Formatter) -> fmt::Result { write!(f, \"array of length {}\", N) }")
L("        fn visit_seq<A: SeqAccess<'de>>(self, mut seq: A) -> Result<Self::Value, A::Error> {")
L('            let mut arr = [0i32; N];')
L('            for (i, elem) in arr.iter_mut().enumerate() { *elem = seq.next_element()?.ok_or_else(|| de::Error::invalid_length(i, &self))?; }')
L('            Ok(arr)')
L('        }')
L('    }')
L("    pub fn deserialize<'de, const N: usize, D: Deserializer<'de>>(d: D) -> Result<[i32; N], D::Error> {")
L('        d.deserialize_tuple(N, BigArrayVisitor::<N>)')
L('    }')
L('}')
L('')
L('#[derive(Copy, Clone, Serialize, Deserialize)]')
L('pub struct EvalParams {')

for name, rtype in struct_fields:
    if name not in p:
        print(f"WARNING: {name} not in params_best.json, skipping")
        continue
    if rtype.startswith("["):
        L(f'    #[serde(with = "big_array")]')
    L(f'    pub {name}: {rtype},')

L('}')
L('')
L('impl Default for EvalParams {')
L('    fn default() -> Self {')
L('        Self {')

for name, rtype in struct_fields:
    if name not in p:
        continue
    val = default_val(name, p[name])
    L(f'            {name}: {val},')

L('        }')
L('    }')
L('}')
L('')

# OnceLock storage
L('use std::sync::OnceLock;')
L('use std::cell::UnsafeCell;')
L('')
L('struct ParamStorage(UnsafeCell<EvalParams>);')
L('unsafe impl Sync for ParamStorage {}')
L('')
L('static PARAMS: OnceLock<ParamStorage> = OnceLock::new();')
L('')
L('fn cell() -> &\'static ParamStorage {')
L('    PARAMS.get_or_init(|| ParamStorage(UnsafeCell::new(EvalParams::default())))')
L('}')
L('')
L('pub fn get_params() -> &\'static EvalParams {')
L('    unsafe { &*cell().0.get() }')
L('}')
L('')
L('pub fn set_params(params: EvalParams) {')
L('    unsafe { *cell().0.get() = params; }')
L('}')

with open("src/eval/params.rs", "w") as f:
    f.write("\n".join(lines) + "\n")

print("Generated params.rs successfully")
print(f"Fields: {len(struct_fields)}")
# Verify all params are present
missing = [name for name, _ in struct_fields if name not in p]
if missing:
    print(f"Missing from JSON: {missing}")
else:
    print("All fields present in params_best.json")
