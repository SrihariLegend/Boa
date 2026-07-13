#!/usr/bin/env python3
"""Bake params_best.json into src/eval/params.rs.

Reads the tuned parameters from params_best.json and regenerates the
complete params.rs source file with all fields, including PST arrays,
mobility tables, material imbalance, and king-safety parameters.
"""

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Field definitions: (name, rust_type, default_value_from_json)
# Types:
#   "i32"             → scalar
#   "(i32,i32)"       → (mg, eg) pair
#   "[i32;N]"         → array of scalars
#   "[(i32,i32);N]"   → array of pairs
#   "kingsafety12"    → special: KING_SAFETY_TABLE (last entry uses i32::MAX)
#   "bigarray64"      → [i32; 64] with #[serde(with = "big_array")]

FIELDS = [
    # ---- PSTs (bigarray64: [i32; 64]) ----
    ("PST_PAWN_MG",          "bigarray64"),
    ("PST_PAWN_EG",          "bigarray64"),
    ("PST_KNIGHT_MG",        "bigarray64"),
    ("PST_KNIGHT_EG",        "bigarray64"),
    ("PST_BISHOP_MG",        "bigarray64"),
    ("PST_BISHOP_EG",        "bigarray64"),
    ("PST_ROOK_MG",          "bigarray64"),
    ("PST_ROOK_EG",          "bigarray64"),
    ("PST_QUEEN_MG",         "bigarray64"),
    ("PST_QUEEN_EG",         "bigarray64"),
    ("PST_KING_MG",          "bigarray64"),
    ("PST_KING_EG",          "bigarray64"),

    # ---- Mobility tables (various sizes) ----
    ("KNIGHT_MOBILITY_MG",   "[i32;9]"),
    ("KNIGHT_MOBILITY_EG",   "[i32;9]"),
    ("BISHOP_MOBILITY_MG",   "[i32;14]"),
    ("BISHOP_MOBILITY_EG",   "[i32;14]"),
    ("ROOK_MOBILITY_MG",     "[i32;15]"),
    ("ROOK_MOBILITY_EG",     "[i32;15]"),
    ("QUEEN_MOBILITY_MG",    "[i32;28]"),
    ("QUEEN_MOBILITY_EG",    "[i32;28]"),

    # ---- Material imbalance ----
    ("BISHOP_PAIR_BONUS",          "(i32,i32)"),
    ("KNIGHT_PAIR_PENALTY",        "(i32,i32)"),
    ("ROOK_PAIR_BONUS",            "(i32,i32)"),
    ("BISHOP_VS_KNIGHT_BONUS",     "(i32,i32)"),
    ("EXCHANGE_UP_PAWN_BONUS",     "(i32,i32)"),
    ("QUEEN_VS_3_MINORS",          "(i32,i32)"),
    ("QUEEN_VS_ROOK_MINOR",        "(i32,i32)"),
    ("ROOK_VS_2_MINORS",           "(i32,i32)"),
    ("QUEEN_VS_2_ROOKS",           "(i32,i32)"),

    # ---- Piece activity ----
    ("ROOK_OPEN_FILE_BONUS",        "(i32,i32)"),
    ("ROOK_SEMI_OPEN_FILE_BONUS",   "(i32,i32)"),
    ("ROOK_ON_SEVENTH_BONUS",       "(i32,i32)"),
    ("OUTPOST_SUPPORTED",           "i32"),
    ("OUTPOST_UNSUPPORTED",         "i32"),
    ("BISHOP_OUTPOST_SUPPORTED",    "i32"),
    ("BISHOP_OUTPOST_UNSUPPORTED",  "i32"),
    ("BISHOP_PAWNS_SAME_COLOR_PENALTY", "(i32,i32)"),
    ("TRAPPED_ROOK_PENALTY",        "(i32,i32)"),
    ("ROOK_XRAY_QUEEN_BONUS",       "(i32,i32)"),

    # ---- Pawn structure ----
    ("DOUBLED_PAWN_PENALTY",   "(i32,i32)"),
    ("ISOLATED_PAWN_PENALTY",  "(i32,i32)"),
    ("BACKWARD_PAWN_PENALTY",  "(i32,i32)"),
    ("PAWN_CHAIN_BONUS",       "(i32,i32)"),
    ("PAWN_PHALANX_BONUS",     "(i32,i32)"),

    # ---- Passed pawns ----
    ("PASSED_PAWN_BONUS_MG",    "[i32;8]"),
    ("PASSED_PAWN_BONUS_EG",    "[i32;8]"),
    ("PASSER_PATH_CLEAR_BONUS",   "(i32,i32)"),
    ("PASSER_SUPPORTED_BONUS",    "(i32,i32)"),
    ("PASSER_BLOCKED_PENALTY",    "(i32,i32)"),
    ("CONNECTED_PASSER_BONUS",    "(i32,i32)"),
    ("PASSER_KING_PROXIMITY_EG",  "i32"),
    ("PASSER_ENEMY_KING_DIST_EG", "i32"),
    ("ROOK_BEHIND_PASSER_BONUS",  "(i32,i32)"),
    ("CANDIDATE_PASSER_BONUS_MG", "[i32;8]"),
    ("CANDIDATE_PASSER_BONUS_EG", "[i32;8]"),
    ("UNSTOPPABLE_PASSER_BONUS",  "(i32,i32)"),

    # ---- King safety ----
    ("PAWN_SHIELD_PER_PAWN",       "i32"),
    ("PAWN_SHIELD_BASE",   "i32"),
    ("KING_ATTACK_WEIGHT_KNIGHT",  "i32"),
    ("KING_ATTACK_WEIGHT_BISHOP",  "i32"),
    ("KING_ATTACK_WEIGHT_ROOK",    "i32"),
    ("KING_ATTACK_WEIGHT_QUEEN",   "i32"),
    ("KING_SAFETY_TABLE",          "kingsafety12"),
    ("KING_CENTRALIZATION_EG",     "i32"),
    ("PAWN_STORM_MG",              "i32"),
    ("PAWN_STORM_EG",              "i32"),
    ("KS_QUEENLESS_REDUCTION_NUM", "i32"),
    ("KS_QUEENLESS_REDUCTION_DEN", "i32"),
    ("KING_OPEN_FILE_PENALTY",     "(i32,i32)"),
    ("KING_WEAK_SQUARE_PENALTY",   "(i32,i32)"),

    # ---- Space ----
    ("SPACE_BONUS_PER_SQUARE_MG", "i32"),

    # ---- Threats ----
    ("THREAT_PAWN_MG",    "i32"),
    ("THREAT_PAWN_EG",    "i32"),
    ("THREAT_PAWN_PUSH_MG", "i32"),
    ("THREAT_PAWN_PUSH_EG", "i32"),
    ("THREAT_MINOR_ATTACK_MAJOR_MG", "i32"),
    ("THREAT_MINOR_ATTACK_MAJOR_EG", "i32"),

    # ---- Misc ----
    ("TEMPO_BONUS", "i32"),
]


def load_params():
    """Load params from params_best.json, falling back to engine dump."""
    if os.path.exists("params_best.json"):
        with open("params_best.json") as f:
            return json.load(f)
    print("ERROR: params_best.json not found. Run tuning first or provide a params file.")
    sys.exit(1)


def format_value(key, typ, value):
    """Format a single field value as Rust code."""
    if typ == "i32":
        return str(int(value))
    elif typ == "(i32,i32)":
        return f"({int(value[0])}, {int(value[1])})"
    elif typ.startswith("[i32;"):
        inner = ", ".join(str(int(v)) for v in value)
        return f"[{inner}]"
    elif typ == "bigarray64":
        inner = ", ".join(str(int(v)) for v in value)
        return f"[{inner}]"
    elif typ == "kingsafety12":
        lines = []
        for i, pair in enumerate(value):
            if i == 11:  # last entry → i32::MAX
                lines.append(f"                (i32::MAX, {int(pair[1])})")
            else:
                lines.append(f"                ({int(pair[0])}, {int(pair[1])})")
        return "[\n" + ",\n".join(lines) + "\n            ]"
    return str(value)


def struct_field(name, typ):
    """Generate the struct field declaration."""
    if typ == "i32":
        return f"    pub {name}: i32,"
    elif typ == "(i32,i32)":
        return f"    pub {name}: (i32, i32),"
    elif typ.startswith("[i32;"):
        size = typ.split(";")[1].rstrip("]")
        return f"    pub {name}: [i32; {size}],"
    elif typ == "bigarray64":
        return f'    #[serde(with = "big_array")]\n    pub {name}: [i32; 64],'
    elif typ == "kingsafety12":
        return f"    pub {name}: [(i32, i32); 12],"
    return f"    pub {name}: ???,"


def main():
    params = load_params()

    # Generate struct fields
    struct_lines = "\n".join(struct_field(name, typ) for name, typ in FIELDS)

    # Generate Default impl values
    default_lines = []
    for name, typ in FIELDS:
        if name in params:
            val = format_value(name, typ, params[name])
        else:
            print(f"WARNING: {name} not found in params, using 0")
            val = "0"
        default_lines.append(f"            {name}: {val},")
    defaults_block = "\n".join(default_lines)

    # Generate static PARAMS values (same as defaults)
    static_lines = []
    for name, typ in FIELDS:
        if name in params:
            val = format_value(name, typ, params[name])
        else:
            val = "0"
        static_lines.append(f"    {name}: {val},")
    static_block = "\n".join(static_lines)

    content = f"""#![allow(non_snake_case)]
use serde::{{Serialize, Deserialize, Serializer, Deserializer}};
use serde::de::{{self, SeqAccess, Visitor}};
use std::fmt;

// ---- Serde helpers for large arrays (serde only auto-impls up to [T; 32]) ----

mod big_array {{
    use super::*;

    pub fn serialize<const N: usize, S: Serializer>(arr: &[i32; N], s: S) -> Result<S::Ok, S::Error> {{
        use serde::ser::SerializeTuple;
        let mut tup = s.serialize_tuple(N)?;
        for v in arr {{ tup.serialize_element(v)?; }}
        tup.end()
    }}

    struct BigArrayVisitor<const N: usize>;

    impl<'de, const N: usize> Visitor<'de> for BigArrayVisitor<N> {{
        type Value = [i32; N];

        fn expecting(&self, f: &mut fmt::Formatter) -> fmt::Result {{
            write!(f, "an array of length {{}}", N)
        }}

        fn visit_seq<A: SeqAccess<'de>>(self, mut seq: A) -> Result<Self::Value, A::Error> {{
            let mut arr = [0i32; N];
            for (i, elem) in arr.iter_mut().enumerate() {{
                *elem = seq.next_element()?.ok_or_else(|| de::Error::invalid_length(i, &self))?;
            }}
            Ok(arr)
        }}
    }}

    pub fn deserialize<'de, const N: usize, D: Deserializer<'de>>(d: D) -> Result<[i32; N], D::Error> {{
        d.deserialize_tuple(N, BigArrayVisitor::<N>)
    }}
}}

#[derive(Copy, Clone, Serialize, Deserialize)]
pub struct EvalParams {{
{struct_lines}
}}

impl Default for EvalParams {{
    fn default() -> Self {{
        Self {{
{defaults_block}
        }}
    }}
}}

use std::sync::OnceLock;
use std::cell::UnsafeCell;

struct ParamsCell(UnsafeCell<EvalParams>);
unsafe impl Sync for ParamsCell {{}}

static PARAMS: OnceLock<ParamsCell> = OnceLock::new();

fn cell() -> &'static ParamsCell {{
    PARAMS.get_or_init(|| ParamsCell(UnsafeCell::new(EvalParams::default())))
}}

pub fn get_params() -> &'static EvalParams {{
    unsafe {{ &*cell().0.get() }}
}}

pub fn set_params(params: EvalParams) {{
    unsafe {{ *cell().0.get() = params; }}
}}

pub fn init_params() {{
    cell();
}}

pub fn dump_params() -> String {{
    serde_json::to_string(get_params()).unwrap()
}}
"""

    output_path = os.path.join(ROOT, "src/eval/params.rs")
    with open(output_path, "w") as f:
        f.write(content)

    print(f"Baked {len(FIELDS)} params from params_best.json → {output_path}")


if __name__ == "__main__":
    main()
